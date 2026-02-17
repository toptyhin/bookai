"""Book model."""
import uuid
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.book_environment import BookEnvironment


class Book(Base):
    """Uploaded book and processing status."""

    __tablename__ = "books"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    author: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    file_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="uploaded", index=True
    )  # uploaded | processing | ready | failed
    metadata_: Mapped[Optional[dict[str, Any]]] = mapped_column(
        "metadata", JSONB, nullable=True
    )

    characters: Mapped[list["Character"]] = relationship(
        "Character", back_populates="book", cascade="all, delete-orphan"
    )
    environment: Mapped[Optional["BookEnvironment"]] = relationship(
        "BookEnvironment", back_populates="book", uselist=False, cascade="all, delete-orphan"
    )
