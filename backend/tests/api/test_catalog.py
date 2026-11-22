from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from backend.api.movies import get_movie_client
from backend.clients import SourceError
from backend.clients.tmdb import TMDBClient
from backend.clients.types import MovieData
from backend.config import get_settings
from backend.main import app
from backend.models import Movie
from backend.services.queries import event_summaries
from backend.tests import factories


class FakeTMDB:
    configured = True

    def __init__(self, results=(), detail=None, error=None):
        self.results, self.detail, self.error = list(results), detail, error
        self.searches: list[str] = []

    def search(self, query, page=1):
        self.searches.append(query)
        if self.error:
            raise self.error
        return self.results

    def get_movie(self, tmdb_id):
        if self.error:
            raise self.error
        return self.detail


@pytest.fixture
def tmdb():
    fake = FakeTMDB()
    app.dependency_overrides[get_movie_client] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_movie_client, None)


def names(client, **params):
    return [e["name"] for e in client.get("/api/events", params=params).json()["items"]]


def test_openapi_lists_core_routes(client):
    paths = client.get("/api/openapi.json").json()["paths"]
    for path in ["/api/events", "/api/events/{event_id}", "/api/movies/{movie_id}/showtimes",
                 "/api/cheapest/events/{event_id}", "/api/cheapest/movies/{movie_id}"]:
        assert path in paths


class TestEvents:
    def test_lists_upcoming_events_with_cheapest_current_price(self, client, catalog):
        body = client.get("/api/events").json()
        assert body["total"] == 2
        concert = next(e for e in body["items"] if e["name"] == "Hollow Pines Live")
        assert concert["cheapest_price"] == 32.5 and concert["cheapest_source"] == "seed"
        assert (concert["category"], concert["parent_category"]) == ("Rock", "Music")

    def test_filters(self, client, catalog, now):
        assert names(client, city="ROANOKE") == ["Rails vs Sentinels"]
        assert names(client, state="va") == ["Hollow Pines Live", "Rails vs Sentinels"]
        assert names(client, category="music") == ["Hollow Pines Live"]
        assert names(client, category="basketball") == ["Rails vs Sentinels"]
        assert names(client, max_price=20) == ["Rails vs Sentinels"]
        assert names(client, q="pines") == ["Hollow Pines Live"]
        assert names(client, end=(now + timedelta(days=4)).isoformat()) == ["Hollow Pines Live"]
        assert names(client, start=(now - timedelta(days=3)).isoformat(), end=now.isoformat()) == ["Old Show"]

    def test_search_treats_wildcards_literally(self, client, catalog, db, now):
        factories.event(db, "100% Pure Rock_n_Roll", catalog["moss"], now + timedelta(days=1))
        assert names(client, q="%") == ["100% Pure Rock_n_Roll"]
        assert names(client, q="_") == ["100% Pure Rock_n_Roll"]
        assert names(client, q="k_n") == ["100% Pure Rock_n_Roll"]
        assert names(client, q="\\") == []

    def test_sorting_and_paging(self, client, catalog):
        assert [e["cheapest_price"] for e in client.get("/api/events", params={"sort": "price"}).json()["items"]] == [15.0, 32.5]
        desc = client.get("/api/events", params={"sort": "price", "order": "desc", "limit": 1}).json()
        assert desc["total"] == 2 and [e["cheapest_price"] for e in desc["items"]] == [32.5]
        assert [e["name"] for e in client.get("/api/events", params={"order": "desc"}).json()["items"]] == [
            "Rails vs Sentinels", "Hollow Pines Live"]
        assert client.get("/api/events", params={"offset": 5}).json()["items"] == []

    def test_detail_includes_sources_and_full_price_history(self, client, catalog):
        body = client.get(f"/api/events/{catalog['concert'].id}").json()
        assert body["venue"]["name"] == "Moss Arts Center" and body["parent_category"] == "Music"
        assert [(p["source"], p["min_price"]) for p in body["price_history"]] == [
            ("seed", 40.0), ("seed", 32.5), ("ticketmaster", 35.0)]
        assert next(s for s in body["sources"] if s["source"] == "seed")["current_price"]["min_price"] == 32.5

    def test_detail_without_category_or_prices(self, client, catalog, db, now):
        bare = factories.event(db, "Bare", catalog["moss"], now + timedelta(days=1))
        body = client.get(f"/api/events/{bare.id}").json()
        assert (body["category"], body["parent_category"], body["price_history"]) == (None, None, [])
        top = factories.event(db, "Top", catalog["moss"], now + timedelta(days=1), factories.category(db, "Film"))
        assert client.get(f"/api/events/{top.id}").json()["parent_category"] is None

    def test_time_tba_events_today_stay_listed_and_flagged(self, client, catalog, db, now):
        tba = factories.tba_event_today(db, "Hokies vs Cavaliers", catalog["moss"], now)
        factories.tba_event_today(db, "Yesterday TBA", catalog["moss"], now, days=-1)
        listed = {e["name"]: e["time_tba"] for e in client.get("/api/events").json()["items"]}
        assert listed["Hokies vs Cavaliers"] is True and listed["Hollow Pines Live"] is False
        assert "Yesterday TBA" not in listed
        assert client.get(f"/api/events/{tba.id}").json()["time_tba"] is True

    def test_missing_event_is_404(self, client):
        assert client.get("/api/events/999999").status_code == 404

    def test_event_summaries_of_nothing(self, db):
        assert event_summaries(db, []) == {}


class TestCheapest:
    def test_event_compares_current_price_per_source(self, client, catalog):
        body = client.get(f"/api/cheapest/events/{catalog['concert'].id}").json()
        assert body["cheapest"]["source"] == "seed" and body["cheapest"]["min_price"] == 32.5
        assert [(p["source"], p["min_price"]) for p in body["by_source"]] == [("seed", 32.5), ("ticketmaster", 35.0)]

    def test_event_without_listings(self, client, catalog, db, now):
        bare = factories.event(db, "Bare", catalog["moss"], now + timedelta(days=1))
        assert client.get(f"/api/cheapest/events/{bare.id}").json() == {
            "event_id": bare.id, "event_name": "Bare", "cheapest": None, "by_source": []}

    def test_movie_ties_break_by_distance_when_location_given(self, client, catalog):
        body = client.get(f"/api/cheapest/movies/{catalog['movie'].id}", params={"lat": 37.2296, "lon": -80.4139, "radius_miles": 50}).json()
        assert [o["showtime_id"] for o in body["options"]] == [catalog["near_late"].id, catalog["far_early"].id, catalog["pricey"].id]
        assert body["cheapest"]["theater"]["name"] == "The Lyric Theatre" and body["cheapest"]["distance_miles"] == 0.0

    def test_movie_ties_break_by_soonest_without_location(self, client, catalog):
        body = client.get(f"/api/cheapest/movies/{catalog['movie'].id}").json()
        assert [o["showtime_id"] for o in body["options"]] == [catalog["far_early"].id, catalog["near_late"].id, catalog["pricey"].id]

    def test_unpriced_showtimes_are_not_options(self, client, catalog, db, now):
        factories.showtime(db, catalog["lyric"], catalog["movie"], now + timedelta(hours=3), None)
        body = client.get(f"/api/cheapest/movies/{catalog['movie'].id}").json()
        assert len(body["options"]) == 3 and all(o["price"] for o in body["options"])

    def test_movie_without_showtimes_and_missing_ids(self, client, db):
        movie = factories.movie(db, "Unscreened")
        assert client.get(f"/api/cheapest/movies/{movie.id}").json()["cheapest"] is None
        assert client.get("/api/cheapest/movies/999999").status_code == 404
        assert client.get("/api/cheapest/events/999999").status_code == 404


def test_default_movie_client_is_a_closed_after_use_tmdb_client():
    dependency = get_movie_client()
    client = next(dependency)
    assert isinstance(client, TMDBClient)
    dependency.close()
    assert client.http.is_closed


class TestMovies:
    def test_search_by_title_and_genre(self, client, catalog, tmdb):
        body = client.get("/api/movies", params={"q": "incep"}).json()
        assert body["total"] == 1 and body["items"][0]["title"] == "Inception"
        assert [g["name"] for g in body["items"][0]["genres"]] == ["Action", "Science Fiction"]
        assert client.get("/api/movies", params={"genre": "science fiction"}).json()["total"] == 1
        assert client.get("/api/movies", params={"genre": "Drama"}).json()["total"] == 0
        assert client.get("/api/movies").json()["total"] == 1

    def test_search_falls_back_to_tmdb_and_caches_results(self, client, db, tmdb):
        tmdb.results = [MovieData(tmdb_id=603, title="The Matrix", poster_path="/m.jpg")]
        body = client.get("/api/movies", params={"q": "matrix"}).json()
        assert body["total"] == 1 and body["items"][0]["poster_url"] == "https://image.tmdb.org/t/p/w500/m.jpg"
        assert db.scalar(select(Movie.tmdb_id).where(Movie.title == "The Matrix")) == 603
        client.get("/api/movies", params={"q": "matrix", "offset": 1})
        assert tmdb.searches == ["matrix"]

    def test_search_survives_tmdb_errors(self, client, db, catalog, tmdb):
        db.commit()
        tmdb.error = SourceError("tmdb down")
        assert client.get("/api/movies", params={"q": "incep"}).json()["total"] == 1

    def test_search_survives_conflicting_tmdb_data(self, client, db, tmdb):
        factories.movie(db, "By TMDB id", tmdb_id=1)
        factories.movie(db, "By IMDb id", imdb_id="tt2")
        db.commit()
        tmdb.results = [MovieData(tmdb_id=1, imdb_id="tt2", title="Conflict")]
        body = client.get("/api/movies", params={"q": "by"}).json()
        assert sorted(m["title"] for m in body["items"]) == ["By IMDb id", "By TMDB id"]

    def test_unconfigured_tmdb_is_not_called(self, client, catalog, tmdb):
        tmdb.configured = False
        client.get("/api/movies", params={"q": "zzz"})
        assert tmdb.searches == []

    def test_detail_refreshes_stale_metadata(self, client, db, catalog, tmdb):
        movie = catalog["movie"]
        movie.metadata_fetched_at = datetime.now(UTC) - timedelta(days=8)
        db.flush()
        tmdb.detail = MovieData(tmdb_id=27205, title="Inception", runtime_minutes=148, complete=True)
        body = client.get(f"/api/movies/{movie.id}").json()
        assert body["runtime_minutes"] == 148 and body["metadata_fetched_at"] > movie.created_at.isoformat()

    def test_detail_keeps_cached_data_when_refresh_fails_or_is_empty(self, client, db, catalog, tmdb):
        movie = catalog["movie"]
        movie.metadata_fetched_at = None
        db.commit()
        tmdb.error = SourceError("down")
        assert client.get(f"/api/movies/{movie.id}").json()["title"] == "Inception"
        tmdb.error, tmdb.detail = None, None
        assert client.get(f"/api/movies/{movie.id}").json()["runtime_minutes"] is None

    def test_fresh_detail_is_served_from_cache(self, client, catalog, tmdb):
        tmdb.error = AssertionError("should not be called")
        assert client.get(f"/api/movies/{catalog['movie'].id}").json()["tmdb_id"] == 27205

    def test_missing_movie_is_404(self, client, tmdb):
        assert client.get("/api/movies/999999").status_code == 404
        assert client.get("/api/movies/999999/showtimes").status_code == 404

    def test_showtimes_near_lat_lon_filter_by_radius(self, client, catalog):
        movie_id = catalog["movie"].id
        near = client.get(f"/api/movies/{movie_id}/showtimes", params={"lat": 37.2296, "lon": -80.4139, "radius_miles": 5}).json()
        assert [s["theater"]["name"] for s in near] == ["The Lyric Theatre"]
        wide = client.get(f"/api/movies/{movie_id}/showtimes", params={"lat": 37.2296, "lon": -80.4139, "radius_miles": 50}).json()
        assert len(wide) == 3 and wide[0]["showtime_id"] == catalog["pricey"].id

    def test_showtimes_near_zip_and_by_day(self, client, catalog, now):
        movie_id = catalog["movie"].id
        shows = client.get(f"/api/movies/{movie_id}/showtimes", params={"zip": "24015", "radius_miles": 5}).json()
        assert {s["theater"]["name"] for s in shows} == {"Grandin Theatre"}
        assert client.get(f"/api/movies/{movie_id}/showtimes", params={"zip": "24099"}).status_code == 200
        assert client.get(f"/api/movies/{movie_id}/showtimes", params={"zip": "90210"}).status_code == 422
        day = catalog["near_late"].starts_at.astimezone(ZoneInfo(get_settings().local_timezone)).date()
        by_day = client.get(f"/api/movies/{movie_id}/showtimes", params={"day": day.isoformat()}).json()
        assert catalog["near_late"].id in [s["showtime_id"] for s in by_day]

    def test_screening_exposes_optional_booking_event_without_claiming_inventory(self, client, catalog, db):
        url = f"/api/movies/{catalog['movie'].id}/showtimes"
        assert all(s["booking_event_id"] is None for s in client.get(url).json())
        event, show = catalog["concert"], catalog["near_late"]
        event.event_type, event.starts_at = "movie", show.starts_at
        show.event_id, show.theater.venue_id = event.id, event.venue_id
        db.flush()
        result = next(s for s in client.get(url).json() if s["showtime_id"] == show.id)
        assert result["booking_event_id"] == event.id
        assert event.booking_enabled is False

    def test_showtime_listed_once_even_with_several_price_sources(self, client, catalog, db):
        factories.listing(db, catalog["near_late"], "movieglu", "8.25")
        shows = client.get(f"/api/movies/{catalog['movie'].id}/showtimes").json()
        assert [s["showtime_id"] for s in shows].count(catalog["near_late"].id) == 1
        assert next(s for s in shows if s["showtime_id"] == catalog["near_late"].id)["price"]["min_price"] == 8.25

    @pytest.mark.parametrize("params", [{"lat": 37.0}, {"lon": -80.0}])
    def test_lat_and_lon_must_come_together(self, client, catalog, params):
        assert client.get(f"/api/movies/{catalog['movie'].id}/showtimes", params=params).status_code == 422
