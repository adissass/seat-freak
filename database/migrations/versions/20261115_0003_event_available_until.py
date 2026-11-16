"""event available until

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-15 20:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from backend.models.events import AVAILABLE_UNTIL_SQL

revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('events', sa.Column('available_until', sa.DateTime(timezone=True),
                                      sa.Computed(AVAILABLE_UNTIL_SQL, persisted=True), nullable=True))


def downgrade() -> None:
    op.drop_column('events', 'available_until')
