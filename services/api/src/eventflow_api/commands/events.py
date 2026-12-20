"""Event creation (blank, plan import, rehearsal copy), export and run control."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timedelta
from typing import Any

import psycopg

from eventflow_domain.model import Demand, EdgeSpec, TransferSpec
from eventflow_domain.plan_format import ActiveFact, DoneFact, PlanActivity, PlanDocument, PlanResource
from eventflow_domain.timeutil import local_text
from eventflow_store.db import Row
from eventflow_store.execution import evaluate_readiness
from eventflow_store.facts import append_fact, audit, lock_event
from eventflow_store.problem import load_state

WORKFLOW_VERSION = "replan@1"


def create_event(conn: psycopg.Connection[Row], plan: PlanDocument, *, actor_id: uuid.UUID, wall_now: datetime,
                 mode: str = "live", org_id: uuid.UUID | None = None, go_live: bool | None = None,
                 source_event_id: uuid.UUID | None = None) -> uuid.UUID:
    """Create event, run, resources, activities, orders and the baseline (revision 1).

    The creator becomes coordinator. Execution facts in the plan (active/done work) imply a live run.
    A plan with ``simulated_now`` gets a simulated run clock anchored at the current wall time.
    """
    event_id = uuid.uuid4()
    run_id = uuid.uuid4()
    org_id = org_id or actor_id
    conn.execute(
        "INSERT INTO events (id, org_id, name, timezone, window_start, window_end, mode, source_event_id, created_by)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (event_id, org_id, plan.name, plan.timezone, plan.window_start, plan.window_end, mode, source_event_id,
         actor_id))
    live = bool(plan.active or plan.done) if go_live is None else go_live
    simulated = plan.simulated_now is not None or mode == "rehearsal"
    conn.execute(
        "INSERT INTO runs (id, event_id, mode, workflow_version, origin_at, status, clock_mode, clock_anchor_real,"
        " clock_anchor_sim, clock_rate) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (run_id, event_id, mode, WORKFLOW_VERSION, plan.window_start, "live" if live else "planning",
         "simulated" if simulated else "real", wall_now if simulated else None,
         (plan.simulated_now or plan.window_start) if simulated else None, 1))
    conn.execute("INSERT INTO memberships (event_id, user_id, role) VALUES (%s,%s,'coordinator')",
                 (event_id, actor_id))
    now = (plan.simulated_now or plan.window_start) if simulated else wall_now

    res_ids: dict[str, uuid.UUID] = {}
    for r in plan.resources:
        res_ids[r.key] = uuid.uuid4()
        conn.execute("INSERT INTO resources (id, event_id, key, name, kind, capacity, mobile) VALUES (%s,%s,%s,%s,%s,"
                     "%s,%s)", (res_ids[r.key], event_id, r.key, r.name, r.kind, r.capacity, r.mobile))
    for t in plan.transfers:
        conn.execute("INSERT INTO transfers (event_id, resource_id, from_zone, to_zone, minutes) VALUES (%s,%s,%s,%s,"
                     "%s)", (event_id, res_ids[t.resource], t.from_zone, t.to_zone, t.minutes))

    act_ids: dict[str, uuid.UUID] = {}
    order_ids: dict[str, uuid.UUID] = {}
    for a in plan.activities:
        act_ids[a.key] = uuid.uuid4()
        order_ids[a.key] = uuid.uuid4()
        conn.execute(
            "INSERT INTO activities (id, event_id, run_id, key, title, zone, notes, fixed_start, min_minutes,"
            " planned_minutes, optional) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (act_ids[a.key], event_id, run_id, a.key, a.title, a.zone, a.notes, a.start if a.fixed else None,
             a.min_minutes, a.minutes, a.optional))
    active = {f.key: f for f in plan.active}
    done = {f.key: f for f in plan.done}
    for a in plan.activities:
        state, start, end, forecast = "PLANNED", None, None, None
        if a.key in done:
            state, start, end = "DONE", done[a.key].actual_start, done[a.key].actual_end
        elif a.key in active:
            f = active[a.key]
            state, start = "ACTIVE", f.actual_start
            forecast = f.forecast_end or f.actual_start + timedelta(minutes=a.minutes)
        conn.execute("INSERT INTO orders (id, event_id, run_id, activity_id, state, actual_start, actual_end,"
                     " forecast_end) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                     (order_ids[a.key], event_id, run_id, act_ids[a.key], state, start, end, forecast))
        for d in a.demands:
            conn.execute("INSERT INTO demands (event_id, activity_id, resource_id, units) VALUES (%s,%s,%s,%s)",
                         (event_id, act_ids[a.key], res_ids[d.resource], d.units))
            if state == "ACTIVE":
                conn.execute("INSERT INTO allocations (event_id, order_id, resource_id, units, acquired_at)"
                             " VALUES (%s,%s,%s,%s,%s)", (event_id, order_ids[a.key], res_ids[d.resource], d.units,
                                                          start))
        for e in a.after:
            conn.execute("INSERT INTO edges (event_id, before_id, after_id, lag_minutes) VALUES (%s,%s,%s,%s)",
                         (event_id, act_ids[e.before], act_ids[a.key], e.lag))

    conn.execute("INSERT INTO plans (event_id, revision, run_id, kind, approved_by, approved_at) VALUES"
                 " (%s,1,%s,'baseline',%s,%s)", (event_id, run_id, actor_id, now))
    for a in plan.activities:
        conn.execute("INSERT INTO slots (event_id, revision, activity_id, start_at, end_at) VALUES (%s,1,%s,%s,%s)",
                     (event_id, act_ids[a.key], a.start, a.start + timedelta(minutes=a.minutes)))
    conn.execute("UPDATE events SET current_revision = 1 WHERE id = %s", (event_id,))
    audit(conn, event_id=event_id, actor_id=actor_id, action="event.created", entity="event", entity_id=event_id,
          data={"activities": len(plan.activities), "resources": len(plan.resources), "mode": mode}, at=now)
    if live:
        lock_event(conn, event_id)
        append_fact(conn, event_id=event_id, run_id=run_id, type="RunStarted", payload={"runId": str(run_id)},
                    occurred_at=now, actor_id=actor_id)
        evaluate_readiness(conn, event_id=event_id, run_id=run_id, now=now, actor_id=actor_id)
    return event_id


def blank_plan(name: str, timezone: str, window_start: datetime, window_end: datetime) -> PlanDocument:
    return PlanDocument(name=name, timezone=timezone, window_start=window_start, window_end=window_end,
                        resources=(), activities=())


def plan_from_db(conn: psycopg.Connection[Row], event_id: uuid.UUID, *, include_execution: bool = True,
                 revision: int | None = None) -> PlanDocument:
    """Current plan (published revision) as a plan document, used for JSON export and rehearsal copies."""
    state = load_state(conn, event_id)
    rev = revision or state.event["current_revision"]
    slots = {r["activity_id"]: r for r in conn.execute("SELECT * FROM slots WHERE event_id = %s AND revision = %s",
                                                       (event_id, rev))}
    res_key = {rid: r["key"] for rid, r in state.resources.items()}
    demands: dict[uuid.UUID, list[Demand]] = {}
    for d in state.demands:
        demands.setdefault(d["activity_id"], []).append(Demand(res_key[d["resource_id"]], d["units"]))
    after: dict[uuid.UUID, list[EdgeSpec]] = {}
    for e in state.edges:
        after.setdefault(e["after_id"], []).append(EdgeSpec(state.key_of(e["before_id"]), state.key_of(e["after_id"]),
                                                            e["lag_minutes"]))
    activities = []
    active, done = [], []
    for aid, a in sorted(state.activities.items(), key=lambda kv: kv[1]["key"]):
        order = state.orders[aid]
        if order["state"] == "CANCELLED" or aid not in slots:
            continue
        activities.append(PlanActivity(
            key=a["key"], title=a["title"], start=slots[aid]["start_at"], minutes=a["planned_minutes"],
            min_minutes=a["min_minutes"], fixed=a["fixed_start"] is not None, optional=a["optional"], zone=a["zone"],
            notes=a["notes"], demands=tuple(sorted(demands.get(aid, []), key=lambda d: d.resource)),
            after=tuple(sorted(after.get(aid, []), key=lambda e: e.before))))
        if include_execution and order["state"] == "ACTIVE":
            active.append(ActiveFact(a["key"], order["actual_start"], order["forecast_end"]))
        if include_execution and order["state"] == "DONE":
            done.append(DoneFact(a["key"], order["actual_start"], order["actual_end"]))
    resources = tuple(PlanResource(r["key"], r["name"], r["kind"], r["capacity"], r["mobile"])
                      for r in state.resources.values())
    transfers = tuple(TransferSpec(res_key[t["resource_id"]], t["from_zone"], t["to_zone"], t["minutes"])
                      for t in state.transfers)
    simulated = state.now if state.run["clock_mode"] == "simulated" else None
    return PlanDocument(name=state.event["name"], timezone=state.event["timezone"],
                        window_start=state.event["window_start"], window_end=state.event["window_end"],
                        resources=resources, activities=tuple(activities), transfers=transfers,
                        simulated_now=simulated, active=tuple(active), done=tuple(done))


CSV_COLUMNS = ["revision", "key", "title", "start_local", "end_local", "minutes", "fixed", "state", "resources",
               "zone"]


def export_csv(conn: psycopg.Connection[Row], event_id: uuid.UUID, *, redact: bool) -> str:
    state = load_state(conn, event_id)
    tz = state.event["timezone"]
    res_names = {rid: r["name"] for rid, r in state.resources.items()}
    by_act: dict[uuid.UUID, list[str]] = {}
    for d in state.demands:
        by_act.setdefault(d["activity_id"], []).append(res_names[d["resource_id"]])
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_COLUMNS)
    rows: list[list[Any]] = []
    for aid, slot in state.slots.items():
        a = state.activities[aid]
        order = state.orders[aid]
        rows.append([state.event["current_revision"], a["key"], _csv_safe(a["title"]),
                     local_text(slot["start_at"], tz), local_text(slot["end_at"], tz), a["planned_minutes"],
                     a["fixed_start"] is not None, order["state"],
                     "" if redact else _csv_safe(";".join(sorted(by_act.get(aid, [])))), a["zone"] or ""])
    for r in sorted(rows, key=lambda x: (x[3], x[1])):
        writer.writerow(r)
    return out.getvalue()


def _csv_safe(value: str) -> str:
    """Neutralise spreadsheet formula injection."""
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value


def go_live(conn: psycopg.Connection[Row], event_id: uuid.UUID, *, actor_id: uuid.UUID) -> dict[str, Any]:
    lock_event(conn, event_id)
    state = load_state(conn, event_id)
    run = state.run
    if run["status"] == "live":
        return {"runId": str(run["id"]), "status": "live"}
    conn.execute("UPDATE runs SET status = 'live' WHERE id = %s", (run["id"],))
    append_fact(conn, event_id=event_id, run_id=run["id"], type="RunStarted", payload={"runId": str(run["id"])},
                occurred_at=state.now, actor_id=actor_id)
    ready = evaluate_readiness(conn, event_id=event_id, run_id=run["id"], now=state.now, actor_id=actor_id)
    audit(conn, event_id=event_id, actor_id=actor_id, action="run.live", entity="run", entity_id=run["id"],
          data={"ready": len(ready)}, at=state.now)
    return {"runId": str(run["id"]), "status": "live", "ready": len(ready)}
