"""Task 02: sessions, membership checks, invitations, editor, transitions, locks and audit."""

import threading

import psycopg
import pytest

from tests.conftest import TEST_PASSWORD
from tests.integration.api import small_plan
from tests.integration.conftest import BESTMAN, COORD, OBSERVER, PHOTO, make_user, order_ids

pytestmark = pytest.mark.db


def test_login_logout_and_session(wedding, users):
    anon = users()
    r = anon.client.post("/api/v1/session", json={"email": COORD, "password": "wrong-password"})
    assert r.status_code == 401 and r.json()["code"] == "INVALID_CREDENTIALS"
    assert set(r.json()) == {"code", "message", "fields", "correlationId"}
    coord = users(COORD)
    me = coord.get("/session").json()
    assert me["memberships"][0]["role"] == "coordinator"
    cookie = coord.client.cookies.get("ef_session")
    assert cookie and "ef_session" in coord.client.cookies
    r = coord.client.delete("/api/v1/session", headers={"X-CSRF-Token": coord.csrf})
    assert r.status_code == 204
    coord.client.cookies.set("ef_session", cookie)
    assert coord.get("/session").status_code == 401  # revoked server-side


def test_session_cookie_flags(wedding, users):
    r = users().client.post("/api/v1/session", json={"email": COORD, "password": TEST_PASSWORD})
    header = "; ".join(v for k, v in r.headers.multi_items() if k == "set-cookie" and v.startswith("ef_session"))
    assert "HttpOnly" in header and "SameSite=lax" in header and "Path=/" in header


def test_csrf_origin_and_idempotency_key_required(wedding, users, db):
    coord = users(COORD)
    oid = order_ids(db, wedding)["shoot"]
    body = {"orderVersion": oid["version"], "remainingMinutes": 45}
    path = f"/events/{wedding}/orders/{oid['id']}/forecast"
    assert coord.post(path, body, csrf=False).json()["code"] == "CSRF_FAILED"
    r = coord.post(path, body, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["code"] == "ORIGIN_REJECTED"
    r = coord.client.post(f"/api/v1{path}", json=body, headers={"X-CSRF-Token": coord.csrf})
    assert r.status_code == 422 and r.json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_non_member_and_cross_event_ids_get_404(wedding, users, db):
    outsider_email = "outsider@eventflow.test"
    make_user(db, outsider_email)
    outsider = users(outsider_email)
    oid = order_ids(db, wedding)["shoot"]
    r = outsider.post(f"/events/{wedding}/orders/{oid['id']}/forecast", {"orderVersion": 1, "remainingMinutes": 5})
    assert r.status_code == 404
    # own event, foreign order id
    created = outsider.post("/events", {"plan": small_plan()})
    own = created.json()["eventId"]
    r = outsider.post(f"/events/{own}/orders/{oid['id']}/forecast", {"orderVersion": 1, "remainingMinutes": 5})
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def test_contributor_cannot_mutate_other_orders_and_observer_cannot_write(wedding, users, db):
    orders = order_ids(db, wedding)
    bestman = users(BESTMAN)
    r = bestman.post(f"/events/{wedding}/orders/{orders['shoot']['id']}/forecast",
                     {"orderVersion": orders["shoot"]["version"], "remainingMinutes": 5})
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"
    observer = users(OBSERVER)
    r = observer.post(f"/events/{wedding}/orders/{orders['shoot']['id']}/complete",
                      {"orderVersion": orders["shoot"]["version"]})
    assert r.status_code == 403
    r = bestman.post(f"/events/{wedding}/invitations", {"role": "observer", "displayName": "X"})
    assert r.status_code == 403


def test_forecast_is_idempotent_and_keeps_order_active(wedding, users, db):
    photo = users(PHOTO)
    shoot = order_ids(db, wedding)["shoot"]
    body = {"orderVersion": shoot["version"], "remainingMinutes": 45}
    path = f"/events/{wedding}/orders/{shoot['id']}/forecast"
    first = photo.post(path, body, key="forecast-key-1")
    assert first.status_code == 202
    second = photo.post(path, body, key="forecast-key-1")
    assert second.status_code == 202 and second.json() == first.json()
    assert second.headers.get("idempotent-replayed") == "true"
    assert first.json()["forecastEnd"] == "2027-06-12T15:30:00Z"  # 17:30 local
    with psycopg.connect(db) as conn:
        facts = conn.execute("SELECT count(*) FROM facts WHERE event_id = %s AND type = 'ForecastUpdated'",
                             (wedding,)).fetchone()[0]
        state = conn.execute("SELECT state FROM orders WHERE id = %s", (shoot["id"],)).fetchone()[0]
    assert facts == 1 and state == "ACTIVE"
    reuse = photo.post(path, {**body, "remainingMinutes": 50}, key="forecast-key-1")
    assert reuse.status_code == 409 and reuse.json()["code"] == "IDEMPOTENCY_KEY_REUSED"
    stale = photo.post(path, body)  # orderVersion is outdated now
    assert stale.status_code == 409 and stale.json()["code"] == "ORDER_VERSION_CONFLICT"


def test_completion_requires_start(wedding, users, db):
    coord = users(COORD)
    group = order_ids(db, wedding)["group"]
    r = coord.post(f"/events/{wedding}/orders/{group['id']}/complete", {"orderVersion": group["version"]})
    assert r.status_code == 409 and r.json()["code"] == "ORDER_NOT_STARTED"


def test_start_requires_ready_order(wedding, users, db):
    coord = users(COORD)
    group = order_ids(db, wedding)["group"]
    r = coord.post(f"/events/{wedding}/orders/{group['id']}/start", {"orderVersion": group["version"]})
    assert r.status_code == 409 and r.json()["code"] == "ORDER_NOT_READY"


def _event_with_two_orders(users, db):
    make_user(db, "lead@eventflow.test")
    lead = users("lead@eventflow.test")
    event_id = lead.post("/events", {"plan": small_plan()}).json()["eventId"]
    assert lead.post(f"/events/{event_id}/go-live").status_code == 200
    return lead, event_id


def test_concurrent_starts_cannot_both_reserve_the_same_person(users, db):
    lead, event_id = _event_with_two_orders(users, db)
    orders = order_ids(db, event_id)
    assert orders["a"]["state"] == orders["b"]["state"] == "READY"
    second = users("lead@eventflow.test")
    barrier = threading.Barrier(2)
    results = {}

    def go(api, key):
        barrier.wait()
        results[key] = api.post(f"/events/{event_id}/orders/{orders[key]['id']}/start",
                                {"orderVersion": orders[key]["version"]})

    threads = [threading.Thread(target=go, args=(lead, "a")), threading.Thread(target=go, args=(second, "b"))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    codes = sorted(r.status_code for r in results.values())
    assert codes == [200, 409]
    loser = next(r for r in results.values() if r.status_code == 409)
    assert loser.json()["code"] == "RESOURCE_BUSY" and loser.json()["resources"] == ["pat"]
    with psycopg.connect(db) as conn:
        open_locks = conn.execute("SELECT count(*) FROM allocations WHERE event_id = %s AND released_at IS NULL",
                                  (event_id,)).fetchone()[0]
    assert open_locks == 1


def test_start_window_and_completion_release_locks(users, db, wall):
    lead, event_id = _event_with_two_orders(users, db)
    orders = order_ids(db, event_id)
    lead.post(f"/events/{event_id}/clock", {"simulatedNow": "2027-06-12T09:30", "rate": 0})
    r = lead.post(f"/events/{event_id}/orders/{orders['a']['id']}/start", {"orderVersion": orders["a"]["version"]})
    assert r.status_code == 409 and r.json()["code"] == "START_WINDOW_NOT_OPEN"
    lead.post(f"/events/{event_id}/clock", {"simulatedNow": "2027-06-12T10:00", "rate": 0})
    started = lead.post(f"/events/{event_id}/orders/{orders['a']['id']}/start",
                        {"orderVersion": orders["a"]["version"]})
    assert started.status_code == 200 and started.json()["actualStart"] == "2027-06-12T08:00:00Z"
    done = lead.post(f"/events/{event_id}/orders/{orders['a']['id']}/complete",
                     {"orderVersion": started.json()["orderVersion"]})
    assert done.status_code == 200 and done.json()["state"] == "DONE"
    r = lead.post(f"/events/{event_id}/orders/{orders['b']['id']}/start", {"orderVersion": orders["b"]["version"]})
    assert r.status_code == 200


def test_travel_time_between_zones_is_enforced_at_start(users, db):
    make_user(db, "lead@eventflow.test")
    lead = users("lead@eventflow.test")
    plan = small_plan(
        resources=[{"key": "pat", "name": "Pat", "capacity": 1, "mobile": True}],
        transfers=[{"resource": "pat", "fromZone": "hall", "toZone": "garden", "minutes": 10}],
        activities=[{"key": "a", "title": "A", "start": "2027-06-12T10:00", "minutes": 30, "zone": "hall",
                     "resources": [{"key": "pat"}]},
                    {"key": "b", "title": "B", "start": "2027-06-12T10:40", "minutes": 30, "zone": "garden",
                     "resources": [{"key": "pat"}]}],
        simulated_now="2027-06-12T10:00")
    event_id = lead.post("/events", {"plan": plan}).json()["eventId"]
    lead.post(f"/events/{event_id}/go-live")
    o = order_ids(db, event_id)
    a = lead.post(f"/events/{event_id}/orders/{o['a']['id']}/start", {"orderVersion": o["a"]["version"]}).json()
    lead.post(f"/events/{event_id}/clock", {"simulatedNow": "2027-06-12T10:30", "rate": 0})
    lead.post(f"/events/{event_id}/orders/{o['a']['id']}/complete", {"orderVersion": a["orderVersion"]})
    r = lead.post(f"/events/{event_id}/orders/{o['b']['id']}/start", {"orderVersion": o["b"]["version"]})
    assert r.status_code == 409 and r.json()["code"] == "TRAVEL_TIME_PENDING"
    lead.post(f"/events/{event_id}/clock", {"simulatedNow": "2027-06-12T10:40", "rate": 0})
    r = lead.post(f"/events/{event_id}/orders/{o['b']['id']}/start", {"orderVersion": o["b"]["version"]})
    assert r.status_code == 200


def test_invitations_are_one_use_and_expire(wedding, users, db, wall):
    coord = users(COORD)
    with psycopg.connect(db) as conn:
        dj = conn.execute("SELECT id FROM resources WHERE event_id = %s AND key = 'dj'", (wedding,)).fetchone()[0]
    r = coord.post(f"/events/{wedding}/invitations", {"role": "contributor", "displayName": "Second DJ",
                                                      "resourceId": str(dj)})
    assert r.status_code == 201
    token = r.json()["token"]
    guest = users()
    ok = guest.client.post("/api/v1/invitations/accept", json={"token": token})
    assert ok.status_code == 200 and ok.json()["memberships"][0]["role"] == "contributor"
    again = users().client.post("/api/v1/invitations/accept", json={"token": token})
    assert again.status_code == 410 and again.json()["code"] == "INVITATION_INVALID"
    late = coord.post(f"/events/{wedding}/invitations", {"role": "observer", "displayName": "Late"}).json()["token"]
    wall.advance(hours=73)
    assert users().client.post("/api/v1/invitations/accept", json={"token": late}).status_code == 410
    with psycopg.connect(db) as conn:
        stored = conn.execute("SELECT count(*) FROM invitations WHERE token_hash = %s", (token.encode(),)).fetchone()[0]
    assert stored == 0  # only hashes are stored


def test_activity_editor_only_before_go_live(users, db):
    make_user(db, "planner@eventflow.test")
    planner = users("planner@eventflow.test")
    event_id = planner.post("/events", {"plan": small_plan(simulated_now=None)}).json()["eventId"]
    with psycopg.connect(db) as conn:
        pat = conn.execute("SELECT id FROM resources WHERE event_id = %s", (event_id,)).fetchone()[0]
        a = conn.execute("SELECT id FROM activities WHERE event_id = %s AND key = 'a'", (event_id,)).fetchone()[0]
    created = planner.post(f"/events/{event_id}/activities", {
        "key": "c", "title": "Sound check", "start": "2027-06-12T11:00", "minutes": 20,
        "resources": [{"resourceId": str(pat)}], "after": [{"activityId": str(a)}]})
    assert created.status_code == 201
    assert {v["code"] for v in created.json()["violations"]} == {"CAPACITY"}  # a and b overlap in the draft
    c = created.json()["activityId"]
    cyc = planner.put(f"/events/{event_id}/activities/{a}", {
        "title": "Setup A", "start": "2027-06-12T10:00", "minutes": 30, "after": [{"activityId": c}]})
    assert cyc.status_code == 422 and cyc.json()["code"] == "CYCLIC_DEPENDENCY"
    ambiguous = planner.post(f"/events/{event_id}/activities", {"title": "X", "start": "2027-10-31T02:30",
                                                                "minutes": 10})
    assert ambiguous.status_code == 422
    planner.post(f"/events/{event_id}/go-live")
    frozen = planner.put(f"/events/{event_id}/activities/{a}", {"title": "Changed", "start": "2027-06-12T10:00",
                                                                "minutes": 30})
    assert frozen.status_code == 409 and frozen.json()["code"] == "BASELINE_FROZEN"


def test_cancel_requires_approval_and_successor_review(wedding, users, db):
    coord = users(COORD)
    o = order_ids(db, wedding)
    path = f"/events/{wedding}/orders/{o['game']['id']}/cancel"
    r = coord.post(path, {"orderVersion": o["game"]["version"], "reason": "rain"})
    assert r.status_code == 422 and r.json()["code"] == "APPROVAL_REQUIRED"
    r = coord.post(path, {"orderVersion": o["game"]["version"], "reason": "rain", "approve": True})
    assert r.status_code == 409 and r.json()["successors"][0]["key"] == "cake"
    r = coord.post(path, {"orderVersion": o["game"]["version"], "reason": "rain", "approve": True,
                          "reviewedSuccessors": [o["cake"]["id"]]})
    assert r.status_code == 200 and r.json()["state"] == "CANCELLED"
    # active work can never be cancelled
    r = coord.post(f"/events/{wedding}/orders/{o['shoot']['id']}/cancel",
                   {"orderVersion": o["shoot"]["version"], "reason": "x", "approve": True})
    assert r.status_code == 409


def test_hold_and_resume(wedding, users, db):
    coord = users(COORD)
    o = order_ids(db, wedding)["cake"]
    held = coord.post(f"/events/{wedding}/orders/{o['id']}/hold", {"orderVersion": o["version"], "reason": "wait"})
    assert held.json()["state"] == "HOLD"
    resumed = coord.post(f"/events/{wedding}/orders/{o['id']}/resume", {"orderVersion": held.json()["orderVersion"]})
    assert resumed.json()["state"] == "PLANNED"  # readiness evaluated again: predecessors pending


def test_audit_trail_records_actions(wedding, users, db):
    photo = users(PHOTO)
    shoot = order_ids(db, wedding)["shoot"]
    photo.post(f"/events/{wedding}/orders/{shoot['id']}/forecast", {"orderVersion": shoot["version"],
                                                                    "remainingMinutes": 45})
    with psycopg.connect(db) as conn:
        actions = [r[0] for r in conn.execute("SELECT action FROM audit WHERE event_id = %s ORDER BY id", (wedding,))]
    assert "event.created" in actions and "order.forecast" in actions
