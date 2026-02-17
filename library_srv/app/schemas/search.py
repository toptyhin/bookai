"""Search context schemas for internal RAG API."""
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class SearchContextRequest(BaseModel):
    """Request for semantic search (Generation Worker)."""

    book_id: UUID
    query: str = Field(..., min_length=1)
    character_name: Optional[str] = None
    top_k: int = Field(5, ge=1, le=20)


class SearchContextResponse(BaseModel):
    """Top-K relevant text chunks."""

    chunks: list[str]
