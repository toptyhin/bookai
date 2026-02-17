"""Book upload, delete, and task enqueue."""
import io
import uuid
from typing import BinaryIO, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.s3_client import s3_client
from app.clients.qdrant_client import qdrant_client
from app.models.book import Book
from app.repositories.book_repository import book_repository


def _check_epub(filename: str) -> bool:
    """Allow only .epub extension."""
    return filename.lower().endswith(".epub")


async def upload_book(
    db: AsyncSession,
    user_id: int,
    file_data: BinaryIO,
    filename: str,
) -> tuple[Optional[Book], Optional[str]]:
    """
    Validate epub, upload to S3, create DB record, enqueue task.
    Returns (book, None) on success or (None, error_message).
    """
    if not _check_epub(filename):
        return None, "Only .epub files are allowed"
    # Stub: user limits check (always allow)
    book_id = uuid.uuid4()
    file_url = s3_client.get_file_url(user_id, book_id)
    try:
        book = await book_repository.create(
            db, user_id=user_id, file_url=file_url, title="", author="", book_id=book_id
        )
    except Exception as e:
        return None, f"Database error: {e!s}"
    try:
        s3_client.upload_book_file(user_id, book.id, file_data)
    except Exception as e:
        await book_repository.delete(db, book)
        return None, f"Upload failed: {e!s}"
    # Enqueue Celery task (import here to avoid circular import and to allow app to start without Redis)
    try:
        from app.tasks.analyze_book import task_analyze_book
        task_analyze_book.delay(str(book.id))
    except Exception:
        pass
    await book_repository.update_status(db, book.id, "processing")
    await db.refresh(book)
    return book, None


async def delete_book(
    db: AsyncSession,
    book_id: uuid.UUID,
    user_id: int,
) -> Optional[str]:
    """
    Delete book: S3 file, Qdrant points, DB record. Returns None on success or error message.
    """
    book = await book_repository.get_by_id_and_user(db, book_id, user_id)
    if not book:
        return "Not found"
    s3_client.delete_book_file(book.user_id, book.id)
    qdrant_client.delete_by_book_id(book.id)
    await book_repository.delete(db, book)
    return None


class BookService:
    upload_book = staticmethod(upload_book)
    delete_book = staticmethod(delete_book)
    check_epub = staticmethod(_check_epub)


book_service = BookService()
