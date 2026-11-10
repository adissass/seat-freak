from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class Area:
    city: str
    state: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    radius_miles: int = 50

    @property
    def label(self) -> str:
        return f"{self.city}, {self.state}" if self.state else self.city

    @property
    def has_coordinates(self) -> bool:
        return self.latitude is not None and self.longitude is not None


@dataclass
class VenueData:
    external_id: str
    name: str
    city: str
    address: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str = "US"
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    capacity: int | None = None
    url: str | None = None


@dataclass
class PerformerData:
    external_id: str
    name: str
    performer_type: str | None = None
    image_url: str | None = None
    url: str | None = None


@dataclass
class PriceData:
    min_price: Decimal
    max_price: Decimal | None
    currency: str = "USD"


@dataclass
class EventData:
    source: str
    external_id: str
    name: str
    starts_at: datetime
    venue: VenueData
    url: str | None = None
    timezone: str | None = None
    time_tba: bool = False
    status: str = "scheduled"
    sale_status: str = "unknown"
    category: str | None = None
    subcategory: str | None = None
    image_url: str | None = None
    performers: list[PerformerData] = field(default_factory=list)
    price: PriceData | None = None


@dataclass
class MovieData:
    tmdb_id: int
    title: str
    imdb_id: str | None = None
    original_title: str | None = None
    overview: str | None = None
    poster_path: str | None = None
    backdrop_path: str | None = None
    release_date: date | None = None
    runtime_minutes: int | None = None
    vote_average: Decimal | None = None
    vote_count: int | None = None
    original_language: str | None = None
    genres: list[tuple[int, str]] = field(default_factory=list)
    genre_ids: list[int] = field(default_factory=list)
    complete: bool = False


@dataclass
class TheaterData:
    external_id: str
    name: str
    address: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None


@dataclass
class FilmRef:
    external_id: str
    title: str
    imdb_id: str | None = None


@dataclass
class ShowtimeData:
    theater_external_id: str
    film: FilmRef
    starts_local: datetime
    format: str = "standard"
    booking_url: str | None = None
