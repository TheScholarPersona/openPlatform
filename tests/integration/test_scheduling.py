"""Task 04: solve jobs through the worker on PostgreSQL (T01 end to end, blocked case, stale results).

The request is inserted with its ActivityRequested fact directly here; the HTTP command arrives in Task 05.
"""

import json
import uuid

import psycopg
import pytest

from eventflow_store.facts import append_fact, lock_event
from tests.integration.conftest import PHOTO, order_ids, settle
from tests.integration.test_messaging import forecast, q

pytestmark = pytest.mark.db


def _add_request(db, event_id, wall):
    with psycopg.connect(db, row_factory=psycopg.rows.dict_row) as conn, conn.transaction():
        lock_event(conn, uuid.UUID(event_id))
        run = conn.execute("SELECT * FROM runs WHERE event_id = %s", (event_id,)).fetchone()
        res = {r["key"]: str(r["id"]) for r in conn.execute("SELECT * FROM resources WHERE event_id = %s",
                                                              (event_id,))}
        acts = {r["key"]: str(r["id"]) for r in conn.execute("SELECT * FROM activities WHERE event_id = %s",
                                                               (event_id,))}
        user = conn.execute("SELECT id FROM users WHERE email = 'coordinator@eventflow.test'").fetchone()
        payload = {"title": "Best man speech", "durationMinutes": 10,
                   "resourceIds": [res["couple"], res["dj"], res["bestman"]],
                   "predecessorIds": [acts["speech"]], "successorIds": [acts["game"]]}
        rid = uuid.uuid4()
        conn.execute("INSERT INTO requests (id, event_id, run_id, requested_by, status, payload, created_at)"
                     " VALUES (%s,%s,%s,%s,'PENDING',%s,%s)", (rid, event_id, run["id"], user["id"],
                                                                json.dumps(payload), wall()))
        append_fact(conn, event_id=uuid.UUID(event_id), run_id=run["id"], type="ActivityRequested",
                    payload={"requestId": str(rid), **payload}, occurred_at=wall(), actor_id=user["id"])
    return rid


def _local(iso):
    from zoneinfo import ZoneInfo

    from eventflow_domain.timeutil import parse_instant

    return parse_instant(iso, "UTC").astimezone(ZoneInfo("Europe/Berlin")).strftime("%H:%M")


def test_t01_forecast_and_request_produce_validated_proposals(wedding, users, db, worker, wall, fixture_data):
    forecast(users(PHOTO), wedding, order_ids(db, wedding)["shoot"], 45)
    rid = _add_request(db, wedding, wall)
    settle(worker, wall)
    wf = q(db, "SELECT * FROM workflows WHERE event_id = %s", wedding)[0]
    assert wf["state"] == "REVIEW"
    jobs = q(db, "SELECT * FROM jobs WHERE event_id = %s ORDER BY created_at", wedding)
    assert [j["status"] for j in jobs][-1] == "DONE" and jobs[-1]["outcome"] == "FEASIBLE"
    assert jobs[-1]["request_ids"] == [rid]
    proposals = q(db, "SELECT * FROM proposals WHERE event_id = %s AND status = 'READY' ORDER BY rank", wedding)
    assert 1 <= len(proposals) <= 3
    best = proposals[0]["payload"]
    starts = {s["key"] if not s["key"].startswith("req-") else "extra": _local(s["start"]) for s in best["slots"]}
    assert starts == fixture_data["expectedStarts"]
    assert best["optimal"] is True and best["requiresConsent"] == []
    dance = next(f for f in best["headline"]["fixedStarts"] if f["key"] == "dance")
    assert dance["kept"] and dance["slackMinutes"] == 5
    reasons = {c["key"]: c["reason"] for c in best["changes"]}
    assert reasons[f"req-{str(rid)[:8]}"] == "REQUESTED" and reasons["group"] == "RESCHEDULED"
    assert "dinner" not in reasons and "dance" not in reasons  # fixed starts kept, not changed
    # the plan itself is untouched until a human approves
    event = q(db, "SELECT current_revision FROM events WHERE id = %s", wedding)[0]
    assert event["current_revision"] == 1
    facts = [f["type"] for f in q(db, "SELECT type FROM facts WHERE event_id = %s ORDER BY seq", wedding)]
    assert facts.count("ProposalReady") == 1 and "PlanPublished" not in facts
    expiry = q(db, "SELECT * FROM timers WHERE workflow_id = %s AND kind = 'proposal_expiry'"
                   " AND fired_at IS NULL AND NOT cancelled", wf["id"])
    assert len(expiry) == 1


def test_t01_blocked_case_opens_blocker_without_proposals(wedding, users, db, worker, wall):
    forecast(users(PHOTO), wedding, order_ids(db, wedding)["shoot"], 50)  # shoot ends 17:35: dinner unreachable
    settle(worker, wall)
    wf = q(db, "SELECT * FROM workflows WHERE event_id = %s", wedding)[0]
    assert wf["state"] == "BLOCKED"
    job = q(db, "SELECT * FROM jobs WHERE event_id = %s", wedding)[0]
    assert job["outcome"] == "INFEASIBLE" and job["result"]["explanationVerified"] is True
    codes = {(e["code"], tuple(e["refs"])) for e in job["result"]["explanation"]}
    assert ("FIXED_START", ("dinner",)) in codes and ("ACTIVE_FORECAST", ("shoot",)) in codes
    fixed = next(e for e in job["result"]["explanation"] if e["code"] == "FIXED_START")
    assert fixed["data"]["fixedStart"] == "2027-06-12T16:00:00Z"
    assert q(db, "SELECT * FROM proposals WHERE event_id = %s", wedding) == []
    alerts = q(db, "SELECT * FROM alerts WHERE event_id = %s AND kind = 'PLAN_BLOCKED' AND status = 'OPEN'",
               wedding)
    assert len(alerts) == 1


def test_corrected_input_returns_from_blocked_to_review(wedding, users, db, worker, wall):
    photo = users(PHOTO)
    shoot = order_ids(db, wedding)["shoot"]
    v = forecast(photo, wedding, shoot, 50).json()["orderVersion"]
    settle(worker, wall)
    assert q(db, "SELECT state FROM workflows WHERE event_id = %s", wedding)[0]["state"] == "BLOCKED"
    forecast(photo, wedding, {"id": shoot["id"], "version": v}, 45)
    settle(worker, wall)
    assert q(db, "SELECT state FROM workflows WHERE event_id = %s", wedding)[0]["state"] == "REVIEW"
    assert q(db, "SELECT * FROM alerts WHERE event_id = %s AND kind = 'PLAN_BLOCKED' AND status = 'OPEN'",
             wedding) == []


def test_result_of_a_stale_job_is_discarded(wedding, users, db, pool, worker, wall):
    photo = users(PHOTO)
    shoot = order_ids(db, wedding)["shoot"]
    v = forecast(photo, wedding, shoot, 45).json()["orderVersion"]
    # let the workflow reach SOLVING without running the job
    for _ in range(4):
        worker.dispatcher.run_once()
        wall.advance(seconds=0.35)
        from eventflow_worker.timers import fire_due

        fire_due(pool, wall)
        worker.dispatcher.run_once()
    jobs = q(db, "SELECT * FROM jobs WHERE event_id = %s", wedding)
    assert [j["status"] for j in jobs] == ["QUEUED"]
    forecast(photo, wedding, {"id": shoot["id"], "version": v}, 40)  # newer report before the solve finishes
    from eventflow_worker.jobs import run_next_job

    assert run_next_job(pool, wall, 2.0)
    assert q(db, "SELECT status FROM jobs WHERE id = %s", jobs[0]["id"])[0]["status"] == "STALE"
    assert q(db, "SELECT * FROM proposals WHERE event_id = %s", wedding) == []
    settle(worker, wall)
    proposals = q(db, "SELECT * FROM proposals WHERE event_id = %s AND status = 'READY'", wedding)
    assert proposals and all(p["job_id"] != jobs[0]["id"] for p in proposals)
    assert q(db, "SELECT state FROM workflows WHERE event_id = %s", wedding)[0]["state"] == "REVIEW"


def test_fresh_report_during_review_invalidates_proposals(wedding, users, db, worker, wall):
    photo = users(PHOTO)
    shoot = order_ids(db, wedding)["shoot"]
    v = forecast(photo, wedding, shoot, 45).json()["orderVersion"]
    settle(worker, wall)
    first = q(db, "SELECT id FROM proposals WHERE event_id = %s AND status = 'READY'", wedding)
    assert first
    forecast(photo, wedding, {"id": shoot["id"], "version": v}, 40)
    settle(worker, wall)
    statuses = {r["id"]: r["status"] for r in q(db, "SELECT id, status FROM proposals WHERE event_id = %s", wedding)}
    assert all(statuses[r["id"]] == "STALE" for r in first)
    assert any(s == "READY" for s in statuses.values())


def test_job_lease_expiry_lets_another_worker_finish_once(wedding, users, db, pool, worker, wall):
    from eventflow_worker.jobs import _claim, run_next_job

    forecast(users(PHOTO), wedding, order_ids(db, wedding)["shoot"], 45)
    for _ in range(4):
        worker.dispatcher.run_once()
        wall.advance(seconds=0.35)
        from eventflow_worker.timers import fire_due

        fire_due(pool, wall)
        worker.dispatcher.run_once()
    crashed = _claim(pool, wall())  # a worker claims the job and dies
    assert crashed is not None
    assert not run_next_job(pool, wall, 2.0)  # leased: nobody else touches it
    wall.advance(seconds=31)
    assert run_next_job(pool, wall, 2.0)
    job = q(db, "SELECT * FROM jobs WHERE id = %s", crashed["id"])[0]
    assert job["status"] == "DONE" and job["attempts"] == 2
    facts = [f["type"] for f in q(db, "SELECT type FROM facts WHERE event_id = %s", wedding)]
    assert facts.count("ProposalReady") == 1
