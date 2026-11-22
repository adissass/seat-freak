"""Batch seller availability checks without changing price-history semantics.

Revision ID: 0009
Revises: 0008
"""
from importlib import import_module

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # An event/source is blocked only when every provider link has stopped selling.
    op.execute("""
        CREATE OR REPLACE VIEW available_listings AS
        SELECT cl.*
        FROM current_listings cl
        LEFT JOIN (
            SELECT event_id, source_code
            FROM event_sources
            GROUP BY event_id, source_code
            HAVING bool_and(sale_status IN ('offsale', 'soldout', 'cancelled'))
        ) blocked ON blocked.event_id = cl.event_id AND blocked.source_code = cl.source_code
        WHERE blocked.event_id IS NULL
    """)


def downgrade() -> None:
    previous = import_module("database.migrations.versions.20261116_0006_available_listings")
    op.execute(previous.AVAILABLE_LISTINGS.replace("CREATE VIEW", "CREATE OR REPLACE VIEW", 1))
