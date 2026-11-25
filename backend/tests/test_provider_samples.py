"""Issue #23: the production parsers on sanitized real payloads (fixtures/providers, retrieved 2026-11-17). Offline."""

import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select

from backend.clients import ticketmaster
from backend.clients.tmdb import parse_movie
from backend.models import Event
from backend.tests.test_sync import FakeEventSource, make_clients, run

SAMPLES = Path(__file__).parent / "fixtures" / "providers"
TM = json.loads((SAMPLES / "ticketmaster_events.json").read_text())
TMDB = json.loads((SAMPLES / "tmdb_movies.json").read_text())


def tm_events():
    return {raw["id"]: ticketmaster.parse_event(raw) for raw in TM["events"]}


def test_every_ticketmaster_sample_parses_without_inventing_prices():
    parsed = tm_events()
    assert all(parsed.values())
    assert all(event.price is None for event in parsed.values())
    assert all(event.sale_status == "onsale" and event.status == "scheduled" for event in parsed.values())


def test_ticketmaster_time_and_timezone_cases():
    parsed = tm_events()
    timed = parsed["vv177ZbyGkXwUnwL"]
    assert (timed.starts_at, timed.time_tba, timed.timezone) == (datetime(2026, 11, 21, 1, tzinfo=UTC), False, "America/New_York")
    no_timezone = parsed["Z7r9jZ1AAZMod"]
    assert (no_timezone.starts_at, no_timezone.timezone) == (datetime(2026, 11, 27, 22, tzinfo=UTC), None)
    tba = parsed["Z7r9jZ1A7qIay"]
    assert tba.time_tba and tba.starts_at.isoformat() == "2026-11-28T00:00:00-05:00"


def test_ticketmaster_lists_one_game_twice_and_the_same_source_rule_keeps_both(db, session_factory):
    pair = [tm_events()[i] for i in ("Z7r9jZ1AA7KO4", "Z7r9jZ1AAev88")]
    assert [e.time_tba for e in pair] == [False, True] and pair[0].venue.external_id == pair[1].venue.external_id
    run(session_factory, make_clients(FakeEventSource("ticketmaster", pair)), include_movies=False)
    assert db.scalar(select(func.count(Event.id))) == 2


def test_tmdb_samples_parse_with_metadata_but_never_prices():
    listed = [parse_movie(raw) for raw in TMDB["now_playing"]["results"]]
    assert all(m.title and m.tmdb_id and m.poster_path for m in listed)
    detail = parse_movie(TMDB["movie"]["body"], complete=True)
    assert detail.runtime_minutes and detail.imdb_id and detail.genre_ids
    assert not any(hasattr(m, "price") for m in [*listed, detail])
