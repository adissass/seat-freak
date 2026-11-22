import subprocess
import sys

import pytest

from backend import cli
from backend.tests.test_sync import FakeEventSource, make_clients, tm_event


def run_cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["backend.cli", *args])
    cli.main()


def test_sync_command_reports_each_source(monkeypatch, session_factory, capsys):
    clients = make_clients(FakeEventSource("ticketmaster", [tm_event()]), FakeEventSource("seatgeek", [], configured=False))
    monkeypatch.setattr(cli, "SessionLocal", session_factory)
    monkeypatch.setattr(cli, "build_clients", lambda settings: clients)
    closed = []
    monkeypatch.setattr(clients, "close", lambda: closed.append(True))

    run_cli(monkeypatch, "sync", "--events-only", "--force")

    out = capsys.readouterr().out
    assert "Sync for Blacksburg, VA:" in out
    assert "ticketmaster  ok       items=1" in out
    assert "seatgeek      skipped  items=0  (missing API credentials)" in out
    assert closed == [True]


def test_sync_command_accepts_a_custom_area(monkeypatch, capsys):
    seen = {}

    def fake_sync(factory, clients, settings, area, **kwargs):
        seen.update(area=area, **kwargs)
        return []

    monkeypatch.setattr(cli, "sync_area", fake_sync)
    run_cli(monkeypatch, "sync", "--city", "Richmond", "--state", "VA", "--radius", "10", "--movies-only")
    assert (seen["area"].label, seen["area"].radius_miles, seen["include_events"], seen["include_movies"]) == ("Richmond, VA", 10, False, True)


def test_sync_flags_are_mutually_exclusive(monkeypatch):
    with pytest.raises(SystemExit):
        run_cli(monkeypatch, "sync", "--events-only", "--movies-only")


def test_seed_command_delegates(monkeypatch):
    calls = []
    import database.seeds.seed as seed_module

    monkeypatch.setattr(seed_module, "run", lambda reset_first: calls.append(reset_first))
    run_cli(monkeypatch, "seed", "--reset")
    run_cli(monkeypatch, "seed")
    assert calls == [True, False]


@pytest.mark.parametrize(("flag", "expected_prefix"), [
    (["--docker", "seatfreak-db"], ["docker", "exec", "seatfreak-db", "pg_dump"]),
    ([], ["pg_dump", "postgresql://"]),
])
def test_export_schema_writes_schema_and_reference_rows(monkeypatch, tmp_path, capsys, flag, expected_prefix):
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        if "--schema-only" in command:
            out = "\\restrict abc\n-- Dumped by pg_dump\nSET transaction_timeout = 0;\nCREATE TABLE public.sources ();\n\\unrestrict abc\n"
        else:
            out = "SET x = 1;\nINSERT INTO public.sources VALUES ('seed');\n"
        return subprocess.CompletedProcess(command, 0, stdout=out)

    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    target = tmp_path / "schema.sql"
    run_cli(monkeypatch, "export-schema", "--output", str(target), *flag)

    text = target.read_text()
    assert "CREATE TABLE public.sources" in text and "INSERT INTO public.sources VALUES ('seed');" in text
    assert "restrict" not in text and "Dumped" not in text and "SET x" not in text
    assert "transaction_timeout" not in text
    assert commands[0][: len(expected_prefix) - 1] == expected_prefix[:-1]
    assert commands[0][len(expected_prefix) - 1].startswith(expected_prefix[-1])
    assert f"Wrote {target}" in capsys.readouterr().out


def test_command_is_required(monkeypatch):
    with pytest.raises(SystemExit):
        run_cli(monkeypatch)


def test_module_entry_point(monkeypatch, capsys):
    import runpy

    monkeypatch.setattr(sys, "argv", ["backend.cli", "--help"])
    monkeypatch.delitem(sys.modules, "backend.cli")
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_module("backend.cli", run_name="__main__")
    assert exit_info.value.code == 0 and "sync" in capsys.readouterr().out
