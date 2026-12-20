"""Task 05: approval transaction, notifications, escalation, rejection, rollback (T04, walkthrough)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from zoneinfo import ZoneInfo

import psycopg
import pytest

from eventflow_worker.loop import Worker
from tests.integration.conftest import BESTMAN, COORD, DJ, KITCHEN, OBSERVER, PHOTO, order_ids, settle
from tests.integration.test_messaging import forecast, q

pytestmark = pytest.mark.db

FATHER = "father@eventflow.test"


def _ids(db, event_id, table):
    return {r["key"]: str(r["id"]) for r in q(db, f"SELECT id, key FROM {table} WHERE event_id = %s", event_id)}


def _request_extra(api, db, event_id):
    res, acts = _ids(db, event_id, "resources"), _ids(db, event_id, "activities")
    return api.post(f"/events/{event_id}/requests", {
        "title": "Best man speech", "durationMinutes": 10,
        "resourceIds": [res["couple"], res["dj"], res["bestman"]],
        "predecessorIds": [acts["speech"]], "successorIds": [acts["game"]]})


def _to_review(db, event_id, users, worker, wall, *, minutes=45, extra=True):
    forecast(users(PHOTO), event_id, order_ids(db, event_id)["shoot"], minutes)
    if extra:
        assert _request_extra(users(BESTMAN), db, event_id).status_code == 201
    settle(worker, wall)
    coord = users(COORD)
    snap = coord.get(f"/events/{event_id}/snapshot").json()
    assert snap["workflow"]["state"] == "REVIEW", snap["workflow"]
    return coord, snap


def _approve(api, event_id, snap, proposal_id, key=None, consents=()):
    return api.post(f"/events/{event_id}/proposals/{proposal_id}/approve",
                    {"baseRevision": snap["revision"], "factsVersion": snap["factsVersion"],
                     "consents": list(consents)}, key=key)


def _local(iso):
    from datetime import datetime

    return datetime.fromisoformat(iso).astimezone(ZoneInfo("Europe/Berlin")).strftime("%H:%M")


def _move_run_clock(db, event_id, minutes):
    with psycopg.connect(db) as conn:
        conn.execute("UPDATE runs SET clock_anchor_sim = clock_anchor_sim + %s WHERE event_id = %s",
                     (timedelta(minutes=minutes), event_id))


def test_request_is_validated_and_stays_pending(wedding, users, db):
    bestman = users(BESTMAN)
    res = _ids(db, wedding, "resources")
    bad = bestman.post(f"/events/{wedding}/requests", {"title": "x", "durationMinutes": 10,
                                                       "resourceIds": [wedding]})
    assert bad.status_code == 422 and bad.json()["code"] == "INVALID_REQUEST"
    assert users(OBSERVER).post(f"/events/{wedding}/requests", {"title": "x", "durationMinutes": 10,
                                                                "resourceIds": [res["dj"]]}).status_code == 403
    ok = _request_extra(bestman, db, wedding)
    assert ok.status_code == 201 and ok.json()["status"] == "PENDING"
    assert q(db, "SELECT count(*) AS n FROM plans WHERE event_id = %s", wedding)[0]["n"] == 1
    snap = users(COORD).get(f"/events/{wedding}/snapshot").json()
    assert all(a["key"] != ok.json()["key"] for a in snap["activities"])  # nothing scheduled before approval


def test_three_session_walkthrough_publishes_once_and_notifies_each_change_once(wedding, users, db, worker, wall,
                                                                                fixture_data):
    coord, snap = _to_review(db, wedding, users, worker, wall)
    pending = snap["pendingApprovals"]
    assert pending and pending[0]["rank"] == 1
    detail = coord.get(f"/events/{wedding}/proposals/{pending[0]['proposalId']}").json()
    assert detail["status"] == "READY" and detail["requiresConsent"] == []
    impacted = {i["resource"]: i["changes"] for i in detail["impactedAssignments"]}
    assert "kitchen" in impacted and "dinner" not in impacted["kitchen"]
    # nobody has an instruction before approval
    assert q(db, "SELECT count(*) AS n FROM notifications WHERE event_id = %s", wedding)[0]["n"] == 0

    r = _approve(coord, wedding, snap, pending[0]["proposalId"], key="approve-1")
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 2
    again = _approve(coord, wedding, snap, pending[0]["proposalId"], key="approve-1")
    assert again.status_code == 200 and again.headers.get("Idempotent-Replayed") == "true"
    other = _approve(coord, wedding, snap, pending[0]["proposalId"], key="approve-2")
    assert other.status_code == 409
    settle(worker, wall)

    snap = coord.get(f"/events/{wedding}/snapshot").json()
    assert snap["revision"] == 2
    published = {a["key"]: _local(a["published"]["start"]) for a in snap["activities"] if a.get("published")}
    extra_key = next(k for k in published if k.startswith("req-"))
    published["extra"] = published.pop(extra_key)
    assert published == fixture_data["expectedStarts"]
    assert snap["workflow"]["state"] == "AWAITING_ACK"

    rows = q(db, "SELECT u.email, a.key FROM notifications n JOIN users u ON u.id = n.recipient_id JOIN orders o"
                 " ON o.id = n.order_id JOIN activities a ON a.id = o.activity_id WHERE n.event_id = %s", wedding)
    pairs = [(r["email"].split("@")[0], r["key"]) for r in rows]
    assert len(pairs) == len(set(pairs))  # no duplicate instructions
    by_person: dict[str, set[str]] = {}
    for who, key in pairs:
        by_person.setdefault(who, set()).add(key)
    assert by_person["kitchen"] == {"cake"}  # dinner unchanged: the 18:00 instruction stands
    assert by_person["photographer"] == {"group"}
    assert by_person["bestman"] == {extra_key}
    assert by_person["dj"] == {"speech", extra_key, "game", "cake"}
    assert by_person["father"] == {"speech"}

    # recipient-only acknowledgement; the workflow closes after the last one
    kitchen = users(KITCHEN)
    mine = kitchen.get(f"/events/{wedding}/snapshot").json()["notifications"]
    assert [n["key"] for n in mine] == ["cake"]
    assert users(DJ).post(f"/events/{wedding}/notifications/{mine[0]['notificationId']}/ack").status_code == 403
    assert kitchen.post(f"/events/{wedding}/notifications/{mine[0]['notificationId']}/ack").status_code == 200
    for email in (DJ, PHOTO, BESTMAN, FATHER):
        api = users(email)
        for n in api.get(f"/events/{wedding}/snapshot").json()["notifications"]:
            if n["status"] == "SENT":
                assert api.post(f"/events/{wedding}/notifications/{n['notificationId']}/ack").status_code == 200
    settle(worker, wall)
    assert coord.get(f"/events/{wedding}/snapshot").json()["workflow"]["state"] == "CLOSED"
    # the published request became a planned order
    assert order_ids(db, wedding)[extra_key]["state"] == "PLANNED"
    assert q(db, "SELECT status FROM requests WHERE event_id = %s", wedding)[0]["status"] == "APPROVED"


def test_t04_concurrent_approvals_publish_exactly_once(wedding, users, db, worker, wall):
    coord, snap = _to_review(db, wedding, users, worker, wall)
    ids = [p["proposalId"] for p in snap["pendingApprovals"]]
    assert len(ids) >= 2, "two proposals from the same revision"
    second = users(COORD)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda args: _approve(args[0], wedding, snap, args[1]),
                                [(coord, ids[0]), (second, ids[1])]))
    codes = sorted(r.status_code for r in results)
    assert codes == [200, 409], [r.text for r in results]
    assert q(db, "SELECT current_revision FROM events WHERE id = %s", wedding)[0]["current_revision"] == 2
    assert q(db, "SELECT count(*) AS n FROM plans WHERE event_id = %s", wedding)[0]["n"] == 2
    statuses = sorted(r["status"] for r in q(db, "SELECT status FROM proposals WHERE event_id = %s", wedding))
    assert statuses.count("APPROVED") == 1 and "READY" not in statuses


def test_t04_newer_forecast_before_approval_publishes_nothing(wedding, users, db, worker, wall):
    coord, snap = _to_review(db, wedding, users, worker, wall, extra=False)
    shoot = order_ids(db, wedding)["shoot"]
    forecast(users(PHOTO), wedding, shoot, 40)
    r = _approve(coord, wedding, snap, snap["pendingApprovals"][0]["proposalId"])
    assert r.status_code == 409 and r.json()["code"] == "STALE_STATE"
    assert r.json()["refresh"] == f"/api/v1/events/{wedding}/snapshot"
    settle(worker, wall)  # the consumer also marks the old proposals stale
    old = q(db, "SELECT status FROM proposals WHERE id = %s", snap["pendingApprovals"][0]["proposalId"])[0]
    assert old["status"] == "STALE"
    assert q(db, "SELECT count(*) AS n FROM plans WHERE event_id = %s", wedding)[0]["n"] == 1
    assert "PlanPublished" not in {f["type"] for f in q(db, "SELECT type FROM facts WHERE event_id = %s", wedding)}


def test_t04_rollback_before_commit_lets_no_notification_escape(wedding, users, db, worker, wall, monkeypatch):
    coord, snap = _to_review(db, wedding, users, worker, wall)
    from eventflow_api.commands import coordination

    def boom(*args, **kwargs):
        raise RuntimeError("simulated failure after PlanPublished, before commit")

    monkeypatch.setattr(coordination, "evaluate_readiness", boom)
    with pytest.raises(RuntimeError):
        _approve(coord, wedding, snap, snap["pendingApprovals"][0]["proposalId"])
    settle(worker, wall)
    assert q(db, "SELECT current_revision FROM events WHERE id = %s", wedding)[0]["current_revision"] == 1
    assert q(db, "SELECT count(*) AS n FROM notifications WHERE event_id = %s", wedding)[0]["n"] == 0
    assert "PlanPublished" not in {f["type"] for f in q(db, "SELECT type FROM facts WHERE event_id = %s", wedding)}
    assert q(db, "SELECT status FROM proposals WHERE id = %s",
             snap["pendingApprovals"][0]["proposalId"])[0]["status"] == "READY"
    monkeypatch.undo()
    assert _approve(coord, wedding, snap, snap["pendingApprovals"][0]["proposalId"]).status_code == 200


def test_proposals_are_coordinator_only_and_rejection_keeps_conflict_visible(wedding, users, db, worker, wall):
    coord, snap = _to_review(db, wedding, users, worker, wall, extra=False)
    pid = snap["pendingApprovals"][0]["proposalId"]
    assert users(OBSERVER).get(f"/events/{wedding}/proposals/{pid}").status_code == 403
    assert users(PHOTO).get(f"/events/{wedding}/proposals/{pid}").status_code == 403
    assert users(PHOTO).post(f"/events/{wedding}/proposals/{pid}/approve",
                             {"baseRevision": 1, "factsVersion": snap["factsVersion"]}).status_code == 403
    job = coord.get(f"/events/{wedding}/jobs/{snap['lastJob']['jobId']}")
    assert job.status_code == 200 and pid in job.json()["proposalIds"]
    assert coord.post(f"/events/{wedding}/proposals/{pid}/reject", {"reason": ""}).status_code == 422
    for p in snap["pendingApprovals"]:
        assert coord.post(f"/events/{wedding}/proposals/{p['proposalId']}/reject",
                          {"reason": "Prefer to ask the couple first"}).status_code == 200
    settle(worker, wall)
    snap = coord.get(f"/events/{wedding}/snapshot").json()
    assert snap["workflow"]["state"] == "CLOSED" and snap["revision"] == 1
    group = next(a for a in snap["activities"] if a["key"] == "group")
    assert group["forecast"]["delayMinutes"] == 30  # the live conflict is still visible


def test_explicit_consent_is_required_for_omitted_or_shortened_work(wedding, users, db, worker, wall):
    coord, snap = _to_review(db, wedding, users, worker, wall, extra=False)
    pid = snap["pendingApprovals"][0]["proposalId"]
    acts = _ids(db, wedding, "activities")
    with psycopg.connect(db) as conn:  # simulate a candidate that shortens the speech
        conn.execute("UPDATE proposals SET payload = jsonb_set(payload, '{requiresConsent}', %s::jsonb) WHERE id = %s",
                     (f'[{{"key": "speech", "ref": "activity:{acts["speech"]}", "kind": "SHORTEN", "minutes": 5}}]',
                      pid))
    r = _approve(coord, wedding, snap, pid)
    assert r.status_code == 422 and r.json()["code"] == "CONSENT_REQUIRED"
    assert _approve(coord, wedding, snap, pid, consents=[f"activity:{acts['speech']}"]).status_code == 200


def test_expired_proposal_cannot_be_approved(wedding, users, db, worker, wall):
    coord, snap = _to_review(db, wedding, users, worker, wall, extra=False)
    _move_run_clock(db, wedding, 3)  # beyond 120 s
    r = _approve(coord, wedding, snap, snap["pendingApprovals"][0]["proposalId"])
    assert r.status_code == 409 and r.json()["code"] == "PROPOSAL_EXPIRED"
    settle(worker, wall)
    assert {p["status"] for p in q(db, "SELECT status FROM proposals WHERE event_id = %s", wedding)} == {"EXPIRED"}
    alerts = q(db, "SELECT kind FROM alerts WHERE event_id = %s AND status = 'OPEN'", wedding)
    assert {"kind": "PROPOSALS_EXPIRED"} in alerts


def test_missing_acknowledgement_escalates_and_ack_resolves(wedding, users, db, worker, wall):
    coord, snap = _to_review(db, wedding, users, worker, wall)
    assert _approve(coord, wedding, snap, snap["pendingApprovals"][0]["proposalId"]).status_code == 200
    settle(worker, wall)
    _move_run_clock(db, wedding, 3)
    settle(worker, wall)
    alerts = q(db, "SELECT ref, params FROM alerts WHERE event_id = %s AND kind = 'ACK_MISSING' AND status = 'OPEN'",
               wedding)
    sent = q(db, "SELECT id FROM notifications WHERE event_id = %s AND status = 'SENT'", wedding)
    assert {a["ref"] for a in alerts} == {str(n["id"]) for n in sent}
    assert all(a["params"]["fallback"] == "manual contact" for a in alerts)
    kitchen = users(KITCHEN)
    n = kitchen.get(f"/events/{wedding}/snapshot").json()["notifications"][0]
    assert kitchen.post(f"/events/{wedding}/notifications/{n['notificationId']}/ack").status_code == 200
    settle(worker, wall)
    open_refs = {a["ref"] for a in q(db, "SELECT ref FROM alerts WHERE event_id = %s AND kind = 'ACK_MISSING'"
                                         " AND status = 'OPEN'", wedding)}
    assert n["notificationId"] not in open_refs


def test_notification_consumer_crash_creates_no_duplicates(wedding, users, db, pool, worker, wall):
    coord, snap = _to_review(db, wedding, users, worker, wall)
    assert _approve(coord, wedding, snap, snap["pendingApprovals"][0]["proposalId"]).status_code == 200
    crashing = Worker(pool, wall=wall)

    class Crash(Exception):
        pass

    def crash(envelope):
        if envelope["type"] == "PlanPublished":
            raise Crash("killed after notifications were committed")

    crashing.dispatcher.before_ack = crash
    with pytest.raises(Crash):
        for _ in range(20):
            crashing.dispatcher.run_once()
    first = q(db, "SELECT count(*) AS n FROM notifications WHERE event_id = %s", wedding)[0]["n"]
    assert first > 0
    wall.advance(seconds=31)
    settle(Worker(pool, wall=wall), wall)
    assert q(db, "SELECT count(*) AS n FROM notifications WHERE event_id = %s", wedding)[0]["n"] == first
    assert q(db, "SELECT state FROM workflows WHERE event_id = %s", wedding)[0]["state"] == "AWAITING_ACK"


def test_rule_change_blocks_and_human_correction_returns_to_review(wedding, users, db, worker, wall):
    """USER_STORIES "Blocked": an explicit rule (group photos 5 minutes before dinner) makes the plan
    infeasible; the blocker names it; a human change to that rule leads back to review."""
    coord, snap = _to_review(db, wedding, users, worker, wall, extra=False)
    acts = _ids(db, wedding, "activities")
    body = {"beforeId": acts["group"], "afterId": acts["dinner"], "lagMinutes": 5,
            "reason": "Guests need five minutes to reach the hall"}
    assert users(PHOTO).put(f"/events/{wedding}/dependencies", body).status_code == 403
    r = coord.put(f"/events/{wedding}/dependencies", body)
    assert r.status_code == 200 and r.json()["previousLagMinutes"] == 0, r.text
    settle(worker, wall)
    snap = coord.get(f"/events/{wedding}/snapshot").json()
    assert snap["workflow"]["state"] == "BLOCKED" and snap["pendingApprovals"] == []
    assert any(a["kind"] == "PLAN_BLOCKED" for a in snap["alerts"])
    job = coord.get(f"/events/{wedding}/jobs/{snap['lastJob']['jobId']}").json()
    assert job["outcome"] == "INFEASIBLE", job
    assert any(e["code"] == "PRECEDENCE" and e["refs"] == ["group", "dinner"] and e["data"]["lagMinutes"] == 5
               for e in job["explanation"]), job["explanation"]
    r = coord.put(f"/events/{wedding}/dependencies", {**body, "lagMinutes": 0, "reason": "Hall is next door"})
    assert r.status_code == 200
    settle(worker, wall)
    snap = coord.get(f"/events/{wedding}/snapshot").json()
    assert snap["workflow"]["state"] == "REVIEW" and snap["pendingApprovals"]
    assert not any(a["kind"] == "PLAN_BLOCKED" for a in snap["alerts"])
    cyclic = coord.put(f"/events/{wedding}/dependencies", {"beforeId": acts["dance"], "afterId": acts["shoot"],
                                                           "lagMinutes": 0, "reason": "test"})
    assert cyclic.status_code == 422 and cyclic.json()["code"] == "CYCLIC_DEPENDENCY"


def test_forward_only_rollback_is_a_new_validated_revision(wedding, users, db, worker, wall):
    coord, snap = _to_review(db, wedding, users, worker, wall, extra=False)
    assert _approve(coord, wedding, snap, snap["pendingApprovals"][0]["proposalId"]).status_code == 200
    settle(worker, wall)
    snap = coord.get(f"/events/{wedding}/snapshot").json()
    # while the shoot still overruns, the old timing is not feasible
    bad = coord.post(f"/events/{wedding}/rollback", {"targetRevision": 1, "baseRevision": 2,
                                                     "factsVersion": snap["factsVersion"]})
    assert bad.status_code == 409 and bad.json()["code"] == "ROLLBACK_INVALID"
    # the photographer corrects the report: the shoot ends now
    shoot = order_ids(db, wedding)["shoot"]
    forecast(users(PHOTO), wedding, shoot, 0)
    settle(worker, wall)
    snap = coord.get(f"/events/{wedding}/snapshot").json()
    r = coord.post(f"/events/{wedding}/rollback", {"targetRevision": 1, "baseRevision": 2,
                                                   "factsVersion": snap["factsVersion"]})
    assert r.status_code == 201, r.text
    snap = coord.get(f"/events/{wedding}/snapshot").json()
    assert snap["revision"] == 2  # nothing changes before approval
    ok = _approve(coord, wedding, snap, r.json()["proposalId"])
    assert ok.status_code == 200 and ok.json()["revision"] == 3
    rev1 = {str(r["activity_id"]): (r["start_at"], r["end_at"]) for r in q(
        db, "SELECT * FROM slots WHERE event_id = %s AND revision = 1", wedding)}
    rev3 = {str(r["activity_id"]): (r["start_at"], r["end_at"]) for r in q(
        db, "SELECT * FROM slots WHERE event_id = %s AND revision = 3", wedding)}
    group = _ids(db, wedding, "activities")["group"]
    assert rev3[group] == rev1[group]
    assert q(db, "SELECT count(*) AS n FROM slots WHERE event_id = %s AND revision = 2", wedding)[0]["n"] > 0


def test_snapshot_shows_the_open_workflow_when_a_frozen_clock_ties_creation_times(wedding, users, db, worker, wall):
    coord, snap = _to_review(db, wedding, users, worker, wall, extra=False)
    assert _approve(coord, wedding, snap, snap["pendingApprovals"][0]["proposalId"]).status_code == 200
    settle(worker, wall)
    with psycopg.connect(db) as conn:  # acknowledgements are not needed for this: close it the way acks would
        conn.execute("UPDATE workflows SET state = 'CLOSED' WHERE event_id = %s", (wedding,))
    forecast(users(PHOTO), wedding, order_ids(db, wedding)["shoot"], 50)
    settle(worker, wall)
    with psycopg.connect(db) as conn:  # a frozen run clock (rehearsal, rate 0) stamps both rows alike
        conn.execute("UPDATE workflows SET created_at = (SELECT min(created_at) FROM workflows WHERE event_id = %s)"
                     " WHERE event_id = %s", (wedding, wedding))
    states = sorted(r["state"] for r in q(db, "SELECT state FROM workflows WHERE event_id = %s", wedding))
    assert len(states) == 2 and "CLOSED" in states
    open_state = next(s for s in states if s != "CLOSED")
    for _ in range(5):
        assert coord.get(f"/events/{wedding}/snapshot").json()["workflow"]["state"] == open_state
