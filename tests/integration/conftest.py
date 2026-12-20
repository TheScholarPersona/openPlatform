"""API fixtures for integration tests: app with a controllable wall clock."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from eventflow_api.main import create_app
from eventflow_api.settings import Settings
from eventflow_store.db import create_pool

ORIGIN = "http://localhost:3000"


class WallClock:
    """Test clock: wall time advances only when told to."""

    def __init__(self) -> None:
        self.now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture()
def wall() -> WallClock:
    return WallClock()


@pytest.fixture()
def pool(db: str):
    p = create_pool(db, min_size=1, max_size=8)
    yield p
    p.close()


@pytest.fixture()
def app(db: str, pool, wall):
    settings = Settings(database_url=db, allowed_origins=(ORIGIN,), cookie_secure=False)
    return create_app(settings, pool=pool, wall=wall, listen=False)


@pytest.fixture()
def client(app) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://testserver", headers={"Origin": ORIGIN}) as c:
        yield c


@pytest.fixture()
def users(app):
    """Factory: ``users(email)`` returns a logged-in Api client (closed after the test)."""
    from tests.conftest import TEST_PASSWORD
    from tests.integration.api import Api

    opened = []

    def make(email: str | None = None, password: str = TEST_PASSWORD):
        api = Api(app)
        opened.append(api)
        if email:
            api.login(email, password)
        return api

    yield make
    for api in opened:
        api.close()


@pytest.fixture()
def wedding(db, wall) -> str:
    """Seeded reference wedding (simulated clock frozen at 16:45). Returns the event id."""
    import psycopg

    from eventflow_api.commands.seed import seed_wedding
    from tests.conftest import FIXTURE, TEST_PASSWORD

    with psycopg.connect(db, row_factory=psycopg.rows.dict_row) as conn, conn.transaction():
        event_id = seed_wedding(conn, FIXTURE, TEST_PASSWORD, wall_now=wall())
        conn.execute("UPDATE runs SET clock_rate = 0 WHERE event_id = %s", (event_id,))
    return str(event_id)


def order_ids(db: str, event_id: str) -> dict[str, dict]:
    import psycopg

    with psycopg.connect(db, row_factory=psycopg.rows.dict_row) as conn:
        rows = conn.execute("SELECT a.key, o.id, o.state, o.row_version FROM orders o JOIN activities a"
                            " ON a.id = o.activity_id WHERE o.event_id = %s", (event_id,)).fetchall()
    return {r["key"]: {"id": str(r["id"]), "state": r["state"], "version": r["row_version"]} for r in rows}


def make_user(db: str, email: str, name: str = "Synthetic user") -> str:
    import psycopg

    from eventflow_api.commands.seed import ensure_user
    from eventflow_api.security import hash_password
    from tests.conftest import TEST_PASSWORD

    with psycopg.connect(db, row_factory=psycopg.rows.dict_row) as conn, conn.transaction():
        return str(ensure_user(conn, email, name, hash_password(TEST_PASSWORD)))


COORD = "coordinator@eventflow.test"
PHOTO = "photographer@eventflow.test"
BESTMAN = "bestman@eventflow.test"
OBSERVER = "observer@eventflow.test"
DJ = "dj@eventflow.test"
KITCHEN = "kitchen@eventflow.test"


@pytest.fixture()
def worker(pool, wall):
    from eventflow_worker.loop import Worker

    return Worker(pool, wall=wall, idle_sleep=0.0)


def settle(worker, wall, rounds: int = 6) -> None:
    """Drain the worker, letting coalescing timers (300 ms wall time) expire between rounds."""
    for _ in range(rounds):
        worker.drain()
        wall.advance(seconds=0.35)
    worker.drain()
