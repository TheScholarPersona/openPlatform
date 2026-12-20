"""Input adapter: live database state -> domain :class:`Problem` (integer minutes from the run origin).

Only facts, the published plan, constraints and the selected pending requests go in. Nothing in the
database stores an expected schedule; the solver never sees one.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import psycopg

from eventflow_domain.model import (
    ActivitySpec,
    ActivityStatus,
    Demand,
    EdgeSpec,
    Problem,
    ResourceSpec,
    TransferSpec,
)
from eventflow_domain.timeutil import to_minutes, to_minutes_ceil

from .clock import WallClock, run_now, wall_now
from .db import Row

_STATUS = {
    "PLANNED": ActivityStatus.PENDING,
    "READY": ActivityStatus.PENDING,
    "HOLD": ActivityStatus.PENDING,
    "ACTIVE": ActivityStatus.ACTIVE,
    "DONE": ActivityStatus.DONE,
}


@dataclass
class RunState:
    event: Row
    run: Row
    now: datetime
    activities: dict[uuid.UUID, Row]
    orders: dict[uuid.UUID, Row]  # by activity id
    demands: list[Row]
    edges: list[Row]
    resources: dict[uuid.UUID, Row]
    transfers: list[Row]
    slots: dict[uuid.UUID, Row]  # current revision, by activity id
    baseline: dict[uuid.UUID, Row]  # revision 1, by activity id
    requests: dict[uuid.UUID, Row] = field(default_factory=dict)  # pending requests by id

    @property
    def origin(self) -> datetime:
        return self.run["origin_at"]

    def minutes(self, instant: datetime | None) -> int | None:
        return None if instant is None else to_minutes(self.origin, instant)

    def instant(self, minutes: int) -> datetime:
        return self.origin + timedelta(minutes=minutes)

    def key_of(self, activity_id: uuid.UUID) -> str:
        return self.activities[activity_id]["key"]

    def activity_by_key(self) -> dict[str, Row]:
        return {a["key"]: a for a in self.activities.values()}


def current_run(conn: psycopg.Connection[Row], event_id: uuid.UUID) -> Row | None:
    return conn.execute("SELECT * FROM runs WHERE event_id = %s AND status <> 'closed'"
                        " ORDER BY created_at DESC LIMIT 1", (event_id,)).fetchone()


def load_state(conn: psycopg.Connection[Row], event_id: uuid.UUID, wall: WallClock = wall_now) -> RunState:
    event = conn.execute("SELECT * FROM events WHERE id = %s", (event_id,)).fetchone()
    if event is None:
        raise LookupError(f"event {event_id}")
    run = current_run(conn, event_id)
    if run is None:
        raise LookupError(f"no open run for event {event_id}")
    rid = run["id"]
    acts = {r["id"]: r for r in conn.execute("SELECT * FROM activities WHERE event_id = %s AND run_id = %s"
                                             " ORDER BY key", (event_id, rid))}
    orders = {r["activity_id"]: r for r in conn.execute("SELECT * FROM orders WHERE event_id = %s AND run_id = %s",
                                                         (event_id, rid))}
    demands = list(conn.execute("SELECT * FROM demands WHERE event_id = %s", (event_id,)))
    edges = list(conn.execute("SELECT * FROM edges WHERE event_id = %s", (event_id,)))
    resources = {r["id"]: r for r in conn.execute("SELECT * FROM resources WHERE event_id = %s ORDER BY key",
                                                  (event_id,))}
    transfers = list(conn.execute("SELECT * FROM transfers WHERE event_id = %s", (event_id,)))
    slots = {r["activity_id"]: r for r in conn.execute("SELECT * FROM slots WHERE event_id = %s AND revision = %s",
                                                       (event_id, event["current_revision"]))}
    baseline = {r["activity_id"]: r for r in conn.execute("SELECT * FROM slots WHERE event_id = %s AND revision = 1",
                                                          (event_id,))}
    requests = {r["id"]: r for r in conn.execute("SELECT * FROM requests WHERE event_id = %s AND run_id = %s"
                                                 " AND status = 'PENDING' ORDER BY created_at, id", (event_id, rid))}
    return RunState(event, run, run_now(run, wall), acts, orders, demands, edges, resources, transfers, slots,
                    baseline, requests)


def request_key(request_id: uuid.UUID) -> str:
    return f"req-{str(request_id)[:8]}"


@dataclass(frozen=True)
class ProblemMapping:
    activity_ids: dict[str, uuid.UUID]  # key -> activity id (requests are absent)
    request_ids: dict[str, uuid.UUID]  # key -> request id


def to_problem(state: RunState, request_ids: list[uuid.UUID] | tuple[uuid.UUID, ...] = ()) -> tuple[Problem,
                                                                                                      ProblemMapping]:
    """Build the solver problem. Unknown or non-pending request IDs raise ``KeyError``."""
    origin = state.origin
    now_min = to_minutes_ceil(origin, state.now)
    res_key = {rid: r["key"] for rid, r in state.resources.items()}
    by_activity: dict[uuid.UUID, list[Demand]] = {}
    for d in state.demands:
        by_activity.setdefault(d["activity_id"], []).append(Demand(res_key[d["resource_id"]], d["units"]))

    specs: list[ActivitySpec] = []
    ids: dict[str, uuid.UUID] = {}
    cancelled: set[uuid.UUID] = set()
    for aid, a in state.activities.items():
        order = state.orders.get(aid)
        if order is None or order["state"] == "CANCELLED":
            cancelled.add(aid)
            continue
        slot = state.slots.get(aid)
        ids[a["key"]] = aid
        specs.append(ActivitySpec(
            key=a["key"], title=a["title"], planned_minutes=a["planned_minutes"], min_minutes=a["min_minutes"],
            demands=tuple(sorted(by_activity.get(aid, []), key=lambda d: d.resource)), zone=a["zone"],
            fixed_start=state.minutes(a["fixed_start"]), earliest=state.minutes(a["earliest"]),
            latest_end=state.minutes(a["latest_end"]), optional=a["optional"], status=_STATUS[order["state"]],
            actual_start=state.minutes(order["actual_start"]), actual_end=state.minutes(order["actual_end"]),
            forecast_end=state.minutes(order["forecast_end"]),
            published_start=state.minutes(slot["start_at"]) if slot else None,
            published_end=state.minutes(slot["end_at"]) if slot else None,
        ))
    edges = [EdgeSpec(state.key_of(e["before_id"]), state.key_of(e["after_id"]), e["lag_minutes"])
             for e in state.edges if e["before_id"] not in cancelled and e["after_id"] not in cancelled]

    req_map: dict[str, uuid.UUID] = {}
    by_res_id = {str(k): v for k, v in res_key.items()}
    for request_id in request_ids:
        req = state.requests[request_id]
        p: dict[str, Any] = req["payload"]
        key = request_key(request_id)
        req_map[key] = request_id
        earliest = p.get("earliestStart")
        specs.append(ActivitySpec(
            key=key, title=p["title"], planned_minutes=int(p["durationMinutes"]),
            demands=tuple(sorted((Demand(by_res_id[r], 1) for r in p.get("resourceIds", [])),
                                 key=lambda d: d.resource)),
            zone=p.get("zone"),
            earliest=to_minutes(origin, datetime.fromisoformat(earliest)) if earliest else None,
            requested=True,
        ))
        for pred in map(uuid.UUID, p.get("predecessorIds", [])):
            if pred not in cancelled:
                edges.append(EdgeSpec(state.key_of(pred), key, 0))
        for succ in map(uuid.UUID, p.get("successorIds", [])):
            if succ not in cancelled:
                edges.append(EdgeSpec(key, state.key_of(succ), 0))

    resources = tuple(ResourceSpec(r["key"], r["capacity"], r["mobile"]) for r in state.resources.values())
    transfers = tuple(TransferSpec(res_key[t["resource_id"]], t["from_zone"], t["to_zone"], t["minutes"])
                      for t in state.transfers)
    horizon = to_minutes(origin, state.event["window_end"])
    problem = Problem(now=now_min, horizon=horizon, activities=tuple(sorted(specs, key=lambda s: s.key)),
                      edges=tuple(edges), resources=resources, transfers=transfers)
    return problem, ProblemMapping(ids, req_map)
