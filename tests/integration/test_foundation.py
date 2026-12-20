import shutil
import uuid

import psycopg
import pytest

from eventflow_api.commands.seed import seed_wedding
from eventflow_store.migrations import MigrationError, migrate
from tests.conftest import FIXTURE, ROOT, TEST_PASSWORD

pytestmark = pytest.mark.db


def test_migrations_are_idempotent(db):
    assert migrate(db, ROOT / "db" / "migrations") == []


def test_changed_migration_is_rejected(db, tmp_path):
    copy = tmp_path / "migrations"
    shutil.copytree(ROOT / "db" / "migrations", copy)
    first = sorted(copy.iterdir())[0]
    first.write_text(first.read_text() + "\n-- edited\n")
    with pytest.raises(MigrationError, match="changed"):
        migrate(db, copy)


def test_seed_creates_live_wedding_with_baseline(db, wall):
    with psycopg.connect(db, row_factory=psycopg.rows.dict_row) as conn, conn.transaction():
        event_id = seed_wedding(conn, FIXTURE, TEST_PASSWORD, wall_now=wall())
    with psycopg.connect(db, row_factory=psycopg.rows.dict_row) as conn:
        event = conn.execute("SELECT * FROM events WHERE id = %s", (event_id,)).fetchone()
        assert event["current_revision"] == 1
        states = {r["key"]: r["state"] for r in conn.execute(
            "SELECT a.key, o.state FROM orders o JOIN activities a ON a.id = o.activity_id WHERE o.event_id = %s",
            (event_id,))}
        assert states["shoot"] == "ACTIVE"
        assert all(s == "PLANNED" for k, s in states.items() if k != "shoot")  # all wait for predecessors
        assert conn.execute("SELECT count(*) AS n FROM slots WHERE event_id = %s AND revision = 1",
                            (event_id,)).fetchone()["n"] == 7
        assert conn.execute("SELECT count(*) AS n FROM memberships WHERE event_id = %s",
                            (event_id,)).fetchone()["n"] == 7
        locks = conn.execute("SELECT count(*) AS n FROM allocations WHERE event_id = %s AND released_at IS NULL",
                             (event_id,)).fetchone()["n"]
        assert locks == 2  # couple and photographer are held by the active shoot


def test_composite_keys_prevent_cross_event_links(db, wall):
    with psycopg.connect(db, row_factory=psycopg.rows.dict_row) as conn, conn.transaction():
        a = seed_wedding(conn, FIXTURE, TEST_PASSWORD, wall_now=wall(), name="A")
        b = seed_wedding(conn, FIXTURE, TEST_PASSWORD, wall_now=wall(), name="B")
    with psycopg.connect(db, row_factory=psycopg.rows.dict_row) as conn:
        act_a = conn.execute("SELECT id FROM activities WHERE event_id = %s LIMIT 1", (a,)).fetchone()["id"]
        res_b = conn.execute("SELECT id FROM resources WHERE event_id = %s LIMIT 1", (b,)).fetchone()["id"]
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            conn.execute("INSERT INTO demands (event_id, activity_id, resource_id, units) VALUES (%s,%s,%s,1)",
                         (a, act_a, res_b))


def test_audit_and_facts_are_append_only(db, wall):
    with psycopg.connect(db, row_factory=psycopg.rows.dict_row) as conn, conn.transaction():
        seed_wedding(conn, FIXTURE, TEST_PASSWORD, wall_now=wall())
    with psycopg.connect(db) as conn:
        for table in ("audit", "facts"):
            with pytest.raises(psycopg.errors.RaiseException, match="append-only"), conn.transaction():
                conn.execute(f"UPDATE {table} SET correlation_id = %s", (uuid.uuid4(),))


def test_health_probes(client):
    assert client.get("/health/live").json() == {"status": "UP"}
    ready = client.get("/health/ready")
    assert ready.status_code == 200 and ready.json()["status"] == "UP"
