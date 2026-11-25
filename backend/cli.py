import argparse
import logging
import subprocess
from pathlib import Path

from backend.clients import build_clients
from backend.config import ROOT, get_settings
from backend.db import SessionLocal
from backend.sync.runner import resolve_area, sync_area


def cmd_sync(args: argparse.Namespace) -> None:
    settings = get_settings()
    area = resolve_area(settings, args.city, args.state, args.lat, args.lon, args.radius)
    clients = build_clients(settings)
    try:
        results = sync_area(
            SessionLocal, clients, settings, area, force=args.force,
            include_events=not args.movies_only, include_movies=not args.events_only,
        )
    finally:
        clients.close()
    print(f"Sync for {area.label}:")
    for r in results:
        print(f"  {r.source:<13} {r.status:<8} items={r.items}" + (f"  ({r.message})" if r.message else ""))


def cmd_seed(args: argparse.Namespace) -> None:
    from database.seeds.seed import run

    run(reset_first=args.reset)


def cmd_export_schema(args: argparse.Namespace) -> None:
    if args.docker:
        command = ["docker", "exec", args.docker, "pg_dump", "-U", "seatfreak", "seatfreak"]
    else:
        url = get_settings().database_url.replace("postgresql+psycopg://", "postgresql://")
        command = ["pg_dump", url]
    flags = ["--no-owner", "--no-privileges"]
    schema = subprocess.run(command + flags + ["--schema-only", "--exclude-table=alembic_version"],
                            check=True, capture_output=True, text=True).stdout
    reference = subprocess.run(command + flags + ["--data-only", "--inserts", "--table=sources"],
                               check=True, capture_output=True, text=True).stdout
    reference_rows = [line for line in reference.splitlines() if line.startswith("INSERT")]
    # PG17's session setting is not understood by the project's PostgreSQL 16.
    lines = [line for line in schema.splitlines()
             if not line.startswith(("\\restrict", "\\unrestrict", "-- Dumped", "SET transaction_timeout ="))]
    lines += ["", "--", "-- Reference data", "--", "", *reference_rows]
    out = Path(args.output)
    out.write_text("\n".join(lines) + "\n")
    print(f"Wrote {out}")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="python -m backend.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    sync = sub.add_parser("sync", help="pull events, movies and showtimes for an area")
    sync.add_argument("--city", help="defaults to DEFAULT_CITY (Blacksburg, 50mi radius covers Roanoke)")
    sync.add_argument("--state")
    sync.add_argument("--lat", type=float)
    sync.add_argument("--lon", type=float)
    sync.add_argument("--radius", type=int, help="miles")
    sync.add_argument("--force", action="store_true", help="ignore cache freshness")
    group = sync.add_mutually_exclusive_group()
    group.add_argument("--events-only", action="store_true")
    group.add_argument("--movies-only", action="store_true")
    sync.set_defaults(func=cmd_sync)

    seed = sub.add_parser("seed", help="load demo data")
    seed.add_argument("--reset", action="store_true", help="truncate all tables first")
    seed.set_defaults(func=cmd_seed)

    export = sub.add_parser("export-schema", help="write database/schema.sql with pg_dump")
    export.add_argument("--docker", metavar="CONTAINER", help="run pg_dump inside this container (e.g. seatfreak-db)")
    export.add_argument("--output", default=str(ROOT / "database" / "schema.sql"))
    export.set_defaults(func=cmd_export_schema)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
