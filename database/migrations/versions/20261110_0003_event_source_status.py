"""event source status

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-10 21:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('event_sources', sa.Column('status', sa.String(length=16), server_default='scheduled', nullable=False))
    op.create_check_constraint(
        op.f('ck_event_sources_status_valid'), 'event_sources',
        "status IN ('scheduled', 'cancelled', 'postponed', 'rescheduled')",
    )
    op.execute("UPDATE event_sources es SET status = e.status FROM events e WHERE e.id = es.event_id")


def downgrade() -> None:
    op.drop_constraint(op.f('ck_event_sources_status_valid'), 'event_sources', type_='check')
    op.drop_column('event_sources', 'status')
