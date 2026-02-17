"""Character repository."""
import uuid
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.character import Character


class CharacterRepository:
    """CRUD for characters."""

    async def create_many(
        self,
        db: AsyncSession,
        book_id: uuid.UUID,
        characters: list[dict],
    ) -> list[Character]:
        """Bulk create characters for a book. Each dict: name, description?, visual_description?, importance_rank?."""
        created = []
        for c in characters:
            ch = Character(
                book_id=book_id,
                name=c["name"],
                description=c.get("description"),
                visual_description=c.get("visual_description"),
                importance_rank=c.get("importance_rank", 1),
            )
            db.add(ch)
            created.append(ch)
        await db.flush()
        for ch in created:
            await db.refresh(ch)
        return created

    async def get_by_book_id(
        self, db: AsyncSession, book_id: uuid.UUID
    ) -> list[Character]:
        """Get all characters for a book (with events eager-loaded)."""
        result = await db.execute(
            select(Character)
            .where(Character.book_id == book_id)
            .order_by(Character.importance_rank, Character.name)
            .options(selectinload(Character.events))
        )
        return list(result.scalars().all())

    async def get_by_id(
        self, db: AsyncSession, character_id: uuid.UUID
    ) -> Optional[Character]:
        """Get character by id."""
        result = await db.execute(select(Character).where(Character.id == character_id))
        return result.scalar_one_or_none()

    async def update_avatar_url(
        self,
        db: AsyncSession,
        character_id: uuid.UUID,
        avatar_url: str,
    ) -> Optional[Character]:
        """Update character avatar_url. Returns updated character or None if not found."""
        character = await self.get_by_id(db, character_id)
        if not character:
            return None
        character.avatar_url = avatar_url
        await db.flush()
        await db.refresh(character)
        return character


character_repository = CharacterRepository()
