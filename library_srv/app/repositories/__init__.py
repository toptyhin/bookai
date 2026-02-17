"""Data access layer."""
from app.repositories.book_repository import book_repository
from app.repositories.character_repository import character_repository

__all__ = ["book_repository", "character_repository"]
