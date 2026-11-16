import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.clients import Area, Clients, SourceClient
from backend.config import Settings
from backend.models import SyncRun
from backend.services.alerts import evaluate_alerts
from backend.sync.events import CACHE_KEY, upsert_event
from backend.sync.movies import sync_showtimes, sync_tmdb

log = logging.getLogger(__name__)

SYNC_LOCK_ID = 46_040_001


@dataclass
class SourceResult:
    source: str
    status: str
    items: int = 0
    message: str | None = None


def coverage(area: Area) -> dict:
    """The geographic coverage a run is keyed by: label, rounded coordinates (if any) and radius."""
    lat, lon = (round(Decimal(repr(c)), 6) for c in (area.latitude, area.longitude)) if area.has_coordinates else (None, None)
    return {"area": area.label, "latitude": lat, "longitude": lon, "radius_miles": area.radius_miles}


def is_fresh(session: Session, source: str, area: Area, ttl: timedelta, now: datetime) -> bool:
    """A successful run is reused only for the same label, coordinates and radius; runs logged before
    coverage was recorded (radius_miles NULL) never match."""
    key = coverage(area)
    last_ok = session.scalar(
        select(func.max(SyncRun.finished_at)).where(
            SyncRun.source_code == source,
            func.lower(SyncRun.area) == key["area"].lower(),
            SyncRun.latitude.is_not_distinct_from(key["latitude"]),
            SyncRun.longitude.is_not_distinct_from(key["longitude"]),
            SyncRun.radius_miles == key["radius_miles"],
            SyncRun.status == "ok",
        )
    )
    return last_ok is not None and last_ok > now - ttl


def run_source(
    session_factory: sessionmaker,
    client: SourceClient,
    area: Area,
    ttl: timedelta,
    work: Callable[[Session, datetime], int],
    force: bool = False,
) -> SourceResult:
    source = client.source_code
    now = datetime.now(UTC)
    with session_factory() as session:
        if not client.configured:
            log.warning("Skipping %s: API credentials are not configured", source)
            return _record(session, source, area, now, "skipped", 0, "missing API credentials")
        if not force and is_fresh(session, source, area, ttl, now):
            return _record(session, source, area, now, "skipped", 0, "cache is fresh")

        run = SyncRun(source_code=source, **coverage(area), started_at=now, status="running")
        session.add(run)
        session.commit()
        try:
            session.execute(select(func.pg_advisory_xact_lock(SYNC_LOCK_ID)))
            items = work(session, now)
            run.status, run.items_upserted = "ok", items
            session.commit()
        except Exception as exc:
            session.rollback()
            log.exception("Sync for %s failed", source)
            run = session.get(SyncRun, run.id)
            run.status, run.message = "failed", str(exc)[:1000]
        run.finished_at = datetime.now(UTC)
        session.commit()
        return SourceResult(source, run.status, run.items_upserted, run.message)


def _record(session: Session, source: str, area: Area, now: datetime, status: str, items: int, message: str) -> SourceResult:
    session.add(SyncRun(source_code=source, **coverage(area), started_at=now, finished_at=now,
                        status=status, items_upserted=items, message=message))
    session.commit()
    return SourceResult(source, status, items, message)


def sync_area(
    session_factory: sessionmaker,
    clients: Clients,
    settings: Settings,
    area: Area,
    force: bool = False,
    include_events: bool = True,
    include_movies: bool = True,
) -> list[SourceResult]:
    results: list[SourceResult] = []

    if include_events:
        def event_work(client):
            def work(session: Session, now: datetime) -> int:
                events = client.fetch_events(area, now, now + timedelta(days=settings.sync_days_ahead))
                saved = 0
                for data in events:
                    try:
                        with session.begin_nested():
                            upsert_event(session, data, now)
                        saved += 1
                    except Exception:
                        session.info.pop(CACHE_KEY, None)
                        log.exception("Skipping %s event %s", data.source, data.external_id)
                return saved
            return work

        for client in clients.events:
            ttl = timedelta(hours=settings.event_ttl_hours)
            results.append(run_source(session_factory, client, area, ttl, event_work(client), force))

    if include_movies:
        tz = ZoneInfo(settings.local_timezone)
        clients.showtimes.use_area(area)
        results.append(run_source(
            session_factory, clients.showtimes, area, timedelta(hours=settings.showtime_ttl_hours),
            lambda s, now: sync_showtimes(s, clients.showtimes, now, tz, days=settings.showtime_days_ahead),
            force,
        ))
        results.append(run_source(
            session_factory, clients.movies, area, timedelta(hours=settings.now_playing_ttl_hours),
            lambda s, now: sync_tmdb(s, clients.movies, now, timedelta(days=settings.movie_ttl_days)),
            force,
        ))

    with session_factory() as session:
        triggered = evaluate_alerts(session)
        session.commit()
    if triggered:
        log.info("Triggered %d price alert(s)", len(triggered))
    return results


def resolve_area(
    settings: Settings,
    city: str | None = None,
    state: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    radius_miles: int | None = None,
) -> Area:
    radius = radius_miles or settings.default_radius_miles
    if city is None or (city.lower() == settings.default_city.lower() and latitude is None):
        return Area(settings.default_city, state or settings.default_state,
                    latitude if latitude is not None else settings.default_latitude,
                    longitude if longitude is not None else settings.default_longitude, radius)
    return Area(city, state, latitude, longitude, radius)
