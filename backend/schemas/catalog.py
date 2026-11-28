from datetime import date, datetime

from pydantic import BaseModel

from backend.schemas.common import ORM, Money

TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"


class VenueOut(ORM):
    id: int
    name: str
    address: str | None
    city: str
    state: str | None
    postal_code: str | None
    latitude: Money | None
    longitude: Money | None


class PriceOut(BaseModel):
    listing_id: int
    source: str
    min_price: Money
    max_price: Money | None
    currency: str
    url: str | None
    fetched_at: datetime


class EventSummary(BaseModel):
    booking_enabled: bool = False
    booking_price: Money | None = None
    timezone: str | None = None
    id: int
    name: str
    starts_at: datetime
    time_tba: bool
    status: str
    category: str | None
    parent_category: str | None
    venue_name: str
    city: str
    state: str | None
    image_url: str | None
    cheapest_price: Money | None
    currency: str | None
    cheapest_source: str | None


class PerformerOut(BaseModel):
    id: int
    name: str
    performer_type: str | None
    is_headliner: bool


class EventSourceOut(BaseModel):
    source: str
    external_id: str
    url: str | None
    sale_status: str
    available: bool
    fetched_at: datetime
    current_price: PriceOut | None


class PricePoint(BaseModel):
    source: str
    min_price: Money
    max_price: Money | None
    currency: str
    fetched_at: datetime


class EventDetail(BaseModel):
    id: int
    name: str
    description: str | None
    starts_at: datetime
    time_tba: bool
    timezone: str | None
    status: str
    category: str | None
    parent_category: str | None
    image_url: str | None
    venue: VenueOut
    performers: list[PerformerOut]
    sources: list[EventSourceOut]
    price_history: list[PricePoint]


class CheapestEventOut(BaseModel):
    event_id: int
    event_name: str
    cheapest: PriceOut | None
    by_source: list[PriceOut]


class GenreOut(ORM):
    id: int
    name: str


class MovieSummary(ORM):
    id: int
    tmdb_id: int | None
    title: str
    release_date: date | None
    vote_average: Money | None
    poster_url: str | None = None
    genres: list[GenreOut] = []

    @classmethod
    def build(cls, movie) -> "MovieSummary":
        out = cls.model_validate(movie)
        out.poster_url = f"{TMDB_IMAGE_BASE}{movie.poster_path}" if movie.poster_path else None
        return out


class MovieDetail(MovieSummary):
    imdb_id: str | None
    original_title: str | None
    overview: str | None
    runtime_minutes: int | None
    vote_count: int | None
    original_language: str | None
    metadata_fetched_at: datetime | None


class TheaterOut(ORM):
    id: int
    name: str
    address: str | None
    city: str | None
    state: str | None
    postal_code: str | None


class ShowtimeOut(BaseModel):
    timezone: str
    showtime_id: int
    booking_event_id: int | None = None
    movie_id: int
    movie_title: str
    starts_at: datetime
    format: str
    theater: TheaterOut
    distance_miles: float | None
    price: PriceOut | None
    booking_url: str | None


class CheapestMovieOut(BaseModel):
    movie_id: int
    movie_title: str
    cheapest: ShowtimeOut | None
    options: list[ShowtimeOut]
