from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text

from backend.clients import Area, Clients
from backend.clients.types import (
    EventData,
    FilmRef,
    MovieData,
    PerformerData,
    PriceData,
    ShowtimeData,
    TheaterData,
    VenueData,
)
from backend.config import Settings
from backend.db import Base
from backend.models import (
    Category,
    Event,
    EventPerformer,
    EventSource,
    Genre,
    Movie,
    MovieSource,
    Performer,
    PriceAlert,
    Showtime,
    SyncRun,
    Theater,
    TicketListing,
    Venue,
)
from backend.models.events import tba_day_end
from backend.services.queries import search_events
from backend.sync.events import record_price, resolve_category
from backend.sync.matching import EventCandidate, same_slot
from backend.sync.movies import resolve_film, upsert_genres, upsert_movie
from backend.sync.runner import resolve_area, sync_area
from backend.tests import factories

AREA = Area("Blacksburg", "VA", 37.2296, -80.4139, 50)
SETTINGS = Settings(_env_file=None)
START = (datetime.now(UTC) + timedelta(days=10)).replace(hour=0, minute=30, second=0, microsecond=0)


def tm_event(**overrides) -> EventData:
    data = EventData(
        source="ticketmaster", external_id="tm-1", name="Blacksburg Bisons vs. Roanoke Rails", starts_at=START,
        venue=VenueData("tm-v1", "Cassell Coliseum", "Blacksburg", state="VA",
                        latitude=Decimal("37.222400"), longitude=Decimal("-80.419600")),
        category="Sports", subcategory="Basketball", sale_status="onsale",
        performers=[PerformerData("tm-p1", "Blacksburg Bisons"), PerformerData("tm-p2", "Roanoke Rails")],
        price=PriceData(Decimal("25.00"), Decimal("90.00")),
    )
    return replace(data, **overrides)


def sg_event(**overrides) -> EventData:
    data = EventData(
        source="seatgeek", external_id="sg-1", name="Roanoke Rails at Blacksburg Bisons",
        starts_at=START + timedelta(minutes=30),
        venue=VenueData("sg-v1", "Cassell Coliseum - Virginia Tech", "Blacksburg", state="VA",
                        latitude=Decimal("37.222600"), longitude=Decimal("-80.419000")),
        category="Sports", subcategory="Ncaa Basketball", sale_status="onsale",
        performers=[PerformerData("sg-p1", "Blacksburg Bisons"), PerformerData("sg-p2", "Roanoke Rails")],
        price=PriceData(Decimal("19.50"), Decimal("150.00")),
    )
    return replace(data, **overrides)


class FakeEventSource:
    def __init__(self, code: str, events: list, configured: bool = True, error: Exception | None = None):
        self.source_code, self.events, self.configured, self.error = code, events, configured, error
        self.calls = 0

    def fetch_events(self, area, start, end):
        self.calls += 1
        if self.error:
            raise self.error
        return list(self.events)


class FakeTMDB:
    source_code = "tmdb"

    def __init__(self, configured: bool = True, missing: frozenset[int] = frozenset()):
        self.configured, self.missing = configured, missing

    def genres(self):
        return [(28, "Action"), (878, "Science Fiction")]

    def now_playing(self, region="US", page=1):
        return [MovieData(tmdb_id=1001, title="New Release", genre_ids=[28])] if page == 1 else []

    def find_by_imdb(self, imdb_id):
        return {"tt1375666": 27205, "tt0000001": 1001}.get(imdb_id)

    def get_movie(self, tmdb_id):
        if tmdb_id in self.missing:
            return None
        return MovieData(tmdb_id=tmdb_id, title={27205: "Inception"}.get(tmdb_id, "New Release"), runtime_minutes=148,
                         genres=[(28, "Action"), (878, "Science Fiction")], complete=True)


class FakeMovieGlu:
    source_code = "movieglu"

    def __init__(self, configured: bool = True):
        self.configured = configured
        self.area = None

    def use_area(self, area):
        self.area = area

    def cinemas_nearby(self, limit=10):
        return [TheaterData("8842", "Sandbox Cinema", city="Blacksburg", latitude=Decimal("37.23"), longitude=Decimal("-80.41"))]

    def cinema_showtimes(self, cinema_id, day: date):
        film = FilmRef("184126", "Inception", "tt1375666")
        other = FilmRef("999", "Unknown Indie", None)
        return [
            ShowtimeData(cinema_id, film, datetime(day.year, day.month, day.day, 19, 0), booking_url="https://book/1"),
            ShowtimeData(cinema_id, film, datetime(day.year, day.month, day.day, 21, 30), format="imax"),
            ShowtimeData(cinema_id, other, datetime(day.year, day.month, day.day, 20, 0)),
        ]


def make_clients(*event_sources, movies=None, showtimes=None) -> Clients:
    return Clients(list(event_sources), movies or FakeTMDB(configured=False), showtimes or FakeMovieGlu(configured=False))


def run(session_factory, clients, **kwargs):
    return {r.source: r for r in sync_area(session_factory, clients, SETTINGS, AREA, **kwargs)}


def count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def all_counts(db) -> dict[str, int]:
    return {t.name: db.scalar(select(func.count()).select_from(t)) for t in Base.metadata.sorted_tables if t.name != "sync_runs"}


class TestCrossSourceMerging:
    def test_same_event_from_two_sources_is_merged(self, db, session_factory):
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [tm_event()]), FakeEventSource("seatgeek", [sg_event()])),
            include_movies=False)

        assert count(db, Venue) == 1 and count(db, Event) == 1 and count(db, Performer) == 2
        event = db.scalar(select(Event))
        assert event.name == "Blacksburg Bisons vs. Roanoke Rails" and event.starts_at == START
        assert event.category.name == "Basketball" and event.category.parent.name == "Sports"
        assert {(s.source_code, s.external_id) for s in event.sources} == {("ticketmaster", "tm-1"), ("seatgeek", "sg-1")}
        prices = db.execute(select(TicketListing.source_code, TicketListing.min_price).order_by(TicketListing.min_price)).all()
        assert prices == [("seatgeek", Decimal("19.50")), ("ticketmaster", Decimal("25.00"))]
        links = db.scalars(select(EventPerformer).order_by(EventPerformer.billing_order)).all()
        assert [(link.billing_order, link.is_headliner) for link in links] == [(1, True), (2, False)]

    def test_different_events_at_same_venue_stay_separate(self, db, session_factory):
        other = sg_event(external_id="sg-2", name="Salem Sentinels at Blacksburg Bisons")
        late = sg_event(external_id="sg-3", starts_at=START + timedelta(hours=3))
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [tm_event()]), FakeEventSource("seatgeek", [other, late])),
            include_movies=False)
        assert count(db, Venue) == 1 and count(db, Event) == 3

    def test_one_source_listing_two_performances_is_not_merged(self, db, session_factory):
        early = tm_event(external_id="hamlet-7pm", name="Hamlet")
        late = tm_event(external_id="hamlet-9pm", name="Hamlet", starts_at=START + timedelta(hours=2))
        resale = sg_event(external_id="sg-hamlet", name="Hamlet", starts_at=START + timedelta(minutes=10))
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [early, late]), FakeEventSource("seatgeek", [resale])),
            include_movies=False)
        ids = dict(db.execute(select(EventSource.external_id, EventSource.event_id)).all())
        assert count(db, Event) == 2
        assert ids["hamlet-7pm"] != ids["hamlet-9pm"] and ids["sg-hamlet"] == ids["hamlet-7pm"]

    def test_one_source_with_two_nearby_rooms_keeps_two_venues(self, db, session_factory):
        hall = tm_event(external_id="a", venue=VenueData("v-hall", "Moss Arts Center", "Blacksburg", "VA",
                                                          latitude=Decimal("37.2316"), longitude=Decimal("-80.4176")))
        cube = tm_event(external_id="b", name="Other show", venue=VenueData(
            "v-cube", "Moss Arts Center Cube", "Blacksburg", "VA", latitude=Decimal("37.2317"), longitude=Decimal("-80.4175")))
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [hall, cube])), include_movies=False)
        assert count(db, Venue) == 2

    def test_non_latin_names_merge_across_sources(self, db, session_factory):
        a = tm_event(name="東京事変 Live", performers=[PerformerData("p", "東京事変")])
        b = sg_event(name="東京事変", performers=[PerformerData("q", "東京事変")])
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [a]), FakeEventSource("seatgeek", [b])),
            include_movies=False)
        assert count(db, Event) == 1 and count(db, Performer) == 1

    def test_venue_without_coordinates_matches_by_name_and_fills_them_in(self, db, session_factory):
        no_coords = tm_event(venue=VenueData("tm-v1", "Cassell Coliseum", "Blacksburg", "VA"))
        with_coords = sg_event(venue=VenueData("sg-v1", "Cassell Coliseum", "blacksburg", "VA", latitude=Decimal("37.2226"),
                                               longitude=Decimal("-80.419"), capacity=8925))
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [no_coords]), FakeEventSource("seatgeek", [with_coords])),
            include_movies=False)
        venue = db.scalar(select(Venue))
        assert count(db, Venue) == 1 and venue.latitude == Decimal("37.222600") and venue.capacity == 8925

    def test_same_named_venue_merges_despite_a_source_geocoding_it_4km_away(self, db, session_factory):
        seeded = tm_event(source="seed", external_id="seed-1", name="Seed game", starts_at=START + timedelta(days=5),
                          venue=VenueData("lane-stadium", "Lane Stadium", "Blacksburg", "VA",
                                          latitude=Decimal("37.219900"), longitude=Decimal("-80.418000")))
        live = tm_event(venue=VenueData("KovZpZAFnIEA", "Lane Stadium", "Blacksburg", "VA",
                                        latitude=Decimal("37.255600"), longitude=Decimal("-80.429001")))
        run(session_factory, make_clients(FakeEventSource("seed", [seeded]), FakeEventSource("ticketmaster", [live])),
            include_movies=False)
        venue = db.scalar(select(Venue))
        assert count(db, Venue) == 1 and venue.latitude == Decimal("37.219900")

    def test_secondary_source_does_not_rename_but_can_cancel(self, db, session_factory):
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [tm_event()]), FakeEventSource("seatgeek", [sg_event()])),
            include_movies=False)
        cancelled = sg_event(status="cancelled", name="Renamed by SeatGeek", starts_at=START + timedelta(hours=1))
        run(session_factory, make_clients(FakeEventSource("seatgeek", [cancelled])), include_movies=False, force=True)
        event = db.scalar(select(Event))
        db.refresh(event)
        assert (event.name, event.starts_at, event.status) == ("Blacksburg Bisons vs. Roanoke Rails", START, "cancelled")

    def test_event_returns_to_scheduled_when_its_only_source_does(self, db, session_factory):
        source = FakeEventSource("ticketmaster", [tm_event(status="postponed")])
        run(session_factory, make_clients(source), include_movies=False)
        event = db.scalar(select(Event))
        assert event.status == "postponed"
        source.events = [tm_event()]
        run(session_factory, make_clients(source), include_movies=False, force=True)
        db.refresh(event)
        assert event.status == "scheduled"

    def test_most_severe_source_status_wins_and_is_stable(self, db, session_factory):
        tm = FakeEventSource("ticketmaster", [tm_event(status="postponed")])
        sg = FakeEventSource("seatgeek", [sg_event(status="rescheduled")])
        for _ in range(2):
            run(session_factory, make_clients(tm, sg), include_movies=False, force=True)
            event = db.scalar(select(Event))
            db.refresh(event)
            assert event.status == "postponed"
        assert sorted(db.scalars(select(EventSource.status))) == ["postponed", "rescheduled"]

    def test_cancellation_lifts_only_when_every_source_agrees(self, db, session_factory):
        tm = FakeEventSource("ticketmaster", [tm_event(status="cancelled")])
        sg = FakeEventSource("seatgeek", [sg_event(status="cancelled")])
        run(session_factory, make_clients(tm, sg), include_movies=False)
        tm.events = [tm_event()]
        run(session_factory, make_clients(tm), include_movies=False, force=True)
        event = db.scalar(select(Event))
        db.refresh(event)
        assert event.status == "cancelled"
        sg.events = [sg_event()]
        run(session_factory, make_clients(sg), include_movies=False, force=True)
        db.refresh(event)
        assert event.status == "scheduled"

    def test_later_source_fills_a_missing_category(self, db, session_factory):
        uncategorized = tm_event(category=None)
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [uncategorized]), FakeEventSource("seatgeek", [sg_event()])),
            include_movies=False)
        assert db.scalar(select(Event)).category.name == "Ncaa Basketball"

    def test_single_source_updates_name_and_time(self, db, session_factory):
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [tm_event()])), include_movies=False)
        moved = tm_event(name="Bisons vs Rails (moved)", starts_at=START + timedelta(days=1))
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [moved])), include_movies=False, force=True)
        event = db.scalar(select(Event))
        db.refresh(event)
        assert (event.name, event.starts_at) == ("Bisons vs Rails (moved)", START + timedelta(days=1))

    def test_performers_from_same_source_with_same_name_stay_distinct(self, db, session_factory):
        a = tm_event(performers=[PerformerData("john-1", "John Smith")])
        b = tm_event(external_id="tm-2", name="Other", starts_at=START + timedelta(days=2),
                     performers=[PerformerData("john-2", "John Smith"), PerformerData("john-2", "John Smith")])
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [a, b])), include_movies=False)
        assert count(db, Performer) == 2 and count(db, EventPerformer) == 2


NY = "America/New_York"
FALL_BACK = datetime(2026, 11, 1, 4, tzinfo=UTC)
SPRING_FORWARD = datetime(2027, 3, 14, 5, tzinfo=UTC)


class TestTimeTBAAcrossDST:
    """A time-TBA date covers its whole local calendar day, which is 25 h on fall-back and 23 h on spring-forward."""

    @pytest.mark.parametrize(("starts_at", "timezone", "day_end"), [
        (FALL_BACK, NY, datetime(2026, 11, 2, 5, tzinfo=UTC)),
        (SPRING_FORWARD, NY, datetime(2027, 3, 15, 4, tzinfo=UTC)),
        (datetime(2026, 11, 10, 5, tzinfo=UTC), NY, datetime(2026, 11, 11, 5, tzinfo=UTC)),
        (datetime(2026, 11, 10, 8, tzinfo=UTC), "America/Los_Angeles", datetime(2026, 11, 11, 8, tzinfo=UTC)),
        (FALL_BACK, None, datetime(2026, 11, 2, 5, tzinfo=UTC)),
        (FALL_BACK, "Not/AZone", datetime(2026, 11, 2, 5, tzinfo=UTC)),
    ])
    def test_day_end_is_the_next_local_midnight(self, starts_at, timezone, day_end):
        assert tba_day_end(starts_at, timezone) == day_end

    def reloaded(self, db, starts_at):
        db.execute(text("SET TIME ZONE 'UTC'"))
        venue = factories.venue(db, "Lane Stadium", "Blacksburg", "24061", 37.22, -80.42)
        event = factories.event(db, "Hokies vs Cavaliers", venue, starts_at)
        event.time_tba, event.timezone = True, NY
        db.flush()
        db.expunge_all()
        return db.get(Event, event.id)

    @pytest.mark.parametrize(("starts_at", "last_local_minute", "next_day"), [
        (FALL_BACK, datetime(2026, 11, 2, 4, 59, tzinfo=UTC), datetime(2026, 11, 2, 5, 0, tzinfo=UTC)),
        (SPRING_FORWARD, datetime(2027, 3, 15, 3, 59, tzinfo=UTC), datetime(2027, 3, 15, 4, 0, tzinfo=UTC)),
    ], ids=["fall back", "spring forward"])
    def test_reloaded_event_is_available_until_its_local_day_ends(self, db, starts_at, last_local_minute, next_day):
        event = self.reloaded(db, starts_at)
        assert event.starts_at == starts_at and event.available_until == next_day
        assert not event.has_started(last_local_minute) and event.has_started(next_day)

    @pytest.mark.parametrize(("starts_at", "inside", "outside"), [
        (FALL_BACK, datetime(2026, 11, 2, 4, 30, tzinfo=UTC), datetime(2026, 11, 2, 5, 30, tzinfo=UTC)),
        (SPRING_FORWARD, datetime(2027, 3, 15, 3, 30, tzinfo=UTC), datetime(2027, 3, 15, 4, 30, tzinfo=UTC)),
    ], ids=["fall back", "spring forward"])
    def test_matching_covers_exactly_the_local_day(self, db, starts_at, inside, outside):
        event = self.reloaded(db, starts_at)
        day = EventCandidate(event.id, event.name, event.venue_id, event.starts_at, True, event.timezone)
        assert same_slot(day, EventCandidate(0, event.name, event.venue_id, inside))
        assert not same_slot(day, EventCandidate(0, event.name, event.venue_id, outside))

    def test_search_keeps_the_event_listed_through_the_extra_fall_back_hour(self, db):
        event = self.reloaded(db, FALL_BACK)
        found = lambda start: [e.id for e in search_events(
            db, q="Hokies", city=None, state=None, start=start, end=None, category=None, max_price=None,
            sort="date", order="asc", limit=10, offset=0)[1]]
        assert found(datetime(2026, 11, 2, 4, 30, tzinfo=UTC)) == [event.id]
        assert found(datetime(2026, 11, 2, 5, 30, tzinfo=UTC)) == []

    def test_sync_merges_a_timed_listing_in_the_extra_fall_back_hour(self, db, session_factory):
        tba = tm_event(starts_at=FALL_BACK, time_tba=True, timezone=NY)
        late = sg_event(starts_at=datetime(2026, 11, 2, 4, 30, tzinfo=UTC), timezone=NY)
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [tba]), FakeEventSource("seatgeek", [late])),
            include_movies=False)
        event = db.scalar(select(Event))
        assert count(db, Event) == 1 and not event.time_tba and event.starts_at == late.starts_at

    def test_unknown_source_timezones_are_not_stored(self, db, session_factory):
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [tm_event(timezone="Mars/Olympus")])),
            include_movies=False)
        assert db.scalar(select(Event.timezone)) is None


class TestTimeTBA:
    def tba_day(self):
        return START.replace(hour=0, minute=0) - timedelta(hours=1)

    def test_tba_event_is_stored_and_later_gets_its_time(self, db, session_factory):
        source = FakeEventSource("ticketmaster", [tm_event(starts_at=self.tba_day(), time_tba=True)])
        run(session_factory, make_clients(source), include_movies=False)
        event = db.scalar(select(Event))
        assert event.time_tba and event.starts_at == self.tba_day()
        source.events = [tm_event()]
        run(session_factory, make_clients(source), include_movies=False, force=True)
        db.refresh(event)
        assert not event.time_tba and event.starts_at == START

    def test_tba_from_one_source_merges_with_a_timed_event_from_another(self, db, session_factory):
        tba = tm_event(starts_at=self.tba_day(), time_tba=True)
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [tba]), FakeEventSource("seatgeek", [sg_event()])),
            include_movies=False)
        event = db.scalar(select(Event))
        assert count(db, Event) == 1 and not event.time_tba and event.starts_at == sg_event().starts_at

    def test_timed_event_is_not_downgraded_by_a_tba_source(self, db, session_factory):
        tba = sg_event(starts_at=self.tba_day(), time_tba=True)
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [tm_event()]), FakeEventSource("seatgeek", [tba])),
            include_movies=False)
        event = db.scalar(select(Event))
        assert count(db, Event) == 1 and not event.time_tba and event.starts_at == START


class TestIdempotencyAndHistory:
    def test_syncing_twice_creates_no_duplicates(self, db, session_factory):
        sources = [FakeEventSource("ticketmaster", [tm_event(), tm_event(external_id="tm-2", name="Hollow Pines",
                                                                          starts_at=START + timedelta(days=1))]),
                   FakeEventSource("seatgeek", [sg_event()])]
        run(session_factory, make_clients(*sources, movies=FakeTMDB(), showtimes=FakeMovieGlu()))
        first = all_counts(db)
        run(session_factory, make_clients(*sources, movies=FakeTMDB(), showtimes=FakeMovieGlu()), force=True)
        assert all_counts(db) == first

    def test_price_history_appends_only_on_change(self, db, session_factory):
        source = FakeEventSource("ticketmaster", [tm_event()])
        run(session_factory, make_clients(source), include_movies=False)
        run(session_factory, make_clients(source), include_movies=False, force=True)
        assert count(db, TicketListing) == 1
        source.events = [tm_event(price=PriceData(Decimal("21.004"), Decimal("90")))]
        run(session_factory, make_clients(source), include_movies=False, force=True)
        source.events = [tm_event(price=PriceData(Decimal("21.00"), Decimal("90.00"), "CAD"))]
        run(session_factory, make_clients(source), include_movies=False, force=True)
        history = db.execute(select(TicketListing.min_price, TicketListing.currency).order_by(TicketListing.id)).all()
        assert history == [(Decimal("25.00"), "USD"), (Decimal("21.00"), "USD"), (Decimal("21.00"), "CAD")]

    def test_events_without_price_or_category(self, db, session_factory):
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [tm_event(price=None, category=None)])), include_movies=False)
        assert count(db, Event) == 1 and count(db, TicketListing) == 0 and db.scalar(select(Event.category_id)) is None

    def test_record_price_for_showtimes(self, db, catalog, now):
        show = catalog["near_late"]
        assert record_price(db, "seed", PriceData(Decimal("9.00"), None), None, now, showtime_id=show.id) is None
        new = record_price(db, "seed", PriceData(Decimal("8.50"), None), "https://x", now, showtime_id=show.id)
        assert new.showtime_id == show.id and new.min_price == Decimal("8.50")

    def test_overlong_strings_from_a_source_are_trimmed_not_dropped(self, db, session_factory):
        venue = replace(tm_event().venue, name="V" * 300, external_id="x" * 120)
        long = tm_event(name="N" * 500, external_id="E" * 150, venue=venue)
        result = run(session_factory, make_clients(FakeEventSource("ticketmaster", [long])), include_movies=False)
        assert result["ticketmaster"].items == 1
        assert len(db.scalar(select(Event.name))) == 300

    def test_resolve_category_variants(self, db):
        assert resolve_category(db, None, "Rock") is None
        parent = resolve_category(db, "Music", None)
        assert parent.parent_id is None
        assert resolve_category(db, "Music", "Music") is parent
        child = resolve_category(db, "Music", "Rock")
        db.flush()
        assert child.parent_id == parent.id and resolve_category(db, "Music", "Rock") is child
        assert count(db, Category) == 2


class TestRunner:
    def test_fresh_cache_skips_refetch_until_stale_or_forced(self, db, session_factory):
        source = FakeEventSource("ticketmaster", [tm_event()])
        run(session_factory, make_clients(source), include_movies=False)
        second = run(session_factory, make_clients(source), include_movies=False)
        assert source.calls == 1
        assert (second["ticketmaster"].status, second["ticketmaster"].message) == ("skipped", "cache is fresh")

        aged = timedelta(hours=SETTINGS.event_ttl_hours + 1)
        db.execute(SyncRun.__table__.update().values(started_at=SyncRun.started_at - aged, finished_at=SyncRun.finished_at - aged))
        run(session_factory, make_clients(source), include_movies=False)
        assert source.calls == 2

    def test_freshness_is_per_area(self, db, session_factory):
        source = FakeEventSource("ticketmaster", [])
        run(session_factory, make_clients(source), include_movies=False)
        sync_area(session_factory, make_clients(source), SETTINGS, Area("Roanoke", "VA"), include_movies=False)
        assert source.calls == 2

    def sync_at(self, session_factory, source, area, **kwargs):
        return {r.source: r for r in sync_area(session_factory, make_clients(source), SETTINGS, area,
                                               include_movies=False, **kwargs)}["ticketmaster"]

    @pytest.mark.parametrize(("first", "second"), [
        (replace(AREA, radius_miles=5), replace(AREA, radius_miles=50)),
        (replace(AREA, radius_miles=50), replace(AREA, radius_miles=5)),
        (AREA, replace(AREA, latitude=37.30, longitude=-80.50)),
        (AREA, replace(AREA, latitude=None, longitude=None)),
    ], ids=["broader radius", "narrower radius", "moved coordinates", "dropped coordinates"])
    def test_a_run_only_covers_its_own_coordinates_and_radius(self, db, session_factory, first, second):
        source = FakeEventSource("ticketmaster", [])
        assert self.sync_at(session_factory, source, first).status == "ok"
        assert self.sync_at(session_factory, source, second).status == "ok"
        assert source.calls == 2

    def test_identical_coverage_is_fresh_even_with_float_noise(self, db, session_factory):
        source = FakeEventSource("ticketmaster", [])
        self.sync_at(session_factory, source, AREA)
        noisy = replace(AREA, city="blacksburg", latitude=AREA.latitude + 1e-9)
        assert (self.sync_at(session_factory, source, noisy).message, source.calls) == ("cache is fresh", 1)
        assert self.sync_at(session_factory, source, noisy, force=True).status == "ok" and source.calls == 2

    def test_runs_record_human_readable_area_and_coverage(self, db, session_factory):
        self.sync_at(session_factory, FakeEventSource("ticketmaster", []), AREA)
        self.sync_at(session_factory, FakeEventSource("ticketmaster", []), Area("Roanoke", "VA", radius_miles=20))
        rows = db.execute(select(SyncRun.area, SyncRun.latitude, SyncRun.longitude, SyncRun.radius_miles)
                          .where(SyncRun.status == "ok").order_by(SyncRun.id)).all()
        assert rows == [("Blacksburg, VA", Decimal("37.229600"), Decimal("-80.413900"), 50), ("Roanoke, VA", None, None, 20)]

    def test_runs_logged_before_coverage_was_recorded_are_never_reused(self, db, session_factory):
        finished = datetime.now(UTC)
        db.add(SyncRun(source_code="ticketmaster", area=AREA.label, status="ok",
                       started_at=finished - timedelta(minutes=1), finished_at=finished))
        db.flush()
        source = FakeEventSource("ticketmaster", [])
        assert self.sync_at(session_factory, source, AREA).status == "ok" and source.calls == 1

    def test_missing_credentials_and_failures_are_recorded_not_raised(self, db, session_factory):
        missing = FakeEventSource("ticketmaster", [tm_event()], configured=False)
        broken = FakeEventSource("seatgeek", [], error=RuntimeError("boom"))
        results = run(session_factory, make_clients(missing, broken))
        assert missing.calls == 0
        assert (results["ticketmaster"].status, results["ticketmaster"].message) == ("skipped", "missing API credentials")
        assert results["seatgeek"].status == "failed" and "boom" in results["seatgeek"].message
        statuses = dict(db.execute(select(SyncRun.source_code, SyncRun.status)).all())
        assert statuses == {"ticketmaster": "skipped", "seatgeek": "failed", "tmdb": "skipped", "movieglu": "skipped"}

    def test_one_bad_record_does_not_abort_the_run(self, db, session_factory):
        bad = tm_event(external_id="tm-bad", price=PriceData(Decimal("-5"), None))
        huge = tm_event(external_id="tm-huge", name="Huge", starts_at=START + timedelta(days=3), price=PriceData(Decimal("1e12"), None))
        good = tm_event(external_id="tm-2", name="Hollow Pines", starts_at=START + timedelta(days=1))
        result = run(session_factory, make_clients(FakeEventSource("ticketmaster", [bad, huge, good])), include_movies=False)
        assert result["ticketmaster"].status == "ok" and result["ticketmaster"].items == 1
        assert db.scalars(select(Event.name)).all() == ["Hollow Pines"]

    def test_sync_triggers_price_alerts(self, db, session_factory, user):
        run(session_factory, make_clients(FakeEventSource("ticketmaster", [tm_event()])), include_movies=False)
        cheap = PriceAlert(user_id=user.id, event_id=db.scalar(select(Event.id)), target_price=Decimal("20.00"))
        db.add(cheap)
        db.commit()
        run(session_factory, make_clients(FakeEventSource("seatgeek", [sg_event()])), include_movies=False)
        db.refresh(cheap)
        assert cheap.triggered_at is not None
        assert db.get(TicketListing, cheap.triggered_listing_id).source_code == "seatgeek"

    @pytest.mark.parametrize(("args", "expected"), [
        ({}, ("Blacksburg", "VA", True, 50)),
        ({"city": "blacksburg"}, ("Blacksburg", "VA", True, 50)),
        ({"city": "Blacksburg", "latitude": 1.0, "longitude": 2.0}, ("Blacksburg", None, True, 50)),
        ({"latitude": 1.5, "longitude": 2.5, "radius_miles": 5}, ("Blacksburg", "VA", True, 5)),
        ({"city": "Richmond", "state": "VA"}, ("Richmond", "VA", False, 50)),
    ])
    def test_resolve_area(self, args, expected):
        area = resolve_area(SETTINGS, **args)
        assert (area.city, area.state, area.has_coordinates, area.radius_miles) == expected


class TestMovies:
    def test_loads_theaters_showtimes_and_tmdb_metadata(self, db, session_factory):
        glu = FakeMovieGlu()
        results = run(session_factory, make_clients(movies=FakeTMDB(), showtimes=glu), include_events=False)
        assert glu.area == AREA
        assert results["movieglu"].items == 3 and results["tmdb"].status == "ok"
        assert db.scalar(select(Theater.name)) == "Sandbox Cinema"
        inception = db.scalar(select(Movie).where(Movie.imdb_id == "tt1375666"))
        assert inception.tmdb_id == 27205 and inception.runtime_minutes == 148
        assert {g.name for g in inception.genres} == {"Action", "Science Fiction"}
        assert inception.metadata_fetched_at is not None
        indie = db.scalar(select(Movie).where(Movie.title == "Unknown Indie"))
        assert indie.tmdb_id is None and indie.imdb_id is None
        assert sorted(db.scalars(select(Showtime.format))) == ["imax", "standard", "standard"]
        assert db.scalar(select(Showtime.booking_url).where(Showtime.format == "standard", Showtime.movie_id == inception.id))
        assert db.scalar(select(Movie.title).where(Movie.tmdb_id == 1001)) == "New Release"

    def test_imdb_lookup_never_steals_an_existing_tmdb_id(self, db, session_factory):
        factories.movie(db, "Already Synced", tmdb_id=1001)
        orphan = factories.movie(db, "Orphan", imdb_id="tt0000001")
        db.commit()
        run(session_factory, make_clients(movies=FakeTMDB()), include_events=False)
        db.refresh(orphan)
        assert orphan.tmdb_id is None

    def test_missing_detail_leaves_movie_untouched(self, db, session_factory):
        movie = factories.movie(db, "Gone", tmdb_id=4242)
        movie.metadata_fetched_at = None
        db.commit()
        run(session_factory, make_clients(movies=FakeTMDB(missing=frozenset({4242, 1001}))), include_events=False)
        db.refresh(movie)
        assert movie.metadata_fetched_at is None and movie.title == "Gone"

    def test_upsert_genres_adopts_existing_names(self, db):
        seeded = Genre(name="Action")
        db.add(seeded)
        db.flush()
        genres = upsert_genres(db, [(28, "Action"), (12, "Adventure")])
        assert genres[28] is seeded and seeded.tmdb_id == 28 and genres[12].name == "Adventure"

    def test_upsert_movie_matches_imdb_and_keeps_existing_genres(self, db, now):
        movie = factories.movie(db, "Seeded", imdb_id="tt9", genres=["Drama"])
        updated = upsert_movie(db, MovieData(tmdb_id=9, title="Real Title", imdb_id="tt9", genre_ids=[28]), now)
        assert updated is movie and movie.tmdb_id == 9 and [g.name for g in movie.genres] == ["Drama"]
        fresh = upsert_movie(db, MovieData(tmdb_id=10, title="Fresh", genre_ids=[999]), now)
        assert fresh.genres == [] and fresh.metadata_fetched_at is None

    def test_resolve_film_reuses_links_and_imdb_matches(self, db, now):
        seeded = factories.movie(db, "Inception", imdb_id="tt1375666")
        first = resolve_film(db, "movieglu", FilmRef("184126", "Inception", "tt1375666"), now)
        again = resolve_film(db, "movieglu", FilmRef("184126", "Inception", "tt1375666"), now)
        assert first is seeded and again is seeded and count(db, MovieSource) == 1
