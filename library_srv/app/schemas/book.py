"""Book request/response schemas."""
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.character import CharacterPreview


class BookStatusEnum:
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class BookCreateResponse(BaseModel):
    """Response after uploading a book."""

    book_id: UUID
    status: str = "processing"


class BookListItem(BaseModel):
    """Book in list response."""

    id: UUID
    title: str
    author: str
    status: str
    metadata: Optional[dict[str, Any]] = Field(None, validation_alias="metadata_")

    model_config = {"from_attributes": True}


class BookListResponse(BaseModel):
    """Paginated list of books."""

    items: list[BookListItem]
    total: int
    skip: int
    limit: int


class BookDetailResponse(BaseModel):
    """Book detail with optional character preview."""

    id: UUID
    title: str
    author: str
    status: str
    file_url: str
    metadata: Optional[dict[str, Any]] = Field(None, validation_alias="metadata_")
    characters: Optional[list[CharacterPreview]] = None

    model_config = {"from_attributes": True}


class AskRequest(BaseModel):
    """Request body for asking a question about a book."""

    question: str = Field(..., min_length=1, max_length=2000)


class ChunkScore(BaseModel):
    """Relevant chunk with similarity score."""

    text: str
    score: float


class AskResponse(BaseModel):
    """Relevant book chunks for the question (semantic search result)."""

    chunks: list[ChunkScore]
