"""Character schemas for internal API."""
from typing import Any, List, Optional
from uuid import UUID

from pydantic import BaseModel, field_validator


class CharacterEventInternal(BaseModel):
    """Event with context from book (exact excerpt describing the event)."""

    event_title: str
    event_context: Optional[str] = None


class CharacterInternal(BaseModel):
    """Character for internal consumers (Diary Orchestrator)."""

    id: UUID
    name: str
    description: Optional[str] = None
    visual_description: Optional[str] = None
    avatar_url: Optional[str] = None
    importance_rank: int
    events: List[CharacterEventInternal] = []

    model_config = {"from_attributes": True}

    @field_validator("events", mode="before")
    @classmethod
    def events_from_relationship(cls, v: Any) -> List[dict]:
        """Convert CharacterEvent list to {event_title, event_context} dicts, preserving order."""
        if not v:
            return []
        if isinstance(v, list) and v and hasattr(v[0], "event_title"):
            return [
                {"event_title": e.event_title, "event_context": getattr(e, "event_context", None)}
                for e in v
            ]
        return list(v) if isinstance(v, list) else []


class CharacterAvatarUpdateRequest(BaseModel):
    """Request body for PATCH /internal/characters/{id}/avatar."""

    avatar_url: str


class CharacterPreview(BaseModel):
    """Character preview in book detail."""

    id: UUID
    name: str
    importance_rank: int

    model_config = {"from_attributes": True}
