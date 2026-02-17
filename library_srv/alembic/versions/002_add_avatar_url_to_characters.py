"""add avatar_url to characters

Revision ID: 002_avatar_url
Revises: 001_add_event_context
Create Date: 2026-02-16 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "002_avatar_url"
down_revision: Union[str, None] = "001_add_event_context"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "characters",
        sa.Column("avatar_url", sa.String(2048), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("characters", "avatar_url")
