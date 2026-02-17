"""Diary model."""
import uuid
from datetime import datetime, timezone
from typing import Any, TYPE_CHECKING, Optional

from sqlalchemy import DateTime, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.diary_entry import DiaryEntry


class Diary(Base):
    """Diary project: book, character, settings, status."""

    __tablename__ = "diaries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    book_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    visual_reference_id: Mapped[Optional[str]] = mapped_column(
        String(512), nullable=True
    )
    settings: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB, nullable=True
    )  # tone, style, num_entries
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft", index=True
    )  # draft | planning | generating | completed | failed
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), onupdate=lambda: datetime.now(timezone.utc), nullable=False
    )

    entries: Mapped[list["DiaryEntry"]] = relationship(
        "DiaryEntry", back_populates="diary", cascade="all, delete-orphan", order_by="DiaryEntry.order_index"
    )
