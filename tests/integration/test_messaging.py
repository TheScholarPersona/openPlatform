"""Task 03 / T03: durable messaging, workflow and timers on PostgreSQL."""

import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

from eventflow_api.main import create_app
from eventflow_api.settings import Settings
from eventflow_store.facts import append_fact, lock_event
from eventflow_worker.loop import Worker
from tests.integration.api import ORIGIN
from tests.integration.conftest import COORD, OBSERVER, PHOTO, order_ids, settle

pytestmark = pytest.mark.db


def q(db, sql, *args):
    with psycopg.connect(db, row_factory=psycopg.rows.dict_row) as conn:
        return conn.execute(sql, args).fetchall()


def forecast(api, event_id, order, minutes, key=None):
    return api.post(f"/events/{event_id}/orders/{order['id']}/forecast",
                    {"orderVersion": order["version"], "remainingMinutes": minutes}, key=key)


def test_forecast_starts_replan_and_queues_one_job(wedding, users, db, worker, wall):
    photo = users(PHOTO)
    shoot = order_ids(db, wedding)["shoot"]
    assert forecast(photo, wedding, shoot, 45).status_code == 202
    worker.drain()
    wf = q(db, "SELECT * FROM workflows WHERE event_id = %s", wedding)
    assert [w["state"] for w in wf] == ["RECEIVED"]
    timers = q(db, "SELECT kind, clock FROM timers WHERE workflow_id = %s AND fired_at IS NULL", wf[0]["id"])
    assert timers == [{"kind": "coalesce", "clock": "real"}]
    settle(worker, wall)
    wf = q(db, "SELECT * FROM workflows WHERE event_id = %s", wedding)[0]
    jobs = q(db, "SELECT * FROM jobs WHERE event_id = %s", wedding)
    event = q(db, "SELECT * FROM events WHERE id = %s", wedding)[0]
    assert len(jobs) == 1 and jobs[0]["facts_version"] == event["facts_version"] and jobs[0]["base_revision"] == 1
    assert wf["state"] in ("SOLVING", "REVIEW", "BLOCKED")
    assert wf["version"] == "replan@1"


def test_reports_within_300ms_are_coalesced(wedding, users, db, worker, wall):
    photo = users(PHOTO)
    shoot = order_ids(db, wedding)["shoot"]
    r1 = forecast(photo, wedding, shoot, 40).json()
    worker.drain()
    wall.advance(seconds=0.1)
    forecast(photo, wedding, {"id": shoot["id"], "version": r1["orderVersion"]}, 45)
    worker.drain()
    wall.advance(seconds=0.25)  # 350 ms after the first report, 250 ms after the second
    worker.drain()
    assert q(db, "SELECT count(*) AS n FROM jobs WHERE event_id = %s", wedding)[0]["n"] == 0
    settle(worker, wall)
    assert q(db, "SELECT count(*) AS n FROM jobs WHERE event_id = %s", wedding)[0]["n"] == 1


def test_duplicate_forecast_key_gives_one_fact_and_one_version_increment(wedding, users, db, worker, wall):
    photo = users(PHOTO)
    shoot = order_ids(db, wedding)["shoot"]
    before = q(db, "SELECT facts_version FROM events WHERE id = %s", wedding)[0]["facts_version"]
    a = forecast(photo, wedding, shoot, 45, key="same-forecast-key")
    b = forecast(photo, wedding, shoot, 45, key="same-forecast-key")
    assert a.json() == b.json()
    after = q(db, "SELECT facts_version FROM events WHERE id = %s", wedding)[0]["facts_version"]
    assert after == before + 1
    assert q(db, "SELECT count(*) AS n FROM facts WHERE event_id = %s AND type = 'ForecastUpdated'",
             wedding)[0]["n"] == 1
    settle(worker, wall)
    assert q(db, "SELECT count(*) AS n FROM workflows WHERE event_id = %s", wedding)[0]["n"] == 1


def test_worker_crash_after_dispatch_before_ack_causes_no_duplicate_effects(wedding, users, db, pool, wall):
    photo = users(PHOTO)
    shoot = order_ids(db, wedding)["shoot"]
    wall.advance(minutes=1)
    done = photo.post(f"/events/{wedding}/orders/{shoot['id']}/complete", {"orderVersion": shoot["version"]})
    assert done.status_code == 200
    crashing = Worker(pool, wall=wall)

    class Crash(Exception):
        pass

    def crash(envelope):
        if envelope["type"] == "OrderCompleted":
            raise Crash("killed after dispatch, before acknowledgement")

    crashing.dispatcher.before_ack = crash
    with pytest.raises(Crash):
        for _ in range(10):  # earlier facts are delivered first (per-event order)
            crashing.dispatcher.run_once()
    # effects of the consumers are committed, the outbox row is still leased and pending
    assert order_ids(db, wedding)["group"]["state"] == "READY"
    msg = q(db, "SELECT status, attempts FROM outbox WHERE event_id = %s AND kind = 'OrderCompleted'", wedding)[0]
    assert msg["status"] == "PENDING" and msg["attempts"] == 1
    # restart after the lease expired
    wall.advance(seconds=31)
    restarted = Worker(pool, wall=wall)
    settle(restarted, wall)
    msg = q(db, "SELECT status, attempts FROM outbox WHERE event_id = %s AND kind = 'OrderCompleted'", wedding)[0]
    assert msg["status"] == "DONE" and msg["attempts"] == 2
    ready_facts = q(db, "SELECT payload FROM facts WHERE event_id = %s AND type = 'OrderReady'", wedding)
    group_id = order_ids(db, wedding)["group"]["id"]
    assert sum(1 for f in ready_facts if f["payload"]["orderId"] == group_id) == 1
    group = q(db, "SELECT row_version FROM orders WHERE id = %s", group_id)[0]
    assert group["row_version"] == 2  # PLANNED -> READY exactly once


def _append(db, event_id, type_, version=1):
    with psycopg.connect(db, row_factory=psycopg.rows.dict_row) as conn, conn.transaction():
        lock_event(conn, uuid.UUID(event_id))
        run = conn.execute("SELECT id FROM runs WHERE event_id = %s", (event_id,)).fetchone()
        return append_fact(conn, event_id=uuid.UUID(event_id), run_id=run["id"], type=type_, payload={},
                           occurred_at=conn.execute("SELECT now() AS n").fetchone()["n"], actor_id=None,
                           schema_version=version)


def test_unknown_schema_is_quarantined_and_does_not_block(wedding, users, db, worker, wall):
    mystery = _append(db, wedding, "Mystery")
    future = _append(db, wedding, "ForecastUpdated", version=9)
    photo = users(PHOTO)
    forecast(photo, wedding, order_ids(db, wedding)["shoot"], 45)
    settle(worker, wall)
    rows = {r["id"]: r for r in q(db, "SELECT id, status, last_error FROM outbox WHERE event_id = %s", wedding)}
    assert rows[uuid.UUID(mystery["messageId"])]["status"] == "PARKED"
    assert rows[uuid.UUID(future["messageId"])]["last_error"].startswith("UNKNOWN_SCHEMA")
    assert all(r["status"] in ("DONE", "PARKED") for r in rows.values())
    alerts = q(db, "SELECT kind FROM alerts WHERE event_id = %s AND kind = 'MESSAGE_PARKED'", wedding)
    assert len(alerts) == 2
    coord = users(COORD)
    parked = coord.get(f"/events/{wedding}/messages").json()
    assert {m["type"] for m in parked} == {"Mystery", "ForecastUpdated"}
    r = coord.post(f"/events/{wedding}/messages/{mystery['messageId']}/replay")
    assert r.status_code == 200
    assert q(db, "SELECT status FROM outbox WHERE id = %s", mystery["messageId"])[0]["status"] == "PENDING"


def test_failures_retry_with_backoff_then_park(wedding, users, db, pool, wall):
    w = Worker(pool, wall=wall)
    calls = []

    def broken(conn, envelope):
        calls.append(envelope["sequence"])
        raise RuntimeError("downstream unavailable")

    w.dispatcher.consumers["replan"] = broken
    w.drain()  # earlier facts (run start, readiness) first
    forecast(users(PHOTO), wedding, order_ids(db, wedding)["shoot"], 45)
    delays = []
    for _ in range(5):
        w.dispatcher.run_once()
        row = q(db, "SELECT status, attempts, next_attempt_at FROM outbox WHERE event_id = %s"
                    " AND kind = 'ForecastUpdated'", wedding)[0]
        if row["status"] == "PARKED":
            break
        delays.append(round((row["next_attempt_at"] - wall()).total_seconds()))
        wall.now = row["next_attempt_at"]
    assert delays == [1, 5, 30, 120]
    assert row["status"] == "PARKED" and row["attempts"] == 5 and len(calls) == 5


def test_paused_dispatch_holds_messages(wedding, users, db, worker, wall):
    coord = users(COORD)
    assert coord.get(f"/events/{wedding}/snapshot").json()["dispatchPaused"] is False
    coord.post(f"/events/{wedding}/dispatch", {"paused": True})
    assert coord.get(f"/events/{wedding}/snapshot").json()["dispatchPaused"] is True
    forecast(users(PHOTO), wedding, order_ids(db, wedding)["shoot"], 45)
    settle(worker, wall)
    assert q(db, "SELECT count(*) AS n FROM outbox WHERE event_id = %s AND status = 'PENDING'", wedding)[0]["n"] >= 1
    coord.post(f"/events/{wedding}/dispatch", {"paused": False})
    settle(worker, wall)
    assert q(db, "SELECT count(*) AS n FROM outbox WHERE event_id = %s AND status = 'PENDING'", wedding)[0]["n"] == 0
    assert coord.get(f"/events/{wedding}/snapshot").json()["dispatchPaused"] is False


def test_per_event_order_is_preserved(wedding, users, db, worker, wall):
    photo = users(PHOTO)
    shoot = order_ids(db, wedding)["shoot"]
    v = shoot["version"]
    for minutes in (40, 45, 50):
        v = forecast(photo, wedding, {"id": shoot["id"], "version": v}, minutes).json()["orderVersion"]
        wall.advance(seconds=0.01)
    settle(worker, wall)
    rows = q(db, "SELECT seq, done_at FROM outbox WHERE event_id = %s AND status = 'DONE' ORDER BY seq", wedding)
    done = [r["done_at"] for r in rows]
    assert done == sorted(done)


def test_snapshot_is_filtered_by_role(wedding, users, db):
    photo = users(PHOTO)
    forecast(photo, wedding, order_ids(db, wedding)["shoot"], 45)
    coord = users(COORD).get(f"/events/{wedding}/snapshot").json()
    assert coord["revision"] == 1 and coord["factsVersion"] >= 1 and coord["sequence"] >= 1
    acts = {a["key"]: a for a in coord["activities"]}
    assert acts["shoot"]["forecastEnd"] == "2027-06-12T15:30:00Z"
    assert acts["group"]["forecast"]["delayMinutes"] == 30
    assert acts["group"]["published"]["start"] == acts["group"]["baseline"]["start"] == "2027-06-12T15:00:00Z"
    assert acts["dinner"]["forecast"]["fixedAtRisk"] is True
    assert "pendingApprovals" in coord and "workflow" in coord
    assert coord["nextFixedStart"] == "2027-06-12T16:00:00Z"
    obs = users(OBSERVER).get(f"/events/{wedding}/snapshot").json()
    assert "alerts" not in obs and "pendingApprovals" not in obs and "requests" not in obs
    assert all("orderVersion" not in a and "notes" not in a and "forecast" not in a for a in obs["activities"])
    mine = users(PHOTO).get(f"/events/{wedding}/snapshot").json()
    assert "pendingApprovals" not in mine
    assert {a["key"] for a in mine["activities"] if a["assignedToMe"]} == {"shoot", "group"}


def test_restart_resumes_persisted_timers(wedding, users, db, pool, wall):
    forecast(users(PHOTO), wedding, order_ids(db, wedding)["shoot"], 45)
    first = Worker(pool, wall=wall)
    first.drain()  # timer persisted, not yet due
    assert q(db, "SELECT count(*) AS n FROM timers WHERE fired_at IS NULL", )[0]["n"] == 1
    del first  # "process dies"
    wall.advance(seconds=1)
    settle(Worker(pool, wall=wall), wall)
    assert q(db, "SELECT count(*) AS n FROM jobs WHERE event_id = %s", wedding)[0]["n"] == 1


def test_websocket_invalidation_and_resync(wedding, users, db, pool, wall):
    settings = Settings(database_url=db, allowed_origins=(ORIGIN,), cookie_secure=False)
    app = create_app(settings, pool=pool, wall=wall, listen=True)
    with TestClient(app, headers={"Origin": ORIGIN}) as live:
        r = live.post("/api/v1/session", json={"email": PHOTO, "password": "synthetic-test-password"})
        csrf = r.json()["csrfToken"]
        seq = live.get(f"/api/v1/events/{wedding}/snapshot").json()["sequence"]
        assert app.state.hub.connected.wait  # listener task started
        with live.websocket_connect(f"/ws/events/{wedding}", headers={"Origin": ORIGIN}) as ws:
            ws.send_json({"after": seq})
            ready = ws.receive_json()
            assert ready["type"] == "ready" and ready["cursor"] == seq
            import time

            for _ in range(50):
                if app.state.hub.connected.is_set():
                    break
                time.sleep(0.05)
            shoot = order_ids(db, wedding)["shoot"]
            live.post(f"/api/v1/events/{wedding}/orders/{shoot['id']}/forecast",
                      json={"orderVersion": shoot["version"], "remainingMinutes": 45},
                      headers={"X-CSRF-Token": csrf, "Idempotency-Key": "ws-forecast-1"})
            msg = ws.receive_json()
            assert msg == {"type": "invalidate", "cursor": seq + 1, "kind": "ForecastUpdated"}
        with live.websocket_connect(f"/ws/events/{wedding}", headers={"Origin": ORIGIN}) as ws:
            ws.send_json({"after": seq})  # stale cursor
            assert ws.receive_json()["type"] == "ready"
            assert ws.receive_json() == {"type": "resync", "cursor": seq + 1}
        from starlette.websockets import WebSocketDisconnect

        with pytest.raises(WebSocketDisconnect) as denied, \
                live.websocket_connect(f"/ws/events/{wedding}", headers={"Origin": "https://evil.example"}) as ws:
            ws.receive_json()
        assert denied.value.code == 4403
        other = str(uuid.uuid4())
        with pytest.raises(WebSocketDisconnect) as missing, \
                live.websocket_connect(f"/ws/events/{other}", headers={"Origin": ORIGIN}) as ws:
            ws.receive_json()
        assert missing.value.code == 4404
