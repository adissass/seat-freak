import socket
import threading
import time
from collections.abc import Iterator
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from backend.db import Base, get_db
from backend.main import app
from backend.tests.api.conftest import client, headers  # noqa: F401  (shared API fixtures)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def committed(engine: Engine) -> Iterator[sessionmaker]:
    """Real, committed sessions on the test database (wiped afterwards) for multi-connection tests."""
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    yield factory
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables if t.name != "sources")
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def live(committed: sessionmaker) -> Iterator[SimpleNamespace]:
    def real_db():
        with committed() as session:
            yield session

    app.dependency_overrides[get_db] = real_db
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "server did not start"
        time.sleep(0.02)
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30) as http:
        yield SimpleNamespace(http=http, factory=committed)
    server.should_exit = True
    thread.join(timeout=10)
    app.dependency_overrides.clear()
