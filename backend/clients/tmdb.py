from typing import Any

from backend.clients.base import BaseClient, parse_date, parse_each, to_decimal
from backend.clients.types import MovieData


class TMDBClient(BaseClient):
    source_code = "tmdb"
    base_url = "https://api.themoviedb.org/3/"
    per_second = 20.0

    def __init__(self, token: str, **kwargs):
        self.token = token
        super().__init__(**kwargs)

    @property
    def configured(self) -> bool:
        return bool(self.token)

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}

    def get_movie(self, tmdb_id: int) -> MovieData | None:
        body = self.get_json(f"movie/{tmdb_id}")
        return parse_movie(body, complete=True) if body else None

    def find_by_imdb(self, imdb_id: str) -> int | None:
        body = self.get_json(f"find/{imdb_id}", {"external_source": "imdb_id"}) or {}
        results = parse_each(self.source_code, body.get("movie_results") or [], lambda r: int(r["id"]))
        return results[0] if results else None

    def search(self, query: str, page: int = 1) -> list[MovieData]:
        body = self.get_json("search/movie", {"query": query, "page": page, "include_adult": "false"}) or {}
        return parse_each(self.source_code, body.get("results") or [], parse_movie)

    def now_playing(self, region: str = "US", page: int = 1) -> list[MovieData]:
        body = self.get_json("movie/now_playing", {"region": region, "page": page}) or {}
        return parse_each(self.source_code, body.get("results") or [], parse_movie)

    def genres(self) -> list[tuple[int, str]]:
        body = self.get_json("genre/movie/list") or {}
        return parse_each(self.source_code, body.get("genres") or [], lambda g: (int(g["id"]), str(g["name"])))


def parse_movie(raw: dict[str, Any], complete: bool = False) -> MovieData:
    return MovieData(
        tmdb_id=int(raw["id"]),
        title=raw.get("title") or raw.get("original_title") or "Untitled",
        imdb_id=raw.get("imdb_id") or None,
        original_title=raw.get("original_title"),
        overview=raw.get("overview") or None,
        poster_path=raw.get("poster_path"),
        backdrop_path=raw.get("backdrop_path"),
        release_date=parse_date(raw.get("release_date")),
        runtime_minutes=raw.get("runtime") or None,
        vote_average=to_decimal(raw.get("vote_average")),
        vote_count=raw.get("vote_count"),
        original_language=raw.get("original_language"),
        genres=[(g["id"], g["name"]) for g in raw.get("genres") or []],
        genre_ids=list(raw.get("genre_ids") or [g["id"] for g in raw.get("genres") or []]),
        complete=complete,
    )
