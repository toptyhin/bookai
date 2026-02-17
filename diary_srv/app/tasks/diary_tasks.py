"""Celery tasks: plan diary (LLM events), generate entry (RAG + LLM + image)."""
import base64
import io
import json
import logging
import re
import uuid

import boto3
import httpx
from botocore.config import Config
from httpx import HTTPStatusError
from openrouter import OpenRouter
from PIL import Image
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models.diary import Diary
from app.models.diary_entry import DiaryEntry
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)
settings = get_settings()

# Создаем engine и sessionmaker один раз на уровне модуля
_engine = None
_SessionLocal = None


def _get_sync_session() -> Session:
    """Sync SQLAlchemy session for worker."""
    global _engine, _SessionLocal
    if _engine is None:
        _engine = create_engine(settings.DATABASE_URL_SYNC, pool_pre_ping=True)
        _SessionLocal = sessionmaker(_engine, expire_on_commit=False)
    return _SessionLocal()


def _library_get_characters(book_id: uuid.UUID) -> list[dict]:
    """Sync GET Library /internal/books/{book_id}/characters."""
    url = f"{settings.LIBRARY_SERVICE_URL.rstrip('/')}/internal/books/{book_id}/characters"
    with httpx.Client(timeout=30.0) as client:
        r = client.get(url, headers={"X-Internal-Api-Key": settings.INTERNAL_API_KEY})
    r.raise_for_status()
    return r.json()


def _library_patch_character_avatar(character_id: uuid.UUID, avatar_url: str) -> None:
    """Sync PATCH Library /internal/characters/{character_id}/avatar. Raises on error."""
    url = f"{settings.LIBRARY_SERVICE_URL.rstrip('/')}/internal/characters/{character_id}/avatar"
    with httpx.Client(timeout=30.0) as client:
        r = client.patch(
            url,
            json={"avatar_url": avatar_url},
            headers={"X-Internal-Api-Key": settings.INTERNAL_API_KEY},
        )
    r.raise_for_status()


def _library_search_context(book_id: uuid.UUID, query: str, character_name: str | None = None, top_k: int = 5) -> list[str]:
    """Sync POST Library /internal/search/context. Returns list of chunk texts."""
    url = f"{settings.LIBRARY_SERVICE_URL.rstrip('/')}/internal/search/context"
    payload = {"book_id": str(book_id), "query": query, "top_k": top_k}
    if character_name:
        payload["character_name"] = character_name
    with httpx.Client(timeout=30.0) as client:
        r = client.post(url, json=payload, headers={"X-Internal-Api-Key": settings.INTERNAL_API_KEY})
    r.raise_for_status()
    data = r.json()
    return data.get("chunks") or []


def _upload_image_to_s3(entry_id: uuid.UUID, image_bytes: bytes, content_type: str = "image/png") -> str:
    """Upload image bytes to S3, return public or presigned URL. Used when Image API returns bytes."""
    client = boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT_URL,
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
        config=Config(signature_version="s3v4"),
    )
    key = f"{settings.S3_DIARY_IMAGES_PREFIX}/{entry_id}.png"
    client.put_object(
        Bucket=settings.S3_BUCKET,
        Key=key,
        Body=image_bytes,
        ContentType=content_type,
    )
    base = settings.STORAGE_PUBLIC_URL.rstrip("/")
    return f"{base}/{settings.S3_BUCKET}/{key}"


def _upload_avatar_to_s3(character_id: uuid.UUID, image_bytes: bytes, content_type: str = "image/png") -> str:
    """Upload avatar image bytes to S3, return URL. Used by character avatar generation."""
    client = boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT_URL,
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
        config=Config(signature_version="s3v4"),
    )
    key = f"{settings.S3_AVATAR_IMAGES_PREFIX}/{character_id}.png"
    client.put_object(
        Bucket=settings.S3_BUCKET,
        Key=key,
        Body=image_bytes,
        ContentType=content_type,
    )
    base = settings.STORAGE_PUBLIC_URL.rstrip("/")
    return f"{base}/{settings.S3_BUCKET}/{key}"


def _upload_jpeg_to_s3(entry_id: uuid.UUID, image_bytes: bytes) -> str:
    """Upload JPEG bytes to S3 for Instagram (key entry_id-ig.jpg), return public URL."""
    client = boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT_URL,
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
        config=Config(signature_version="s3v4"),
    )
    key = f"{settings.S3_DIARY_IMAGES_PREFIX}/{entry_id}-ig.jpg"
    client.put_object(
        Bucket=settings.S3_BUCKET,
        Key=key,
        Body=image_bytes,
        ContentType="image/jpeg",
    )
    base = settings.STORAGE_PUBLIC_URL.rstrip("/")
    return f"{base}/{settings.S3_BUCKET}/{key}"


def _ensure_jpeg_url_for_instagram(entry_id: uuid.UUID, image_url: str) -> str:
    """Download image from URL, convert to JPEG if needed, upload to S3 as -ig.jpg, return URL."""
    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        r = client.get(image_url)
    r.raise_for_status()
    raw = r.content
    img = Image.open(io.BytesIO(raw))
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    elif img.mode != "RGB":
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return _upload_jpeg_to_s3(entry_id, buf.getvalue())


def _instagram_create_container(ig_user_id: str, access_token: str, image_url: str, caption: str) -> str:
    """Create Instagram media container. Returns creation_id for media_publish."""
    url = f"https://graph.instagram.com/{ig_user_id}/media"
    params = {"image_url": image_url, "caption": caption[:2200], "access_token": access_token}
    with httpx.Client(timeout=30.0) as client:
        r = client.post(url, params=params)
    r.raise_for_status()
    data = r.json()
    creation_id = data.get("id")
    if not creation_id:
        raise ValueError("Instagram API did not return creation id")
    return creation_id


def _instagram_publish(ig_user_id: str, access_token: str, creation_id: str) -> None:
    """Publish Instagram media container."""
    url = f"https://graph.instagram.com/{ig_user_id}/media_publish"
    params = {"creation_id": creation_id, "access_token": access_token}
    with httpx.Client(timeout=30.0) as client:
        r = client.post(url, params=params)
    r.raise_for_status()


def _generate_image_openrouter(prompt: str, image_config: dict | None = None) -> bytes | None:
    """Generate image via OpenRouter FLUX. Returns decoded image bytes or None on failure."""
    if not (settings.OPENROUTER_API_KEY or "").strip():
        logger.warning("OPENROUTER_API_KEY not set, skipping image generation")
        return None
    if not (settings.OPENROUTER_IMAGE_MODEL or "").strip():
        logger.warning("OPENROUTER_IMAGE_MODEL not set, skipping image generation")
        return None
    try:
        with OpenRouter(api_key=settings.OPENROUTER_API_KEY) as open_router:
            resp = open_router.chat.send(
                messages=[{"role": "user", "content": prompt}],
                model=settings.OPENROUTER_IMAGE_MODEL,
                modalities=["image"],
                stream=False,
                image_config=image_config,
            )
        choices = getattr(resp, "choices", None) or []
        if not choices:
            logger.warning("OpenRouter image: no choices in response")
            return None
        msg = getattr(choices[0], "message", None)
        if not msg:
            logger.warning("OpenRouter image: no message in first choice")
            return None
        images = getattr(msg, "images", None) or []
        if not images:
            logger.warning("OpenRouter image: no images in message")
            return None
        first_image = images[0]
        image_url_obj = getattr(first_image, "image_url", None)
        if not image_url_obj:
            logger.warning("OpenRouter image: no image_url in first image")
            return None
        data_url = getattr(image_url_obj, "url", None) or ""
        if not data_url.startswith("data:"):
            logger.warning("OpenRouter image: unexpected url format")
            return None
        # data:image/png;base64,<payload>
        if ";base64," in data_url:
            b64 = data_url.split(";base64,", 1)[1]
        else:
            logger.warning("OpenRouter image: no base64 in data url")
            return None
        return base64.b64decode(b64)
    except Exception as e:
        logger.exception("OpenRouter image generation failed: %s", e)
        return None


def _diary_callback(event_type: str, entry_id: uuid.UUID, text_content: str | None = None, image_url: str | None = None, error_message: str | None = None) -> None:
    """Sync POST Diary /internal/callback."""
    url = f"{settings.DIARY_SERVICE_URL.rstrip('/')}/internal/callback"
    payload = {"event_type": event_type, "entry_id": str(entry_id)}
    if text_content is not None:
        payload["text_content"] = text_content
    if image_url is not None:
        payload["image_url"] = image_url
    if error_message is not None:
        payload["error_message"] = error_message
    with httpx.Client(timeout=30.0) as client:
        r = client.post(url, json=payload, headers={"X-Internal-Api-Key": settings.INTERNAL_API_KEY})
    r.raise_for_status()


def _llm_events(character_name: str, num_entries: int) -> list[str]:
    """Call OpenRouter to suggest N diary event titles (chronological)."""
    if not settings.OPENROUTER_API_KEY:
        return [f"Event {i+1}" for i in range(num_entries)]
    prompt = f"""Suggest exactly {num_entries} emotionally significant diary events for a character named "{character_name}" in chronological order.
Return a JSON array of strings, e.g. ["First meeting", "Conflict", ...]. No other text."""
    try:
        with OpenRouter(api_key=settings.OPENROUTER_API_KEY) as open_router:
            resp = open_router.chat.send(
                messages=[
                    {"role": "system", "content": "You output only a valid JSON array of strings."},
                    {"role": "user", "content": prompt},
                ],
                model=settings.OPENROUTER_LLM_MODEL,
                stream=False,
            )
        choices = getattr(resp, "choices", None) or []
        first = choices[0] if choices else None
        msg = getattr(first, "message", first) if first else None
        content = (getattr(msg, "content", None) or "").strip()
        if content.startswith("```"):
            content = re.sub(r"^```\w*\n?", "", content).rstrip("`")
        data = json.loads(content)
        if isinstance(data, list):
            return [str(x)[:500] for x in data[:num_entries]]
    except Exception as e:
        logger.warning("LLM events failed: %s", e)
    return [f"Event {i+1}" for i in range(num_entries)]


def _get_next_order_index_sync(db: Session, diary_id: uuid.UUID) -> int:
    """Sync version: get next order_index for new entry (max + 1, or 1 if no entries)."""
    result = db.execute(
        select(func.max(DiaryEntry.order_index))
        .where(DiaryEntry.diary_id == diary_id)
    )
    max_index = result.scalar_one_or_none()
    return (max_index or 0) + 1


def _get_next_event_title(book_id: uuid.UUID, character_id: uuid.UUID, order_index: int, character_name: str) -> tuple[str, str | None]:
    """Get event title for given order_index from Library or generate via LLM if needed.
    Returns (event_title, event_context)."""
    characters = _library_get_characters(book_id)
    character = next((c for c in characters if str(c["id"]) == str(character_id)), None)
    if not character:
        logger.warning("_get_next_event_title: character not found character_id=%s", character_id)
        # Generate single event via LLM
        events_llm = _llm_events(character_name, 1)
        return (events_llm[0] if events_llm else f"Event {order_index}", None)
    
    events = character.get("events") or []
    if not events:
        logger.info("_get_next_event_title: no events from Library, generating via LLM order_index=%s", order_index)
        events_llm = _llm_events(character_name, 1)
        return (events_llm[0] if events_llm else f"Event {order_index}", None)
    
    # Find event with matching order_index (events are 0-indexed in list, but order_index is 1-indexed)
    if order_index <= len(events):
        ev = events[order_index - 1]
        if isinstance(ev, dict):
            title = str(ev.get("event_title", ""))[:512]
            ctx = (ev.get("event_context") or "").strip() or None
        else:
            title = str(ev)[:512]
            ctx = None
        if title.strip():
            return (title, ctx)
    
    # If order_index exceeds available events, generate new one via LLM
    logger.info("_get_next_event_title: order_index=%s exceeds available events (%s), generating via LLM", order_index, len(events))
    events_llm = _llm_events(character_name, 1)
    return (events_llm[0] if events_llm else f"Event {order_index}", None)


def _llm_diary_text(character_name: str, event_title: str, tone: str | None, context_chunks: list[str], character_description: str | None = None) -> str:
    """Generate one diary entry text via OpenRouter."""
    context = "\n\n".join(context_chunks[:5]) if context_chunks else "(no context)"
    tone_str = tone or "neutral"
    character_traits = ""
    if character_description and character_description.strip():
        character_traits = f"\nCharacter traits: {character_description.strip()}"
    prompt = f"""You write a diary entry in first person as the character "{character_name}".{character_traits}
Event: {event_title}. Tone: {tone_str}.
Use this book context if relevant:\n{context[:8000]}\n\nWrite one short diary entry (2-4 sentences)."""
    if not settings.OPENROUTER_API_KEY:
        return f"[Diary entry about {event_title}]"
    try:
        with OpenRouter(api_key=settings.OPENROUTER_API_KEY) as open_router:
            resp = open_router.chat.send(
                messages=[{"role": "user", "content": prompt}],
                model=settings.OPENROUTER_LLM_MODEL,
                stream=False,
            )
        choices = getattr(resp, "choices", None) or []
        first = choices[0] if choices else None
        msg = getattr(first, "message", first) if first else None
        content = (getattr(msg, "content", None) or "").strip()
        return content[:20000] if content else f"[Entry: {event_title}]"
    except Exception as e:
        logger.warning("LLM diary text failed: %s", e)
        return f"[Entry: {event_title}]"


@celery_app.task(bind=True, name="diary.tasks.generate_character_avatar", max_retries=2)
def task_generate_character_avatar(self, character_id: str, book_id: str) -> None:
    """Generate avatar image from character visual_description, upload to S3, update Library."""
    cid = uuid.UUID(character_id)
    bid = uuid.UUID(book_id)
    try:
        characters = _library_get_characters(bid)
        character = next((c for c in characters if str(c["id"]) == str(cid)), None)
        if not character:
            logger.error("generate_character_avatar: character not found character_id=%s", character_id)
            return
        # Skip if avatar already exists (idempotent: avoid re-generating on double enqueue)
        if character.get("avatar_url"):
            logger.info("generate_character_avatar: skip, avatar exists character_id=%s", character_id)
            return
        visual_description = (character.get("visual_description") or "").strip()
        if not visual_description:
            logger.warning("generate_character_avatar: no visual_description for character_id=%s", character_id)
            return
        prompt = f"Portrait, head and shoulders, realistic style. Character: {visual_description}. No text in image."
        image_config = {"aspect_ratio": "3:4"}
        image_bytes = _generate_image_openrouter(prompt, image_config=image_config)
        if not image_bytes:
            logger.warning("generate_character_avatar: image generation returned None character_id=%s", character_id)
            raise Exception("OpenRouter image generation failed")
        avatar_url = _upload_avatar_to_s3(cid, image_bytes)
        _library_patch_character_avatar(cid, avatar_url)
        logger.info("generate_character_avatar: done character_id=%s avatar_url=%s", character_id, avatar_url[:80])
    except Exception as e:
        logger.exception("generate_character_avatar failed character_id=%s book_id=%s: %s", character_id, book_id, e)
        raise self.retry(exc=e)


@celery_app.task(bind=True, name="diary.tasks.plan_diary")
def task_plan_diary(self, diary_id: str) -> None:
    """Planning: get character from Library, LLM for events, create diary_entries, enqueue generate_entry for each."""
    did = uuid.UUID(diary_id)
    db = _get_sync_session()
    try:
        diary = db.execute(select(Diary).where(Diary.id == did)).scalar_one_or_none()
        if not diary:
            logger.error("plan_diary: diary not found diary_id=%s", diary_id)
            return
        logger.info("plan_diary: start diary_id=%s book_id=%s character_id=%s", diary_id, diary.book_id, diary.character_id)
        characters = _library_get_characters(diary.book_id)
        logger.info("plan_diary: got %s characters from Library", len(characters))
        character = next((c for c in characters if str(c["id"]) == str(diary.character_id)), None)
        if not character:
            logger.warning("plan_diary: character_id=%s not found among %s characters", diary.character_id, len(characters))
        character_name = character.get("name", "Character") if character else "Character"
        num_entries = 10
        if diary.settings and isinstance(diary.settings, dict):
            num_entries = int(diary.settings.get("num_entries", 10))
        events = character.get("events") if character else []
        events_source = "library"
        if not events:
            logger.info("plan_diary: no events from Library, falling back to LLM for num_entries=%s", num_entries)
            events_llm = _llm_events(character_name, num_entries)
            events = [{"event_title": t} for t in events_llm]
            events_source = "llm"
        logger.info("plan_diary: events_count=%s source=%s", len(events), events_source)
        created_count = 0
        for i, ev in enumerate(events):
            if isinstance(ev, dict):
                title = str(ev.get("event_title", ""))[:512]
                ctx = (ev.get("event_context") or "").strip() or None
            else:
                title = str(ev)[:512]
                ctx = None
            if not title.strip():
                logger.warning("plan_diary: skipping event at index %s (empty title) ev=%s", i, ev)
                continue
            entry = DiaryEntry(
                diary_id=diary.id,
                order_index=i + 1,
                event_title=title,
                event_context=ctx,
                status="pending_text",
            )
            db.add(entry)
            created_count += 1
        logger.info("plan_diary: created %s diary_entries (skipped %s)", created_count, len(events) - created_count)
        diary.status = "generating"
        db.commit()
        # Enqueue generate_entry for each (entries are now in DB)
        db2 = _get_sync_session()
        try:
            result = db2.execute(select(DiaryEntry).where(DiaryEntry.diary_id == did).order_by(DiaryEntry.order_index))
            entries = list(result.scalars().all())
            logger.info("plan_diary: enqueuing generate_entry for %s entries", len(entries))
            for e in entries:
                task_generate_entry.delay(str(e.id))
                logger.debug("plan_diary: enqueued entry_id=%s order_index=%s event_title=%s", e.id, e.order_index, (e.event_title or "")[:80])
            logger.info("plan_diary: done diary_id=%s entries_created=%s tasks_enqueued=%s", diary_id, created_count, len(entries))
        finally:
            db2.close()
    except Exception as e:
        logger.exception("plan_diary failed diary_id=%s", diary_id)
        try:
            db.rollback()
            diary = db.execute(select(Diary).where(Diary.id == did)).scalar_one_or_none()
            if diary:
                diary.status = "failed"
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


@celery_app.task(bind=True, name="diary.tasks.generate_entry", max_retries=3)
def task_generate_entry(self, entry_id: str) -> None:
    """Generate one entry: RAG via Library, LLM text, callback; then image via OpenRouter FLUX, S3, callback."""
    eid = uuid.UUID(entry_id)
    db = _get_sync_session()
    entry = None
    diary = None
    text_content = None
    try:
        entry = db.execute(select(DiaryEntry).where(DiaryEntry.id == eid)).scalar_one_or_none()
        if not entry:
            logger.error("generate_entry: entry not found entry_id=%s", entry_id)
            return
        # Skip if already completed with image (idempotent: avoid re-generating on double enqueue)
        if entry.status == "completed" and entry.image_url:
            logger.info("generate_entry: skip already completed entry_id=%s", entry_id)
            db.close()
            return
        diary = db.execute(select(Diary).where(Diary.id == entry.diary_id)).scalar_one_or_none()
        if not diary:
            logger.error("generate_entry: diary not found for entry_id=%s diary_id=%s", entry_id, entry.diary_id)
            return
        logger.info("generate_entry: start entry_id=%s diary_id=%s order_index=%s event_title=%s", entry_id, entry.diary_id, entry.order_index, (entry.event_title or "")[:80])
        character_name = None
        character_description = None
        try:
            characters = _library_get_characters(diary.book_id)
            character = next((c for c in characters if str(c["id"]) == str(diary.character_id)), None)
            if character:
                character_name = character.get("name")
                character_description = character.get("description")
        except Exception as e:
            logger.warning("generate_entry: get characters failed entry_id=%s: %s", entry_id, e)

        # Context: use event_context (exact excerpt from book) if available, else RAG search
        if entry.event_context and entry.event_context.strip():
            context_chunks = [entry.event_context]
            context_source = "event_context"
        else:
            context_chunks = _library_search_context(
                diary.book_id, entry.event_title, character_name=character_name
            )
            context_source = "rag"
        logger.info("generate_entry: context source=%s chunks_count=%s entry_id=%s", context_source, len(context_chunks), entry_id)
        tone = None
        if diary.settings and isinstance(diary.settings, dict):
            tone = diary.settings.get("tone")
        text_content = _llm_diary_text(
            character_name or "Character", entry.event_title, tone, context_chunks, character_description
        )
        _diary_callback("text_done", eid, text_content=text_content)
        logger.info("generate_entry: text_done entry_id=%s", entry_id)
    except Exception as e:
        logger.exception("generate_entry failed entry_id=%s error=%s", entry_id, e)
        try:
            _diary_callback("text_failed", eid, error_message=str(e)[:500])
        except Exception:
            pass
        raise self.retry(exc=e)

    # Image phase: no retry; on failure only callback image_failed so entry stays text_done
    if entry is None or diary is None:
        db.close()
        return
    # Reload entry: may have been updated by parallel task or callback; skip if image already exists
    db.refresh(entry)
    if entry.image_url:
        logger.info("generate_entry: skip image phase, already exists entry_id=%s", entry_id)
        db.close()
        return
    try:
        characters = _library_get_characters(diary.book_id)
        character = next((c for c in characters if str(c["id"]) == str(diary.character_id)), None)
        visual_description = (character.get("visual_description") or "").strip() if character else ""
        scene_summary = (text_content or "")[:500].replace("\n", " ")
        prompt = (
            f"Diary scene, one moment. Event: {entry.event_title}. "
            f"Scene: {scene_summary or 'No description'}. "
            f"Character appearance: {visual_description or 'person'}. "
            "Style: consistent, storybook. No text in image."
        )
        image_bytes = _generate_image_openrouter(prompt, image_config={"aspect_ratio": "4:3"})
        if image_bytes:
            image_url = _upload_image_to_s3(eid, image_bytes)
            _diary_callback("image_done", eid, image_url=image_url)
            logger.info("generate_entry: image_done entry_id=%s", entry_id)
        else:
            _diary_callback("image_failed", eid, error_message="Image generation returned no data")
            logger.info("generate_entry: image_failed (no image) entry_id=%s", entry_id)
    except Exception as e:
        logger.exception("generate_entry: image phase failed entry_id=%s: %s", entry_id, e)
        try:
            _diary_callback("image_failed", eid, error_message=str(e)[:500])
        except Exception:
            pass
    finally:
        db.close()


@celery_app.task(bind=True, name="diary.tasks.create_single_entry")
def task_create_single_entry(self, user_id: str, book_id: str, character_id: str, entry_id: str | None = None) -> None:
    """Create or update single diary entry: find/create diary, get next event, update/create entry, enqueue generation."""
    uid = uuid.UUID(user_id)
    bid = uuid.UUID(book_id)
    cid = uuid.UUID(character_id)
    db = _get_sync_session()
    try:
        # Get character info first (needed for both diary creation and event selection)
        characters = _library_get_characters(bid)
        character = next((c for c in characters if str(c["id"]) == str(cid)), None)
        if not character:
            logger.error("create_single_entry: character not found character_id=%s", cid)
            return
        character_name = character.get("name", "Character")
        
        # Get or create diary
        diary_stmt = select(Diary).where(
            Diary.user_id == uid,
            Diary.book_id == bid,
            Diary.character_id == cid,
        )
        diary = db.execute(diary_stmt).scalar_one_or_none()
        if not diary:
            logger.info("create_single_entry: creating new diary user_id=%s book_id=%s character_id=%s", uid, bid, cid)
            diary = Diary(
                user_id=uid,
                book_id=bid,
                character_id=cid,
                status="generating",
            )
            db.add(diary)
            db.flush()
            db.refresh(diary)
        else:
            logger.info("create_single_entry: found existing diary diary_id=%s status=%s", diary.id, diary.status)
        
        # If entry_id provided, update existing entry; otherwise create new one
        if entry_id:
            eid = uuid.UUID(entry_id)
            entry = db.execute(select(DiaryEntry).where(DiaryEntry.id == eid)).scalar_one_or_none()
            if entry and entry.diary_id == diary.id:
                logger.info("create_single_entry: updating existing entry entry_id=%s", entry_id)
                # Get event title for this entry's order_index
                event_title, event_context = _get_next_event_title(bid, cid, entry.order_index, character_name)
                entry.event_title = event_title
                entry.event_context = event_context
                entry.status = "pending_text"
                db.commit()
                db.refresh(entry)
            else:
                logger.warning("create_single_entry: entry not found or wrong diary entry_id=%s", entry_id)
                entry = None
        else:
            entry = None
        
        # Create new entry if not updating existing one
        if not entry:
            # Get next order_index
            next_order = _get_next_order_index_sync(db, diary.id)
            logger.info("create_single_entry: next_order_index=%s diary_id=%s", next_order, diary.id)
            
            # Get next event title
            event_title, event_context = _get_next_event_title(bid, cid, next_order, character_name)
            logger.info("create_single_entry: event_title=%s order_index=%s", event_title[:80], next_order)
            
            # Create entry
            entry = DiaryEntry(
                diary_id=diary.id,
                order_index=next_order,
                event_title=event_title,
                event_context=event_context,
                status="pending_text",
            )
            db.add(entry)
        
        # Update diary status to generating
        diary.status = "generating"
        db.commit()
        db.refresh(entry)
        
        # Enqueue generation
        task_generate_entry.delay(str(entry.id))
        logger.info("create_single_entry: entry_id=%s order_index=%s enqueued generation", entry.id, entry.order_index)
    except HTTPStatusError as e:
        if e.response.status_code == 404:
            logger.error(
                "create_single_entry: book/characters not found (404) book_id=%s — book may not exist or analysis not done. Skipping retry.",
                bid,
            )
            try:
                db.rollback()
                if entry_id:
                    eid = uuid.UUID(entry_id)
                    entry = db.execute(select(DiaryEntry).where(DiaryEntry.id == eid)).scalar_one_or_none()
                    if entry:
                        entry.status = "failed"
                        db.commit()
                        _diary_callback("text_failed", eid, error_message="Book not found or characters not extracted yet")
            except Exception:
                pass
        else:
            logger.exception("create_single_entry failed user_id=%s book_id=%s character_id=%s", uid, bid, cid)
            try:
                db.rollback()
            except Exception:
                pass
            raise self.retry(exc=e)
    except Exception as e:
        logger.exception("create_single_entry failed user_id=%s book_id=%s character_id=%s", uid, bid, cid)
        try:
            db.rollback()
        except Exception:
            pass
        raise self.retry(exc=e)
    finally:
        db.close()


@celery_app.task(bind=True, name="diary.tasks.post_diary_to_instagram", max_retries=2)
def task_post_diary_to_instagram(self, entry_id: str) -> None:
    """After a diary entry has image_done: optionally post it to Instagram (caption from text_content, image as JPEG)."""
    if not settings.INSTAGRAM_ENABLED or not (settings.INSTAGRAM_ACCESS_TOKEN or "").strip() or not (settings.INSTAGRAM_USER_ID or "").strip():
        logger.debug("post_diary_to_instagram: disabled or missing config, skip entry_id=%s", entry_id)
        return
    eid = uuid.UUID(entry_id)
    db = _get_sync_session()
    try:
        entry = db.execute(select(DiaryEntry).where(DiaryEntry.id == eid)).scalar_one_or_none()
        if not entry:
            logger.warning("post_diary_to_instagram: entry not found entry_id=%s", entry_id)
            return
        if not entry.image_url:
            logger.warning("post_diary_to_instagram: no image_url entry_id=%s", entry_id)
            return
        caption_parts = []
        if entry.event_title:
            caption_parts.append(entry.event_title.strip())
        if entry.text_content:
            caption_parts.append(entry.text_content.strip())
        caption = "\n\n".join(caption_parts).strip() or "Diary entry"
        caption = caption[:2200]
        jpeg_url = _ensure_jpeg_url_for_instagram(eid, entry.image_url)
        creation_id = _instagram_create_container(
            settings.INSTAGRAM_USER_ID, settings.INSTAGRAM_ACCESS_TOKEN, jpeg_url, caption
        )
        _instagram_publish(settings.INSTAGRAM_USER_ID, settings.INSTAGRAM_ACCESS_TOKEN, creation_id)
        logger.info("post_diary_to_instagram: published entry_id=%s", entry_id)
    except Exception as e:
        logger.exception("post_diary_to_instagram failed entry_id=%s: %s", entry_id, e)
        raise self.retry(exc=e)
    finally:
        db.close()


@celery_app.task(bind=True, name="diary.tasks.daily_entry_cron")
def task_daily_entry_cron(self) -> None:
    """Cron orchestrator: find all active diaries and create entry for each."""
    db = _get_sync_session()
    try:
        # Get all active diaries (status generating or completed)
        diaries_stmt = select(Diary).where(
            Diary.status.in_(["generating", "completed"])
        )
        diaries = list(db.execute(diaries_stmt).scalars().all())
        logger.info("daily_entry_cron: found %s active diaries", len(diaries))
        
        enqueued = 0
        for diary in diaries:
            try:
                task_create_single_entry.delay(
                    str(diary.user_id),
                    str(diary.book_id),
                    str(diary.character_id),
                    None,  # No entry_id for cron - create new entry
                )
                enqueued += 1
                logger.debug("daily_entry_cron: enqueued diary_id=%s user_id=%s", diary.id, diary.user_id)
            except Exception as e:
                logger.warning("daily_entry_cron: failed to enqueue diary_id=%s: %s", diary.id, e)
        
        logger.info("daily_entry_cron: completed enqueued=%s total=%s", enqueued, len(diaries))
    except Exception as e:
        logger.exception("daily_entry_cron failed")
        raise self.retry(exc=e)
    finally:
        db.close()
