from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base, CreatedAtMixin, FitsStrings, bigint_pk
from backend.models.events import LAT_CHECK, LON_CHECK
from backend.models.reference import Genre

SHOWTIME_FORMATS = ("standard", "3d", "imax", "dolby")


class Movie(FitsStrings, CreatedAtMixin, Base):
    __tablename__ = "movies"
    __table_args__ = (
        CheckConstraint("runtime_minutes IS NULL OR runtime_minutes > 0", name="runtime_positive"),
        CheckConstraint("vote_average IS NULL OR vote_average BETWEEN 0 AND 10", name="vote_average_range"),
        CheckConstraint("vote_count IS NULL OR vote_count >= 0", name="vote_count_nonneg"),
        Index("ix_movies_title_lower", func.lower(text("title"))),
    )

    id: Mapped[bigint_pk]
    tmdb_id: Mapped[int | None] = mapped_column(Integer, unique=True)
    imdb_id: Mapped[str | None] = mapped_column(String(16), unique=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    original_title: Mapped[str | None] = mapped_column(String(300))
    overview: Mapped[str | None] = mapped_column(Text)
    poster_path: Mapped[str | None] = mapped_column(String(200))
    backdrop_path: Mapped[str | None] = mapped_column(String(200))
    release_date: Mapped[date | None] = mapped_column(Date, index=True)
    runtime_minutes: Mapped[int | None] = mapped_column(Integer)
    vote_average: Mapped[Decimal | None] = mapped_column(Numeric(3, 1))
    vote_count: Mapped[int | None] = mapped_column(Integer)
    original_language: Mapped[str | None] = mapped_column(String(8))
    metadata_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    genres: Mapped[list[Genre]] = relationship(secondary="movie_genres", order_by=Genre.name)


class MovieSource(FitsStrings, Base):
    __tablename__ = "movie_sources"
    __table_args__ = (UniqueConstraint("source_code", "external_id"),)

    id: Mapped[bigint_pk]
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"), index=True, nullable=False)
    source_code: Mapped[str] = mapped_column(ForeignKey("sources.code"), nullable=False)
    external_id: Mapped[str] = mapped_column(String(100), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class MovieGenre(Base):
    __tablename__ = "movie_genres"

    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"), primary_key=True)
    genre_id: Mapped[int] = mapped_column(ForeignKey("genres.id", ondelete="CASCADE"), primary_key=True, index=True)


class Theater(FitsStrings, CreatedAtMixin, Base):
    __tablename__ = "theaters"
    __table_args__ = (
        UniqueConstraint("source_code", "external_id"),
        CheckConstraint(LAT_CHECK, name="latitude_range"),
        CheckConstraint(LON_CHECK, name="longitude_range"),
        Index("ix_theaters_city_state", func.lower(text("city")), "state"),
        Index("ix_theaters_postal_code", "postal_code"),
    )

    id: Mapped[bigint_pk]
    venue_id: Mapped[int | None] = mapped_column(ForeignKey("venues.id", ondelete="RESTRICT"), index=True)
    source_code: Mapped[str] = mapped_column(ForeignKey("sources.code"), nullable=False)
    external_id: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(50))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Showtime(FitsStrings, CreatedAtMixin, Base):
    __tablename__ = "showtimes"
    __table_args__ = (
        UniqueConstraint("theater_id", "movie_id", "starts_at", "format"),
        CheckConstraint(f"format IN {SHOWTIME_FORMATS}", name="format_valid"),
        Index("ix_showtimes_movie_starts_at", "movie_id", "starts_at"),
        Index("ix_showtimes_theater_starts_at", "theater_id", "starts_at"),
    )

    id: Mapped[bigint_pk]
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="RESTRICT"), unique=True)
    theater_id: Mapped[int] = mapped_column(ForeignKey("theaters.id", ondelete="CASCADE"), nullable=False)
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    format: Mapped[str] = mapped_column(String(16), nullable=False, server_default="standard")
    source_code: Mapped[str] = mapped_column(ForeignKey("sources.code"), nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(100))
    booking_url: Mapped[str | None] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    theater: Mapped[Theater] = relationship()
    movie: Mapped[Movie] = relationship()
