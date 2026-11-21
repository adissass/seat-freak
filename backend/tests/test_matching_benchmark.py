"""Issue #24: run the labelled matching benchmark through the production parsers, matching rules and upsert.

Cases and their reasoning live in fixtures/matching_benchmark.json; the summary in docs/matching-benchmark.md is
produced from the same results.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from backend.clients import seatgeek, ticketmaster
from backend.models import Event, EventSource
from backend.tests.test_sync import FakeEventSource, make_clients, run

BENCHMARK = json.loads((Path(__file__).parent / "fixtures" / "matching_benchmark.json").read_text())
VENUES = BENCHMARK["venues"]
CASES = {case["id"]: case for case in BENCHMARK["cases"]}
TZ_NAME = "America/New_York"


def _times(local: str) -> tuple[str, str | None]:
    """(local date, UTC ISO time or None for a date-only/TBA record)."""
    if "T" not in local:
        return local, None
    moment = datetime.fromisoformat(local).replace(tzinfo=ZoneInfo(TZ_NAME))
    return local[:10], moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def ticketmaster_raw(record: dict, venue: dict) -> dict:
    local_date, utc = _times(record["local"])
    start = {"localDate": local_date} | ({"dateTime": utc} if utc else {"timeTBA": True, "noSpecificTime": True})
    location = {"location": {"latitude": str(venue["lat"]), "longitude": str(venue["lon"])}} if "lat" in venue else {}
    return {
        "id": record["ref"] + "-" + record["case"], "name": record["name"],
        "dates": {"start": start, "timezone": TZ_NAME, "status": {"code": record.get("status", "onsale")}},
        "_embedded": {"venues": [{"id": venue["id"], "name": venue["name"], "city": {"name": venue["city"]},
                                  "state": {"stateCode": venue["state"]}} | location]},
    }


def seatgeek_raw(record: dict, venue: dict) -> dict:
    local_date, utc = _times(record["local"])
    location = {"location": {"lat": venue["lat"], "lon": venue["lon"]}} if "lat" in venue else {}
    return {
        "id": record["ref"] + "-" + record["case"], "title": record["name"],
        "datetime_local": record["local"] if utc else f"{local_date}T03:30:00", "datetime_utc": utc,
        "time_tbd": utc is None, "status": record.get("status", "normal"),
        "venue": {"id": venue["id"], "name": venue["name"], "city": venue["city"], "state": venue["state"],
                  "timezone": TZ_NAME} | location,
    }


def parsed(case: dict, source: str):
    builder, parser = (ticketmaster_raw, ticketmaster.parse_event) if source == "ticketmaster" else (seatgeek_raw, seatgeek.parse_event)
    return [parser(builder(r | {"case": case["id"]}, VENUES[r["venue"]])) for r in case["records"] if r["source"] == source]


def partitions(db, case: dict) -> tuple[list[list[str]], list[list[str]], dict[str, Event]]:
    by_ref: dict[str, Event] = {}
    for record in case["records"]:
        link = db.scalar(select(EventSource).where(EventSource.source_code == record["source"],
                                                   EventSource.external_id == record["ref"] + "-" + case["id"]))
        by_ref[record["ref"]] = link.event

    def group(key) -> list[list[str]]:
        groups: dict[int, list[str]] = {}
        for ref, event in by_ref.items():
            groups.setdefault(key(event), []).append(ref)
        return sorted(sorted(g) for g in groups.values())

    return group(lambda e: e.id), group(lambda e: e.venue_id), by_ref


def outcome(db, session_factory, case: dict, order: tuple[str, str] = ("ticketmaster", "seatgeek")):
    sources = [FakeEventSource(code, parsed(case, code)) for code in order]
    run(session_factory, make_clients(*sources), include_movies=False)
    return partitions(db, case)


def expected(case: dict, key: str) -> list[list[str]]:
    return sorted(sorted(g) for g in case[key])


@pytest.mark.parametrize("case_id", sorted(CASES))
def test_case_matches_its_label(db, session_factory, case_id):
    case = CASES[case_id]
    events, venues, by_ref = outcome(db, session_factory, case)
    assert (events, venues) == (expected(case, "events"), expected(case, "venues")), case["why"]
    if "status" in case:
        assert {e.status for e in by_ref.values()} == {case["status"]}


@pytest.mark.parametrize("case_id", sorted(CASES))
def test_result_does_not_depend_on_source_order_and_resync_is_idempotent(db, session_factory, case_id):
    case = CASES[case_id]
    first = outcome(db, session_factory, case, ("seatgeek", "ticketmaster"))[:2]
    sources = [FakeEventSource(code, parsed(case, code)) for code in ("ticketmaster", "seatgeek")]
    run(session_factory, make_clients(*sources), include_movies=False, force=True)
    assert partitions(db, case)[:2] == first == (expected(case, "events"), expected(case, "venues"))
    assert db.scalar(select(EventSource.id).where(EventSource.external_id.like(f"%-{case_id}")).limit(1)) is not None


def test_every_record_parses_and_every_ref_is_labelled_once():
    for case in CASES.values():
        refs = [r["ref"] for r in case["records"]]
        for key in ("events", "venues"):
            assert sorted(ref for group in case[key] for ref in group) == sorted(refs), (case["id"], key)
        assert all(parsed(case, source) and None not in parsed(case, source) for source in {r["source"] for r in case["records"]})
        assert case["expect"] in {"match", "nonmatch", "ambiguous"} and case["why"] and case["provenance"]
