"""Operations for coordinators: pause dispatch, inspect failed messages, replay with the original ID."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from eventflow_domain.timeutil import iso_utc
from eventflow_store.facts import audit, lock_event, replay_message

from ..context import User, current_user, membership, read_conn, require_role, run_command, wall
from ..errors import not_found

router = APIRouter(tags=["operations"])


class DispatchIn(BaseModel):
    paused: bool


@router.post("/events/{event_id}/dispatch")
def set_dispatch(event_id: uuid.UUID, body: DispatchIn, request: Request,
                 user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    def command(conn):  # type: ignore[no-untyped-def]
        require_role(membership(conn, event_id, user), "coordinator")
        lock_event(conn, event_id)
        conn.execute("UPDATE events SET dispatch_paused = %s WHERE id = %s", (body.paused, event_id))
        audit(conn, event_id=event_id, actor_id=user.id, action="dispatch.pause" if body.paused else "dispatch.resume",
              entity="event", entity_id=event_id, at=wall(request)())
        return 200, {"paused": body.paused}

    return run_command(request, user, route=f"POST /events/{event_id}/dispatch", payload=body.model_dump(),
                       event_id=event_id, command=command)


@router.get("/events/{event_id}/messages")
def messages(event_id: uuid.UUID, request: Request, user: Annotated[User, Depends(current_user)],
             status: str = "PARKED") -> list[dict[str, Any]]:
    with read_conn(request) as conn:
        require_role(membership(conn, event_id, user), "coordinator")
        rows = conn.execute("SELECT id, seq, kind, schema_version, status, attempts, last_error, created_at"
                            " FROM outbox WHERE event_id = %s AND status = %s ORDER BY seq LIMIT 200",
                            (event_id, status.upper())).fetchall()
    return [{"messageId": str(r["id"]), "sequence": r["seq"], "type": r["kind"], "schemaVersion": r["schema_version"],
             "status": r["status"], "attempts": r["attempts"], "lastError": r["last_error"],
             "createdAt": iso_utc(r["created_at"])} for r in rows]


@router.post("/events/{event_id}/messages/{message_id}/replay")
def replay(event_id: uuid.UUID, message_id: uuid.UUID, request: Request,
           user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    def command(conn):  # type: ignore[no-untyped-def]
        require_role(membership(conn, event_id, user), "coordinator")
        lock_event(conn, event_id)
        if not replay_message(conn, event_id, message_id, wall(request)()):
            raise not_found("Parked message")
        audit(conn, event_id=event_id, actor_id=user.id, action="message.replay", entity="outbox",
              entity_id=message_id, at=wall(request)())
        return 200, {"messageId": str(message_id), "status": "PENDING"}

    return run_command(request, user, route=f"POST /events/{event_id}/messages/{message_id}/replay", payload={},
                       event_id=event_id, command=command)
