"""Activity and resource editor for the planning phase.

Before go-live the baseline (revision 1) is a draft and is edited in place. After go-live the baseline is
immutable and changes go through requests, the solver and an approved proposal.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

import psycopg

from eventflow_domain.model import EdgeSpec, Schedule, Slot, find_cycle
from eventflow_domain.timeutil import TimeInputError, iso_utc, parse_instant
from eventflow_domain.validator import validate
from eventflow_store.db import Row
from eventflow_store.facts import append_fact, audit, lock_event
from eventflow_store.problem import load_state, to_problem

from ..errors import conflict, invalid, not_found


def _planning_run(conn: psycopg.Connection[Row], event_id: uuid.UUID) -> Row:
    run = conn.execute("SELECT * FROM runs WHERE event_id = %s AND status <> 'closed'", (event_id,)).fetchone()
    if run is None:
        raise not_found("Run")
    if run["status"] != "planning":
        raise conflict("BASELINE_FROZEN", "The baseline is immutable after go-live; submit a request instead")
    return run


def _time(event: Row, value: str, field: str) -> datetime:
    try:
        instant = parse_instant(value, event["timezone"])
    except TimeInputError as exc:
        raise invalid(exc.code, str(exc), {field: exc.code}) from exc
    return instant


def plan_violations(conn: psycopg.Connection[Row], event_id: uuid.UUID) -> list[dict[str, Any]]:
    """Validate the draft baseline with the independent validator (as if nothing has started)."""
    state = load_state(conn, event_id)
    problem, _ = to_problem(state)
    problem = replace(problem, now=0)
    slots = {a.key: Slot(a.published_start, a.published_end) for a in problem.activities
             if a.published_start is not None and a.published_end is not None}
    return [{"code": v.code, "refs": list(v.refs), "detail": v.detail} for v in validate(problem, Schedule(slots))]


def upsert_resource(conn: psycopg.Connection[Row], event_id: uuid.UUID, actor_id: uuid.UUID, body: dict[str, Any],
                    now: datetime) -> dict[str, Any]:
    lock_event(conn, event_id)
    _planning_run(conn, event_id)
    rid = uuid.uuid4()
    row = conn.execute(
        "INSERT INTO resources (id, event_id, key, name, kind, capacity, mobile) VALUES (%s,%s,%s,%s,%s,%s,%s)"
        " ON CONFLICT (event_id, key) DO UPDATE SET name = EXCLUDED.name, kind = EXCLUDED.kind,"
        " capacity = EXCLUDED.capacity, mobile = EXCLUDED.mobile RETURNING *",
        (rid, event_id, body["key"], body["name"], body["kind"], body["capacity"], body["mobile"])).fetchone()
    assert row is not None
    audit(conn, event_id=event_id, actor_id=actor_id, action="resource.upsert", entity="resource",
          entity_id=row["id"], data={"key": body["key"]}, at=now)
    return {"id": str(row["id"]), "key": row["key"], "name": row["name"], "kind": row["kind"],
            "capacity": row["capacity"], "mobile": row["mobile"]}


def save_activity(conn: psycopg.Connection[Row], event_id: uuid.UUID, actor_id: uuid.UUID, body: dict[str, Any],
                  activity_id: uuid.UUID | None, now: datetime) -> dict[str, Any]:
    event = lock_event(conn, event_id)
    run = _planning_run(conn, event_id)
    start = _time(event, body["start"], "start")
    minutes, min_minutes = body["minutes"], body.get("minMinutes") or body["minutes"]
    if min_minutes > minutes:
        raise invalid("INVALID_INPUT", "minMinutes must not exceed minutes", {"minMinutes": "<= minutes"})
    end = start + timedelta(minutes=minutes)
    if start < event["window_start"] or end > event["window_end"]:
        raise invalid("OUTSIDE_WINDOW", "Activity must lie within the event window", {"start": "outside window"})

    resources = {r["id"]: r for r in conn.execute("SELECT * FROM resources WHERE event_id = %s", (event_id,))}
    for i, d in enumerate(body.get("resources", [])):
        res = resources.get(uuid.UUID(str(d["resourceId"])))
        if res is None:
            raise invalid("INVALID_INPUT", "Unknown resource", {f"resources[{i}].resourceId": "unknown"})
        if d.get("units", 1) > res["capacity"]:
            raise invalid("INVALID_INPUT", "Units exceed capacity", {f"resources[{i}].units": "exceeds capacity"})
    acts = {r["id"]: r for r in conn.execute("SELECT id, key FROM activities WHERE event_id = %s AND run_id = %s",
                                             (event_id, run["id"]))}
    preds = [uuid.UUID(str(p["activityId"])) for p in body.get("after", [])]
    for i, p in enumerate(preds):
        if p not in acts:
            raise invalid("INVALID_INPUT", "Unknown predecessor", {f"after[{i}].activityId": "unknown"})

    fixed = start if body.get("fixed") else None
    if activity_id is None:
        activity_id = uuid.uuid4()
        key = body.get("key") or f"a{activity_id.hex[:6]}"
        if any(a["key"] == key for a in acts.values()):
            raise invalid("INVALID_INPUT", "Duplicate activity key", {"key": "duplicate"})
        conn.execute("INSERT INTO activities (id, event_id, run_id, key, title, zone, notes, fixed_start, min_minutes,"
                     " planned_minutes, optional) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                     (activity_id, event_id, run["id"], key, body["title"], body.get("zone"), body.get("notes", ""),
                      fixed, min_minutes, minutes, body.get("optional", False)))
        conn.execute("INSERT INTO orders (id, event_id, run_id, activity_id, state) VALUES (%s,%s,%s,%s,'PLANNED')",
                     (uuid.uuid4(), event_id, run["id"], activity_id))
        acts[activity_id] = {"id": activity_id, "key": key}
        action = "activity.create"
    else:
        if activity_id not in acts:
            raise not_found("Activity")
        conn.execute("UPDATE activities SET title = %s, zone = %s, notes = %s, fixed_start = %s, min_minutes = %s,"
                     " planned_minutes = %s, optional = %s WHERE event_id = %s AND id = %s",
                     (body["title"], body.get("zone"), body.get("notes", ""), fixed, min_minutes, minutes,
                      body.get("optional", False), event_id, activity_id))
        conn.execute("DELETE FROM demands WHERE event_id = %s AND activity_id = %s", (event_id, activity_id))
        conn.execute("DELETE FROM edges WHERE event_id = %s AND after_id = %s", (event_id, activity_id))
        action = "activity.update"
    for d in body.get("resources", []):
        conn.execute("INSERT INTO demands (event_id, activity_id, resource_id, units) VALUES (%s,%s,%s,%s)",
                     (event_id, activity_id, uuid.UUID(str(d["resourceId"])), d.get("units", 1)))
    for p, raw in zip(preds, body.get("after", []), strict=True):
        if p == activity_id:
            raise invalid("CYCLIC_DEPENDENCY", "An activity cannot follow itself", {"after": "self reference"})
        conn.execute("INSERT INTO edges (event_id, before_id, after_id, lag_minutes) VALUES (%s,%s,%s,%s)",
                     (event_id, p, activity_id, raw.get("lagMinutes", 0)))
    edges = [EdgeSpec(acts[e["before_id"]]["key"], acts[e["after_id"]]["key"])
             for e in conn.execute("SELECT before_id, after_id FROM edges WHERE event_id = %s", (event_id,))]
    cycle = find_cycle([a["key"] for a in acts.values()], edges)
    if cycle:
        raise invalid("CYCLIC_DEPENDENCY", "Dependencies would form a cycle: " + " -> ".join(cycle),
                      {"after": "cycle"})
    conn.execute("INSERT INTO slots (event_id, revision, activity_id, start_at, end_at) VALUES (%s,1,%s,%s,%s)"
                 " ON CONFLICT (event_id, revision, activity_id) DO UPDATE SET start_at = EXCLUDED.start_at,"
                 " end_at = EXCLUDED.end_at", (event_id, activity_id, start, end))
    append_fact(conn, event_id=event_id, run_id=run["id"], type="PlanEdited",
                payload={"activityId": str(activity_id), "action": action}, occurred_at=now, actor_id=actor_id)
    audit(conn, event_id=event_id, actor_id=actor_id, action=action, entity="activity", entity_id=activity_id,
          data={"title": body["title"], "start": iso_utc(start), "minutes": minutes}, at=now)
    return {"activityId": str(activity_id), "key": acts[activity_id]["key"],
            "violations": plan_violations(conn, event_id)}
