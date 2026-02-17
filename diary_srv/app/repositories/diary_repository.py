"""Diary repository."""
import uuid
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.diary import Diary


class DiaryRepository:
    """CRUD for diaries."""

    async def create(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        book_id: uuid.UUID,
        character_id: uuid.UUID,
        visual_reference_id: Optional[str] = None,
        settings: Optional[dict[str, Any]] = None,
        status: str = "draft",
    ) -> Diary:
        """Create a new diary."""
        diary = Diary(
            user_id=user_id,
            book_id=book_id,
            character_id=character_id,
            visual_reference_id=visual_reference_id,
            settings=settings,
            status=status,
        )
        db.add(diary)
        await db.flush()
        await db.refresh(diary)
        return diary

    async def get_by_id(
        self, db: AsyncSession, diary_id: uuid.UUID, load_entries: bool = True
    ) -> Optional[Diary]:
        """Get diary by id. Optionally load entries."""
        stmt = select(Diary).where(Diary.id == diary_id)
        if load_entries:
            stmt = stmt.options(selectinload(Diary.entries))
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id_and_user(
        self,
        db: AsyncSession,
        diary_id: uuid.UUID,
        user_id: uuid.UUID,
        load_entries: bool = True,
    ) -> Optional[Diary]:
        """Get diary by id and owner user_id."""
        stmt = (
            select(Diary)
            .where(Diary.id == diary_id, Diary.user_id == user_id)
        )
        if load_entries:
            stmt = stmt.options(selectinload(Diary.entries))
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def update_status(
        self, db: AsyncSession, diary_id: uuid.UUID, status: str
    ) -> Optional[Diary]:
        """Update diary status."""
        diary = await self.get_by_id(db, diary_id, load_entries=False)
        if not diary:
            return None
        diary.status = status
        await db.flush()
        await db.refresh(diary)
        return diary

    async def get_active_diaries(
        self, db: AsyncSession
    ) -> list[Diary]:
        """Get all active diaries (status generating or completed)."""
        stmt = select(Diary).where(
            Diary.status.in_(["generating", "completed"])
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_or_create_by_params(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        book_id: uuid.UUID,
        character_id: uuid.UUID,
        visual_reference_id: Optional[str] = None,
        settings: Optional[dict[str, Any]] = None,
    ) -> Diary:
        """Get existing diary by params or create new one. Updates settings/visual_reference_id if diary exists."""
        stmt = select(Diary).where(
            Diary.user_id == user_id,
            Diary.book_id == book_id,
            Diary.character_id == character_id,
        )
        result = await db.execute(stmt)
        diary = result.scalar_one_or_none()
        if diary:
            # Update settings and visual_reference_id if provided
            updated = False
            if settings is not None:
                diary.settings = settings
                updated = True
            if visual_reference_id is not None:
                diary.visual_reference_id = visual_reference_id
                updated = True
            if updated:
                await db.flush()
                await db.refresh(diary)
            return diary
        return await self.create(
            db,
            user_id=user_id,
            book_id=book_id,
            character_id=character_id,
            visual_reference_id=visual_reference_id,
            settings=settings,
            status="generating",
        )


diary_repository = DiaryRepository()
