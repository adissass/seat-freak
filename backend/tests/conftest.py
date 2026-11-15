import os
import secrets

os.environ["SEATFREAK_ENV_FILE"] = ""
os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from backend.config import ROOT, get_settings
from backend.tests import factories


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = make_url(get_settings().test_database_url)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()

    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url.render_as_string(hide_password=False)
    command.upgrade(config, "head")

    engine = create_engine(url, pool_size=20, max_overflow=20)
    yield engine
    engine.dispose()


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    with engine.connect() as conn:
        outer = conn.begin()
        yield conn
        outer.rollback()


@pytest.fixture
def session_factory(connection: Connection) -> sessionmaker:
    return sessionmaker(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)


@pytest.fixture
def db(session_factory: sessionmaker) -> Iterator[Session]:
    with session_factory() as session:
        yield session


@pytest.fixture
def now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


@pytest.fixture
def user(db: Session):
    return factories.user(db, "fan@example.com")


@pytest.fixture
def admin(db: Session):
    return factories.user(db, "boss@example.com", is_admin=True)


@pytest.fixture
def catalog(db: Session, now: datetime) -> dict:
    """Two venues, three events with price history, two theaters and showtimes for one movie."""
    music = factories.category(db, "Rock", parent="Music")
    sports = factories.category(db, "Basketball", parent="Sports")
    moss = factories.venue(db, "Moss Arts Center", "Blacksburg", "24061", 37.2316, -80.4176)
    berglund = factories.venue(db, "Berglund Center", "Roanoke", "24016", 37.2830, -79.9330)

    concert = factories.event(db, "Hollow Pines Live", moss, now + timedelta(days=3), music)
    factories.listing(db, concert, "seed", "40.00", now - timedelta(days=4), max_price="90.00")
    factories.listing(db, concert, "seed", "32.50", now - timedelta(days=1), max_price="80.00")
    factories.listing(db, concert, "ticketmaster", "35.00", now - timedelta(hours=2))

    game = factories.event(db, "Rails vs Sentinels", berglund, now + timedelta(days=5), sports)
    factories.listing(db, game, "seed", "15.00", now - timedelta(days=1))

    past = factories.event(db, "Old Show", moss, now - timedelta(days=2), music)
    past_listing = factories.listing(db, past, "seed", "5.00", now - timedelta(days=3))

    movie = factories.movie(db, "Inception", tmdb_id=27205, genres=["Action", "Science Fiction"])
    lyric = factories.theater(db, "lyric", "The Lyric Theatre", "Blacksburg", "24060", 37.2296, -80.4139)
    grandin = factories.theater(db, "grandin", "Grandin Theatre", "Roanoke", "24015", 37.2716, -79.9858)
    near_late = factories.showtime(db, lyric, movie, now + timedelta(days=2), "9.00")
    far_early = factories.showtime(db, grandin, movie, now + timedelta(days=1), "9.00")
    pricey = factories.showtime(db, grandin, movie, now + timedelta(hours=6), "12.00", fmt="imax")
    db.flush()
    return {
        "concert": concert, "game": game, "past": past, "past_listing": past_listing, "movie": movie,
        "lyric": lyric, "grandin": grandin, "near_late": near_late, "far_early": far_early, "pricey": pricey,
        "moss": moss, "berglund": berglund, "music": music,
    }
