"""HTTP client for Library Service (internal API)."""
from uuid import UUID

import httpx

from app.core.config import get_settings

settings = get_settings()


class LibraryClient:
    """Calls Library Service internal endpoints."""

    def __init__(self) -> None:
        self._base = settings.LIBRARY_SERVICE_URL.rstrip("/")
        self._headers = {"X-Internal-Api-Key": settings.INTERNAL_API_KEY}

    async def get_book_characters(self, book_id: UUID) -> list[dict]:
        """GET /internal/books/{book_id}/characters. Returns list of character dicts."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.get(
                f"{self._base}/internal/books/{book_id}/characters",
                headers=self._headers,
            )
        r.raise_for_status()
        return r.json()


library_client = LibraryClient()
