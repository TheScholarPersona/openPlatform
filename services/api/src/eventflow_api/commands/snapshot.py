"""Role-filtered snapshot: revision, facts version, sequence, three timelines, actuals, alerts, approvals.

Observers get a redacted published schedule only (no notes, requests, proposals, alerts or contacts).
Contributors see the published schedule, their own assignments, requests and instructions.
Coordinators see everything including pending approvals and workflow state.
"""

from __future__ import annotations

import uuid
from typing import Any

import psycopg

from eventflow_domain.projection import project
from eventflow_domain.timeutil import iso_utc
from eventflow_store.clock import WallClock
from eventflow_store.db import Row
from eventflow_store.problem import load_state, request_key, to_problem
from eventflow_store.workflow import OPEN_STATES

from ..context import Membership


def build(conn: psycopg.Connection[Row], event_id: uuid.UUID, member: Membership, wall: WallClock) -> dict[str, Any]:
    conn.rollback()  # the snapshot gets its own consistent read-only transaction
    with conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        return _build(conn, event_id, member, wall)


def _build(conn: psycopg.Connection[Row], event_id: uuid.UUID, member: Membership, wall: WallClock) -> dict[str, Any]:
    state = load_state(conn, event_id, wall)
    role = member.role
    coordinator = role == "coordinator"
    observer = role == "observer"
    event, run = state.event, state.run
    pending_ids = list(state.requests)
    problem, _mapping = to_problem(state, pending_ids)
    projection = {p.key: p for p in project(problem)}

    def at(minutes: int | None) -> str | None:
        return None if minutes is None else iso_utc(state.instant(minutes))

    res_by_id = state.resources
    demands: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for d in state.demands:
        r = res_by_id[d["resource_id"]]
        demands.setdefault(d["activity_id"], []).append({"resourceId": str(r["id"]), "key": r["key"],
                                                         "name": r["name"], "units": d["units"]})
    preds: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for e in state.edges:
        preds.setdefault(e["after_id"], []).append({"activityId": str(e["before_id"]),
                                                    "key": state.key_of(e["before_id"]), "lag": e["lag_minutes"]})

    activities = []
    for aid, a in state.activities.items():
        order = state.orders.get(aid)
        if order is None:
            continue
        mine = member.resource_id is not None and any(d["resourceId"] == str(member.resource_id)
                                                      for d in demands.get(aid, []))
        slot, base = state.slots.get(aid), state.baseline.get(aid)
        if observer and slot is None:
            continue
        p = projection.get(a["key"])
        item: dict[str, Any] = {
            "activityId": str(aid), "orderId": str(order["id"]), "key": a["key"], "title": a["title"],
            "zone": a["zone"], "fixed": a["fixed_start"] is not None, "minutes": a["planned_minutes"],
            "state": order["state"],
            "published": {"start": iso_utc(slot["start_at"]), "end": iso_utc(slot["end_at"])} if slot else None,
            "resources": [{k: v for k, v in d.items() if k != "units" or not observer} for d in demands.get(aid, [])],
            "predecessors": sorted(preds.get(aid, []), key=lambda x: x["key"]),
            "assignedToMe": mine,
        }
        if not observer:
            item.update({
                "orderVersion": order["row_version"],
                "minMinutes": a["min_minutes"],
                "optional": a["optional"],
                "baseline": {"start": iso_utc(base["start_at"]), "end": iso_utc(base["end_at"])} if base else None,
                "actual": {"start": iso_utc(order["actual_start"]), "end": iso_utc(order["actual_end"])},
                "forecastEnd": iso_utc(order["forecast_end"]),
                "forecast": {"start": at(p.start), "end": at(p.end), "delayMinutes": p.delay,
                             "fixedAtRisk": p.fixed_at_risk} if p else None,
                "holdReason": order["hold_reason"],
            })
        if coordinator:
            item["notes"] = a["notes"]
        activities.append(item)
    activities.sort(key=lambda x: ((x.get("published") or {}).get("start") or "9999", x["key"]))

    now = state.now
    upcoming_fixed = sorted(a["fixed_start"] for a in state.activities.values()
                             if a["fixed_start"] is not None and a["fixed_start"] >= now
                             and state.orders.get(a["id"], {}).get("state") not in ("DONE", "CANCELLED", "ACTIVE"))
    snapshot: dict[str, Any] = {
        "eventId": str(event_id), "name": event["name"], "timezone": event["timezone"], "mode": event["mode"],
        "role": role, "runId": str(run["id"]), "runStatus": run["status"],
        "dispatchPaused": bool(event["dispatch_paused"]),
        "clock": {"mode": run["clock_mode"], "rate": int(run["clock_rate"]), "now": iso_utc(now)},
        "serverTime": iso_utc(wall()),
        "revision": event["current_revision"], "factsVersion": event["facts_version"], "sequence": event["last_seq"],
        "window": {"start": iso_utc(event["window_start"]), "end": iso_utc(event["window_end"])},
        "nextFixedStart": iso_utc(upcoming_fixed[0]) if upcoming_fixed else None,
        "activities": activities,
        "resources": [{"id": str(r["id"]), "key": r["key"], "name": r["name"], "kind": r["kind"],
                       "capacity": r["capacity"], "mobile": r["mobile"]} for r in res_by_id.values()],
        "myResourceId": str(member.resource_id) if member.resource_id else None,
    }
    if observer:
        return snapshot

    snapshot["requests"] = [
        {"requestId": str(rid), "key": request_key(rid), "status": r["status"], "payload": r["payload"],
         "requestedBy": str(r["requested_by"]), "createdAt": iso_utc(r["created_at"]),
         "forecast": ({"start": at(projection[request_key(rid)].start), "end": at(projection[request_key(rid)].end)}
                      if request_key(rid) in projection else None)}
        for rid, r in state.requests.items() if coordinator or r["requested_by"] == member.user_id]
    snapshot["alerts"] = [
        {"id": str(r["id"]), "kind": r["kind"], "ref": r["ref"], "severity": r["severity"], "params": r["params"],
         "createdAt": iso_utc(r["created_at"])}
        for r in conn.execute("SELECT * FROM alerts WHERE event_id = %s AND status = 'OPEN' ORDER BY created_at",
                              (event_id,))]
    snapshot["notifications"] = [_notification(r) for r in conn.execute(
        "SELECT n.*, a.key, a.title FROM notifications n JOIN orders o ON o.id = n.order_id JOIN activities a"
        " ON a.id = o.activity_id WHERE n.event_id = %s AND n.recipient_id = %s AND n.status <> 'SUPERSEDED'"
        " ORDER BY n.revision DESC, n.new_start", (event_id, member.user_id))]
    if coordinator:
        snapshot["pendingApprovals"] = [_proposal_summary(r) for r in conn.execute(
            "SELECT * FROM proposals WHERE event_id = %s AND run_id = %s AND status = 'READY' ORDER BY created_at,"
            " rank", (event_id, run["id"]))]
        # created_at follows the run clock, which may be frozen: the open workflow (at most one) wins ties
        wf = conn.execute("SELECT id, state, version, context, updated_at FROM workflows WHERE event_id = %s"
                          " AND run_id = %s ORDER BY state = ANY(%s) DESC, created_at DESC LIMIT 1",
                          (event_id, run["id"], list(OPEN_STATES))).fetchone()
        snapshot["workflow"] = ({"id": str(wf["id"]), "state": wf["state"], "version": wf["version"],
                                 "updatedAt": iso_utc(wf["updated_at"])} if wf else None)
        # created_at follows the run clock (may be frozen); finished_at (wall clock) breaks ties, open jobs first
        job = conn.execute("SELECT id, status, outcome, result, created_at FROM jobs WHERE event_id = %s"
                           " AND run_id = %s ORDER BY created_at DESC, finished_at DESC NULLS FIRST LIMIT 1",
                           (event_id, run["id"])).fetchone()
        snapshot["lastJob"] = ({"jobId": str(job["id"]), "status": job["status"], "outcome": job["outcome"],
                                "explanation": (job["result"] or {}).get("explanation")} if job else None)
        snapshot["acknowledgements"] = [
            {"notificationId": str(r["id"]), "recipient": r["display_name"], "key": r["key"], "status": r["status"],
             "revision": r["revision"], "escalated": r["escalated_at"] is not None}
            for r in conn.execute(
                "SELECT n.id, n.status, n.revision, n.escalated_at, u.display_name, a.key FROM notifications n"
                " JOIN users u ON u.id = n.recipient_id JOIN orders o ON o.id = n.order_id JOIN activities a"
                " ON a.id = o.activity_id WHERE n.event_id = %s AND n.revision = %s ORDER BY a.key, u.display_name",
                (event_id, event["current_revision"]))]
    return snapshot


def _notification(r: Row) -> dict[str, Any]:
    return {"notificationId": str(r["id"]), "revision": r["revision"], "orderId": str(r["order_id"]), "key": r["key"],
            "title": r["title"], "status": r["status"],
            "old": {"start": iso_utc(r["old_start"]), "end": iso_utc(r["old_end"])},
            "new": {"start": iso_utc(r["new_start"]), "end": iso_utc(r["new_end"])},
            "sentAt": iso_utc(r["sent_at"]), "acknowledgedAt": iso_utc(r["acked_at"])}


def _proposal_summary(r: Row) -> dict[str, Any]:
    payload = r["payload"]
    return {"proposalId": str(r["id"]), "rank": r["rank"], "baseRevision": r["base_revision"],
            "factsVersion": r["facts_version"], "expiresAt": iso_utc(r["expires_at"]),
            "headline": payload.get("headline"), "optimal": payload.get("optimal"),
            "changes": len(payload.get("changes", []))}

