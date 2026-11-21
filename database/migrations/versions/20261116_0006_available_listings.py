"""available listings

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-16 02:00:00.000000
"""
from collections.abc import Sequence

from alembic import op

revision: str = '0006'
down_revision: str | None = '0005'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AVAILABLE_LISTINGS = """
CREATE VIEW available_listings AS
SELECT cl.*
FROM current_listings cl
WHERE cl.event_id IS NULL
   OR NOT EXISTS (
        SELECT 1 FROM event_sources es
        WHERE es.event_id = cl.event_id AND es.source_code = cl.source_code
          AND es.sale_status IN ('offsale', 'soldout', 'cancelled'))
   OR EXISTS (
        SELECT 1 FROM event_sources es
        WHERE es.event_id = cl.event_id AND es.source_code = cl.source_code
          AND es.sale_status NOT IN ('offsale', 'soldout', 'cancelled'))
"""


def upgrade() -> None:
    op.execute(AVAILABLE_LISTINGS)


def downgrade() -> None:
    op.execute("DROP VIEW available_listings")
