"""Diary entry repository."""
import uuid
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.diary_entry import DiaryEntry


class DiaryEntryRepository:
    """CRUD for diary entries."""

    async def create_single(
        self,
        db: AsyncSession,
        diary_id: uuid.UUID,
        order_index: int,
        event_title: str,
        event_context: Optional[str] = None,
    ) -> DiaryEntry:
        """Create single entry with event_title and order_index. Status pending_text."""
        entry = DiaryEntry(
            diary_id=diary_id,
            order_index=order_index,
            event_title=event_title,
            event_context=event_context,
            status="pending_text",
        )
        db.add(entry)
        await db.flush()
        await db.refresh(entry)
        return entry

    async def create_many(
        self,
        db: AsyncSession,
        diary_id: uuid.UUID,
        events: List[tuple[int, str]],  # (order_index, event_title)
    ) -> List[DiaryEntry]:
        """Bulk create entries with event_title and order_index. Status pending_text."""
        created = []
        for order_index, event_title in events:
            entry = DiaryEntry(
                diary_id=diary_id,
                order_index=order_index,
                event_title=event_title,
                status="pending_text",
            )
            db.add(entry)
            created.append(entry)
        await db.flush()
        for e in created:
            await db.refresh(e)
        return created

    async def get_by_id(
        self, db: AsyncSession, entry_id: uuid.UUID
    ) -> Optional[DiaryEntry]:
        """Get entry by id."""
        result = await db.execute(select(DiaryEntry).where(DiaryEntry.id == entry_id))
        return result.scalar_one_or_none()

    async def get_by_diary_id(
        self, db: AsyncSession, diary_id: uuid.UUID
    ) -> List[DiaryEntry]:
        """Get all entries for a diary, ordered by order_index."""
        result = await db.execute(
            select(DiaryEntry)
            .where(DiaryEntry.diary_id == diary_id)
            .order_by(DiaryEntry.order_index)
        )
        return list(result.scalars().all())

    async def set_text(
        self, db: AsyncSession, entry_id: uuid.UUID, text_content: str
    ) -> Optional[DiaryEntry]:
        """Set text_content and status text_done."""
        entry = await self.get_by_id(db, entry_id)
        if not entry:
            return None
        entry.text_content = text_content
        entry.status = "text_done"
        await db.flush()
        await db.refresh(entry)
        return entry

    async def set_image(
        self, db: AsyncSession, entry_id: uuid.UUID, image_url: str
    ) -> Optional[DiaryEntry]:
        """Set image_url and status completed."""
        entry = await self.get_by_id(db, entry_id)
        if not entry:
            return None
        entry.image_url = image_url
        entry.status = "completed"
        await db.flush()
        await db.refresh(entry)
        return entry

    async def set_text_failed(
        self, db: AsyncSession, entry_id: uuid.UUID
    ) -> Optional[DiaryEntry]:
        """Mark entry as failed (text generation)."""
        entry = await self.get_by_id(db, entry_id)
        if not entry:
            return None
        entry.status = "failed"
        await db.flush()
        await db.refresh(entry)
        return entry

    async def set_image_failed(
        self, db: AsyncSession, entry_id: uuid.UUID
    ) -> Optional[DiaryEntry]:
        """Mark entry as failed_image (image generation)."""
        entry = await self.get_by_id(db, entry_id)
        if not entry:
            return None
        entry.status = "failed_image"
        await db.flush()
        await db.refresh(entry)
        return entry

    async def reset_for_regenerate(
        self, db: AsyncSession, entry_id: uuid.UUID
    ) -> Optional[DiaryEntry]:
        """Clear text/image and set status pending_text for regeneration."""
        entry = await self.get_by_id(db, entry_id)
        if not entry:
            return None
        entry.text_content = None
        entry.image_url = None
        entry.status = "pending_text"
        await db.flush()
        await db.refresh(entry)
        return entry

    async def get_next_order_index(
        self, db: AsyncSession, diary_id: uuid.UUID
    ) -> int:
        """Get next order_index for new entry (max + 1, or 1 if no entries)."""
        result = await db.execute(
            select(func.max(DiaryEntry.order_index))
            .where(DiaryEntry.diary_id == diary_id)
        )
        max_index = result.scalar_one_or_none()
        return (max_index or 0) + 1


diary_entry_repository = DiaryEntryRepository()
