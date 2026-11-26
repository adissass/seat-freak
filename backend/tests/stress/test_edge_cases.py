"""Boundary and hostile inputs across every endpoint: nothing may produce a 500."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from backend.config import get_settings
from backend.schemas.common import MAX_ID, MAX_OFFSET

HUGE = MAX_ID + 1

PATH_ID_ROUTES = [
    ("get", "/api/events/{id}"), ("get", "/api/movies/{id}"), ("get", "/api/movies/{id}/showtimes"),
    ("get", "/api/cheapest/events/{id}"), ("get", "/api/cheapest/movies/{id}"),
    ("delete", "/api/watchlist/{id}"), ("post", "/api/alerts/{id}/reset"),
    ("post", "/api/alerts/{id}/pause"), ("post", "/api/alerts/{id}/resume"), ("delete", "/api/alerts/{id}"),
    ("post", "/api/orders/{id}/cancel"),
]


@pytest.mark.parametrize(("method", "route"), PATH_ID_ROUTES)
@pytest.mark.parametrize(("value", "status"), [(0, 422), (-1, 422), (HUGE, 422), ("abc", 422), (MAX_ID, 404), (1, 404)])
def test_path_ids(client, headers, method, route, value, status):
    assert client.request(method, route.format(id=value), headers=headers).status_code == status


@pytest.mark.parametrize(("path", "body"), [
    ("/api/watchlist", {"event_id": HUGE}),
    ("/api/watchlist", {"movie_id": HUGE}),
    ("/api/alerts", {"event_id": HUGE, "target_price": 5}),
    ("/api/orders", {"listing_id": HUGE, "quantity": 1}),
    ("/api/orders", {"listing_id": 0, "quantity": 1}),
])
def test_body_ids_out_of_range(client, headers, path, body):
    assert client.post(path, headers=headers, json=body).status_code == 422


@pytest.mark.parametrize(("path", "param"), [
    ("/api/events", "q"), ("/api/events", "city"), ("/api/events", "state"), ("/api/events", "category"),
    ("/api/movies", "q"), ("/api/movies", "genre"),
])
@pytest.mark.parametrize(("value", "status"), [
    ("a\x00b", 422), ("", 200), ("東京事変 🎸", 200), ("'; DROP TABLE events; --", 200), ("%_\\", 200),
])
def test_text_filters(client, catalog, path, param, value, status):
    assert client.get(path, params={param: value}).status_code == status


@pytest.mark.parametrize(("path", "param", "limit"), [
    ("/api/events", "q", 200), ("/api/events", "city", 100), ("/api/events", "state", 50), ("/api/events", "category", 100),
    ("/api/movies", "q", 200), ("/api/movies", "genre", 100),
])
def test_text_filter_length_limits(client, path, param, limit):
    assert client.get(path, params={param: "x" * limit}).status_code == 200
    assert client.get(path, params={param: "x" * (limit + 1)}).status_code == 422


@pytest.mark.parametrize("path", ["/api/events", "/api/movies"])
@pytest.mark.parametrize(("params", "status"), [
    ({"limit": 0}, 422), ({"limit": 1}, 200), ({"limit": 100}, 200), ({"limit": 101}, 422),
    ({"offset": -1}, 422), ({"offset": 0}, 200), ({"offset": MAX_OFFSET}, 200), ({"offset": MAX_OFFSET + 1}, 422),
    ({"offset": 10**20}, 422),
])
def test_paging_bounds(client, catalog, path, params, status):
    response = client.get(path, params=params)
    assert response.status_code == status
    if status == 200 and params.get("limit") == 1:
        assert len(response.json()["items"]) <= 1


@pytest.mark.parametrize(("value", "status", "count"), [
    ("0", 200, 0), ("15", 200, 1), ("-0.01", 422, None), ("1e308", 200, 2), ("inf", 200, 2), ("nan", 422, None),
    ("abc", 422, None),
])
def test_max_price(client, catalog, value, status, count):
    response = client.get("/api/events", params={"max_price": value})
    assert response.status_code == status
    if count is not None:
        assert response.json()["total"] == count


@pytest.mark.parametrize(("params", "status"), [
    ({"start": "0001-01-01T00:00:00Z"}, 200), ({"start": "0001-01-02T00:00:00Z"}, 200), ({"start": "0001-01-01"}, 200),
    ({"start": "9999-12-31T23:59:59Z"}, 200),
    ({"end": "0001-01-01T00:00:00Z"}, 200), ({"start": "2026-01-01"}, 200), ({"start": "not-a-date"}, 422),
    ({"start": "2026-11-12T10:00:00"}, 200),
])
def test_date_bounds(client, catalog, params, status):
    assert client.get("/api/events", params=params).status_code == status


def test_far_future_start_returns_nothing(client, catalog):
    assert client.get("/api/events", params={"start": "9999-12-31T00:00:00Z"}).json()["total"] == 0


@pytest.mark.parametrize("route", ["/api/movies/{id}/showtimes", "/api/cheapest/movies/{id}"])
@pytest.mark.parametrize(("params", "status"), [
    ({"lat": 90, "lon": 180}, 200), ({"lat": -90, "lon": -180}, 200), ({"lat": 0, "lon": 0}, 200),
    ({"lat": 90.0001, "lon": 0}, 422), ({"lat": 0, "lon": -180.0001}, 422),
    ({"radius_miles": 0}, 422), ({"radius_miles": 200}, 200), ({"radius_miles": 200.1}, 422),
    ({"zip": "2406"}, 422), ({"zip": "24060-1234"}, 200), ({"zip": "abcde"}, 422),
    ({"day": 0}, 200), ({"day": 366}, 200),
    ({"day": 400}, 422), ({"day": "9999-12-31"}, 422),
    ({"day": "0001-01-01"}, 422),
])
def test_location_and_day_bounds(client, catalog, route, params, status):
    # UTC and Eastern dates differ here; bounds follow the API's local calendar.
    instant = datetime(2026, 11, 26, 2, tzinfo=UTC)
    today = instant.astimezone(ZoneInfo(get_settings().local_timezone)).date()
    if isinstance(params.get("day"), int):
        params = {**params, "day": (today + timedelta(days=params["day"])).isoformat()}
    with patch("backend.api.movies.datetime", wraps=datetime) as clock:
        clock.now.side_effect = lambda tz: instant.astimezone(tz)
        assert client.get(route.format(id=catalog["movie"].id), params=params).status_code == status


def test_poles_and_antimeridian_find_nothing_nearby(client, catalog):
    body = client.get(f"/api/cheapest/movies/{catalog['movie'].id}", params={"lat": 90, "lon": 180, "radius_miles": 200}).json()
    assert body["options"] == []


@pytest.mark.parametrize("payload", [None, "not json", [], {"event_id": None, "movie_id": None}])
def test_malformed_bodies(client, headers, payload):
    kwargs = {"content": payload} if isinstance(payload, str) else {"json": payload}
    assert client.post("/api/watchlist", headers=headers, **kwargs).status_code == 422
