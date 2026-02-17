"""Public diary endpoints: setup, generate, get, regenerate."""
import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_optional_user_id
from app.clients.library_client import library_client
from app.core.database import get_db
from app.repositories.diary_repository import diary_repository
from app.repositories.diary_entry_repository import diary_entry_repository
from app.schemas.diary import (
    DiaryDetailResponse,
    DiaryEntryResponse,
    DiarySettings,
    GenerateRequest,
    GenerateResponse,
    SetupRequest,
    SetupResponse,
)
from app.tasks.diary_tasks import (
    task_create_single_entry,
    task_generate_character_avatar,
    task_generate_entry,
    task_plan_diary,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/setup", response_model=SetupResponse)
async def setup(
    body: SetupRequest,
    user_id: Annotated[UUID, Depends(get_optional_user_id)],
):
    """Initialize: fetch character from Library, return avatar URLs and suggested events."""
    try:
        characters = await library_client.get_book_characters(body.book_id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Library unavailable: {e!s}",
        )
    character = next((c for c in characters if str(c["id"]) == str(body.character_id)), None)
    if not character:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Character not found for this book",
        )
    raw_events = character.get("events") or []
    events = [
        e["event_title"] if isinstance(e, dict) else str(e)
        for e in raw_events
    ]
    if not events:
        events = ["First key moment", "Turning point", "Climax", "Resolution"]
    avatar_url = character.get("avatar_url")
    avatar_urls = [avatar_url] if avatar_url else []
    if not avatar_url and (character.get("visual_description") or "").strip():
        task_generate_character_avatar.delay(str(body.character_id), str(body.book_id))
    return SetupResponse(avatar_urls=avatar_urls, events=events)


@router.post("/generate", response_model=GenerateResponse, status_code=status.HTTP_201_CREATED)
async def generate(
    body: GenerateRequest,
    user_id: Annotated[UUID, Depends(get_optional_user_id)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Create diary, skeleton entries (if events_override), enqueue planning or single entry generation."""
    logger.info(
        "POST /generate request: book_id=%s character_id=%s avatar_id=%s settings=%s events_override_len=%s user_id=%s",
        body.book_id,
        body.character_id,
        body.avatar_id,
        body.settings.model_dump() if body.settings else None,
        len(body.events_override) if body.events_override else 0,
        user_id,
    )
    settings_dict = None
    if body.settings:
        settings_dict = {
            "tone": body.settings.tone,
            "style": body.settings.style,
            "num_entries": body.settings.num_entries,
        }

    flow: str
    entries_created = 0
    tasks_enqueued = 0
    diary_id: UUID
    entry_id: UUID | None = None

    if body.events_override:
        # Legacy flow: create diary and all entries from events_override
        diary = await diary_repository.create(
            db,
            user_id=user_id,
            book_id=body.book_id,
            character_id=body.character_id,
            visual_reference_id=body.avatar_id,
            settings=settings_dict,
            status="planning",
        )
        diary_id = diary.id
        events = [(i + 1, title) for i, title in enumerate(body.events_override)]
        await diary_entry_repository.create_many(db, diary.id, events)
        entries_created = len(events)
        await diary_repository.update_status(db, diary.id, "generating")
        entries = await diary_entry_repository.get_by_diary_id(db, diary.id)
        await db.commit()  # Ensure data visible to worker before enqueue
        for entry in entries:
            task_generate_entry.delay(str(entry.id))
            tasks_enqueued += 1
        flow = "events_override"
    else:
        # New flow: create single entry synchronously (find or create diary)
        diary = await diary_repository.get_or_create_by_params(
            db,
            user_id=user_id,
            book_id=body.book_id,
            character_id=body.character_id,
            visual_reference_id=body.avatar_id,
            settings=settings_dict,
        )
        diary_id = diary.id
        
        # Get character info for event selection
        try:
            characters = await library_client.get_book_characters(body.book_id)
            character = next((c for c in characters if str(c["id"]) == str(body.character_id)), None)
            if not character:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Character not found",
                )
            character_name = character.get("name", "Character")
        except Exception as e:
            logger.error("generate: failed to get character: %s", e)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to get character: {e!s}",
            )
        
        # Get next order_index
        next_order = await diary_entry_repository.get_next_order_index(db, diary_id)
        
        # Create entry with placeholder title (will be updated by task)
        entry = await diary_entry_repository.create_single(
            db,
            diary_id=diary_id,
            order_index=next_order,
            event_title="Генерация...",  # Placeholder, will be updated by task
        )
        entries_created = 1
        entry_id = entry.id
        
        # Update diary status
        await diary_repository.update_status(db, diary_id, "generating")
        await db.commit()  # Ensure diary and entry visible to worker before enqueue
        # Enqueue generation task (will update event_title and generate content)
        # Pass entry_id so task can update the existing entry
        task_create_single_entry.apply_async(
            (str(user_id), str(body.book_id), str(body.character_id), str(entry_id)),
            queue="diary",
        )
        tasks_enqueued = 1
        flow = "single_entry"

    debug = {
        "flow": flow,
        "diary_id": str(diary_id),
        "entries_created": entries_created,
        "tasks_enqueued": tasks_enqueued,
        "request": {
            "book_id": str(body.book_id),
            "character_id": str(body.character_id),
            "avatar_id": body.avatar_id,
            "settings": settings_dict,
            "events_override_count": len(body.events_override) if body.events_override else 0,
        },
    }
    logger.info(
        "POST /generate response: diary_id=%s entry_id=%s flow=%s entries_created=%s tasks_enqueued=%s",
        diary_id,
        entry_id if flow == "single_entry" else None,
        flow,
        entries_created,
        tasks_enqueued,
    )
    return GenerateResponse(
        diary_id=diary_id,
        entry_id=entry_id if flow == "single_entry" else None,
        debug=debug,
    )


@router.get("/{diary_id}", response_model=DiaryDetailResponse)
async def get_diary(
    diary_id: UUID,
    user_id: Annotated[UUID, Depends(get_optional_user_id)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Return diary metadata and entries (for polling progress)."""
    diary = await diary_repository.get_by_id_and_user(db, diary_id, user_id)
    if not diary:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Diary not found")

    character_name: str | None = None
    character_avatar_url: str | None = None
    try:
        characters = await library_client.get_book_characters(diary.book_id)
        character = next(
            (c for c in characters if str(c["id"]) == str(diary.character_id)),
            None,
        )
        if character:
            character_name = character.get("name")
            character_avatar_url = character.get("avatar_url")
    except Exception as e:
        logger.warning("get_diary: failed to fetch character book_id=%s character_id=%s: %s", diary.book_id, diary.character_id, e)

    return DiaryDetailResponse(
        id=diary.id,
        user_id=diary.user_id,
        book_id=diary.book_id,
        character_id=diary.character_id,
        character_name=character_name,
        character_avatar_url=character_avatar_url,
        visual_reference_id=diary.visual_reference_id,
        settings=diary.settings,
        status=diary.status,
        created_at=diary.created_at,
        updated_at=diary.updated_at,
        entries=[
            DiaryEntryResponse(
                id=e.id,
                order_index=e.order_index,
                event_title=e.event_title,
                text_content=e.text_content,
                image_url=e.image_url,
                status=e.status,
            )
            for e in diary.entries
        ],
    )


@router.post("/find-or-create", response_model=GenerateResponse)
async def find_or_create_diary(
    body: GenerateRequest,
    user_id: Annotated[UUID, Depends(get_optional_user_id)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Find existing diary by book_id and character_id, or create new one without generating entries."""
    logger.info(
        "POST /find-or-create request: book_id=%s character_id=%s user_id=%s",
        body.book_id,
        body.character_id,
        user_id,
    )
    settings_dict = None
    if body.settings:
        settings_dict = {
            "tone": body.settings.tone,
            "style": body.settings.style,
            "num_entries": body.settings.num_entries,
        }
    
    diary = await diary_repository.get_or_create_by_params(
        db,
        user_id=user_id,
        book_id=body.book_id,
        character_id=body.character_id,
        visual_reference_id=body.avatar_id,
        settings=settings_dict,
    )
    
    logger.info("POST /find-or-create response: diary_id=%s", diary.id)
    return GenerateResponse(diary_id=diary.id)


@router.put("/{diary_id}/regenerate/{entry_id}", status_code=status.HTTP_202_ACCEPTED)
async def regenerate_entry(
    diary_id: UUID,
    entry_id: UUID,
    user_id: Annotated[UUID, Depends(get_optional_user_id)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Reset entry and enqueue generate_entry again."""
    diary = await diary_repository.get_by_id_and_user(db, diary_id, user_id)
    if not diary:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Diary not found")
    entry = await diary_entry_repository.get_by_id(db, entry_id)
    if not entry or entry.diary_id != diary_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entry not found")
    await diary_entry_repository.reset_for_regenerate(db, entry_id)
    task_generate_entry.delay(str(entry_id))
    return {}
