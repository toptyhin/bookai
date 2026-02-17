"""Character event model."""
import uuid
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Integer, String, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.character import Character


class CharacterEvent(Base):
    """Event involving a character, in chronological order."""

    __tablename__ = "character_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("characters.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    event_title: Mapped[str] = mapped_column(String(512), nullable=False)
    event_context: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    character: Mapped["Character"] = relationship("Character", back_populates="events")
