"""Celery task: analyze book (extract, chunk, embed, extract characters)."""
import io
import json
import logging
import re
import uuid
from typing import Any, List, Optional, Union

import ebooklib
from ebooklib import epub
from openrouter import OpenRouter
from openrouter.errors import ResponseValidationError
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.tasks.celery_app import celery_app

# Optional: llama_index for semantic chunking (fallback to simple chunker on import/usage error)
try:
    from llama_index.core.base.embeddings.base import BaseEmbedding
    from llama_index.core.node_parser import SemanticSplitterNodeParser
    from llama_index.core.schema import Document

    _LLAMA_INDEX_AVAILABLE = True
except ImportError:
    _LLAMA_INDEX_AVAILABLE = False

logger = logging.getLogger(__name__)
settings = get_settings()

# Создаем engine и sessionmaker один раз на уровне модуля
_engine = None
_SessionLocal = None

LOG_PREFIX = "[analyze_book]"

CONTEXT_TOKENS = 8192
CHARS_PER_TOKEN = 4
# Conservative ratio for token estimation: many tokenizers use ~2.5-3 chars/token for non-ASCII
CHARS_PER_TOKEN_SAFE = 3
CONTEXT_CHARS = CONTEXT_TOKENS * CHARS_PER_TOKEN  # 32768
RESERVED_TOKENS = 2048  # prompt template + system + JSON output
# Safety cap: most models have 128K context; avoid exceeding even when config is wrong
MAX_EXCERPT_TOKENS = 100_000


def _format_openrouter_error(exc: Exception) -> str:
    """Extract human-readable error from OpenRouter API when response is 200 but body contains error."""
    if isinstance(exc, ResponseValidationError) and getattr(exc, "body", None):
        try:
            data = json.loads(exc.body)
            if isinstance(data, dict) and "error" in data:
                err = data["error"]
                if isinstance(err, dict) and "message" in err:
                    return f"OpenRouter API error: {err['message']}"
        except (json.JSONDecodeError, TypeError):
            pass
    return str(exc)


def _get_llm_excerpt_chars() -> int:
    """Max characters for excerpt in LLM requests, derived from model context length.
    Uses conservative chars/token ratio and safety cap to avoid context length errors."""
    s = get_settings()
    excerpt_tokens = max(0, s.OPENROUTER_LLM_CONTEXT_LENGTH - RESERVED_TOKENS)
    excerpt_tokens = min(excerpt_tokens, MAX_EXCERPT_TOKENS)
    result = excerpt_tokens * CHARS_PER_TOKEN_SAFE
    logger.info(
        "%s _get_llm_excerpt_chars model=%s context_len=%s excerpt_tokens=%s excerpt_chars=%s",
        LOG_PREFIX, s.OPENROUTER_LLM_MODEL, s.OPENROUTER_LLM_CONTEXT_LENGTH, excerpt_tokens, result
    )
    return result


def _set_book_failed(book_id: str, step: str, error: Exception) -> None:
    """Set book status to failed and store error details in metadata for debugging."""
    err_msg = f"{type(error).__name__}: {_format_openrouter_error(error)}"
    metadata = json.dumps({"last_error": err_msg[:2000], "failed_step": step})
    db = _get_sync_session()
    try:
        db.execute(
            text("UPDATE books SET status = 'failed', metadata = CAST(:meta AS jsonb) WHERE id = :id"),
            {"id": book_id, "meta": metadata},
        )
        db.commit()
        logger.error("%s book_id=%s status=failed step=%s error=%s", LOG_PREFIX, book_id, step, err_msg)
    finally:
        db.close()


def _get_sync_session():
    """Sync SQLAlchemy session for worker."""
    global _engine, _SessionLocal
    if _engine is None:
        _engine = create_engine(settings.DATABASE_URL_SYNC, pool_pre_ping=True)
        _SessionLocal = sessionmaker(_engine, expire_on_commit=False)
    return _SessionLocal()


def _download_epub_bytes(book_id: uuid.UUID, user_id: int) -> bytes:
    """Download book file from S3."""
    import boto3
    from botocore.config import Config
    client = boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT_URL,
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
        config=Config(signature_version="s3v4"),
    )
    key = f"{user_id}/{book_id}.epub"
    buffer = io.BytesIO()
    client.download_fileobj(settings.S3_BUCKET, key, buffer)
    return buffer.getvalue()


def _extract_epub_metadata(data: bytes) -> tuple[str, str, dict[str, Any]]:
    """Extract title, author, and metadata from EPUB (Dublin Core). Returns (title, author, metadata_dict)."""
    book = epub.read_epub(io.BytesIO(data))
    title = ""
    author = ""
    meta: dict[str, Any] = {}

    def _first(items: list, default: str = "") -> str:
        if items and len(items) > 0 and len(items[0]) > 0:
            return str(items[0][0]).strip()[:512]
        return default

    try:
        titles = book.get_metadata("DC", "title")
        title = _first(titles) if titles else ""
    except Exception:
        pass

    try:
        creators = book.get_metadata("DC", "creator")
        author = _first(creators) if creators else ""
    except Exception:
        pass

    for ns_key, attr, default in [
        ("DC", "publisher", None),
        ("DC", "language", None),
        ("DC", "identifier", None),
        ("DC", "subject", None),
    ]:
        try:
            values = book.get_metadata(ns_key, attr)
            if values and values[0][0]:
                val = str(values[0][0]).strip()[:512]
                if val and attr not in meta:
                    meta[attr] = val
        except Exception:
            pass

    return title, author, meta


def _extract_text_from_epub(data: bytes) -> Union[list[str], str]:
    """Extract plain text from epub bytes. Returns list of chapter texts (by spine order) or single string if not splittable."""
    book = epub.read_epub(io.BytesIO(data))

    def _html_to_text(html: bytes) -> str:
        s = html.decode("utf-8", errors="replace")
        s = re.sub(r"<[^>]+>", " ", s)
        s = re.sub(r"\s+", " ", s).strip()
        return s

    parts: list[str] = []
    if getattr(book, "spine", None):
        for idref, _ in book.spine:
            if not idref:
                continue
            item = book.get_item_with_id(idref)
            if item is None or item.get_type() != ebooklib.ITEM_DOCUMENT:
                continue
            text_content = _html_to_text(item.get_content())
            if text_content:
                parts.append(text_content)

    if len(parts) >= 2:
        return parts

    # Fallback: single string (order not guaranteed)
    parts = []
    for item in book.get_items():
        if item.get_type() != ebooklib.ITEM_DOCUMENT:
            continue
        text_content = _html_to_text(item.get_content())
        if text_content:
            parts.append(text_content)
    return "\n\n".join(parts)


def _chunk_by_sentences(text: str, max_chars: int) -> list[str]:
    """Split text into chunks by sentence boundaries; no mid-word cuts. Each chunk <= max_chars."""
    text = text.strip()
    if not text or len(text) <= max_chars:
        return [text] if text else []

    # Split on whitespace that follows sentence-ending punctuation
    sentences = re.split(r"(?<=[.!?])\s+", text)
    sentences = [s.strip() for s in sentences if s.strip()]

    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for sent in sentences:
        sent_len = len(sent) + (1 if current else 0)  # +1 for space between
        if current_len + sent_len <= max_chars or not current:
            current.append(sent)
            current_len += sent_len
        else:
            if current:
                chunks.append(" ".join(current))
            current = [sent]
            current_len = len(sent)

    if current:
        chunks.append(" ".join(current))
    return chunks


def _chunk_units(
    units: list[str], context_chars: int
) -> list[tuple[str, int, int | None]]:
    """Chunk list of units (chapters or single full text). Returns (text, page_number, chapter_index)."""
    result: list[tuple[str, int, int | None]] = []
    for ch_idx, unit in enumerate(units):
        unit = unit.strip()
        if not unit:
            continue
        if len(unit) <= context_chars:
            result.append((unit, 0, ch_idx if len(units) > 1 else None))
        else:
            for chunk in _chunk_by_sentences(unit, context_chars):
                if chunk:
                    result.append((chunk, 0, ch_idx if len(units) > 1 else None))
    return result


def _chunk_text(full_text: str) -> list[tuple[str, int]]:
    """Chunk text ~768 tokens (~3000 chars), overlap ~100 tokens (~400 chars). Returns (text, page)."""
    # Approx 4 chars per token; chunk_size 768, overlap 100
    chunk_chars = 3000
    overlap_chars = 400
    if len(full_text) <= chunk_chars:
        return [(full_text.strip(), 0)] if full_text.strip() else []
    chunks = []
    start = 0
    while start < len(full_text):
        end = start + chunk_chars
        chunk = full_text[start:end]
        # Try to break at sentence or paragraph
        if end < len(full_text):
            for sep in ("\n\n", "\n", ". ", " "):
                last = chunk.rfind(sep)
                if last > chunk_chars // 2:
                    chunk = chunk[: last + len(sep)]
                    end = start + len(chunk)
                    break
        chunk = chunk.strip()
        if chunk:
            chunks.append((chunk, 0))
        start = end - overlap_chars
    return chunks


def _chunk_text_semantic(full_text: str) -> list[tuple[str, int]]:
    """Chunk text using SemanticSplitterNodeParser (llama_index). Returns (text, page). Fallback not applied here."""
    if not _LLAMA_INDEX_AVAILABLE:
        raise RuntimeError("llama_index not available")

    class OpenRouterEmbedding(BaseEmbedding):
        """Sync embedding via OpenRouter for use in SemanticSplitterNodeParser."""

        api_key: str = ""
        model: str = ""

        def _get_text_embedding(self, text: str) -> List[float]:
            with OpenRouter(api_key=self.api_key or settings.OPENROUTER_API_KEY) as open_router:
                resp = open_router.embeddings.generate(
                    input=[text],
                    model=self.model or settings.EMBEDDING_MODEL_OPENROUTER,
                )
            order = sorted(resp.data, key=lambda d: d.index)
            return order[0].embedding if order else []

        def _get_query_embedding(self, query: str) -> List[float]:
            return self._get_text_embedding(query)

        async def _aget_query_embedding(self, query: str) -> List[float]:
            return self._get_query_embedding(query)

        def _get_text_embeddings(self, texts: List[str]) -> List[List[float]]:
            if not texts:
                return []
            with OpenRouter(api_key=self.api_key or settings.OPENROUTER_API_KEY) as open_router:
                resp = open_router.embeddings.generate(
                    input=texts,
                    model=self.model or settings.EMBEDDING_MODEL_OPENROUTER,
                )
            order = sorted(resp.data, key=lambda d: d.index)
            return [d.embedding for d in order]

    embed_model = OpenRouterEmbedding(
        api_key=settings.OPENROUTER_API_KEY,
        model=settings.EMBEDDING_MODEL_OPENROUTER,
        model_name=settings.EMBEDDING_MODEL_OPENROUTER,
    )
    parser = SemanticSplitterNodeParser(
        embed_model=embed_model,
        buffer_size=1,
        breakpoint_percentile_threshold=95,
    )
    doc = Document(text=full_text)
    nodes = parser.get_nodes_from_documents([doc])
    return [(node.get_content(), 0) for node in nodes if node.get_content().strip()]


def _chunk_text_with_fallback(full_text: str) -> list[tuple[str, int]]:
    """Use semantic chunking by default; on any error fall back to simple _chunk_text."""
    try:
        chunks = _chunk_text_semantic(full_text)
        if chunks:
            logger.info("%s step=chunk method=semantic chunks_count=%s", LOG_PREFIX, len(chunks))
            return chunks
    except Exception as e:
        logger.warning("%s step=chunk semantic failed, using fallback: %s", LOG_PREFIX, e)
    chunks = _chunk_text(full_text)
    logger.info("%s step=chunk method=fallback chunks_count=%s", LOG_PREFIX, len(chunks))
    return chunks


def _embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed texts via OpenRouter SDK. При тестировании: если кэш не пуст — отдаём его."""
    # cache_path = settings.EMBED_CACHE_PATH
    if not texts:
        return []
    # try:
    #     with open(cache_path, "r", encoding="utf-8") as f:
    #         content = f.read().strip()
    #     if content:
    #         cached = json.loads(content)
    #         if isinstance(cached, list) and len(cached) >= len(texts):
    #             logger.info("%s using cached embeddings from %s (count=%s)", LOG_PREFIX, cache_path, len(texts))
    #             return cached[: len(texts)]
    # except (FileNotFoundError, json.JSONDecodeError, OSError):
    #     pass
    logger.info("%s embed texts: model=%s texts_count=%s", LOG_PREFIX, settings.EMBEDDING_MODEL_OPENROUTER, len(texts))
    with OpenRouter(api_key=settings.OPENROUTER_API_KEY) as open_router:
        resp = open_router.embeddings.generate(
            input=texts,
            model=settings.EMBEDDING_MODEL_OPENROUTER,
        )
    # CreateEmbeddingsResponse: data — список с полями index, embedding
    order = sorted(resp.data, key=lambda d: d.index)
    vectors = [d.embedding for d in order]
    # try:
    #     with open(cache_path, "w", encoding="utf-8") as f:
    #         json.dump(vectors, f)
    #     logger.info("%s wrote embeddings cache to %s (count=%s)", LOG_PREFIX, cache_path, len(vectors))
    # except OSError as e:
    #     logger.warning("%s could not write embed cache: %s", LOG_PREFIX, e)
    return vectors


def _upsert_qdrant(
    book_id: uuid.UUID,
    chunks: list[tuple[str, list[float], int, int | None]],
) -> None:
    """Upsert vectors to Qdrant. chunks: (text, vector, page_number, chapter_index?)."""
    client = QdrantClient(url=settings.QDRANT_URL)
    coll = settings.QDRANT_COLLECTION
    try:
        client.get_collection(coll)
    except Exception:
        client.create_collection(
            collection_name=coll,
            vectors_config=qmodels.VectorParams(size=settings.QDRANT_VECTOR_SIZE, distance=qmodels.Distance.COSINE),
        )
    points = []
    for i, (text, vec, pn, ch_idx) in enumerate(chunks):
        payload: dict[str, Any] = {"book_id": str(book_id), "text": text, "page_number": pn}
        if ch_idx is not None:
            payload["chapter_index"] = ch_idx
        points.append(
            qmodels.PointStruct(
                id=uuid.uuid5(uuid.NAMESPACE_DNS, f"{book_id}_{i}"),
                vector=vec,
                payload=payload,
            )
        )
    client.upsert(collection_name=coll, points=points)


def _extract_characters_with_llm(chunk_texts: list[str], max_chunks: int = 15) -> list[dict[str, Any]]:
    """Use LLM via OpenRouter SDK to extract main characters from first N chunks. Returns list of {name, description?, visual_description?, importance_rank}."""
    if not chunk_texts or not settings.OPENROUTER_API_KEY:
        return []
    excerpt_chars = _get_llm_excerpt_chars()
    combined = "\n\n---\n\n".join(chunk_texts[:max_chunks])
    excerpt = combined[:excerpt_chars]
    prompt = """From the following book excerpt, list the main characters. Max 3 characters. For each character provide:
- name (canonical name)
- description: detailed description in Russian of the character's personality, speech manner, etc. 
- visual_description: detailed physical description for illustrations in Russian
- importance_rank: 1 = main character, 2 = secondary

Output as JSON array of objects with keys: name, description, visual_description, importance_rank. Only include characters that appear in the text. Deduplicate (e.g. "Ivan" and "Vanya" as one)."""
    user_content = f"{prompt}\n\nExcerpt:\n{excerpt}"
    logger.info(
        "%s extract chars: model=%s excerpt_chars=%s combined_len=%s truncated_len=%s est_tokens~%s",
        LOG_PREFIX, settings.OPENROUTER_LLM_MODEL, excerpt_chars, len(combined), len(excerpt),
        len(user_content) // CHARS_PER_TOKEN_SAFE
    )
    try:
        with OpenRouter(api_key=settings.OPENROUTER_API_KEY) as open_router:
            resp = open_router.chat.send(
                messages=[
                    {"role": "system", "content": "You output only valid JSON arrays."},
                    {"role": "user", "content": user_content},
                ],
                model=settings.OPENROUTER_LLM_MODEL,
                stream=False,
            )
        # SDK: ответ может быть итератором при stream=True; при stream=False — объект с choices
        choices = getattr(resp, "choices", None) or []
        first = choices[0] if choices else None
        msg = getattr(first, "message", first) if first else None
        content = (getattr(msg, "content", None) or "").strip()
        if content.startswith("```"):
            content = re.sub(r"^```\w*\n?", "", content).rstrip("`")
        data = json.loads(content)
        if not isinstance(data, list):
            return []
        result = []
        for item in data:
            if isinstance(item, dict) and item.get("name"):
                result.append({
                    "name": str(item["name"])[:255],
                    "description": str(item.get("description", ""))[:2000] or None,
                    "visual_description": str(item.get("visual_description", ""))[:2000] or None,
                    "importance_rank": int(item.get("importance_rank", 1)),
                })
        return result
    except Exception as e:
        logger.warning("Character extraction failed: %s", _format_openrouter_error(e))
        return []


def _extract_environment_with_llm(chunk_texts: list[str], max_chunks: int = 20) -> dict:
    """Extract environment/setting from book text. Returns dict with time_period, world, country, settlement, environment_features."""
    if not chunk_texts or not settings.OPENROUTER_API_KEY:
        return {}
    excerpt_chars = _get_llm_excerpt_chars()
    combined = "\n\n---\n\n".join(chunk_texts[:max_chunks])
    excerpt = combined[:excerpt_chars]
    prompt = """From the following book excerpt, extract the story environment/setting. Provide:
- time_period: when the action takes place (era, year, "present day", etc.)
- world: the world (real or fictional)
- country: country
- settlement: city, town, village, etc.
- environment_features: notable features of the setting

Output as JSON object with keys: time_period, world, country, settlement, environment_features. Use null for unknown. Language: Russian for descriptive fields."""
    user_content = f"{prompt}\n\nExcerpt:\n{excerpt}"
    est_tokens = len(user_content) // CHARS_PER_TOKEN_SAFE
    logger.info(
        "%s extract environment: model=%s excerpt_chars=%s combined_len=%s truncated_len=%s est_tokens~%s",
        LOG_PREFIX, settings.OPENROUTER_LLM_MODEL, excerpt_chars, len(combined), len(excerpt), est_tokens
    )
    try:
        with OpenRouter(api_key=settings.OPENROUTER_API_KEY) as open_router:
            resp = open_router.chat.send(
                messages=[
                    {"role": "system", "content": "You output only valid JSON objects."},
                    {"role": "user", "content": user_content},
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
        if not isinstance(data, dict):
            return {}
        return {k: (v if v is None else str(v)[:512]) for k, v in data.items() if k in ("time_period", "world", "country", "settlement", "environment_features")}
    except Exception as e:
        logger.warning("Environment extraction failed: %s", _format_openrouter_error(e))
        return {}


def _extract_character_events_with_llm(
    chunk_texts: list[str],
    character_name: str,
) -> list[dict]:
    """Extract main events for a character from chunks. Returns list of {order_index, event_title, event_context} in chronological order."""
    if not chunk_texts or not settings.OPENROUTER_API_KEY:
        return []
    excerpt_chars = _get_llm_excerpt_chars()
    batch_size = max(1, excerpt_chars // CONTEXT_CHARS)
    seen_titles: set[str] = set()
    result: list[dict] = []
    for start in range(0, len(chunk_texts), batch_size):
        batch = chunk_texts[start : start + batch_size]
        combined = "\n\n---\n\n".join(batch)
#         prompt = f"""From the following book excerpt, list the main events that happen to the character "{character_name}". Chronological order.
# Output as JSON array: [{{"order_index": 1, "event_title": "..."}}, ...]. Only events from this text. Brief titles in Russian."""
        prompt = f"""The character "{character_name}" may be referred to by various diminutive, affectionate, or abbreviated forms in the text (e.g., for "Yulia": Yulia, Yulka, Yulchik, etc.). Please treat all such variations as referring to the same character.

                From the following book excerpt, analyze the character "{character_name}" (and all its name variants).

                Identify and list the **key plot points and significant character development moments** that happen to {character_name}. Focus on events that:
                1.  **Change the course of the story** for the character (inciting incidents, turning points, climax).
                2.  **Reveal or change his/her core personality** (moments of decision, moral dilemmas, important dialogues that show motivation).
                3.  **Alter his/her relationships** with other major characters.
                4.  **Are essential to understand the plot** (cannot be skipped in a summary).

                For each event, provide the following JSON output.
                **Crucially, for the `event_context` field, quote the exact sentence or phrase from the text that describes the event.**

                Output as a JSON array:
                [
                {{
                    "order_index": 1,
                    "event_title": "Краткий заголовок события на русском",
                    "event_context": "Дословная цитата из текста, описывающая событие..."
                }},
                ...
                ]

                Only include events from this text. Ignore minor actions (like walking, eating, sleeping) unless they have significant plot relevance."""
        excerpt = combined[:excerpt_chars]
        user_content = f"{prompt}\n\nExcerpt:\n{excerpt}"
        logger.info(
            "%s extract char events char=%s batch=%s: model=%s excerpt_chars=%s combined_len=%s truncated_len=%s est_tokens~%s",
            LOG_PREFIX, character_name, start, settings.OPENROUTER_LLM_MODEL, excerpt_chars, len(combined), len(excerpt),
            len(user_content) // CHARS_PER_TOKEN_SAFE
        )
        try:
            with OpenRouter(api_key=settings.OPENROUTER_API_KEY) as open_router:
                resp = open_router.chat.send(
                    messages=[
                        {"role": "system", "content": "You output only valid JSON arrays."},
                        {"role": "user", "content": user_content},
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
            if not isinstance(data, list):
                continue
            for item in data:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("event_title", ""))[:512].strip()
                if not title:
                    continue
                norm = title.lower()
                if norm in seen_titles:
                    continue
                seen_titles.add(norm)
                event_context = str(item.get("event_context", ""))[:5000].strip() or None
                result.append({
                    "order_index": len(result) + 1,
                    "event_title": title,
                    "event_context": event_context
                })
        except Exception as e:
            logger.warning(
                "Character events extraction failed for %s (batch %s): %s",
                character_name, start, _format_openrouter_error(e),
            )
    return sorted(result, key=lambda x: x["order_index"])


def _update_book_metadata(
    session,
    book_id: uuid.UUID,
    title: str = "",
    author: str = "",
    metadata_: Optional[dict[str, Any]] = None,
) -> None:
    """Update book title, author, and metadata (JSONB)."""
    meta_json = json.dumps(metadata_ or {}) if metadata_ is not None else None
    session.execute(
        text(
            "UPDATE books SET title = :title, author = :author, "
            "metadata = COALESCE(CAST(:meta AS jsonb), metadata) WHERE id = :id"
        ),
        {"id": str(book_id), "title": (title or "")[:512], "author": (author or "")[:512], "meta": meta_json},
    )


def _save_environment(session, book_id: uuid.UUID, env: dict) -> None:
    """Insert or replace book environment (upsert by book_id)."""
    session.execute(
        text("""
            INSERT INTO book_environment (id, book_id, time_period, world, country, settlement, environment_features)
            VALUES (gen_random_uuid(), :book_id, :time_period, :world, :country, :settlement, :environment_features)
            ON CONFLICT (book_id) DO UPDATE SET
                time_period = EXCLUDED.time_period,
                world = EXCLUDED.world,
                country = EXCLUDED.country,
                settlement = EXCLUDED.settlement,
                environment_features = EXCLUDED.environment_features
        """),
        {
            "book_id": str(book_id),
            "time_period": (env.get("time_period") or "")[:512] or None,
            "world": (env.get("world") or "")[:512] or None,
            "country": (env.get("country") or "")[:512] or None,
            "settlement": (env.get("settlement") or "")[:512] or None,
            "environment_features": (env.get("environment_features") or "")[:10000] or None,
        },
    )


def _save_characters_and_status(
    session,
    book_id: uuid.UUID,
    characters: list[dict],
    status: str = "ready",
) -> None:
    """Insert characters with events and update book status (sync)."""
    session.execute(text("UPDATE books SET status = :s WHERE id = :id"), {"s": status, "id": str(book_id)})
    for c in characters:
        row = session.execute(
            text("""
                INSERT INTO characters (id, book_id, name, description, visual_description, importance_rank)
                VALUES (gen_random_uuid(), :book_id, :name, :description, :visual_description, :importance_rank)
                RETURNING id
            """),
            {
                "book_id": str(book_id),
                "name": c["name"],
                "description": c.get("description"),
                "visual_description": c.get("visual_description"),
                "importance_rank": c.get("importance_rank", 1),
            },
        ).fetchone()
        char_id = row[0]
        events = c.get("events") or []
        for i, ev in enumerate(events):
            if isinstance(ev, str):
                title = ev
                order_idx = i + 1
                event_context = None
            else:
                title = ev.get("event_title", str(ev))
                order_idx = ev.get("order_index", i + 1)
                event_context = ev.get("event_context")
                if event_context:
                    event_context = str(event_context)[:5000].strip() or None
            session.execute(
                text("""
                    INSERT INTO character_events (id, character_id, order_index, event_title, event_context)
                    VALUES (gen_random_uuid(), :character_id, :order_index, :event_title, :event_context)
                """),
                {
                    "character_id": str(char_id),
                    "order_index": order_idx,
                    "event_title": str(title)[:512],
                    "event_context": event_context,
                },
            )
    session.commit()


@celery_app.task(bind=True, name="app.tasks.analyze_book.task_analyze_book")
def task_analyze_book(self, book_id: str):
    """Pipeline: download epub -> extract text -> chunk -> embed -> Qdrant -> extract characters -> DB."""
    logger.info("%s START book_id=%s", LOG_PREFIX, book_id)
    bid = uuid.UUID(book_id)
    db = _get_sync_session()
    try:
        row = db.execute(text("SELECT id, user_id FROM books WHERE id = :id"), {"id": book_id}).fetchone()
        if not row:
            logger.error("%s Book not found: book_id=%s", LOG_PREFIX, book_id)
            return
        user_id = row[1]
        logger.info(
            "%s step=load_book user_id=%s OPENROUTER_LLM_MODEL=%s OPENROUTER_LLM_CONTEXT_LENGTH=%s",
            LOG_PREFIX, user_id, settings.OPENROUTER_LLM_MODEL, settings.OPENROUTER_LLM_CONTEXT_LENGTH
        )
        if not (settings.OPENROUTER_LLM_MODEL or "").strip():
            logger.error(
                "%s ABORT: OPENROUTER_LLM_MODEL is not set. Set OPENROUTER_LLM_MODEL in .env or docker env (e.g. qwen/qwen3.5-plus-02-15)",
                LOG_PREFIX
            )
            _set_book_failed(book_id, "config", ValueError("OPENROUTER_LLM_MODEL is not set"))
            return
    finally:
        db.close()

    # Step 1: Download from S3
    try:
        data = _download_epub_bytes(bid, user_id)
        logger.info("%s step=download ok size_bytes=%s", LOG_PREFIX, len(data))
    except Exception as e:
        logger.exception("%s FAILED step=download book_id=%s user_id=%s bucket=%s key=%s/%s.epub",
                         LOG_PREFIX, book_id, user_id, settings.S3_BUCKET, user_id, book_id)
        _set_book_failed(book_id, "download", e)
        return

    # Step 1b: Extract metadata (title, author, etc.) from EPUB
    try:
        book_title, book_author, book_metadata = _extract_epub_metadata(data)
        logger.info("%s step=metadata title=%r author=%r", LOG_PREFIX, book_title[:80] if book_title else "", book_author[:80] if book_author else "")
    except Exception as e:
        logger.warning("%s step=metadata extraction failed: %s", LOG_PREFIX, e)
        book_title, book_author, book_metadata = "", "", {}

    # Step 2: Extract text from epub (chapters by spine or single string)
    try:
        extracted = _extract_text_from_epub(data)
        units = extracted if isinstance(extracted, list) else [extracted]
        total_chars = sum(len(u) for u in units)
        logger.info(
            "%s step=extract ok units=%s total_chars=%s",
            LOG_PREFIX,
            len(units),
            total_chars,
        )
    except Exception as e:
        logger.exception("%s FAILED step=extract book_id=%s", LOG_PREFIX, book_id)
        _set_book_failed(book_id, "extract", e)
        return

    # Step 3: Chunk only when unit exceeds context size (by sentence boundaries)
    chunks_with_meta = _chunk_units(units, CONTEXT_CHARS)
    if not chunks_with_meta:
        logger.warning("%s step=chunk no chunks, setting status=ready book_id=%s", LOG_PREFIX, book_id)
        db = _get_sync_session()
        try:
            _update_book_metadata(db, bid, book_title, book_author, book_metadata)
            db.execute(text("UPDATE books SET status = 'ready' WHERE id = :id"), {"id": book_id})
            db.commit()
        finally:
            db.close()
        return

    logger.info("%s step=chunk chunks_count=%s", LOG_PREFIX, len(chunks_with_meta))
    texts = [t for t, _pn, _ci in chunks_with_meta]
    # Step 4: Embeddings
    try:
        vectors = _embed_texts(texts)
        logger.info("%s step=embed ok vectors_count=%s", LOG_PREFIX, len(vectors))
    except Exception as e:
        logger.exception("%s FAILED step=embed book_id=%s openrouter_key_set=%s",
                         LOG_PREFIX, book_id, bool(settings.OPENROUTER_API_KEY))
        _set_book_failed(book_id, "embed", e)
        return

    chunk_tuples = [
        (t, vec, pn, ci)
        for (t, pn, ci), vec in zip(chunks_with_meta, vectors)
    ]
    # Step 5: Qdrant upsert
    try:
        _upsert_qdrant(bid, chunk_tuples)
        logger.info("%s step=qdrant ok points=%s", LOG_PREFIX, len(chunk_tuples))
    except Exception as e:
        logger.exception("%s FAILED step=qdrant book_id=%s qdrant_url=%s",
                         LOG_PREFIX, book_id, settings.QDRANT_URL)
        _set_book_failed(book_id, "qdrant", e)
        return

    # Step 6: Extract environment (non-fatal)
    environment = _extract_environment_with_llm(texts)
    logger.info("%s step=environment extracted=%s", LOG_PREFIX, bool(environment))

    # Step 7: Extract characters (non-fatal)
    characters = _extract_characters_with_llm(texts)
    logger.info("%s step=characters extracted=%s", LOG_PREFIX, len(characters))

    # Step 8: Extract events for each character (non-fatal)
    for c in characters:
        events = _extract_character_events_with_llm(texts, c["name"])
        c["events"] = [
            {
                "order_index": e["order_index"],
                "event_title": e["event_title"],
                "event_context": e.get("event_context"),
            }
            for e in events
        ]
    logger.info("%s step=events extracted", LOG_PREFIX)

    # Step 9: Save metadata, environment, characters with events, and set ready
    db = _get_sync_session()
    try:
        _update_book_metadata(db, bid, book_title, book_author, book_metadata)
        if environment:
            _save_environment(db, bid, environment)
        _save_characters_and_status(db, bid, characters, "ready")
        logger.info("%s DONE book_id=%s status=ready characters=%s", LOG_PREFIX, book_id, len(characters))
    except Exception as e:
        logger.exception("%s FAILED step=save book_id=%s", LOG_PREFIX, book_id)
        _set_book_failed(book_id, "save", e)
        return
    finally:
        db.close()
