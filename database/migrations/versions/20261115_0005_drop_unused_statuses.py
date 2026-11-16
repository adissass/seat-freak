"""drop unused statuses

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-10 21:10:00.000000
"""
from collections.abc import Sequence

from alembic import op

revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHECKS = {
    ('orders', 'status_valid'): ("status IN ('confirmed', 'cancelled')",
                                 "status IN ('pending', 'confirmed', 'cancelled')"),
    ('event_sources', 'sale_status_valid'): ("sale_status IN ('onsale', 'offsale', 'cancelled', 'unknown')",
                                            "sale_status IN ('onsale', 'offsale', 'soldout', 'cancelled', 'unknown')"),
}


def _replace(new: bool) -> None:
    for (table, name), (current, previous) in CHECKS.items():
        constraint = op.f(f'ck_{table}_{name}')
        op.drop_constraint(constraint, table, type_='check')
        op.create_check_constraint(constraint, table, current if new else previous)


def upgrade() -> None:
    _replace(new=True)


def downgrade() -> None:
    _replace(new=False)
