"""Order commands: start, complete, forecast (202), hold, resume, cancel."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..commands import orders as cmd
from ..context import User, current_user, membership, run_command, settings, wall
from ..errors import current_correlation

router = APIRouter(tags=["orders"])


class VersionIn(BaseModel):
    orderVersion: int = Field(ge=1)


class ForecastIn(VersionIn):
    remainingMinutes: int = Field(ge=0, le=1440)


class HoldIn(VersionIn):
    reason: str = Field(min_length=1, max_length=500)


class CancelIn(VersionIn):
    reason: str = Field(min_length=1, max_length=500)
    approve: bool = False
    reviewedSuccessors: list[str] = []


def _run(request: Request, user: User, event_id: uuid.UUID, order_id: uuid.UUID, verb: str, body: BaseModel,
         status: int, action) -> JSONResponse:  # type: ignore[no-untyped-def]
    def command(conn):  # type: ignore[no-untyped-def]
        member = membership(conn, event_id, user)
        ctx = cmd.OrderContext(conn, event_id, order_id, member, wall(request))
        return status, action(ctx)

    return run_command(request, user, route=f"POST /events/{event_id}/orders/{order_id}/{verb}",
                       payload=body.model_dump(), event_id=event_id, command=command)


@router.post("/events/{event_id}/orders/{order_id}/start")
def start(event_id: uuid.UUID, order_id: uuid.UUID, body: VersionIn, request: Request,
          user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    early = settings(request).early_start_minutes
    return _run(request, user, event_id, order_id, "start", body, 200,
                lambda ctx: cmd.start(ctx, order_version=body.orderVersion, early_minutes=early,
                                      correlation_id=current_correlation()))


@router.post("/events/{event_id}/orders/{order_id}/complete")
def complete(event_id: uuid.UUID, order_id: uuid.UUID, body: VersionIn, request: Request,
             user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    return _run(request, user, event_id, order_id, "complete", body, 200,
                lambda ctx: cmd.complete(ctx, order_version=body.orderVersion, correlation_id=current_correlation()))


@router.post("/events/{event_id}/orders/{order_id}/forecast", status_code=202)
def forecast(event_id: uuid.UUID, order_id: uuid.UUID, body: ForecastIn, request: Request,
             user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    """Report remaining minutes. The server timestamps receipt; the order stays active."""
    return _run(request, user, event_id, order_id, "forecast", body, 202,
                lambda ctx: cmd.forecast(ctx, order_version=body.orderVersion, remaining_minutes=body.remainingMinutes,
                                         correlation_id=current_correlation()))


@router.post("/events/{event_id}/orders/{order_id}/hold")
def hold(event_id: uuid.UUID, order_id: uuid.UUID, body: HoldIn, request: Request,
         user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    return _run(request, user, event_id, order_id, "hold", body, 200,
                lambda ctx: cmd.hold(ctx, order_version=body.orderVersion, reason=body.reason,
                                     correlation_id=current_correlation()))


@router.post("/events/{event_id}/orders/{order_id}/resume")
def resume(event_id: uuid.UUID, order_id: uuid.UUID, body: VersionIn, request: Request,
           user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    return _run(request, user, event_id, order_id, "resume", body, 200,
                lambda ctx: cmd.resume(ctx, order_version=body.orderVersion, correlation_id=current_correlation()))


@router.post("/events/{event_id}/orders/{order_id}/cancel")
def cancel(event_id: uuid.UUID, order_id: uuid.UUID, body: CancelIn, request: Request,
           user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    return _run(request, user, event_id, order_id, "cancel", body, 200,
                lambda ctx: cmd.cancel(ctx, order_version=body.orderVersion, reason=body.reason, approved=body.approve,
                                       reviewed_successors=body.reviewedSuccessors,
                                       correlation_id=current_correlation()))
