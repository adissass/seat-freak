"""order idempotency key

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-17 22:00:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0007'
down_revision: str | None = '0006'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('orders', sa.Column('idempotency_key', sa.String(length=128), nullable=True))
    op.create_unique_constraint(op.f('uq_orders_user_id_idempotency_key'), 'orders', ['user_id', 'idempotency_key'])


def downgrade() -> None:
    op.drop_constraint(op.f('uq_orders_user_id_idempotency_key'), 'orders', type_='unique')
    op.drop_column('orders', 'idempotency_key')
