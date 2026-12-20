"""Shared fixtures. Database tests create a fresh PostgreSQL database per session from migrations."""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "DEMO_WEDDING.json"
TEST_PASSWORD = "synthetic-test-password"


@pytest.fixture(scope="session")
def fixture_data() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _admin_url() -> str | None:
    return os.environ.get("EVENTFLOW_TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    admin = _admin_url()
    if not admin:
        pytest.skip("EVENTFLOW_TEST_DATABASE_URL not set (run 'make test')")
    name = f"ef_test_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = psycopg.conninfo.make_conninfo(admin, dbname=name)
    from eventflow_store.migrations import migrate

    migrate(url, ROOT / "db" / "migrations")
    try:
        yield url
    finally:
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))


TABLES = ("notifications", "alerts", "proposals", "jobs", "timers", "workflows", "inbox", "outbox", "facts",
          "idempotency", "audit", "allocations", "slots", "plans", "requests", "edges", "demands", "orders",
          "activities", "transfers", "invitations", "memberships", "resources", "runs", "events", "sessions", "users")


@pytest.fixture()
def db(database_url: str) -> Iterator[str]:
    """Empty database for one test (schema kept)."""
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("TRUNCATE " + ", ".join(TABLES) + " RESTART IDENTITY CASCADE")
    yield database_url
