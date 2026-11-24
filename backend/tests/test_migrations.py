from collections.abc import Iterator
from io import StringIO

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import DBAPIError

from backend.config import ROOT, get_settings


def test_offline_migrations_include_catalog_and_checkout_schema():
    output = StringIO()
    config = Config(str(ROOT / "alembic.ini"), output_buffer=output)
    command.upgrade(config, "head", sql=True)
    sql = output.getvalue()
    assert "CREATE TABLE events" in sql
    assert "CREATE TABLE venues" in sql
    assert "INSERT INTO sources" in sql
    assert "uq_orders_user_id_idempotency_key" in sql
    assert "'0008'" in sql
    assert "CREATE TABLE booking_orders" in sql

LEGACY_ROWS = """
INSERT INTO users (email, password_hash, display_name) VALUES ('old@example.com', 'x', 'Old');
INSERT INTO venues (name, city) VALUES ('Old Venue', 'Blacksburg');
INSERT INTO events (name, venue_id, starts_at) SELECT 'Old Event', id, now() + interval '3 days' FROM venues;
INSERT INTO event_sources (event_id, source_code, external_id, sale_status) SELECT id, 'seed', 'old', 'soldout' FROM events;
INSERT INTO ticket_listings (event_id, source_code, min_price, currency) SELECT id, 'seed', 10, 'USD' FROM events;
INSERT INTO orders (user_id, listing_id, quantity, unit_price, currency, status)
    SELECT u.id, l.id, 1, 10, 'USD', 'pending' FROM users u, ticket_listings l;
INSERT INTO orders (user_id, listing_id, quantity, unit_price, currency, status)
    SELECT u.id, l.id, 2, 10, 'USD', 'confirmed' FROM users u, ticket_listings l;
"""


@pytest.fixture
def scratch_database() -> Iterator[tuple[Config, Engine]]:
    url = make_url(get_settings().test_database_url).set(database="seatfreak_migrations")
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text('DROP DATABASE IF EXISTS "seatfreak_migrations" WITH (FORCE)'))
        conn.execute(text('CREATE DATABASE "seatfreak_migrations"'))
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url.render_as_string(hide_password=False)
    engine = create_engine(url)
    yield config, engine
    engine.dispose()
    with admin.connect() as conn:
        conn.execute(text('DROP DATABASE "seatfreak_migrations" WITH (FORCE)'))
    admin.dispose()


def test_upgrade_keeps_soldout_sources_and_pending_orders_from_earlier_revisions(scratch_database):
    config, engine = scratch_database
    command.upgrade(config, "0002")
    with engine.begin() as conn:
        conn.execute(text(LEGACY_ROWS))
    command.upgrade(config, "head")
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT sale_status FROM event_sources")) == "soldout"
        assert conn.execute(text("SELECT status, idempotency_key FROM orders ORDER BY id")).all() == [
            ("pending", None), ("confirmed", None),
        ]


def test_every_migration_downgrades_and_upgrades_again(scratch_database):
    config, _ = scratch_database
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")


def test_booking_upgrade_preserves_legacy_data_and_refuses_destructive_downgrade(scratch_database):
    config, engine = scratch_database
    command.upgrade(config, "0007")
    with engine.begin() as conn:
        conn.execute(text(LEGACY_ROWS))
    command.upgrade(config, "0008")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT event_type, max_tickets_per_user, resale_enabled, booking_enabled FROM events")).one() == (
            None, None, None, False,
        )
        assert conn.scalar(text("SELECT count(*) FROM booking_orders")) == 0
        assert conn.execute(text("SELECT status, unit_price FROM orders ORDER BY id")).all() == [("pending", 10), ("confirmed", 10)]
    with engine.begin() as conn:
        conn.execute(text("UPDATE venues SET capacity = 2"))
        conn.execute(text("INSERT INTO sections (venue_id, name, section_type, capacity) SELECT id, 'GA', 'ga', 2 FROM venues"))
    with pytest.raises(DBAPIError, match="Refusing to discard local booking data"):
        command.downgrade(config, "0007")
    with engine.begin() as conn:
        assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "0008"
        assert conn.scalar(text("SELECT count(*) FROM sections")) == 1
        conn.execute(text("DELETE FROM sections"))
    command.downgrade(config, "0007")
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM orders")) == 2
    command.upgrade(config, "0008")

def test_local_0006_order_keys_upgrade_without_losing_orders(scratch_database):
    config, engine = scratch_database
    command.upgrade(config, "0005")
    with engine.begin() as conn:
        conn.execute(text(LEGACY_ROWS))
        conn.execute(text("ALTER TABLE orders ADD COLUMN idempotency_key VARCHAR(128)"))
        conn.execute(text("ALTER TABLE orders ADD CONSTRAINT uq_orders_user_id_idempotency_key UNIQUE (user_id, idempotency_key)"))
        conn.execute(text("UPDATE orders SET idempotency_key = 'local-checkout' WHERE quantity = 1"))
    command.stamp(config, "0006")
    command.upgrade(config, "head")
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "0008"
        assert conn.execute(text("SELECT quantity, idempotency_key FROM orders ORDER BY id")).all() == [
            (1, "local-checkout"), (2, None),
        ]
        assert conn.scalar(text("SELECT count(*) FROM available_listings")) == 0
