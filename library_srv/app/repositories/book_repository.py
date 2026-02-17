"""Book repository."""
import uuid
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.book import Book
from app.models.book_environment import BookEnvironment


class BookRepository:
    """CRUD and listing for books."""

    async def create(
        self,
        db: AsyncSession,
        user_id: int,
        file_url: str,
        title: str = "",
        author: str = "",
        metadata_: Optional[dict] = None,
        book_id: Optional[uuid.UUID] = None,
    ) -> Book:
        """Create a new book with status uploaded. Optional book_id for S3 key consistency."""
        book = Book(
            id=book_id or uuid.uuid4(),
            user_id=user_id,
            title=title,
            author=author,
            file_url=file_url,
            status="uploaded",
            metadata_=metadata_,
        )
        db.add(book)
        await db.flush()
        await db.refresh(book)
        return book

    async def get_by_id(self, db: AsyncSession, book_id: uuid.UUID) -> Optional[Book]:
        """Get book by id."""
        result = await db.execute(select(Book).where(Book.id == book_id))
        return result.scalar_one_or_none()

    async def get_environment_by_book_id(
        self, db: AsyncSession, book_id: uuid.UUID
    ) -> Optional[BookEnvironment]:
        """Get book environment by book_id."""
        result = await db.execute(
            select(BookEnvironment).where(BookEnvironment.book_id == book_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id_and_user(
        self, db: AsyncSession, book_id: uuid.UUID, user_id: int, load_characters: bool = False
    ) -> Optional[Book]:
        """Get book by id and owner user_id. Optionally load characters."""
        stmt = select(Book).where(Book.id == book_id, Book.user_id == user_id)
        if load_characters:
            stmt = stmt.options(selectinload(Book.characters))
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_user(
        self,
        db: AsyncSession,
        user_id: int,
        skip: int = 0,
        limit: int = 20,
        status: Optional[str] = None,
    ) -> tuple[list[Book], int]:
        """List books for user with optional status filter. Returns (items, total)."""
        base_filter = select(Book).where(Book.user_id == user_id)
        if status is not None:
            base_filter = base_filter.where(Book.status == status)
        count_stmt = select(func.count()).select_from(base_filter.subquery())
        total = (await db.execute(count_stmt)).scalar_one() or 0
        list_stmt = base_filter.order_by(Book.id).offset(skip).limit(limit)
        result = await db.execute(list_stmt)
        items = list(result.scalars().all())
        return items, total

    async def update_status(
        self, db: AsyncSession, book_id: uuid.UUID, status: str
    ) -> Optional[Book]:
        """Update book status."""
        book = await self.get_by_id(db, book_id)
        if not book:
            return None
        book.status = status
        await db.flush()
        await db.refresh(book)
        return book

    async def delete(self, db: AsyncSession, book: Book) -> None:
        """Delete book (characters cascade)."""
        await db.delete(book)
        await db.flush()


book_repository = BookRepository()
