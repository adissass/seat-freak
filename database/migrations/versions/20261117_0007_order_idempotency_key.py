"""order idempotency key

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-17 22:00:00.000000
"""
from collections.abc import Sequence

from alembic import op

revision: str = '0007'
down_revision: str | None = '0006'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A formerly unpublished local branch also used revision 0006 for order
    # keys instead of available_listings. Reconcile that deployed shape without
    # resetting data: restore 0006's view and reuse any existing order identity.
    # Frozen definition from canonical 0006; works for online and --sql upgrades.
    op.execute("""
        CREATE OR REPLACE VIEW available_listings AS
        SELECT cl.* FROM current_listings cl
        WHERE cl.event_id IS NULL
           OR NOT EXISTS (
                SELECT 1 FROM event_sources es
                WHERE es.event_id = cl.event_id AND es.source_code = cl.source_code
                  AND es.sale_status IN ('offsale', 'soldout', 'cancelled'))
           OR EXISTS (
                SELECT 1 FROM event_sources es
                WHERE es.event_id = cl.event_id AND es.source_code = cl.source_code
                  AND es.sale_status NOT IN ('offsale', 'soldout', 'cancelled'))
    """)
    op.execute('ALTER TABLE orders ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(128)')
    op.execute("""
        DO $$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conrelid = 'orders'::regclass AND conname = 'uq_orders_user_id_idempotency_key'
            ) THEN
                ALTER TABLE orders ADD CONSTRAINT uq_orders_user_id_idempotency_key
                    UNIQUE (user_id, idempotency_key);
            END IF;
        END $$;
    """)


def downgrade() -> None:
    op.drop_constraint(op.f('uq_orders_user_id_idempotency_key'), 'orders', type_='unique')
    op.drop_column('orders', 'idempotency_key')
