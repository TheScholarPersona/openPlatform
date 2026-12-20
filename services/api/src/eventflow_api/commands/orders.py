"""Order execution commands: start, complete, forecast, hold, resume, cancel.

Every command locks the event row first (sequence allocation, serialised decisions), then the order,
then resources in stable ID order. Guards are re-checked inside the transaction (DOMAIN_MODEL.md
"Release guards", RESOURCE_MANAGEMENT.md "Execution locks").
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

import psycopg

from eventflow_domain.orders import Command, OrderState, TransitionError, transition
from eventflow_domain.timeutil import iso_utc
from eventflow_store.clock import run_now
from eventflow_store.db import Row
from eventflow_store.execution import evaluate_readiness
from eventflow_store.facts import append_fact, audit, lock_event, resolve_alerts
from eventflow_store.problem import current_run

from ..context import Membership
from ..errors import ApiError, conflict, forbidden, invalid, not_found


def order_vo(order: Row, activity: Row) -> dict[str, Any]:
    return {
        "id": str(order["id"]),
        "activityId": str(activity["id"]),
        "key": activity["key"],
        "title": activity["title"],
        "state": order["state"],
        "actualStart": iso_utc(order["actual_start"]),
        "actualEnd": iso_utc(order["actual_end"]),
        "forecastEnd": iso_utc(order["forecast_end"]),
        "holdReason": order["hold_reason"],
        "orderVersion": order["row_version"],
    }


class OrderContext:
    """Loaded and locked state for one order command."""

    def __init__(self, conn: psycopg.Connection[Row], event_id: uuid.UUID, order_id: uuid.UUID,
                 member: Membership, wall: Any) -> None:
        self.conn = conn
        self.event = lock_event(conn, event_id)
        run = current_run(conn, event_id)
        if run is None:
            raise not_found("Run")
        self.run = run
        self.now: datetime = run_now(run, wall)
        order = conn.execute("SELECT * FROM orders WHERE event_id = %s AND id = %s FOR UPDATE",
                             (event_id, order_id)).fetchone()
        if order is None:
            raise not_found("Order")
        self.order = order
        activity = conn.execute("SELECT * FROM activities WHERE event_id = %s AND id = %s",
                                (event_id, order["activity_id"])).fetchone()
        assert activity is not None
        self.activity = activity
        self.member = member
        self.demands = list(conn.execute(
            "SELECT d.resource_id, d.units, r.key, r.capacity, r.mobile FROM demands d JOIN resources r"
            " ON r.event_id = d.event_id AND r.id = d.resource_id WHERE d.event_id = %s AND d.activity_id = %s"
            " ORDER BY d.resource_id", (event_id, activity["id"])))

    @property
    def event_id(self) -> uuid.UUID:
        return self.event["id"]

    def require_live(self) -> None:
        if self.run["status"] != "live":
            raise conflict("RUN_NOT_LIVE", "The event is not in live mode")

    def require_assignee_or_coordinator(self) -> None:
        if self.member.is_coordinator:
            return
        if self.member.role == "contributor" and self.member.resource_id is not None and any(
                d["resource_id"] == self.member.resource_id for d in self.demands):
            return
        raise forbidden("Only the coordinator or an assigned contributor can change this order")

    def require_version(self, version: int) -> None:
        if version != self.order["row_version"]:
            raise conflict("ORDER_VERSION_CONFLICT", "The order changed; refresh and retry",
                           orderVersion=self.order["row_version"], refresh=f"/api/v1/events/{self.event_id}/snapshot")

    def target(self, command: Command) -> OrderState:
        try:
            return transition(OrderState(self.order["state"]), command)
        except TransitionError as exc:
            raise conflict(exc.code, str(exc)) from exc

    def fact(self, type: str, payload: dict[str, Any], correlation_id: uuid.UUID | None) -> dict[str, Any]:
        return append_fact(self.conn, event_id=self.event_id, run_id=self.run["id"], type=type,
                           payload={"orderId": str(self.order["id"]), "activityKey": self.activity["key"], **payload},
                           occurred_at=self.now, actor_id=self.member.user_id, correlation_id=correlation_id)

    def audit(self, action: str, data: dict[str, Any], correlation_id: uuid.UUID | None) -> None:
        audit(self.conn, event_id=self.event_id, actor_id=self.member.user_id, action=action, entity="order",
              entity_id=self.order["id"], data=data, correlation_id=correlation_id, at=self.now)

    def reload(self) -> dict[str, Any]:
        order = self.conn.execute("SELECT * FROM orders WHERE id = %s", (self.order["id"],)).fetchone()
        assert order is not None
        return order_vo(order, self.activity)


def start(ctx: OrderContext, *, order_version: int, early_minutes: int,
          correlation_id: uuid.UUID | None) -> dict[str, Any]:
    ctx.require_live()
    ctx.require_assignee_or_coordinator()
    ctx.require_version(order_version)
    ctx.target(Command.START)
    conn, event_id, now = ctx.conn, ctx.event_id, ctx.now

    slot = conn.execute("SELECT * FROM slots WHERE event_id = %s AND revision = %s AND activity_id = %s",
                        (event_id, ctx.event["current_revision"], ctx.activity["id"])).fetchone()
    if slot is None:
        raise conflict("NOT_IN_ACTIVE_REVISION", "The order has no slot in the published revision")
    if now < slot["start_at"] - timedelta(minutes=early_minutes):
        raise conflict("START_WINDOW_NOT_OPEN", "The start window has not opened yet",
                       opensAt=iso_utc(slot["start_at"] - timedelta(minutes=early_minutes)))
    pending = conn.execute(
        "SELECT a.key FROM edges e JOIN orders p ON p.event_id = e.event_id AND p.activity_id = e.before_id"
        " JOIN activities a ON a.id = e.before_id WHERE e.event_id = %s AND e.after_id = %s AND p.state <> 'DONE'",
        (event_id, ctx.activity["id"])).fetchall()
    if pending:
        raise conflict("DEPENDENCIES_PENDING", "Predecessors are not complete",
                       predecessors=sorted(r["key"] for r in pending))

    # Execution locks: resources in stable ID order, then re-check actual occupancy.
    resource_ids = [d["resource_id"] for d in ctx.demands]
    if resource_ids:
        conn.execute("SELECT id FROM resources WHERE event_id = %s AND id = ANY(%s) ORDER BY id FOR UPDATE",
                     (event_id, resource_ids))
    busy = []
    for d in ctx.demands:
        used = conn.execute("SELECT COALESCE(sum(units), 0) AS u FROM allocations WHERE event_id = %s"
                            " AND resource_id = %s AND released_at IS NULL", (event_id, d["resource_id"])).fetchone()
        assert used is not None
        if used["u"] + d["units"] > d["capacity"]:
            busy.append(d["key"])
        elif d["mobile"] and d["capacity"] == 1:
            _check_travel(conn, event_id, d, ctx.activity["zone"], now)
    if busy:
        raise conflict("RESOURCE_BUSY", "Required resources are occupied", resources=sorted(busy))
    for d in ctx.demands:
        conn.execute("INSERT INTO allocations (event_id, order_id, resource_id, units, acquired_at)"
                     " VALUES (%s,%s,%s,%s,%s) ON CONFLICT (event_id, order_id, resource_id) DO UPDATE"
                     " SET units = EXCLUDED.units, acquired_at = EXCLUDED.acquired_at, released_at = NULL",
                     (event_id, ctx.order["id"], d["resource_id"], d["units"], now))
    forecast = now + timedelta(minutes=ctx.activity["planned_minutes"])
    conn.execute("UPDATE orders SET state = 'ACTIVE', actual_start = %s, forecast_end = %s,"
                 " row_version = row_version + 1, updated_at = %s WHERE id = %s",
                 (now, forecast, now, ctx.order["id"]))
    ctx.fact("OrderStarted", {"actualStart": iso_utc(now), "plannedStart": iso_utc(slot["start_at"])},
             correlation_id)
    ctx.audit("order.start", {"actualStart": iso_utc(now)}, correlation_id)
    return ctx.reload()


def _check_travel(conn: psycopg.Connection[Row], event_id: uuid.UUID, demand: Row, zone: str | None,
                  now: datetime) -> None:
    last = conn.execute(
        "SELECT al.released_at, a.zone FROM allocations al JOIN orders o ON o.event_id = al.event_id"
        " AND o.id = al.order_id JOIN activities a ON a.id = o.activity_id WHERE al.event_id = %s"
        " AND al.resource_id = %s AND al.released_at IS NOT NULL ORDER BY al.released_at DESC LIMIT 1",
        (event_id, demand["resource_id"])).fetchone()
    if last is None or last["zone"] is None or zone is None or last["zone"] == zone:
        return
    travel = conn.execute("SELECT minutes FROM transfers WHERE event_id = %s AND resource_id = %s AND from_zone = %s"
                          " AND to_zone = %s", (event_id, demand["resource_id"], last["zone"], zone)).fetchone()
    if travel is None:
        raise conflict("MISSING_TRAVEL_PATH", "No travel estimate between zones",
                       resource=demand["key"], fromZone=last["zone"], toZone=zone)
    if last["released_at"] + timedelta(minutes=travel["minutes"]) > now:
        raise conflict("TRAVEL_TIME_PENDING", "Travel time to this zone has not elapsed", resource=demand["key"],
                       availableAt=iso_utc(last["released_at"] + timedelta(minutes=travel["minutes"])))


def complete(ctx: OrderContext, *, order_version: int, correlation_id: uuid.UUID | None) -> dict[str, Any]:
    ctx.require_live()
    ctx.require_assignee_or_coordinator()
    ctx.require_version(order_version)
    ctx.target(Command.COMPLETE)
    conn, now = ctx.conn, ctx.now
    slot = conn.execute("SELECT end_at FROM slots WHERE event_id = %s AND revision = %s AND activity_id = %s",
                        (ctx.event_id, ctx.event["current_revision"], ctx.activity["id"])).fetchone()
    conn.execute("UPDATE allocations SET released_at = %s WHERE event_id = %s AND order_id = %s"
                 " AND released_at IS NULL", (now, ctx.event_id, ctx.order["id"]))
    conn.execute("UPDATE orders SET state = 'DONE', actual_end = %s, row_version = row_version + 1, updated_at = %s"
                 " WHERE id = %s", (now, now, ctx.order["id"]))
    planned_end = slot["end_at"] if slot else None
    ctx.fact("OrderCompleted", {"actualEnd": iso_utc(now), "publishedEnd": iso_utc(planned_end),
                                "timingChanged": planned_end is None or abs((now - planned_end).total_seconds()) >= 60},
             correlation_id)
    resolve_alerts(conn, event_id=ctx.event_id, kind="OVERRUN", ref=ctx.activity["key"], at=now)
    ctx.audit("order.complete", {"actualEnd": iso_utc(now)}, correlation_id)
    return ctx.reload()


def forecast(ctx: OrderContext, *, order_version: int, remaining_minutes: int,
             correlation_id: uuid.UUID | None) -> dict[str, Any]:
    ctx.require_live()
    ctx.require_assignee_or_coordinator()
    ctx.require_version(order_version)
    ctx.target(Command.FORECAST)
    if not 0 <= remaining_minutes <= 24 * 60:
        raise invalid("INVALID_INPUT", "remainingMinutes must be between 0 and 1440",
                      {"remainingMinutes": "0..1440"})
    conn, now = ctx.conn, ctx.now
    end = now + timedelta(minutes=remaining_minutes)
    conn.execute("UPDATE orders SET forecast_end = %s, row_version = row_version + 1, updated_at = %s WHERE id = %s",
                 (end, now, ctx.order["id"]))
    envelope = ctx.fact("ForecastUpdated", {"remainingMinutes": remaining_minutes, "asOf": iso_utc(now),
                                            "forecastEnd": iso_utc(end)}, correlation_id)
    ctx.audit("order.forecast", {"remainingMinutes": remaining_minutes, "forecastEnd": iso_utc(end)}, correlation_id)
    vo = ctx.reload()
    return {"factsVersion": envelope["factsVersion"], "receivedAt": iso_utc(now), "forecastEnd": iso_utc(end),
            "orderVersion": vo["orderVersion"], "order": vo}


def hold(ctx: OrderContext, *, order_version: int, reason: str, correlation_id: uuid.UUID | None) -> dict[str, Any]:
    if not ctx.member.is_coordinator:
        raise forbidden()
    ctx.require_version(order_version)
    ctx.target(Command.HOLD)
    ctx.conn.execute("UPDATE orders SET state = 'HOLD', hold_reason = %s, row_version = row_version + 1,"
                     " updated_at = %s WHERE id = %s", (reason, ctx.now, ctx.order["id"]))
    ctx.fact("OrderHeld", {"reason": reason}, correlation_id)
    ctx.audit("order.hold", {"reason": reason}, correlation_id)
    return ctx.reload()


def resume(ctx: OrderContext, *, order_version: int, correlation_id: uuid.UUID | None) -> dict[str, Any]:
    if not ctx.member.is_coordinator:
        raise forbidden()
    ctx.require_version(order_version)
    ctx.target(Command.RESUME)
    ctx.conn.execute("UPDATE orders SET state = 'PLANNED', hold_reason = NULL, row_version = row_version + 1,"
                     " updated_at = %s WHERE id = %s", (ctx.now, ctx.order["id"]))
    envelope = ctx.fact("OrderResumed", {}, correlation_id)
    ctx.audit("order.resume", {}, correlation_id)
    evaluate_readiness(ctx.conn, event_id=ctx.event_id, run_id=ctx.run["id"], now=ctx.now,
                       actor_id=ctx.member.user_id, causation_id=uuid.UUID(envelope["messageId"]),
                       correlation_id=correlation_id)
    return ctx.reload()


def cancel(ctx: OrderContext, *, order_version: int, reason: str, approved: bool, reviewed_successors: list[str],
           correlation_id: uuid.UUID | None) -> dict[str, Any]:
    """Cancel pending work with explicit approval and a dependency review of pending successors."""
    if not ctx.member.is_coordinator:
        raise forbidden()
    ctx.require_version(order_version)
    ctx.target(Command.CANCEL)
    if not approved:
        raise ApiError(422, "APPROVAL_REQUIRED", "Cancellation requires explicit approval", {"approve": "must be true"})
    conn = ctx.conn
    successors = conn.execute(
        "SELECT o.id, a.key FROM edges e JOIN orders o ON o.event_id = e.event_id AND o.activity_id = e.after_id"
        " JOIN activities a ON a.id = e.after_id WHERE e.event_id = %s AND e.before_id = %s"
        " AND o.state NOT IN ('DONE', 'CANCELLED') ORDER BY a.key", (ctx.event_id, ctx.activity["id"])).fetchall()
    missing = [s for s in successors if str(s["id"]) not in set(reviewed_successors)]
    if missing:
        raise conflict("SUCCESSORS_REQUIRE_REVIEW", "Pending successors depend on this order",
                       successors=[{"orderId": str(s["id"]), "key": s["key"]} for s in missing])
    removed = conn.execute("DELETE FROM edges WHERE event_id = %s AND before_id = %s RETURNING after_id, lag_minutes",
                           (ctx.event_id, ctx.activity["id"])).fetchall()
    conn.execute("UPDATE orders SET state = 'CANCELLED', row_version = row_version + 1, updated_at = %s WHERE id = %s",
                 (ctx.now, ctx.order["id"]))
    envelope = ctx.fact("OrderCancelled", {"reason": reason, "releasedSuccessors": [s["key"] for s in successors]},
                        correlation_id)
    ctx.audit("order.cancel", {"reason": reason, "removedEdges": [str(r["after_id"]) for r in removed]},
              correlation_id)
    if ctx.run["status"] == "live":
        evaluate_readiness(conn, event_id=ctx.event_id, run_id=ctx.run["id"], now=ctx.now,
                           actor_id=ctx.member.user_id, causation_id=uuid.UUID(envelope["messageId"]),
                           correlation_id=correlation_id)
    return ctx.reload()
