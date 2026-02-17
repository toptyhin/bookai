"""Character model."""
import uuid
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Integer, String, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.book import Book
    from app.models.character_event import CharacterEvent


class Character(Base):
    """Extracted character from a book."""

    __tablename__ = "characters"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    book_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("books.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    visual_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(2048), nullable=True)
    importance_rank: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    book: Mapped["Book"] = relationship("Book", back_populates="characters")
    events: Mapped[list["CharacterEvent"]] = relationship(
        "CharacterEvent",
        back_populates="character",
        cascade="all, delete-orphan",
        order_by="CharacterEvent.order_index",
    )
