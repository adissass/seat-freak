"""local booking inventory and contract foundation

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-21 20:04:04.110649
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0008'
down_revision: str | None = '0007'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Cross-row rules need locks and queries, not CHECK subqueries. Frozen here so
# later application/model edits cannot change the meaning of this migration.
GUARDS = """
CREATE FUNCTION booking_validate_section() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE venue_capacity integer;
BEGIN
    SELECT capacity INTO venue_capacity FROM venues WHERE id = NEW.venue_id FOR UPDATE;
    IF venue_capacity IS NULL OR NEW.capacity + coalesce((
        SELECT sum(capacity) FROM sections WHERE venue_id = NEW.venue_id AND id <> NEW.id
    ), 0) > venue_capacity THEN
        RAISE EXCEPTION 'Section capacities exceed configured venue capacity' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.section_type <> OLD.section_type AND (
        EXISTS (SELECT 1 FROM seats WHERE section_id = OLD.id) OR
        EXISTS (SELECT 1 FROM tickets WHERE section_id = OLD.id)
    ) THEN
        RAISE EXCEPTION 'Cannot change a populated section mode' USING ERRCODE = '23514';
    END IF;
    IF (SELECT count(*) FROM seats WHERE section_id = NEW.id) > NEW.capacity OR EXISTS (
        SELECT 1 FROM tickets WHERE section_id = NEW.id GROUP BY event_id HAVING count(*) > NEW.capacity
    ) THEN
        RAISE EXCEPTION 'Section capacity cannot be smaller than its seats or issued ticket units' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION booking_validate_seat() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE section_mode text; section_capacity integer;
BEGIN
    SELECT section_type, capacity INTO section_mode, section_capacity
        FROM sections WHERE id = NEW.section_id FOR UPDATE;
    IF section_mode IS DISTINCT FROM 'assigned' OR (
        SELECT count(*) FROM seats WHERE section_id = NEW.section_id AND id <> NEW.id
    ) >= section_capacity THEN
        RAISE EXCEPTION 'Seat requires assigned section with remaining layout capacity' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION booking_validate_ticket() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE section_mode text; section_capacity integer;
BEGIN
    IF TG_OP = 'UPDATE' AND ROW(NEW.event_id, NEW.section_id, NEW.seat_id)
        IS DISTINCT FROM ROW(OLD.event_id, OLD.section_id, OLD.seat_id) THEN
        RAISE EXCEPTION 'Ticket occurrence and seat identity are immutable' USING ERRCODE = '23514';
    END IF;
    SELECT section_type, capacity INTO section_mode, section_capacity
        FROM sections WHERE id = NEW.section_id FOR UPDATE;
    PERFORM 1 FROM event_sections WHERE event_id = NEW.event_id AND section_id = NEW.section_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Ticket requires an event section' USING ERRCODE = '23503';
    END IF;
    IF (section_mode = 'assigned') <> (NEW.seat_id IS NOT NULL) THEN
        RAISE EXCEPTION 'Assigned ticket requires a seat; GA ticket must not have one' USING ERRCODE = '23514';
    END IF;
    IF (SELECT count(*) FROM tickets WHERE event_id = NEW.event_id AND section_id = NEW.section_id AND id <> NEW.id)
        >= section_capacity THEN
        RAISE EXCEPTION 'Issued ticket units exceed section capacity' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION booking_validate_venue() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM sections WHERE venue_id = NEW.id) AND (
        NEW.capacity IS NULL OR NEW.capacity < (SELECT sum(capacity) FROM sections WHERE venue_id = NEW.id)
    ) THEN
        RAISE EXCEPTION 'Venue capacity cannot be smaller than configured sections' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION booking_validate_publication() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE configured_venue venues%ROWTYPE;
BEGIN
    IF NOT NEW.booking_enabled THEN RETURN NEW; END IF;
    SELECT * INTO configured_venue FROM venues WHERE id = NEW.venue_id FOR UPDATE;
    IF configured_venue.capacity IS NULL OR nullif(btrim(configured_venue.address), '') IS NULL
        OR NEW.time_tba OR NEW.starts_at <= CURRENT_TIMESTAMP THEN
        RAISE EXCEPTION 'Booking requires complete venue and known future start' USING ERRCODE = '23514';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM tickets WHERE event_id = NEW.id) THEN
        RAISE EXCEPTION 'Booking requires configured local ticket inventory' USING ERRCODE = '23514';
    END IF;
    IF NEW.event_type = 'movie' AND NOT EXISTS (
        SELECT 1 FROM showtimes s JOIN theaters t ON t.id = s.theater_id
        WHERE s.event_id = NEW.id AND s.starts_at = NEW.starts_at AND t.venue_id = NEW.venue_id
    ) OR EXISTS (
        SELECT 1 FROM showtimes s JOIN theaters t ON t.id = s.theater_id WHERE s.event_id = NEW.id
        AND (NEW.event_type IS DISTINCT FROM 'movie' OR s.starts_at <> NEW.starts_at
            OR t.venue_id IS DISTINCT FROM NEW.venue_id)
    ) THEN
        RAISE EXCEPTION 'Configured screening must match movie event venue and time' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER booking_section_guard BEFORE INSERT OR UPDATE ON sections
    FOR EACH ROW EXECUTE FUNCTION booking_validate_section();
CREATE TRIGGER booking_seat_guard BEFORE INSERT OR UPDATE ON seats
    FOR EACH ROW EXECUTE FUNCTION booking_validate_seat();
CREATE TRIGGER booking_ticket_guard BEFORE INSERT OR UPDATE OF event_id, section_id, seat_id ON tickets
    FOR EACH ROW EXECUTE FUNCTION booking_validate_ticket();
CREATE TRIGGER booking_venue_guard BEFORE UPDATE OF capacity ON venues
    FOR EACH ROW EXECUTE FUNCTION booking_validate_venue();
CREATE TRIGGER booking_publication_guard BEFORE INSERT OR UPDATE OF booking_enabled, event_type,
    max_tickets_per_user, resale_enabled, time_tba, starts_at, venue_id ON events
    FOR EACH ROW EXECUTE FUNCTION booking_validate_publication();
"""


def upgrade() -> None:
    op.add_column('events', sa.Column('event_type', sa.String(length=20), nullable=True))
    op.add_column('events', sa.Column('max_tickets_per_user', sa.Integer(), nullable=True))
    op.add_column('events', sa.Column('resale_enabled', sa.Boolean(), nullable=True))
    op.add_column('events', sa.Column('booking_enabled', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.create_check_constraint('booking_type_valid', 'events', "event_type IN ('movie', 'concert', 'sports')")
    op.create_check_constraint('booking_limit_positive', 'events', 'max_tickets_per_user > 0')
    op.create_check_constraint('booking_configured', 'events',
        'NOT booking_enabled OR (event_type IS NOT NULL AND max_tickets_per_user IS NOT NULL '
        'AND resale_enabled IS NOT NULL AND NOT time_tba)')
    op.create_unique_constraint(op.f('uq_events_id_venue_id'), 'events', ['id', 'venue_id'])
    op.create_table('sections',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('venue_id', sa.BigInteger(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('section_type', sa.String(length=20), nullable=False),
    sa.Column('capacity', sa.Integer(), nullable=False),
    sa.CheckConstraint("section_type IN ('assigned', 'ga')", name=op.f('ck_sections_type_valid')),
    sa.CheckConstraint('capacity > 0', name=op.f('ck_sections_capacity_positive')),
    sa.ForeignKeyConstraint(['venue_id'], ['venues.id'], name=op.f('fk_sections_venue_id_venues'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sections')),
    sa.UniqueConstraint('id', 'venue_id', name=op.f('uq_sections_id_venue_id')),
    sa.UniqueConstraint('venue_id', 'name', name=op.f('uq_sections_venue_id_name'))
    )
    op.create_table('booking_orders',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('event_id', sa.BigInteger(), nullable=False),
    sa.Column('total_amount', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('currency', sa.String(length=3), server_default='USD', nullable=False),
    sa.Column('status', sa.String(length=20), server_default='pending', nullable=False),
    sa.Column('idempotency_key', sa.String(length=128), nullable=False),
    sa.Column('request_fingerprint', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("currency = 'USD'", name=op.f('ck_booking_orders_currency_usd')),
    sa.CheckConstraint("idempotency_key ~ '^[!-~]{1,128}$'", name=op.f('ck_booking_orders_idempotency_key_valid')),
    sa.CheckConstraint("request_fingerprint ~ '^[0-9a-f]{64}$'", name=op.f('ck_booking_orders_request_fingerprint_valid')),
    sa.CheckConstraint("status IN ('pending', 'completed', 'failed', 'cancelled')", name=op.f('ck_booking_orders_status_valid')),
    sa.CheckConstraint("total_amount >= 0 AND total_amount <> 'NaN'::numeric", name=op.f('ck_booking_orders_total_nonneg')),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], name=op.f('fk_booking_orders_event_id_events'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_booking_orders_user_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_booking_orders')),
    sa.UniqueConstraint('id', 'event_id', name=op.f('uq_booking_orders_id_event_id')),
    sa.UniqueConstraint('user_id', 'idempotency_key', name=op.f('uq_booking_orders_user_id_idempotency_key'))
    )
    op.create_index(op.f('ix_booking_orders_event_id'), 'booking_orders', ['event_id'], unique=False)
    op.create_index(op.f('ix_booking_orders_user_id'), 'booking_orders', ['user_id'], unique=False)
    op.create_table('event_sections',
    sa.Column('event_id', sa.BigInteger(), nullable=False),
    sa.Column('section_id', sa.BigInteger(), nullable=False),
    sa.Column('venue_id', sa.BigInteger(), nullable=False),
    sa.Column('price', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.CheckConstraint("price >= 0 AND price <> 'NaN'::numeric", name=op.f('ck_event_sections_price_nonneg')),
    sa.ForeignKeyConstraint(['event_id', 'venue_id'], ['events.id', 'events.venue_id'], name=op.f('fk_event_sections_event_id_events'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['section_id', 'venue_id'], ['sections.id', 'sections.venue_id'], name=op.f('fk_event_sections_section_id_sections'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('event_id', 'section_id', name=op.f('pk_event_sections'))
    )
    op.create_index('ix_event_sections_section_id', 'event_sections', ['section_id'], unique=False)
    op.create_table('seats',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('section_id', sa.BigInteger(), nullable=False),
    sa.Column('row_number', sa.String(length=10), nullable=False),
    sa.Column('seat_number', sa.String(length=10), nullable=False),
    sa.ForeignKeyConstraint(['section_id'], ['sections.id'], name=op.f('fk_seats_section_id_sections'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_seats')),
    sa.UniqueConstraint('id', 'section_id', name=op.f('uq_seats_id_section_id')),
    sa.UniqueConstraint('section_id', 'row_number', 'seat_number', name=op.f('uq_seats_section_id_row_number_seat_number'))
    )
    op.create_table('payments',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('order_id', sa.BigInteger(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='pending', nullable=False),
    sa.Column('payment_method', sa.String(length=30), server_default='simulated', nullable=False),
    sa.CheckConstraint("payment_method IN ('simulated', 'stripe_test')", name=op.f('ck_payments_method_valid')),
    sa.CheckConstraint("status IN ('pending', 'succeeded', 'failed')", name=op.f('ck_payments_status_valid')),
    sa.CheckConstraint("amount >= 0 AND amount <> 'NaN'::numeric", name=op.f('ck_payments_amount_nonneg')),
    sa.ForeignKeyConstraint(['order_id'], ['booking_orders.id'], name=op.f('fk_payments_order_id_booking_orders'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_payments')),
    sa.UniqueConstraint('order_id', name=op.f('uq_payments_order_id'))
    )
    op.create_table('tickets',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('event_id', sa.BigInteger(), nullable=False),
    sa.Column('section_id', sa.BigInteger(), nullable=False),
    sa.Column('seat_id', sa.BigInteger(), nullable=True),
    sa.Column('owner_id', sa.BigInteger(), nullable=True),
    sa.Column('price', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='available', nullable=False),
    sa.CheckConstraint("(status <> 'sold' OR owner_id IS NOT NULL) AND (status <> 'available' OR owner_id IS NULL)", name=op.f('ck_tickets_ownership_state')),
    sa.CheckConstraint("status IN ('available', 'sold', 'cancelled')", name=op.f('ck_tickets_status_valid')),
    sa.CheckConstraint("price >= 0 AND price <> 'NaN'::numeric", name=op.f('ck_tickets_price_nonneg')),
    sa.ForeignKeyConstraint(['event_id', 'section_id'], ['event_sections.event_id', 'event_sections.section_id'], name=op.f('fk_tickets_event_id_event_sections'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_tickets_owner_id_users'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['seat_id', 'section_id'], ['seats.id', 'seats.section_id'], name=op.f('fk_tickets_seat_id_seats'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_tickets')),
    sa.UniqueConstraint('event_id', 'seat_id', name=op.f('uq_tickets_event_id_seat_id')),
    sa.UniqueConstraint('id', 'event_id', name=op.f('uq_tickets_id_event_id'))
    )
    op.create_index('ix_tickets_event_section_status', 'tickets', ['event_id', 'section_id', 'status'], unique=False)
    op.create_index('ix_tickets_owner_id', 'tickets', ['owner_id'], unique=False)
    op.create_table('resales',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('seller_id', sa.BigInteger(), nullable=False),
    sa.Column('ticket_id', sa.BigInteger(), nullable=False),
    sa.Column('price', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='active', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('active', 'sold', 'cancelled')", name=op.f('ck_resales_status_valid')),
    sa.CheckConstraint("price > 0 AND price <> 'NaN'::numeric", name=op.f('ck_resales_price_positive')),
    sa.ForeignKeyConstraint(['seller_id'], ['users.id'], name=op.f('fk_resales_seller_id_users'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['ticket_id'], ['tickets.id'], name=op.f('fk_resales_ticket_id_tickets'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_resales')),
    sa.UniqueConstraint('id', 'ticket_id', name=op.f('uq_resales_id_ticket_id'))
    )
    op.create_index('ix_resales_seller_id', 'resales', ['seller_id'], unique=False)
    op.create_index('uq_resales_active_ticket', 'resales', ['ticket_id'], unique=True, postgresql_where=sa.text("status = 'active'"))
    op.create_table('order_items',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('order_id', sa.BigInteger(), nullable=False),
    sa.Column('ticket_id', sa.BigInteger(), nullable=False),
    sa.Column('event_id', sa.BigInteger(), nullable=False),
    sa.Column('resale_id', sa.BigInteger(), nullable=True),
    sa.Column('price', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.CheckConstraint("price >= 0 AND price <> 'NaN'::numeric", name=op.f('ck_order_items_price_nonneg')),
    sa.ForeignKeyConstraint(['order_id', 'event_id'], ['booking_orders.id', 'booking_orders.event_id'], name=op.f('fk_order_items_order_id_booking_orders'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['ticket_id', 'event_id'], ['tickets.id', 'tickets.event_id'], name=op.f('fk_order_items_ticket_id_tickets'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['resale_id', 'ticket_id'], ['resales.id', 'resales.ticket_id'], name=op.f('fk_order_items_resale_id_resales'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_order_items')),
    sa.UniqueConstraint('order_id', 'ticket_id', name=op.f('uq_order_items_order_id_ticket_id'))
    )
    op.create_index('ix_order_items_ticket_id', 'order_items', ['ticket_id'], unique=False)
    op.create_table('reserve_seat',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('ticket_id', sa.BigInteger(), nullable=False),
    sa.Column('resale_id', sa.BigInteger(), nullable=True),
    sa.Column('quoted_price', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='active', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('active', 'completed', 'expired', 'cancelled')", name=op.f('ck_reserve_seat_status_valid')),
    sa.CheckConstraint('expires_at > created_at', name=op.f('ck_reserve_seat_expiry_after_creation')),
    sa.CheckConstraint("quoted_price >= 0 AND quoted_price <> 'NaN'::numeric", name=op.f('ck_reserve_seat_quote_nonneg')),
    sa.ForeignKeyConstraint(['resale_id', 'ticket_id'], ['resales.id', 'resales.ticket_id'], name=op.f('fk_reserve_seat_resale_id_resales'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['ticket_id'], ['tickets.id'], name=op.f('fk_reserve_seat_ticket_id_tickets'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_reserve_seat_user_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_reserve_seat'))
    )
    op.create_index('ix_reserve_seat_user_status_expiry', 'reserve_seat', ['user_id', 'status', 'expires_at'], unique=False)
    op.create_index('uq_reserve_seat_active_ticket', 'reserve_seat', ['ticket_id'], unique=True, postgresql_where=sa.text("status = 'active'"))
    op.add_column('showtimes', sa.Column('event_id', sa.BigInteger(), nullable=True))
    op.create_unique_constraint(op.f('uq_showtimes_event_id'), 'showtimes', ['event_id'])
    op.create_foreign_key(op.f('fk_showtimes_event_id_events'), 'showtimes', 'events', ['event_id'], ['id'], ondelete='RESTRICT')
    op.add_column('theaters', sa.Column('venue_id', sa.BigInteger(), nullable=True))
    op.create_index(op.f('ix_theaters_venue_id'), 'theaters', ['venue_id'], unique=False)
    op.create_foreign_key(op.f('fk_theaters_venue_id_venues'), 'theaters', 'venues', ['venue_id'], ['id'], ondelete='RESTRICT')
    op.execute(GUARDS)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM sections) OR EXISTS (SELECT 1 FROM booking_orders)
                OR EXISTS (SELECT 1 FROM showtimes WHERE event_id IS NOT NULL)
                OR EXISTS (SELECT 1 FROM theaters WHERE venue_id IS NOT NULL)
                OR EXISTS (SELECT 1 FROM events WHERE event_type IS NOT NULL
                    OR max_tickets_per_user IS NOT NULL OR resale_enabled IS NOT NULL OR booking_enabled) THEN
                RAISE EXCEPTION 'Refusing to discard local booking data; back it up before downgrade'
                    USING ERRCODE = '55000';
            END IF;
        END $$;
    """)
    for table, trigger in [('events', 'publication'), ('venues', 'venue'), ('tickets', 'ticket'),
                           ('seats', 'seat'), ('sections', 'section')]:
        op.execute(f'DROP TRIGGER booking_{trigger}_guard ON {table}')
        op.execute(f'DROP FUNCTION booking_validate_{trigger}()')
    op.drop_constraint(op.f('fk_theaters_venue_id_venues'), 'theaters', type_='foreignkey')
    op.drop_index(op.f('ix_theaters_venue_id'), table_name='theaters')
    op.drop_column('theaters', 'venue_id')
    op.drop_constraint(op.f('fk_showtimes_event_id_events'), 'showtimes', type_='foreignkey')
    op.drop_constraint(op.f('uq_showtimes_event_id'), 'showtimes', type_='unique')
    op.drop_column('showtimes', 'event_id')
    op.drop_index('uq_reserve_seat_active_ticket', table_name='reserve_seat', postgresql_where=sa.text("status = 'active'"))
    op.drop_index('ix_reserve_seat_user_status_expiry', table_name='reserve_seat')
    op.drop_table('reserve_seat')
    op.drop_index('ix_order_items_ticket_id', table_name='order_items')
    op.drop_table('order_items')
    op.drop_index('uq_resales_active_ticket', table_name='resales', postgresql_where=sa.text("status = 'active'"))
    op.drop_index('ix_resales_seller_id', table_name='resales')
    op.drop_table('resales')
    op.drop_index('ix_tickets_owner_id', table_name='tickets')
    op.drop_index('ix_tickets_event_section_status', table_name='tickets')
    op.drop_table('tickets')
    op.drop_table('payments')
    op.drop_table('seats')
    op.drop_index('ix_event_sections_section_id', table_name='event_sections')
    op.drop_table('event_sections')
    op.drop_index(op.f('ix_booking_orders_user_id'), table_name='booking_orders')
    op.drop_index(op.f('ix_booking_orders_event_id'), table_name='booking_orders')
    op.drop_table('booking_orders')
    op.drop_table('sections')
    op.drop_constraint('booking_configured', 'events', type_='check')
    op.drop_constraint('booking_limit_positive', 'events', type_='check')
    op.drop_constraint('booking_type_valid', 'events', type_='check')
    op.drop_constraint(op.f('uq_events_id_venue_id'), 'events', type_='unique')
    op.drop_column('events', 'booking_enabled')
    op.drop_column('events', 'resale_enabled')
    op.drop_column('events', 'max_tickets_per_user')
    op.drop_column('events', 'event_type')
