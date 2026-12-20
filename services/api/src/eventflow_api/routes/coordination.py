"""Plan and decide (API.md): requests, proposals, jobs, approval, rejection, acknowledgement, rollback and
live rule changes. All writes need a session, CSRF, an Idempotency-Key and a server-side role check."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..commands import coordination as cmd
from ..context import User, current_user, membership, read_conn, run_command, wall
from ..errors import current_correlation

router = APIRouter(tags=["coordination"])


class RequestIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    durationMinutes: int = Field(ge=1, le=600)
    earliestStart: str | None = None
    resourceIds: list[uuid.UUID] = Field(min_length=1, max_length=20)
    predecessorIds: list[uuid.UUID] = Field(default=[], max_length=20)
    successorIds: list[uuid.UUID] = Field(default=[], max_length=20)
    zone: str | None = Field(default=None, max_length=80)


class StateIn(BaseModel):
    baseRevision: int = Field(ge=1)
    factsVersion: int = Field(ge=0)


class ProposalsIn(StateIn):
    requestIds: list[uuid.UUID] = Field(default=[], max_length=20)


class ApproveIn(StateIn):
    consents: list[str] = Field(default=[], max_length=100)


class RejectIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class RollbackIn(StateIn):
    targetRevision: int = Field(ge=1)


class AckIn(BaseModel):
    pass


class DependencyIn(BaseModel):
    beforeId: uuid.UUID
    afterId: uuid.UUID
    lagMinutes: int | None = Field(default=None, ge=0, le=600)
    reason: str = Field(min_length=1, max_length=500)


def _write(request: Request, user: User, event_id: uuid.UUID, route: str, body: BaseModel, status: int,
           action: Any) -> JSONResponse:
    def command(conn):  # type: ignore[no-untyped-def]
        return status, action(conn, membership(conn, event_id, user))

    return run_command(request, user, route=route, payload=body.model_dump(mode="json"), event_id=event_id,
                       command=command)


@router.post("/events/{event_id}/requests", status_code=201)
def create_request(event_id: uuid.UUID, body: RequestIn, request: Request,
                   user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    """Request a new item. It stays pending until a proposal that includes it is approved."""
    return _write(request, user, event_id, f"POST /events/{event_id}/requests", body, 201,
                  lambda conn, m: cmd.create_request(conn, event_id, m, body.model_dump(mode="json"),
                                                     wall=wall(request), correlation_id=current_correlation()))


@router.post("/events/{event_id}/proposals", status_code=202)
def request_proposals(event_id: uuid.UUID, body: ProposalsIn, request: Request,
                      user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    return _write(request, user, event_id, f"POST /events/{event_id}/proposals", body, 202,
                  lambda conn, m: cmd.request_proposals(conn, event_id, m, base_revision=body.baseRevision,
                                                        facts_version=body.factsVersion,
                                                        request_ids=body.requestIds, wall=wall(request),
                                                        correlation_id=current_correlation()))


@router.get("/events/{event_id}/jobs/{job_id}")
def get_job(event_id: uuid.UUID, job_id: uuid.UUID, request: Request,
            user: Annotated[User, Depends(current_user)]) -> dict[str, Any]:
    with read_conn(request) as conn:
        return cmd.job_vo(conn, event_id, job_id, membership(conn, event_id, user))


@router.get("/events/{event_id}/proposals/{proposal_id}")
def get_proposal(event_id: uuid.UUID, proposal_id: uuid.UUID, request: Request,
                 user: Annotated[User, Depends(current_user)]) -> dict[str, Any]:
    with read_conn(request) as conn:
        return cmd.proposal_vo(conn, event_id, proposal_id, membership(conn, event_id, user))


@router.post("/events/{event_id}/proposals/{proposal_id}/approve")
def approve(event_id: uuid.UUID, proposal_id: uuid.UUID, body: ApproveIn, request: Request,
            user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    """Publish a new revision. Stale state, expiry, missing consent or a failed re-validation is a 409/422."""
    return _write(request, user, event_id, f"POST /events/{event_id}/proposals/{proposal_id}/approve", body, 200,
                  lambda conn, m: cmd.approve(conn, event_id, proposal_id, m, base_revision=body.baseRevision,
                                              facts_version=body.factsVersion, consents=body.consents,
                                              wall=wall(request), correlation_id=current_correlation()))


@router.post("/events/{event_id}/proposals/{proposal_id}/reject")
def reject(event_id: uuid.UUID, proposal_id: uuid.UUID, body: RejectIn, request: Request,
           user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    return _write(request, user, event_id, f"POST /events/{event_id}/proposals/{proposal_id}/reject", body, 200,
                  lambda conn, m: cmd.reject(conn, event_id, proposal_id, m, reason=body.reason, wall=wall(request),
                                             correlation_id=current_correlation()))


@router.post("/events/{event_id}/notifications/{notification_id}/ack")
def acknowledge(event_id: uuid.UUID, notification_id: uuid.UUID, request: Request,
                user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    body = AckIn()
    return _write(request, user, event_id, f"POST /events/{event_id}/notifications/{notification_id}/ack", body,
                  200, lambda conn, m: cmd.acknowledge(conn, event_id, notification_id, m, wall=wall(request),
                                                       correlation_id=current_correlation()))


@router.post("/events/{event_id}/rollback", status_code=201)
def rollback(event_id: uuid.UUID, body: RollbackIn, request: Request,
             user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    """Forward-only rollback: proposes an earlier revision's timing as a new, validated proposal."""
    return _write(request, user, event_id, f"POST /events/{event_id}/rollback", body, 201,
                  lambda conn, m: cmd.rollback(conn, event_id, m, target_revision=body.targetRevision,
                                               base_revision=body.baseRevision, facts_version=body.factsVersion,
                                               wall=wall(request), correlation_id=current_correlation()))


@router.put("/events/{event_id}/dependencies")
def change_dependency(event_id: uuid.UUID, body: DependencyIn, request: Request,
                      user: Annotated[User, Depends(current_user)]) -> JSONResponse:
    """Change or remove (``lagMinutes: null``) an explicit rule while live. Starts a replan; publishes nothing."""
    return _write(request, user, event_id, f"PUT /events/{event_id}/dependencies", body, 200,
                  lambda conn, m: cmd.change_dependency(conn, event_id, m, before_id=body.beforeId,
                                                        after_id=body.afterId, lag_minutes=body.lagMinutes,
                                                        reason=body.reason, wall=wall(request),
                                                        correlation_id=current_correlation()))
