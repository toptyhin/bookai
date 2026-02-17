"""add event_context to character_events

Revision ID: 001_add_event_context
Revises: 
Create Date: 2026-02-16 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '001_add_event_context'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add event_context column to character_events table
    op.add_column('character_events', sa.Column('event_context', sa.Text(), nullable=True))


def downgrade() -> None:
    # Remove event_context column from character_events table
    op.drop_column('character_events', 'event_context')
