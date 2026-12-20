"""Task 06: rehearsal isolation and the pilot operations used by the runbook."""

import pytest

from tests.integration.conftest import COORD, KITCHEN, PHOTO, order_ids, settle
from tests.integration.test_messaging import forecast, q

pytestmark = pytest.mark.db


def _counts(db, event_id):
    row = q(db, "SELECT current_revision, facts_version, last_seq FROM events WHERE id = %s", event_id)[0]
    notes = q(db, "SELECT count(*) AS n FROM notifications WHERE event_id = %s", event_id)[0]["n"]
    return dict(row) | {"notifications": notes}


def test_rehearsal_is_an_isolated_copy(wedding, users, db, worker, wall):
    coord = users(COORD)
    before = _counts(db, wedding)
    r = coord.post(f"/events/{wedding}/rehearsals")
    assert r.status_code == 201, r.text
    rehearsal = r.json()["eventId"]
    assert rehearsal != wedding

    snap = coord.get(f"/events/{rehearsal}/snapshot").json()
    original = coord.get(f"/events/{wedding}/snapshot").json()
    assert snap["mode"] == "rehearsal" and snap["clock"]["mode"] == "simulated"
    assert sorted(a["key"] for a in snap["activities"]) == sorted(a["key"] for a in original["activities"])
    assert {a["activityId"] for a in snap["activities"]}.isdisjoint(a["activityId"] for a in original["activities"])

    # only the coordinator who started it is a member: contributors cannot see or touch it
    for email in (PHOTO, KITCHEN):
        assert users(email).get(f"/events/{rehearsal}/snapshot").status_code in (403, 404)
    members = coord.get(f"/events/{rehearsal}/members").json()
    assert [m["role"] for m in members] == ["coordinator"]

    # a full replan cycle in the rehearsal changes nothing in the original and notifies nobody
    if snap["runStatus"] != "live":
        assert coord.post(f"/events/{rehearsal}/go-live").status_code == 200
    assert coord.post(f"/events/{rehearsal}/clock", {"simulatedNow": "2027-06-12T16:45", "rate": 0}).status_code == 200
    assert forecast(coord, rehearsal, order_ids(db, rehearsal)["shoot"], 45).status_code == 202
    settle(worker, wall)
    snap = coord.get(f"/events/{rehearsal}/snapshot").json()
    assert snap["workflow"]["state"] == "REVIEW", snap["workflow"]
    approve = coord.post(f"/events/{rehearsal}/proposals/{snap['pendingApprovals'][0]['proposalId']}/approve",
                         {"baseRevision": snap["revision"], "factsVersion": snap["factsVersion"], "consents": []})
    assert approve.status_code == 200, approve.text
    settle(worker, wall)

    assert _counts(db, rehearsal)["current_revision"] == 2
    assert _counts(db, rehearsal)["notifications"] == 0  # no contributor is a member of a rehearsal
    assert _counts(db, wedding) == before
    assert coord.get(f"/events/{wedding}/snapshot").json()["workflow"] == original["workflow"]


def test_rehearsal_and_operations_are_coordinator_only(wedding, users, db):
    photo = users(PHOTO)
    assert photo.post(f"/events/{wedding}/rehearsals").status_code == 403
    assert photo.post(f"/events/{wedding}/dispatch", {"paused": True}).status_code == 403
    assert photo.get(f"/events/{wedding}/messages").status_code == 403
    assert photo.post(f"/events/{wedding}/clock", {"simulatedNow": "2027-06-12T16:45", "rate": 0}).status_code == 403
    assert q(db, "SELECT dispatch_paused FROM events WHERE id = %s", wedding)[0]["dispatch_paused"] is False
