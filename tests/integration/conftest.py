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
