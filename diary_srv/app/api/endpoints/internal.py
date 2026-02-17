"""Internal endpoints for Generation Worker (callback)."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import verify_internal_api_key
from app.core.database import get_db
from app.repositories.diary_entry_repository import diary_entry_repository
from app.repositories.diary_repository import diary_repository
from app.schemas.diary import CallbackRequest
from app.tasks.diary_tasks import task_post_diary_to_instagram

router = APIRouter(dependencies=[Depends(verify_internal_api_key)])


@router.post("/internal/callback")
async def callback(
    body: CallbackRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Worker callback: text_done / image_done / text_failed / image_failed for an entry."""
    entry = await diary_entry_repository.get_by_id(db, body.entry_id)
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entry not found")

    if body.event_type == "text_done" and body.text_content is not None:
        await diary_entry_repository.set_text(db, body.entry_id, body.text_content)
    elif body.event_type == "image_done" and body.image_url is not None:
        await diary_entry_repository.set_image(db, body.entry_id, body.image_url)
        task_post_diary_to_instagram.delay(str(body.entry_id))
    elif body.event_type == "text_failed":
        await diary_entry_repository.set_text_failed(db, body.entry_id)
    elif body.event_type == "image_failed":
        await diary_entry_repository.set_image_failed(db, body.entry_id)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid event_type or missing content",
        )

    # If all entries terminal → diary status completed
    diary = await diary_repository.get_by_id(db, entry.diary_id, load_entries=True)
    if not diary or diary.status != "generating":
        return {"status": "ok"}
    terminal = {"completed", "failed", "failed_image"}
    if all(e.status in terminal for e in diary.entries):
        await diary_repository.update_status(db, diary.id, "completed")
    return {"status": "ok"}
