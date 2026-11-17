import re

from sqlalchemy import text

from backend.config import ROOT
from database.seeds.bulk import generate

QUERIES = ROOT / "docs" / "queries.sql"
EVENT_START_INDEXES = {"ix_events_starts_at", "ix_events_venue_starts_at"}
EXPECTED_INDEXES = {
    1: [EVENT_START_INDEXES, {"ix_ticket_listings_event_history"}],
    3: [{"ix_ticket_listings_event_history"}],
}


def statements() -> dict[int, str]:
    found = {}
    for block in re.split(r";\s*\n", QUERIES.read_text()):
        number = re.search(r"^-- (\d+)\.", block, re.MULTILINE)
        if number:
            found[int(number.group(1))] = "\n".join(line for line in block.splitlines() if not line.startswith("--"))
    return found


def nodes(plan: dict):
    yield plan
    for child in plan.get("Plans", []):
        yield from nodes(child)


def test_file_has_twelve_numbered_queries():
    assert sorted(statements()) == list(range(1, 13))


def test_showcase_queries_run_fast_and_use_indexes_on_10k_events(db):
    from database.seeds.seed import seed

    seed(db)
    generate(db, events=10_000)
    for number, statement in statements().items():
        plan = db.execute(text(f"EXPLAIN (ANALYZE, FORMAT JSON) {statement}")).scalar_one()[0]
        assert plan["Execution Time"] < 2000, number
        used = {n["Index Name"] for n in nodes(plan["Plan"]) if "Index Name" in n}
        assert all(alternatives & used for alternatives in EXPECTED_INDEXES.get(number, [])), (number, used)
