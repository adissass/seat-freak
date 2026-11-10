from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

from backend.clients.base import SourceError, SourceNotConfigured
from backend.clients.movieglu import MovieGluClient
from backend.clients.seatgeek import SeatGeekClient
from backend.clients.ticketmaster import TicketmasterClient
from backend.clients.tmdb import TMDBClient
from backend.clients.types import Area, EventData, MovieData, ShowtimeData, TheaterData
from backend.config import Settings


class SourceClient(Protocol):
    source_code: str

    @property
    def configured(self) -> bool: ...

    def close(self) -> None: ...


class EventSource(SourceClient, Protocol):
    def fetch_events(self, area: Area, start: datetime, end: datetime) -> list[EventData]: ...


class MovieMetadataSource(SourceClient, Protocol):
    def get_movie(self, tmdb_id: int) -> MovieData | None: ...
    def find_by_imdb(self, imdb_id: str) -> int | None: ...
    def search(self, query: str, page: int = 1) -> list[MovieData]: ...
    def now_playing(self, region: str = "US", page: int = 1) -> list[MovieData]: ...
    def genres(self) -> list[tuple[int, str]]: ...


class ShowtimeSource(SourceClient, Protocol):
    def use_area(self, area: Area) -> None: ...
    def cinemas_nearby(self, limit: int = 10) -> list[TheaterData]: ...
    def cinema_showtimes(self, cinema_id: str, day: date) -> list[ShowtimeData]: ...


@dataclass
class Clients:
    events: list[EventSource]
    movies: MovieMetadataSource
    showtimes: ShowtimeSource

    def close(self) -> None:
        for client in [*self.events, self.movies, self.showtimes]:
            client.close()


def build_clients(settings: Settings) -> Clients:
    return Clients(
        events=[
            TicketmasterClient(settings.ticketmaster_api_key),
            SeatGeekClient(settings.seatgeek_client_id, settings.seatgeek_client_secret),
        ],
        movies=TMDBClient(settings.tmdb_token),
        showtimes=MovieGluClient(
            settings.movieglu_api_key,
            settings.movieglu_client,
            settings.movieglu_authorization,
            territory=settings.movieglu_territory,
            api_version=settings.movieglu_api_version,
            geolocation=settings.movieglu_geolocation,
        ),
    )


__all__ = [
    "Area",
    "Clients",
    "EventSource",
    "MovieMetadataSource",
    "ShowtimeSource",
    "SourceError",
    "SourceNotConfigured",
    "build_clients",
]
