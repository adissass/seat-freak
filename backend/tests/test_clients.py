import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx
import pytest

from backend.clients import Area, SourceError, SourceNotConfigured, build_clients
from backend.clients.base import BaseClient, RateLimiter, parse_date, parse_each, parse_utc, to_decimal, to_price
from backend.clients.movieglu import MovieGluClient
from backend.clients.seatgeek import SeatGeekClient
from backend.clients.ticketmaster import TicketmasterClient
from backend.clients.tmdb import TMDBClient
from backend.config import Settings

AREA = Area("Blacksburg", "VA", 37.2296, -80.4139, 50)
START = datetime(2026, 11, 10, tzinfo=UTC)
END = datetime(2026, 12, 10, tzinfo=UTC)


class Recorder:
    def __init__(self, *responses: httpx.Response | Exception):
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


def no_sleep(_: float) -> None:
    pass


def tm(*responses, **kwargs) -> tuple[TicketmasterClient, Recorder]:
    rec = Recorder(*responses)
    return TicketmasterClient("tm-key", transport=rec.transport, sleep=no_sleep, **kwargs), rec


TM_EVENT = {
    "id": "G5vYZ9",
    "name": "Hollow Pines",
    "url": "https://www.ticketmaster.com/event/G5vYZ9",
    "dates": {"start": {"dateTime": "2026-11-21T00:30:00Z"}, "timezone": "America/New_York", "status": {"code": "onsale"}},
    "classifications": [{"segment": {"name": "Music"}, "genre": {"name": "Country"}}],
    "priceRanges": [
        {"type": "standard", "currency": "USD", "min": 45.5, "max": 120.0},
        {"type": "standard including fees", "currency": "USD", "min": 39.0, "max": 99.0},
    ],
    "images": [{"url": "small.jpg", "width": 100}, {"url": "big.jpg", "width": 1024}],
    "_embedded": {
        "venues": [{
            "id": "KovZpZA", "name": "Berglund Center", "postalCode": "24016",
            "city": {"name": "Roanoke"}, "state": {"stateCode": "VA"}, "country": {"countryCode": "US"},
            "address": {"line1": "710 Williamson Rd NE"}, "location": {"latitude": "37.283", "longitude": "-79.933"},
        }],
        "attractions": [
            {"id": "K8vZ91", "name": "Hollow Pines", "classifications": [{"segment": {"name": "Music"}}],
             "images": [{"url": "pines.jpg"}]},
            {"id": "K8vZ92", "name": "Opening Act", "classifications": [{"segment": {"name": "Undefined"}}]},
            {"name": "No id, ignored"},
        ],
    },
}


def tm_page(events, number=0, total_pages=1):
    return httpx.Response(200, json={"_embedded": {"events": events}, "page": {"number": number, "totalPages": total_pages}})


class TestBaseClient:
    def test_retries_429_and_5xx_honouring_retry_after(self):
        sleeps: list[float] = []
        client, rec = tm(httpx.Response(429, headers={"Retry-After": "2"}), httpx.Response(503), tm_page([]),
                         clock=lambda: 0.0)
        client._sleep = sleeps.append
        assert client.fetch_events(AREA, START, END) == []
        assert len(rec.requests) == 3
        assert [s for s in sleeps if s >= 0.5][:2] == [2.0, 1.0]

    def test_non_numeric_retry_after_falls_back_to_exponential_backoff(self):
        client, _ = tm()
        assert client._backoff(3, "Wed, 21 Oct 2026 07:28:00 GMT") == 4.0
        assert client._backoff(10, None) == client.backoff_cap
        assert client._backoff(0, "99999") == client.backoff_cap

    def test_gives_up_after_max_retries(self):
        client, rec = tm(*[httpx.Response(429) for _ in range(5)])
        with pytest.raises(SourceError, match=r"HTTP 429.*after 5 attempts"):
            client.fetch_events(AREA, START, END)
        assert len(rec.requests) == client.max_retries + 1

    def test_timeouts_are_retried_then_reported(self):
        timeout = httpx.ReadTimeout("slow")
        client, rec = tm(timeout, tm_page([TM_EVENT]))
        assert len(client.fetch_events(AREA, START, END)) == 1
        client, rec = tm(*[httpx.ConnectError("down") for _ in range(5)])
        with pytest.raises(SourceError, match="down"):
            client.fetch_events(AREA, START, END)
        assert len(rec.requests) == 5

    @pytest.mark.parametrize("status", [400, 401, 403, 404])
    def test_client_errors_are_not_retried(self, status):
        client, rec = tm(httpx.Response(status))
        with pytest.raises(SourceError, match=str(status)):
            client.fetch_events(AREA, START, END)
        assert len(rec.requests) == 1

    @pytest.mark.parametrize(
        ("response", "message"),
        [
            (httpx.Response(200, text="<html>maintenance</html>"), "invalid JSON"),
            (httpx.Response(200, json=[1, 2, 3]), "expected a JSON object"),
        ],
    )
    def test_malformed_bodies_raise_source_error(self, response, message):
        client, _ = tm(response)
        with pytest.raises(SourceError, match=message):
            client.fetch_events(AREA, START, END)

    def test_no_content_is_an_empty_result(self):
        client, _ = tm(httpx.Response(204))
        assert client.fetch_events(AREA, START, END) == []

    def test_missing_credentials_raise_without_network_calls(self):
        rec = Recorder()
        for client in (TicketmasterClient("", transport=rec.transport), SeatGeekClient("", transport=rec.transport)):
            assert not client.configured
            with pytest.raises(SourceNotConfigured):
                client.fetch_events(AREA, START, END)
        assert rec.requests == []

    def test_base_client_requires_configured_property_and_closes(self):
        class Bare(BaseClient):
            source_code, base_url = "bare", "https://example.invalid/"

        with Bare() as bare:
            with pytest.raises(NotImplementedError):
                _ = bare.configured
            assert bare.auth_params() == {} and bare.headers() == {}
        assert bare.http.is_closed

    def test_build_clients_wires_settings(self):
        settings = Settings(_env_file=None, ticketmaster_api_key="t", seatgeek_client_id="s", tmdb_token="m",
                            movieglu_api_key="k", movieglu_client="c", movieglu_authorization="Basic abc")
        built = build_clients(settings)
        assert all(c.configured for c in [*built.events, built.movies, built.showtimes])
        built.close()
        empty = build_clients(Settings(_env_file=None))
        assert not any(c.configured for c in [*empty.events, empty.movies, empty.showtimes])
        empty.close()


def test_area_label_and_coordinates():
    assert (AREA.label, AREA.has_coordinates) == ("Blacksburg, VA", True)
    assert (Area("Roanoke").label, Area("Roanoke", latitude=1.0).has_coordinates) == ("Roanoke", False)


class TestRateLimiter:
    def test_spaces_requests_and_enforces_daily_cap(self):
        clock = [0.0]
        sleeps: list[float] = []

        def sleep(seconds: float) -> None:
            sleeps.append(seconds)
            clock[0] += seconds

        limiter = RateLimiter(per_second=5, daily_limit=3, clock=lambda: clock[0], sleep=sleep)
        limiter.acquire()
        limiter.acquire()
        clock[0] += 1.0
        limiter.acquire()
        assert sleeps == [pytest.approx(0.2)]
        with pytest.raises(SourceError, match="daily request limit"):
            limiter.acquire()

    def test_daily_count_resets_on_a_new_day(self):
        limiter = RateLimiter(per_second=1000, daily_limit=1, sleep=no_sleep)
        limiter.acquire()
        limiter._day = date.today() - timedelta(days=1)
        limiter.acquire()
        assert limiter._count == 1

    def test_unlimited_when_no_daily_cap(self):
        limiter = RateLimiter(per_second=1_000_000, sleep=no_sleep)
        for _ in range(10_000):
            limiter.acquire()
        assert limiter._count == 10_000


class TestParsingHelpers:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [(None, None), ("", None), ("abc", None), ("12.5", Decimal("12.5")), (0, Decimal("0")), ("1e3", Decimal("1E+3"))],
    )
    def test_to_decimal(self, value, expected):
        assert to_decimal(value) == expected

    @pytest.mark.parametrize("value", [-0.01, "-5", "NaN", "Infinity", "x", None])
    def test_to_price_rejects_negative_and_non_finite(self, value):
        assert to_price(value) is None

    def test_to_price_accepts_zero_and_huge(self):
        assert to_price(0) == 0 and to_price("99999999.99") == Decimal("99999999.99")

    def test_parse_utc(self):
        assert parse_utc(None) is None and parse_utc("") is None
        assert parse_utc("2026-11-21T00:30:00").tzinfo is UTC
        assert parse_utc("2026-11-21T00:30:00+02:00").utcoffset() == timedelta(hours=2)

    @pytest.mark.parametrize(("value", "expected"), [(None, None), ("", None), ("2026-13-01", None), ("2010-07-15", date(2010, 7, 15))])
    def test_parse_date(self, value, expected):
        assert parse_date(value) == expected

    def test_parse_each_skips_bad_records_and_non_lists(self, caplog):
        with caplog.at_level(logging.WARNING):
            assert parse_each("src", [{"v": 1}, {}, None, {"v": 2}], lambda r: r["v"]) == [1, 2]
            assert parse_each("src", {"v": 1}, lambda r: r) == []
            assert parse_each("src", "text", lambda r: r) == []
            assert parse_each("src", [1, 2, 3], lambda r: None if r == 2 else r) == [1, 3]
        assert "malformed record" in caplog.text and "expected a list" in caplog.text


class TestTicketmaster:
    def test_parses_events_and_paginates(self):
        client, rec = tm(tm_page([TM_EVENT], 0, 2), tm_page([{**TM_EVENT, "id": "X2", "_embedded": {}}], 1, 2))
        events = client.fetch_events(AREA, START, END)

        params = rec.requests[0].url.params
        assert params["apikey"] == "tm-key" and params["latlong"] == "37.2296,-80.4139"
        assert params["radius"] == "50" and params["unit"] == "miles"
        assert params["startDateTime"] == "2026-11-10T00:00:00Z"
        assert rec.requests[1].url.params["page"] == "1"

        assert len(events) == 1
        event = events[0]
        assert event.starts_at == datetime(2026, 11, 21, 0, 30, tzinfo=UTC)
        assert (event.category, event.subcategory, event.status, event.sale_status) == ("Music", "Country", "scheduled", "onsale")
        assert event.price.min_price == Decimal("39.0") and event.price.max_price == Decimal("99.0")
        assert event.image_url == "big.jpg"
        assert event.venue.city == "Roanoke" and event.venue.latitude == Decimal("37.283000")
        assert [(p.name, p.performer_type, p.image_url) for p in event.performers] == [
            ("Hollow Pines", "Music", "pines.jpg"), ("Opening Act", None, None)]

    def test_stops_at_max_pages(self):
        client, rec = tm(*[tm_page([], n, 50) for n in range(TicketmasterClient.max_pages)])
        client.fetch_events(AREA, START, END)
        assert len(rec.requests) == TicketmasterClient.max_pages

    def test_missing_page_envelope_stops_after_first_page(self):
        client, rec = tm(httpx.Response(200, json={}))
        assert client.fetch_events(AREA, START, END) == []
        assert len(rec.requests) == 1

    @pytest.mark.parametrize(("area", "expected"), [
        (Area("Roanoke", "VA"), {"city": "Roanoke", "stateCode": "VA"}),
        (Area("Roanoke"), {"city": "Roanoke"}),
    ])
    def test_uses_city_filter_without_coordinates(self, area, expected):
        client, rec = tm(tm_page([]))
        client.fetch_events(area, START, END)
        params = dict(rec.requests[0].url.params)
        assert {k: params[k] for k in expected} == expected
        assert "latlong" not in params and ("stateCode" in params) == ("stateCode" in expected)

    @pytest.mark.parametrize(("code", "status", "sale"), [
        ("cancelled", "cancelled", "cancelled"), ("postponed", "postponed", "unknown"),
        ("rescheduled", "rescheduled", "onsale"), ("offsale", "scheduled", "offsale"), ("weird", "scheduled", "unknown"),
    ])
    def test_status_mapping(self, code, status, sale):
        raw = {**TM_EVENT, "dates": {**TM_EVENT["dates"], "status": {"code": code}}}
        event = tm(tm_page([raw]))[0].fetch_events(AREA, START, END)[0]
        assert (event.status, event.sale_status) == (status, sale)

    def test_local_date_time_fallback_and_bad_timezone(self):
        local = {**TM_EVENT, "dates": {"start": {"localDate": "2026-11-20", "localTime": "19:30:00"}, "timezone": "Mars/Base"}}
        event = tm(tm_page([local]))[0].fetch_events(AREA, START, END)[0]
        assert event.starts_at.utcoffset() == timedelta(hours=-5)
        assert event.starts_at.hour == 19

    def test_skips_records_without_date_venue_or_id_and_malformed_ones(self, caplog):
        records = [
            {**TM_EVENT, "id": "no-date", "dates": {"start": {"localTime": "19:00:00"}}},
            {**TM_EVENT, "id": "date-tba", "dates": {"start": {"localDate": "2026-11-20", "dateTBA": True}}},
            {**TM_EVENT, "id": "no-venue", "_embedded": {}},
            {k: v for k, v in TM_EVENT.items() if k != "id"},
            {**TM_EVENT, "id": "bad-date", "dates": {"start": {"dateTime": "not a date"}}},
            "garbage",
            {**TM_EVENT, "id": "ok"},
        ]
        with caplog.at_level(logging.WARNING):
            events = tm(tm_page(records))[0].fetch_events(AREA, START, END)
        assert [e.external_id for e in events] == ["ok"]

    @pytest.mark.parametrize("start", [
        {"localDate": "2026-11-28", "timeTBA": True},
        {"localDate": "2026-11-28", "noSpecificTime": True},
        {"localDate": "2026-11-28"},
    ])
    def test_known_date_without_time_is_kept_as_time_tba(self, start):
        raw = {**TM_EVENT, "dates": {"start": start, "timezone": "America/New_York"}}
        event = tm(tm_page([raw]))[0].fetch_events(AREA, START, END)[0]
        assert event.time_tba and event.starts_at == datetime(2026, 11, 28, tzinfo=ZoneInfo("America/New_York"))

    def test_timed_events_are_not_tba(self):
        assert not tm(tm_page([TM_EVENT]))[0].fetch_events(AREA, START, END)[0].time_tba

    @pytest.mark.parametrize(("ranges", "expected"), [
        ([], None),
        ([{"min": None}], None),
        (["bad"], None),
        ([{"min": -5, "max": 10}], None),
        ([{"min": 0, "max": 0}], (Decimal("0"), Decimal("0"), "USD")),
        ([{"min": 50, "max": 20, "currency": "CAD"}], (Decimal("50"), None, "CAD")),
        ([{"min": "1e7"}], (Decimal("1E+7"), None, "USD")),
    ])
    def test_price_edge_cases(self, ranges, expected):
        event = tm(tm_page([{**TM_EVENT, "priceRanges": ranges}]))[0].fetch_events(AREA, START, END)[0]
        got = (event.price.min_price, event.price.max_price, event.price.currency) if event.price else None
        assert got == expected

    def test_unicode_and_missing_optional_fields(self):
        raw = {"id": "u1", "name": "東京事変 – Live", "dates": {"start": {"dateTime": "2026-11-21T00:30:00Z"}},
               "_embedded": {"venues": [{"id": "v"}]}}
        event = tm(tm_page([raw]))[0].fetch_events(AREA, START, END)[0]
        assert event.name == "東京事変 – Live" and event.venue.name == "Unknown venue" and event.venue.city == ""
        assert event.category is None and event.image_url is None and event.price is None and event.performers == []


SG_EVENT = {
    "id": 6201,
    "title": "Roanoke Rails at Blacksburg Bisons",
    "url": "https://seatgeek.com/e/6201",
    "datetime_utc": "2026-11-21T00:00:00",
    "type": "ncaa_basketball",
    "status": "normal",
    "taxonomies": [{"id": 1, "name": "sports", "parent_id": None}, {"id": 2, "name": "ncaa_basketball", "parent_id": 1}],
    "stats": {"lowest_price": 18, "highest_price": 140, "listing_count": 42},
    "venue": {
        "id": 99, "name": "Cassell Coliseum", "address": "675 Washington St SW", "city": "Blacksburg",
        "state": "VA", "postal_code": "24061", "country": "US", "capacity": 0,
        "location": {"lat": 37.2224, "lon": -80.4196}, "timezone": "America/New_York",
    },
    "performers": [
        {"id": 2, "name": "Roanoke Rails", "type": "ncaa_basketball", "primary": False},
        {"id": 1, "name": "Blacksburg Bisons", "type": "ncaa_basketball", "primary": True, "image": "bisons.png"},
        {"name": "no id"},
    ],
}


def sg_page(events, total=None):
    return httpx.Response(200, json={"events": events, "meta": {"total": len(events) if total is None else total, "per_page": 100}})


def sg(*responses, secret="sg-secret"):
    rec = Recorder(*responses)
    return SeatGeekClient("sg-id", secret, transport=rec.transport, sleep=no_sleep), rec


class TestSeatGeek:
    def test_parses_events_with_auth_params(self):
        client, rec = sg(sg_page([SG_EVENT]))
        event = client.fetch_events(AREA, START, END)[0]
        params = rec.requests[0].url.params
        assert params["client_id"] == "sg-id" and params["client_secret"] == "sg-secret"
        assert params["range"] == "50mi" and params["lat"] == "37.2296"
        assert event.external_id == "6201" and event.starts_at == datetime(2026, 11, 21, tzinfo=UTC)
        assert (event.category, event.subcategory) == ("Sports", "Ncaa Basketball")
        assert (event.price.min_price, event.price.max_price) == (Decimal("18"), Decimal("140"))
        assert event.sale_status == "onsale" and event.venue.capacity is None
        assert [p.name for p in event.performers] == ["Blacksburg Bisons", "Roanoke Rails"]
        assert event.image_url == "bisons.png"

    def test_secret_is_optional(self):
        client, rec = sg(sg_page([]), secret="")
        client.fetch_events(AREA, START, END)
        assert "client_secret" not in rec.requests[0].url.params

    def test_paginates_until_total_reached(self):
        client, rec = sg(sg_page([SG_EVENT], total=150), sg_page([{**SG_EVENT, "id": 7}], total=150))
        assert [e.external_id for e in client.fetch_events(AREA, START, END)] == ["6201", "7"]
        assert [r.url.params["page"] for r in rec.requests] == ["1", "2"]

    def test_stops_at_max_pages(self):
        client, rec = sg(*[sg_page([SG_EVENT], total=10_000) for _ in range(SeatGeekClient.max_pages)])
        assert len(client.fetch_events(AREA, START, END)) == SeatGeekClient.max_pages
        assert len(rec.requests) == SeatGeekClient.max_pages

    def test_empty_batch_stops(self):
        client, rec = sg(sg_page([], total=500))
        assert client.fetch_events(AREA, START, END) == [] and len(rec.requests) == 1

    @pytest.mark.parametrize("state", ["VA", None])
    def test_city_filter_without_coordinates(self, state):
        client, rec = sg(sg_page([]))
        client.fetch_events(Area("Roanoke", state), START, END)
        params = rec.requests[0].url.params
        assert params["venue.city"] == "Roanoke" and params.get("venue.state") == state and "lat" not in params

    @pytest.mark.parametrize(("overrides", "status", "sale", "price"), [
        ({"status": "cancelled"}, "cancelled", "cancelled", (Decimal("18"), Decimal("140"))),
        ({"status": None, "stats": {}}, "scheduled", "unknown", None),
        ({"stats": {"lowest_price": 50, "highest_price": 10, "listing_count": 1}}, "scheduled", "onsale", (Decimal("50"), None)),
        ({"stats": {"lowest_price": -1, "listing_count": 1}}, "scheduled", "onsale", None),
    ])
    def test_status_and_price_edge_cases(self, overrides, status, sale, price):
        event = sg(sg_page([{**SG_EVENT, **overrides}]))[0].fetch_events(AREA, START, END)[0]
        assert (event.status, event.sale_status) == (status, sale)
        assert ((event.price.min_price, event.price.max_price) if event.price else None) == price

    def test_time_tbd_is_kept_at_local_midnight(self):
        raw = {**SG_EVENT, "time_tbd": True, "datetime_local": "2026-11-29T03:30:00", "datetime_utc": "2026-11-29T08:30:00"}
        event = sg(sg_page([raw]))[0].fetch_events(AREA, START, END)[0]
        assert event.time_tba and event.starts_at == datetime(2026, 11, 29, tzinfo=ZoneInfo("America/New_York"))

    def test_time_tbd_with_unknown_timezone_falls_back_to_eastern(self):
        raw = {**SG_EVENT, "time_tbd": True, "datetime_local": "2026-11-29T03:30:00",
               "venue": {**SG_EVENT["venue"], "timezone": "Mars/Base"}}
        assert sg(sg_page([raw]))[0].fetch_events(AREA, START, END)[0].starts_at.utcoffset() == timedelta(hours=-5)

    def test_unknown_dates_are_skipped_and_time_tbd_needs_a_local_date(self):
        undated = {**SG_EVENT, "date_tbd": True}
        no_local = {**SG_EVENT, "id": 2, "time_tbd": True, "datetime_local": None}
        events = sg(sg_page([undated, no_local]))[0].fetch_events(AREA, START, END)
        assert [(e.external_id, e.time_tba) for e in events] == [("2", False)]

    def test_categories_fall_back_to_titles(self):
        no_tax = sg(sg_page([{**SG_EVENT, "taxonomies": [], "type": None, "performers": []}]))[0].fetch_events(AREA, START, END)[0]
        assert (no_tax.category, no_tax.subcategory, no_tax.image_url) == (None, None, None)
        child_only = {**SG_EVENT, "taxonomies": [{"name": "monster_trucks", "parent_id": 5}]}
        assert sg(sg_page([child_only]))[0].fetch_events(AREA, START, END)[0].category == "Monster Trucks"

    def test_skips_malformed_records(self):
        records = [{**SG_EVENT, "venue": None}, {**SG_EVENT, "datetime_utc": None}, {**SG_EVENT, "id": None,
                   "datetime_utc": "bad"}, {"title": "no id"}, {**SG_EVENT, "id": 1}]
        assert [e.external_id for e in sg(sg_page(records))[0].fetch_events(AREA, START, END)] == ["1"]


class TestTMDB:
    DETAIL = {
        "id": 27205, "imdb_id": "tt1375666", "title": "Inception", "original_title": "Inception",
        "overview": "Dreams.", "poster_path": "/p.jpg", "release_date": "2010-07-15", "runtime": 148,
        "vote_average": 8.369, "vote_count": 37000, "original_language": "en",
        "genres": [{"id": 28, "name": "Action"}, {"id": 878, "name": "Science Fiction"}],
    }

    def client(self, *responses):
        rec = Recorder(*responses)
        return TMDBClient("tmdb-token", transport=rec.transport, sleep=no_sleep), rec

    def test_detail_and_find_use_bearer_token(self):
        client, rec = self.client(httpx.Response(200, json=self.DETAIL), httpx.Response(200, json={"movie_results": [{"id": 27205}]}))
        movie = client.get_movie(27205)
        assert client.find_by_imdb("tt1375666") == 27205
        assert rec.requests[0].headers["Authorization"] == "Bearer tmdb-token"
        assert rec.requests[0].url.path == "/3/movie/27205"
        assert rec.requests[1].url.params["external_source"] == "imdb_id"
        assert movie.complete and movie.runtime_minutes == 148 and movie.release_date == date(2010, 7, 15)
        assert movie.genres == [(28, "Action"), (878, "Science Fiction")] and movie.genre_ids == [28, 878]

    def test_not_found_and_empty_results(self):
        client, _ = self.client(httpx.Response(204), httpx.Response(200, json={"movie_results": []}))
        assert client.get_movie(1) is None
        assert client.find_by_imdb("tt0000000") is None

    def test_lists_skip_malformed_entries(self):
        results = {"results": [{"id": 1, "title": "A", "genre_ids": [28]}, {"title": "no id"}, {"id": "abc"},
                               {"id": 2, "original_title": "Só original", "release_date": ""}]}
        client, rec = self.client(httpx.Response(200, json=results), httpx.Response(200, json=results),
                                  httpx.Response(200, json={"genres": [{"id": 28, "name": "Action"}, {"name": "x"}]}))
        found = client.search("ünïcode query", page=2)
        assert [(m.tmdb_id, m.title, m.genre_ids, m.complete) for m in found] == [
            (1, "A", [28], False), (2, "Só original", [], False)]
        assert found[1].release_date is None
        assert rec.requests[0].url.params["query"] == "ünïcode query"
        assert len(client.now_playing()) == 2
        assert client.genres() == [(28, "Action")]

    def test_minimal_detail_defaults(self):
        movie = self.client(httpx.Response(200, json={"id": 5}))[0].get_movie(5)
        assert (movie.title, movie.runtime_minutes, movie.vote_average, movie.genres) == ("Untitled", None, None, [])


class TestMovieGlu:
    def client(self, *responses, geolocation=""):
        rec = Recorder(*responses)
        return MovieGluClient("mg-key", "SEAT", "Basic abc", territory="XX", api_version="v201",
                              geolocation=geolocation, transport=rec.transport, sleep=no_sleep), rec

    def test_sends_required_headers_and_parses_showtimes(self):
        body = {"films": [{
            "film_id": 184126, "film_name": "Inception", "imdb_title_id": "tt1375666",
            "showings": {
                "Standard": {"times": [{"start_time": "13:15"}, {"start_time": "19:00"}, {"start_time": ""}]},
                "IMAX": {"times": [{"start_time": "21:30"}]},
                "Sensory Friendly": {"times": [{"start_time": "10:00"}]},
            },
        }]}
        client, rec = self.client(httpx.Response(200, json=body))
        client.use_area(AREA)
        shows = client.cinema_showtimes("8842", date(2026, 11, 12))

        headers = rec.requests[0].headers
        assert headers["client"] == "SEAT" and headers["x-api-key"] == "mg-key"
        assert headers["authorization"] == "Basic abc" and headers["territory"] == "XX"
        assert headers["api-version"] == "v201" and headers["geolocation"] == "37.2296;-80.4139"
        assert datetime.fromisoformat(headers["device-datetime"].replace("Z", "+00:00"))
        assert [(s.starts_local.hour, s.format) for s in shows] == [(13, "standard"), (19, "standard"), (21, "imax"), (10, "standard")]
        assert shows[0].film.imdb_id == "tt1375666" and shows[0].theater_external_id == "8842"

    def test_cinemas_and_imdb_number_conversion(self):
        cinemas = {"cinemas": [
            {"cinema_id": 8842, "cinema_name": "Sandbox", "address": "1 Main St", "address2": "Suite 2",
             "city": "Testville", "county": "Somewhere", "postcode": "XX1", "lat": "-22.0", "lng": 14.0},
            {"cinema_name": "no id"},
            {"cinema_id": 9, "address": None},
        ]}
        film_body = {"films": [
            {"film_id": 1, "film_name": "Old", "imdb_id": 68646, "showings": {"2D": {"times": [{"start_time": "12:00"}]}}},
            {"film_id": 2, "showings": {}},
            {"film_name": "missing id"},
            {"film_id": 3, "imdb_id": "x", "showings": {"Standard": {"times": [{"start_time": "1:00"}]}}},
            {"film_id": 4, "showings": {"Standard": {"times": [{"start_time": "25:99"}]}}},
        ]}
        client, _ = self.client(httpx.Response(200, json=cinemas), httpx.Response(200, json=film_body), httpx.Response(204))
        theaters = client.cinemas_nearby(limit=2)
        assert [(t.external_id, t.address, t.state, t.latitude) for t in theaters] == [
            ("8842", "1 Main St, Suite 2", "Somewhere", Decimal("-22.000000")), ("9", None, None, None)]
        assert theaters[1].name == "Unknown cinema"
        shows = client.cinema_showtimes("8842", date(2026, 11, 12))
        assert [(s.film.external_id, s.film.imdb_id, s.film.title) for s in shows] == [("1", "tt0068646", "Old")]
        assert client.cinema_showtimes("8842", date(2026, 11, 13)) == []

    def test_geolocation_precedence(self):
        configured, _ = self.client(geolocation="-22.0;14.0")
        configured.use_area(AREA)
        assert configured.headers()["geolocation"] == "-22.0;14.0"
        unset, _ = self.client()
        unset.use_area(Area("Nowhere"))
        assert unset.headers()["geolocation"] == ""

    @pytest.mark.parametrize(("key", "client", "authorization", "configured"), [
        ("k", "c", "Basic abc==", True),
        ("k", "", "Basic abc==", False),
        ("", "c", "Basic abc==", False),
        ("k", "c", "Basic", False),
        ("k", "c", "Basic ", False),
        ("k", "c", "", False),
    ])
    def test_configured_requires_complete_credentials(self, key, client, authorization, configured):
        assert MovieGluClient(key, client, authorization).configured is configured

    def test_incomplete_authorization_makes_no_requests(self):
        rec = Recorder()
        client = MovieGluClient("k", "c", "Basic", transport=rec.transport)
        with pytest.raises(SourceNotConfigured):
            client.cinemas_nearby()
        assert rec.requests == []
