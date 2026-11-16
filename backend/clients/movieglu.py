from datetime import UTC, date, datetime
from typing import Any

from backend.clients.base import BaseClient, parse_each, to_coord
from backend.clients.types import Area, FilmRef, ShowtimeData, TheaterData

FORMAT_MAP = {"3d": "3d", "imax": "imax", "imax 3d": "imax", "dolby": "dolby", "dolby cinema": "dolby"}


class MovieGluClient(BaseClient):
    source_code = "movieglu"
    base_url = "https://api-gate2.movieglu.com/"
    per_second = 1.0

    def __init__(
        self,
        api_key: str,
        client: str,
        authorization: str,
        territory: str = "XX",
        api_version: str = "v201",
        geolocation: str = "",
        **kwargs,
    ):
        self.api_key = api_key
        self.client = client
        self.authorization = authorization
        self.territory = territory
        self.api_version = api_version
        self.geolocation = geolocation
        self._area_geolocation = ""
        super().__init__(**kwargs)

    @property
    def configured(self) -> bool:
        """An authorization of just the scheme ("Basic") is incomplete; skip instead of spending requests on 400s."""
        return bool(self.api_key and self.client and len(self.authorization.split()) == 2)

    def headers(self) -> dict[str, str]:
        return {
            "client": self.client,
            "x-api-key": self.api_key,
            "authorization": self.authorization,
            "territory": self.territory,
            "api-version": self.api_version,
            "geolocation": self.geolocation or self._area_geolocation,
            "device-datetime": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
        }

    def use_area(self, area: Area) -> None:
        if area.has_coordinates:
            self._area_geolocation = f"{area.latitude};{area.longitude}"

    def cinemas_nearby(self, limit: int = 10) -> list[TheaterData]:
        body = self.get_json("cinemasNearby/", {"n": limit}) or {}
        return parse_each(self.source_code, body.get("cinemas") or [], parse_cinema)

    def cinema_showtimes(self, cinema_id: str, day: date) -> list[ShowtimeData]:
        body = self.get_json("cinemaShowTimes/", {"cinema_id": cinema_id, "date": day.isoformat()}) or {}
        return parse_showtimes(cinema_id, day, body)


def parse_cinema(raw: dict[str, Any]) -> TheaterData:
    address = ", ".join(p for p in (raw.get("address"), raw.get("address2")) if p) or None
    return TheaterData(
        external_id=str(raw["cinema_id"]),
        name=raw.get("cinema_name") or "Unknown cinema",
        address=address,
        city=raw.get("city"),
        state=raw.get("state") or raw.get("county"),
        postal_code=raw.get("postcode"),
        latitude=to_coord(raw.get("lat")),
        longitude=to_coord(raw.get("lng")),
    )


def _imdb(film: dict[str, Any]) -> str | None:
    if film.get("imdb_title_id"):
        return film["imdb_title_id"]
    if film.get("imdb_id"):
        return f"tt{int(film['imdb_id']):07d}"
    return None


def parse_film_showtimes(cinema_id: str, day: date, film: dict[str, Any]) -> list[ShowtimeData]:
    ref = FilmRef(external_id=str(film["film_id"]), title=film.get("film_name") or "Untitled", imdb_id=_imdb(film))
    results: list[ShowtimeData] = []
    for format_name, showing in (film.get("showings") or {}).items():
        fmt = FORMAT_MAP.get(format_name.strip().lower(), "standard")
        for slot in showing.get("times") or []:
            if not slot.get("start_time"):
                continue
            hour, minute = map(int, slot["start_time"].split(":")[:2])
            results.append(ShowtimeData(
                theater_external_id=cinema_id,
                film=ref,
                starts_local=datetime(day.year, day.month, day.day, hour, minute),
                format=fmt,
            ))
    return results


def parse_showtimes(cinema_id: str, day: date, body: dict[str, Any]) -> list[ShowtimeData]:
    per_film = parse_each("movieglu", body.get("films") or [], lambda film: parse_film_showtimes(cinema_id, day, film))
    return [show for shows in per_film for show in shows]
