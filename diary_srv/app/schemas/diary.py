"""Diary and diary entry schemas."""
from datetime import datetime
from typing import Any, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class DiarySettings(BaseModel):
    """Diary generation settings."""

    tone: Optional[str] = None
    style: Optional[str] = None
    num_entries: int = Field(10, ge=1, le=50)


class SetupRequest(BaseModel):
    """Request for POST /setup."""

    book_id: UUID
    character_id: UUID


class SetupResponse(BaseModel):
    """Response: avatars and suggested events."""

    avatar_urls: List[str] = Field(default_factory=list)
    events: List[str] = Field(default_factory=list)


class GenerateRequest(BaseModel):
    """Request for POST /generate."""

    book_id: UUID
    character_id: UUID
    avatar_id: Optional[str] = None  # visual_reference_id
    settings: Optional[DiarySettings] = None
    events_override: Optional[List[str]] = None


class GenerateResponse(BaseModel):
    """Response: diary_id, entry_id (if single entry), and optional debug info."""

    diary_id: UUID
    entry_id: Optional[UUID] = None
    debug: Optional[dict[str, Any]] = None


class DiaryEntryResponse(BaseModel):
    """Single entry in diary response."""

    id: UUID
    order_index: int
    event_title: str
    text_content: Optional[str] = None
    image_url: Optional[str] = None
    status: str

    model_config = {"from_attributes": True}


class DiaryDetailResponse(BaseModel):
    """Diary metadata and entries (GET /{diary_id})."""

    id: UUID
    user_id: UUID
    book_id: UUID
    character_id: UUID
    character_name: Optional[str] = None
    character_avatar_url: Optional[str] = None
    visual_reference_id: Optional[str] = None
    settings: Optional[dict[str, Any]] = None
    status: str
    created_at: datetime
    updated_at: datetime
    entries: List[DiaryEntryResponse] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class CallbackRequest(BaseModel):
    """Request for POST /internal/callback (Worker)."""

    event_type: str  # text_done | image_done | text_failed | image_failed
    entry_id: UUID
    text_content: Optional[str] = None
    image_url: Optional[str] = None
    error_message: Optional[str] = None
