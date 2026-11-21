from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from backend.db import Base
from backend.models import Event, Order, PriceAlert, Showtime, Source, TicketListing, User
from database.seeds import seed as seed_module
from database.seeds.seed import TZ, seed, seed_ticket_price


@pytest.fixture(autouse=True)
def fast_hashing(monkeypatch):
    monkeypatch.setattr(seed_module, "hash_password", lambda password: f"hashed:{password}")


def table_counts(db) -> dict[str, int]:
    return {t.name: db.scalar(select(func.count()).select_from(t)) for t in Base.metadata.sorted_tables}


def test_seed_loads_a_consistent_demo_dataset(db):
    counts = seed(db)
    assert counts["events"] + counts["scenario_events"] == db.scalar(select(func.count(Event.id))) == 14 + 7
    assert counts["users"] == 6 and counts["theaters"] == 3
    assert counts["showtimes"] + counts["scenario_showtimes"] == db.scalar(select(func.count(Showtime.id)))
    assert counts["alerts_triggered"] == db.scalar(select(func.count(PriceAlert.id)).where(PriceAlert.triggered_at.is_not(None)))
    sources = set(db.scalars(select(TicketListing.source_code).distinct()))
    assert sources == {"seed", "demo-seller-a", "demo-seller-b"}
    assert db.scalars(select(Source.kind).where(Source.code.in_(sources)).distinct()).all() == ["internal"]
    admin = db.scalar(select(User).where(User.email == "admin@example.com"))
    assert admin.is_admin
    assert db.scalar(select(func.min(Order.unit_price))) >= 0


@pytest.fixture
def patched_session(monkeypatch, session_factory):
    monkeypatch.setattr(seed_module, "SessionLocal", session_factory)


def test_reset_twice_produces_identical_counts(db, patched_session, capsys):
    seed_module.run(reset_first=True)
    first = table_counts(db)
    seed_module.run(reset_first=True)
    assert table_counts(db) == first
    assert "Seeded: users=6" in capsys.readouterr().out


def test_run_without_reset_refuses_to_duplicate(db, patched_session, capsys):
    seed_module.run()
    before = table_counts(db)
    seed_module.run()
    assert table_counts(db) == before
    assert "already has data" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("theater", "fmt", "hour", "minute", "price"),
    [
        ("lyric", "standard", 15, 59, "7.00"),
        ("lyric", "standard", 16, 0, "9.00"),
        ("regal-nrv", "imax", 13, 15, "16.50"),
        ("regal-nrv", "3d", 21, 45, "16.50"),
    ],
)
def test_movie_seed_prices_by_theater_format_and_matinee(theater, fmt, hour, minute, price):
    starts = datetime(2026, 11, 12, hour, minute, tzinfo=TZ)
    assert seed_ticket_price(theater, fmt, starts) == Decimal(price)


def test_evaluate_alerts_scoping(db, user, catalog):
    from backend.services.alerts import evaluate_alerts

    alert = PriceAlert(user_id=user.id, event_id=catalog["concert"].id, target_price=Decimal("100"))
    db.add(alert)
    db.flush()
    assert evaluate_alerts(db, []) == []
    assert evaluate_alerts(db, [alert.id + 1000]) == []
    assert evaluate_alerts(db, [alert.id]) == [alert.id]
    assert evaluate_alerts(db) == []


def test_movies_come_from_the_tmdb_snapshot_without_invented_runtimes(db):
    from backend.models import Movie
    from database.seeds.seed import snapshot_movies

    seed(db)
    snapshot = snapshot_movies()
    movies = db.scalars(select(Movie).where(Movie.tmdb_id.is_not(None)).order_by(Movie.id)).all()
    assert len(snapshot) == len(movies) == 20
    assert [m.tmdb_id for m in movies] == [m.tmdb_id for m in snapshot]
    assert all(m.runtime_minutes is None and m.metadata_fetched_at is None for m in movies)
    assert all(m.poster_path and m.genres for m in movies)
    hail_mary = next(m for m in movies if m.tmdb_id == 687163)
    assert hail_mary.title == "Project Hail Mary" and {g.name for g in hail_mary.genres} == {"Adventure", "Science Fiction"}
