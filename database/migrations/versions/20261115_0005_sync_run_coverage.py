"""sync run coverage

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-15 19:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('sync_runs', sa.Column('latitude', sa.Numeric(precision=9, scale=6), nullable=True))
    op.add_column('sync_runs', sa.Column('longitude', sa.Numeric(precision=9, scale=6), nullable=True))
    op.add_column('sync_runs', sa.Column('radius_miles', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('sync_runs', 'radius_miles')
    op.drop_column('sync_runs', 'longitude')
    op.drop_column('sync_runs', 'latitude')
