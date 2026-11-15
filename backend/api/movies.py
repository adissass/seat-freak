import logging
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.api.deps import DB
from backend.clients import MovieMetadataSource, SourceError
from backend.clients.tmdb import TMDBClient
from backend.config import get_settings
from backend.db import contains
from backend.models import Genre, Movie, MovieGenre
from backend.schemas.catalog import MovieDetail, MovieSummary, ShowtimeOut
from backend.schemas.common import MAX_OFFSET, CleanStr, Page, PathId
from backend.services.queries import find_showtimes, resolve_zip
from backend.sync.movies import upsert_movie

log = logging.getLogger(__name__)
router = APIRouter(prefix="/movies", tags=["movies"])

MAX_DAYS_FROM_TODAY = 366


def get_movie_client() -> Iterator[MovieMetadataSource]:
    client = TMDBClient(get_settings().tmdb_token)
    try:
        yield client
    finally:
        client.close()


MovieClient = Annotated[MovieMetadataSource, Depends(get_movie_client)]
Latitude = Annotated[float | None, Query(ge=-90, le=90)]
Longitude = Annotated[float | None, Query(ge=-180, le=180)]
ZipCode = Annotated[str | None, Query(pattern=r"^\d{5}(-\d{4})?$")]
Radius = Annotated[float, Query(gt=0, le=200)]
Day = Annotated[date | None, Query(description="local date within a year of today; defaults to the next 7 days")]


def _search_query(q: str | None, genre: str | None):
    query = select(Movie).options(selectinload(Movie.genres))
    if q:
        pattern = contains(q)
        query = query.where(or_(Movie.title.ilike(pattern, escape="\\"), Movie.original_title.ilike(pattern, escape="\\")))
    if genre:
        query = query.where(
            Movie.id.in_(select(MovieGenre.movie_id).join(Genre).where(func.lower(Genre.name) == genre.lower()))
        )
    return query


@router.get("", response_model=Page[MovieSummary])
def search_movies(
    db: DB,
    tmdb: MovieClient,
    q: Annotated[CleanStr | None, Query(max_length=200)] = None,
    genre: Annotated[CleanStr | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
) -> Page[MovieSummary]:
    query = _search_query(q, genre)
    counted = select(func.count()).select_from(query.subquery())
    total = db.scalar(counted)
    if q and offset == 0 and total < limit and tmdb.configured:
        try:
            now = datetime.now(UTC)
            for data in tmdb.search(q):
                upsert_movie(db, data, now)
            db.commit()
        except (SourceError, IntegrityError) as exc:
            db.rollback()
            log.warning("TMDB search fallback failed: %s", exc)
        total = db.scalar(counted)
    movies = db.scalars(
        query.order_by(Movie.release_date.desc().nulls_last(), Movie.id).limit(limit).offset(offset)
    ).all()
    return Page(total=total, limit=limit, offset=offset, items=[MovieSummary.build(m) for m in movies])


def get_movie_or_404(db: Session, movie_id: int) -> Movie:
    movie = db.scalar(select(Movie).where(Movie.id == movie_id).options(selectinload(Movie.genres)))
    if movie is None:
        raise HTTPException(404, "Movie not found")
    return movie


@router.get("/{movie_id}", response_model=MovieDetail)
def get_movie(movie_id: PathId, db: DB, tmdb: MovieClient) -> MovieDetail:
    movie = get_movie_or_404(db, movie_id)
    now = datetime.now(UTC)
    ttl = timedelta(days=get_settings().movie_ttl_days)
    stale = movie.metadata_fetched_at is None or movie.metadata_fetched_at < now - ttl
    if stale and movie.tmdb_id and tmdb.configured:
        try:
            data = tmdb.get_movie(movie.tmdb_id)
            if data:
                upsert_movie(db, data, now)
                db.commit()
                movie = get_movie_or_404(db, movie_id)
        except (SourceError, IntegrityError) as exc:
            db.rollback()
            log.warning("TMDB refresh failed for movie %s: %s", movie_id, exc)
            movie = get_movie_or_404(db, movie_id)
    return MovieDetail.build(movie)


def location(db: Session, lat: float | None, lon: float | None, zip_code: str | None) -> tuple[float, float] | None:
    if (lat is None) != (lon is None):
        raise HTTPException(422, "Provide both lat and lon")
    if lat is not None:
        return lat, lon
    if zip_code:
        point = resolve_zip(db, zip_code)
        if point is None:
            raise HTTPException(422, f"No known theaters or venues near zip {zip_code}")
        return point
    return None


def day_range(day: date | None, days: int) -> tuple[datetime, datetime]:
    tz = ZoneInfo(get_settings().local_timezone)
    now = datetime.now(tz)
    if day is None:
        return now, now + timedelta(days=days)
    if abs((day - now.date()).days) > MAX_DAYS_FROM_TODAY:
        raise HTTPException(422, "day must be within a year of today")
    start = datetime.combine(day, time.min, tzinfo=tz)
    return start, start + timedelta(days=days)


@router.get("/{movie_id}/showtimes", response_model=list[ShowtimeOut])
def movie_showtimes(
    movie_id: PathId,
    db: DB,
    lat: Latitude = None,
    lon: Longitude = None,
    zip: ZipCode = None,
    radius_miles: Radius = 25,
    day: Day = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[ShowtimeOut]:
    get_movie_or_404(db, movie_id)
    start, end = day_range(day, 1 if day else 7)
    return find_showtimes(
        db, movie_id=movie_id, origin=location(db, lat, lon, zip), radius_miles=radius_miles,
        start=start, end=end, sort="time", limit=limit,
    )
