"""Events: create (blank or plan import), list, export, go-live, simulated clock, rehearsal copies, editor."""

from __future__ import annotations

import uuid
from dataclasses import replace
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from eventflow_domain.plan_format import PlanError, export_plan, parse_plan
from eventflow_domain.timeutil import TimeInputError, iso_utc, parse_instant
from eventflow_store.facts import append_fact, audit, lock_event
from eventflow_store.problem import current_run

from ..commands import events as cmd
from ..commands import plan_edit
from ..context import User, current_user, membership, read_conn, require_role, run_command, wall
from ..errors import conflict, current_correlation, invalid, not_found

router = APIRouter(tags=["events"])


class BlankEvent(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    timezone: str
    windowStart: str
    windowEnd: str


class CreateEventIn(BaseModel):
    plan: dict[str, Any] | None = None
    blank: BlankEvent | None = None


def _parse(body: CreateEventIn):  # type: ignore[no-untyped-def]
    if (body.plan is None) == (body.blank is None):
        raise invalid("INVALID_INPUT", "Provide either plan or blank", {"plan": "or blank"})
    if body.plan is not None:
        try:
            return parse_plan(body.plan)
        except PlanError as exc:
            raise invalid("INVALID_PLAN", "The plan document is invalid", {f"plan.{k}": v for k, v in
                                                                          exc.fields.items()}) from exc
    assert body.blank is not None
    b = body.blank
    try:
        return cmd.blank_plan(b.name, b.timezone, parse_instant(b.windowStart, b.timezone),
                              parse_instant(b.windowEnd, b.timezone))
    except TimeInputError as exc:
        raise invalid(exc.code, str(exc), {"blank": exc.code}) from exc


@router.post("/events", status_code=201)
def create_event(body: CreateEventIn, request: Request, user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    plan = _parse(body)

    def command(conn):  # type: ignore[no-untyped-def]
        event_id = cmd.create_event(conn, plan, actor_id=user.id, wall_now=wall(request)())
        return 201, {"eventId": str(event_id)}

    return run_command(request, user, route="POST /events", payload=body.model_dump(mode="json"), event_id=None,
                       command=command)


@router.post("/plans/preview")
def preview_plan(body: CreateEventIn, user: Annotated[User, Depends(current_user)]) -> dict[str, Any]:
    """Validate a plan document without storing it (JSON import preview)."""
    del user
    plan = _parse(body)
    return {"name": plan.name, "timezone": plan.timezone, "windowStart": iso_utc(plan.window_start),
            "windowEnd": iso_utc(plan.window_end), "activities": len(plan.activities),
            "resources": len(plan.resources), "fixed": sorted(a.key for a in plan.activities if a.fixed)}


@router.get("/events")
def list_events(request: Request, user: Annotated[User, Depends(current_user)]) -> list[dict[str, Any]]:
    with read_conn(request) as conn:
        rows = conn.execute("SELECT e.id, e.name, e.mode, e.timezone, e.window_start, m.role FROM memberships m"
                            " JOIN events e ON e.id = m.event_id WHERE m.user_id = %s ORDER BY e.window_start DESC",
                            (user.id,)).fetchall()
    return [{"eventId": str(r["id"]), "name": r["name"], "mode": r["mode"], "timezone": r["timezone"],
             "windowStart": iso_utc(r["window_start"]), "role": r["role"]} for r in rows]


@router.get("/events/{event_id}/export.json")
def export_json(event_id: uuid.UUID, request: Request, user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    with read_conn(request) as conn:
        require_role(membership(conn, event_id, user), "coordinator")
        doc = export_plan(cmd.plan_from_db(conn, event_id))
    return JSONResponse(doc, headers={"Content-Disposition": f'attachment; filename="eventflow-{event_id}.json"'})


@router.get("/events/{event_id}/export.csv")
def export_csv(event_id: uuid.UUID, request: Request, user: Annotated[User, Depends(current_user)]) -> Response:
    with read_conn(request) as conn:
        member = membership(conn, event_id, user)
        text = cmd.export_csv(conn, event_id, redact=member.role == "observer")
    return Response(text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="eventflow-{event_id}.csv"'})


@router.post("/events/{event_id}/go-live")
def go_live(event_id: uuid.UUID, request: Request, user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    def command(conn):  # type: ignore[no-untyped-def]
        require_role(membership(conn, event_id, user), "coordinator")
        return 200, cmd.go_live(conn, event_id, actor_id=user.id)

    return run_command(request, user, route=f"POST /events/{event_id}/go-live", payload={}, event_id=event_id,
                       command=command)


class ClockIn(BaseModel):
    simulatedNow: str
    rate: Literal[0, 1] = 1


@router.post("/events/{event_id}/clock")
def set_clock(event_id: uuid.UUID, body: ClockIn, request: Request,
              user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    """Move the simulated clock of a rehearsal or demo run. Real-time runs cannot be changed."""

    def command(conn):  # type: ignore[no-untyped-def]
        require_role(membership(conn, event_id, user), "coordinator")
        event = lock_event(conn, event_id)
        run = current_run(conn, event_id)
        if run is None:
            raise not_found("Run")
        if run["clock_mode"] != "simulated":
            raise conflict("CLOCK_NOT_SIMULATED", "Only simulated runs have an adjustable clock")
        try:
            sim = parse_instant(body.simulatedNow, event["timezone"])
        except TimeInputError as exc:
            raise invalid(exc.code, str(exc), {"simulatedNow": exc.code}) from exc
        real = wall(request)()
        conn.execute("UPDATE runs SET clock_anchor_real = %s, clock_anchor_sim = %s, clock_rate = %s WHERE id = %s",
                     (real, sim, body.rate, run["id"]))
        append_fact(conn, event_id=event_id, run_id=run["id"], type="ClockChanged",
                    payload={"simulatedNow": iso_utc(sim), "rate": body.rate}, occurred_at=sim, actor_id=user.id,
                    correlation_id=current_correlation())
        audit(conn, event_id=event_id, actor_id=user.id, action="clock.set", entity="run", entity_id=run["id"],
              data={"simulatedNow": iso_utc(sim), "rate": body.rate}, at=sim)
        return 200, {"simulatedNow": iso_utc(sim), "rate": body.rate}

    return run_command(request, user, route=f"POST /events/{event_id}/clock", payload=body.model_dump(),
                       event_id=event_id, command=command)


@router.post("/events/{event_id}/rehearsals", status_code=201)
def rehearsal(event_id: uuid.UUID, request: Request, user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    """Dry run on an isolated copy: new event, simulated clock, coordinator only, no shared state."""

    def command(conn):  # type: ignore[no-untyped-def]
        require_role(membership(conn, event_id, user), "coordinator")
        plan = cmd.plan_from_db(conn, event_id)
        copy = replace(plan, name=f"{plan.name} (rehearsal)"[:200])
        new_id = cmd.create_event(conn, copy, actor_id=user.id, wall_now=wall(request)(), mode="rehearsal",
                                  source_event_id=event_id)
        return 201, {"eventId": str(new_id), "mode": "rehearsal"}

    return run_command(request, user, route=f"POST /events/{event_id}/rehearsals", payload={}, event_id=event_id,
                       command=command)


class ResourceIn(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,39}$")
    name: str = Field(min_length=1, max_length=120)
    kind: Literal["person", "group", "place", "equipment"] = "person"
    capacity: int = Field(default=1, ge=1, le=1000)
    mobile: bool = False


@router.post("/events/{event_id}/resources", status_code=201)
def save_resource(event_id: uuid.UUID, body: ResourceIn, request: Request,
                  user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    def command(conn):  # type: ignore[no-untyped-def]
        require_role(membership(conn, event_id, user), "coordinator")
        return 201, plan_edit.upsert_resource(conn, event_id, user.id, body.model_dump(), wall(request)())

    return run_command(request, user, route=f"POST /events/{event_id}/resources", payload=body.model_dump(),
                       event_id=event_id, command=command)


class DemandIn(BaseModel):
    resourceId: uuid.UUID
    units: int = Field(default=1, ge=1)


class PredecessorIn(BaseModel):
    activityId: uuid.UUID
    lagMinutes: int = Field(default=0, ge=0, le=1440)


class ActivityIn(BaseModel):
    key: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9_-]{0,39}$")
    title: str = Field(min_length=1, max_length=200)
    start: str
    minutes: int = Field(ge=1, le=1440)
    minMinutes: int | None = Field(default=None, ge=1, le=1440)
    fixed: bool = False
    optional: bool = False
    zone: str | None = Field(default=None, max_length=60)
    notes: str = Field(default="", max_length=2000)
    resources: list[DemandIn] = []
    after: list[PredecessorIn] = []


@router.post("/events/{event_id}/activities", status_code=201)
def create_activity(event_id: uuid.UUID, body: ActivityIn, request: Request,
                    user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    def command(conn):  # type: ignore[no-untyped-def]
        require_role(membership(conn, event_id, user), "coordinator")
        return 201, plan_edit.save_activity(conn, event_id, user.id, body.model_dump(mode="json"), None,
                                            wall(request)())

    return run_command(request, user, route=f"POST /events/{event_id}/activities", payload=body.model_dump(mode="json"),
                       event_id=event_id, command=command)


@router.put("/events/{event_id}/activities/{activity_id}")
def update_activity(event_id: uuid.UUID, activity_id: uuid.UUID, body: ActivityIn, request: Request,
                    user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    def command(conn):  # type: ignore[no-untyped-def]
        require_role(membership(conn, event_id, user), "coordinator")
        return 200, plan_edit.save_activity(conn, event_id, user.id, body.model_dump(mode="json"), activity_id,
                                            wall(request)())

    return run_command(request, user, route=f"PUT /events/{event_id}/activities/{activity_id}",
                       payload=body.model_dump(mode="json"), event_id=event_id, command=command)

