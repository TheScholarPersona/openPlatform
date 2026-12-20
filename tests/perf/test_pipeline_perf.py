"""Pilot performance targets (ACCEPTANCE_CRITERIA.md "Performance targets for the pilot").

30 runs on a 50-activity, 15-resource plan through the real pipeline (API -> outbox -> worker -> solver ->
proposal; approval -> LISTEN/NOTIFY -> WebSocket -> fresh snapshot). Wall clock is real; the run clock is a
frozen simulated clock so proposals do not expire during the measurement. Timeouts (UNKNOWN) and feasibility
are reported separately. Results are written to evidence/perf-latest.json.
"""

from __future__ import annotations

import json
import os
import platform
import statistics
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from eventflow_api.main import create_app
from eventflow_api.settings import Settings
from eventflow_store.db import create_pool
from eventflow_worker.loop import Worker
from tests.integration.api import ORIGIN

pytestmark = [pytest.mark.perf, pytest.mark.db]

RUNS = int(os.environ.get("PERF_RUNS", "30"))
ROOT = Path(__file__).resolve().parents[2]


def big_plan() -> dict:
    """5 tracks x 10 activities, 5 exclusive people and 10 pooled places (capacity 5)."""
    resources = [{"key": f"p{t}", "name": f"Person {t}", "kind": "person", "capacity": 1} for t in range(5)]
    resources += [{"key": f"z{i}", "name": f"Place {i}", "kind": "place", "capacity": 5} for i in range(10)]
    activities = []
    for t in range(5):
        for i in range(10):
            minutes = 20
            start = 10 * 60 + i * 30
            activities.append({
                "key": f"t{t}a{i}", "title": f"Track {t} item {i}",
                "start": f"2027-06-12T{start // 60:02d}:{start % 60:02d}",
                "minutes": minutes, "minMinutes": 15 if i % 3 == 0 else minutes, "fixed": i in (5, 9),
                "optional": i == 7,
                "resources": [{"key": f"p{t}"}, {"key": f"z{i}"}],
                "after": [{"key": f"t{t}a{i - 1}"}] if i else [],
            })
    return {
        "format": "eventflow.plan", "version": 1,
        "event": {"name": "Perf 50x15", "timezone": "Europe/Berlin", "windowStart": "2027-06-12T09:00",
                  "windowEnd": "2027-06-12T23:00"},
        "resources": resources, "transfers": [], "activities": activities,
        "clock": {"simulatedNow": "2027-06-12T10:10"},
        "execution": {"active": [{"key": "t0a0", "actualStart": "2027-06-12T10:00"}], "done": []},
    }


def pct(values: list[float], q: float) -> float:
    return statistics.quantiles(values, n=100, method="inclusive")[int(q) - 1] if len(values) > 1 else values[0]


def test_pipeline_latency(database_url, db):
    from tests.integration.conftest import make_user

    make_user(db, "perf@eventflow.test", "Perf coordinator")
    settings = Settings(database_url=db, allowed_origins=(ORIGIN,), cookie_secure=False)
    api_pool = create_pool(db, min_size=1, max_size=8)
    worker_pool = create_pool(db, min_size=1, max_size=4)
    app = create_app(settings, pool=api_pool, listen=True)
    worker = Worker(worker_pool, idle_sleep=0.01)
    thread = threading.Thread(target=worker.run_forever, daemon=True)
    thread.start()
    to_review: list[float] = []
    to_refresh: list[float] = []
    outcomes: dict[str, int] = {}
    timeouts = 0
    try:
        with TestClient(app, headers={"Origin": ORIGIN}) as c:
            csrf = c.post("/api/v1/session", json={"email": "perf@eventflow.test",
                                                   "password": "synthetic-test-password"}).json()["csrfToken"]
            n = 0

            def post(path: str, body: dict):  # type: ignore[no-untyped-def]
                nonlocal n
                n += 1
                return c.post(f"/api/v1{path}", json=body,
                              headers={"X-CSRF-Token": csrf, "Idempotency-Key": f"perf-key-{n:06d}"})

            created = post("/events", {"plan": big_plan()})
            assert created.status_code == 201, created.text
            event_id = created.json()["eventId"]
            post(f"/events/{event_id}/clock", {"simulatedNow": "2027-06-12T10:10", "rate": 0})
            for _ in range(100):
                if app.state.hub.connected.is_set():
                    break
                time.sleep(0.05)
            snap = c.get(f"/api/v1/events/{event_id}/snapshot").json()
            with c.websocket_connect(f"/ws/events/{event_id}", headers={"Origin": ORIGIN}) as ws:
                ws.send_json({"after": snap["sequence"]})
                assert ws.receive_json()["type"] == "ready"
                for run in range(RUNS):
                    active = next(a for a in snap["activities"] if a["key"] == "t0a0")
                    t0 = time.perf_counter()
                    r = post(f"/events/{event_id}/orders/{active['orderId']}/forecast",
                             {"orderVersion": active["orderVersion"], "remainingMinutes": 15 + run % 20})
                    assert r.status_code == 202, r.text
                    facts = r.json()["factsVersion"]
                    deadline = t0 + 20
                    while time.perf_counter() < deadline:
                        snap = c.get(f"/api/v1/events/{event_id}/snapshot").json()
                        job = snap.get("lastJob") or {}
                        if (snap["workflow"] or {}).get("state") in ("REVIEW", "BLOCKED") \
                                and snap["factsVersion"] == facts and job.get("status") == "DONE":
                            break
                        if job.get("outcome") == "UNKNOWN":
                            break
                        time.sleep(0.02)
                    else:
                        timeouts += 1
                        if timeouts == 1:
                            print("TIMEOUT", run, facts, json.dumps({k: snap.get(k) for k in
                                  ("workflow", "factsVersion", "lastJob", "revision")}, default=str))
                        continue
                    to_review.append(time.perf_counter() - t0)
                    outcome = snap["lastJob"]["outcome"]
                    outcomes[outcome] = outcomes.get(outcome, 0) + 1
                    if outcome != "FEASIBLE" or not snap["pendingApprovals"]:
                        continue
                    proposal = snap["pendingApprovals"][0]
                    t1 = time.perf_counter()
                    a = post(f"/events/{event_id}/proposals/{proposal['proposalId']}/approve",
                             {"baseRevision": snap["revision"], "factsVersion": snap["factsVersion"], "consents": []})
                    if a.status_code != 200:
                        outcomes[f"approve_{a.json()['code']}"] = outcomes.get(f"approve_{a.json()['code']}", 0) + 1
                        continue
                    revision = a.json()["revision"]
                    while True:  # the connected client: invalidation, then a fresh snapshot
                        msg = ws.receive_json()
                        if msg.get("kind") == "PlanPublished":
                            break
                    snap = c.get(f"/api/v1/events/{event_id}/snapshot").json()
                    assert snap["revision"] == revision
                    to_refresh.append(time.perf_counter() - t1)
                    time.sleep(0.4)  # let notification consumers settle before the next report
                    snap = c.get(f"/api/v1/events/{event_id}/snapshot").json()
    finally:
        worker.stop()
        thread.join(timeout=5)
        api_pool.close()
        worker_pool.close()

    report = {
        "runs": RUNS, "activities": 50, "resources": 15,
        "host": {"platform": platform.platform(), "python": platform.python_version(), "cpus": os.cpu_count()},
        "forecastToReviewableSeconds": {"p50": round(statistics.median(to_review), 3),
                                        "p95": round(pct(to_review, 95), 3), "max": round(max(to_review), 3),
                                        "samples": len(to_review)},
        "approvalToClientRefreshSeconds": ({"p50": round(statistics.median(to_refresh), 3),
                                            "p95": round(pct(to_refresh, 95), 3), "max": round(max(to_refresh), 3),
                                            "samples": len(to_refresh)} if to_refresh else None),
        "timeouts": timeouts, "outcomes": outcomes,
        "note": "includes the 300 ms coalescing window; one solver worker thread; local PostgreSQL in Docker",
    }
    (ROOT / "evidence").mkdir(exist_ok=True)
    (ROOT / "evidence" / "perf-latest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    assert timeouts == 0
    assert report["forecastToReviewableSeconds"]["p95"] < 3.0
    assert to_refresh and report["approvalToClientRefreshSeconds"]["p95"] < 2.0
