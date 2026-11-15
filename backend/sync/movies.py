from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.clients import MovieMetadataSource, ShowtimeSource
from backend.clients.types import FilmRef, MovieData, TheaterData
from backend.models import Genre, Movie, MovieSource, Showtime, Theater

MOVIE_FIELDS = (
    "title", "original_title", "overview", "poster_path", "backdrop_path", "release_date",
    "runtime_minutes", "vote_average", "vote_count", "original_language",
)


def upsert_genres(session: Session, genres: list[tuple[int, str]]) -> dict[int, Genre]:
    ids = [g for g, _ in genres]
    existing = {g.tmdb_id: g for g in session.scalars(select(Genre).where(Genre.tmdb_id.in_(ids)))}
    for tmdb_id, name in genres:
        if tmdb_id not in existing:
            genre = session.scalar(select(Genre).where(Genre.name == name))
            if genre is None:
                genre = Genre(tmdb_id=tmdb_id, name=name)
                session.add(genre)
            else:
                genre.tmdb_id = tmdb_id
            existing[tmdb_id] = genre
    return existing


def upsert_movie(session: Session, data: MovieData, now: datetime) -> Movie:
    clauses = [Movie.tmdb_id == data.tmdb_id]
    if data.imdb_id:
        clauses.append(Movie.imdb_id == data.imdb_id)
    movie = session.scalars(select(Movie).where(or_(*clauses)).order_by(Movie.tmdb_id.is_(None), Movie.id)).first()
    if movie is None:
        movie = Movie(title=data.title)
        session.add(movie)
    movie.tmdb_id = data.tmdb_id
    if data.imdb_id:
        movie.imdb_id = data.imdb_id
    for field in MOVIE_FIELDS:
        value = getattr(data, field)
        if value is not None:
            setattr(movie, field, value)
    if data.genres:
        movie.genres = list(upsert_genres(session, data.genres).values())
    elif data.genre_ids and not movie.genres:
        movie.genres = list(session.scalars(select(Genre).where(Genre.tmdb_id.in_(data.genre_ids))))
    if data.complete:
        movie.metadata_fetched_at = now
    session.flush()
    return movie


def sync_tmdb(session: Session, client: MovieMetadataSource, now: datetime, ttl: timedelta, pages: int = 2) -> int:
    count = 0
    upsert_genres(session, client.genres())
    for page in range(1, pages + 1):
        for data in client.now_playing(page=page):
            upsert_movie(session, data, now)
            count += 1

    for movie in session.scalars(select(Movie).where(Movie.tmdb_id.is_(None), Movie.imdb_id.is_not(None))).all():
        tmdb_id = client.find_by_imdb(movie.imdb_id)
        if tmdb_id and session.scalar(select(Movie.id).where(Movie.tmdb_id == tmdb_id)) is None:
            movie.tmdb_id = tmdb_id

    stale = session.scalars(
        select(Movie)
        .where(Movie.tmdb_id.is_not(None))
        .where(or_(Movie.metadata_fetched_at.is_(None), Movie.metadata_fetched_at < now - ttl))
        .order_by(Movie.metadata_fetched_at.nulls_first(), Movie.id)
        .limit(50)
    ).all()
    for movie in stale:
        data = client.get_movie(movie.tmdb_id)
        if data:
            upsert_movie(session, data, now)
            count += 1
    return count


def upsert_theater(session: Session, source: str, data: TheaterData, now: datetime) -> Theater:
    theater = session.scalar(
        select(Theater).where(Theater.source_code == source, Theater.external_id == data.external_id)
    )
    if theater is None:
        theater = Theater(source_code=source, external_id=data.external_id, name=data.name)
        session.add(theater)
    for field in ("name", "address", "city", "state", "postal_code", "latitude", "longitude"):
        value = getattr(data, field)
        if value is not None:
            setattr(theater, field, value)
    theater.fetched_at = now
    session.flush()
    return theater


def resolve_film(session: Session, source: str, film: FilmRef, now: datetime) -> Movie:
    link = session.scalar(
        select(MovieSource).where(MovieSource.source_code == source, MovieSource.external_id == film.external_id)
    )
    if link:
        link.fetched_at = now
        return session.get(Movie, link.movie_id)
    movie = session.scalar(select(Movie).where(Movie.imdb_id == film.imdb_id)) if film.imdb_id else None
    if movie is None:
        movie = Movie(title=film.title, imdb_id=film.imdb_id)
        session.add(movie)
        session.flush()
    session.add(MovieSource(movie_id=movie.id, source_code=source, external_id=film.external_id, fetched_at=now))
    return movie


def sync_showtimes(
    session: Session, client: ShowtimeSource, now: datetime, tz: ZoneInfo, days: int = 1, cinemas: int = 10,
) -> int:
    count = 0
    today = datetime.now(tz).date()
    for cinema in client.cinemas_nearby(cinemas):
        theater = upsert_theater(session, client.source_code, cinema, now)
        for offset in range(days):
            day: date = today + timedelta(days=offset)
            for item in client.cinema_showtimes(cinema.external_id, day):
                movie = resolve_film(session, client.source_code, item.film, now)
                starts_at = item.starts_local.replace(tzinfo=tz)
                showtime = session.scalar(
                    select(Showtime).where(
                        Showtime.theater_id == theater.id, Showtime.movie_id == movie.id,
                        Showtime.starts_at == starts_at, Showtime.format == item.format,
                    )
                )
                if showtime is None:
                    showtime = Showtime(
                        theater_id=theater.id, movie_id=movie.id, starts_at=starts_at,
                        format=item.format, source_code=client.source_code,
                    )
                    session.add(showtime)
                showtime.booking_url = item.booking_url or showtime.booking_url
                showtime.fetched_at = now
                count += 1
        session.flush()
    return count
