"""Consumers: map routed facts to workflow inputs and execution rules. No schedule decisions here.

Lock order everywhere: event row, then workflow, then timers/proposals (same as the API).
"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from typing import Any

import psycopg

from eventflow_store.clock import WallClock, run_now
from eventflow_store.db import Row
from eventflow_store.execution import evaluate_readiness
from eventflow_store.facts import lock_event, raise_alert, resolve_alerts
from eventflow_store.jobs import enqueue, pending_request_ids
from eventflow_store.problem import current_run
from eventflow_store.workflow import COALESCE_MS, cancel_timer, schedule_timer, start_or_get, transition

from . import notifications

log = logging.getLogger("eventflow.consumers")

STALE_REASON = "PLAN_CHANGED"


def _ids(envelope: dict[str, Any]) -> tuple[uuid.UUID, uuid.UUID | None]:
    run = envelope.get("runId")
    return uuid.UUID(envelope["eventId"]), uuid.UUID(run) if run else None


class Consumers:
    def __init__(self, wall: WallClock) -> None:
        self.wall = wall

    def as_dict(self) -> dict[str, Any]:
        return {
            "replan": self.replan,
            "successors": self.successors,
            "timer": self.timer,
            "review": self.review,
            "blocked": self.blocked,
            "rejected": self.rejected,
            "notify": self.notify,
            "acknowledge": self.acknowledge,
        }

    # --- execution ---------------------------------------------------------------------------------

    def successors(self, conn: psycopg.Connection[Row], envelope: dict[str, Any]) -> None:
        event_id, run_id = _ids(envelope)
        lock_event(conn, event_id)
        run = current_run(conn, event_id)
        if run is None or run["id"] != run_id:
            return
        evaluate_readiness(conn, event_id=event_id, run_id=run["id"], now=run_now(run, self.wall),
                           causation_id=uuid.UUID(envelope["messageId"]),
                           correlation_id=uuid.UUID(envelope["correlationId"]))

    # --- replan workflow ---------------------------------------------------------------------------

    def replan(self, conn: psycopg.Connection[Row], envelope: dict[str, Any]) -> None:
        """ForecastUpdated / ActivityRequested / timing-relevant changes start or refresh Replan."""
        if envelope["type"] == "OrderCompleted" and not envelope["payload"].get("timingChanged", True):
            return
        event_id, run_id = _ids(envelope)
        lock_event(conn, event_id)
        run = current_run(conn, event_id)
        if run is None or run["id"] != run_id or run["status"] != "live":
            return
        now = run_now(run, self.wall)
        workflow, created = start_or_get(conn, event_id=event_id, run=run,
                                         correlation_id=uuid.UUID(envelope["correlationId"]), now=now)
        if not created and workflow["state"] in ("SOLVING", "REVIEW", "BLOCKED"):
            # A fresh report invalidates proposals under review and any in-flight solve.
            stale = conn.execute("UPDATE proposals SET status = 'STALE', reason = %s, decided_at = %s"
                                 " WHERE event_id = %s AND run_id = %s AND status = 'READY' RETURNING id",
                                 (STALE_REASON, now, event_id, run["id"])).fetchall()
            cancel_timer(conn, workflow["id"], "proposal_expiry")
            workflow = transition(conn, workflow, "RECEIVED", now,
                                  {"staleProposals": [str(r["id"]) for r in stale]})
        schedule_timer(conn, event_id=event_id, workflow_id=workflow["id"], kind="coalesce", clock="real",
                       due_at=self.wall() + timedelta(milliseconds=COALESCE_MS),
                       payload={"trigger": envelope["messageId"]})

    def timer(self, conn: psycopg.Connection[Row], envelope: dict[str, Any]) -> None:
        payload = envelope["payload"]
        event_id, _ = _ids(envelope)
        event = lock_event(conn, event_id)
        workflow = conn.execute("SELECT * FROM workflows WHERE event_id = %s AND id = %s FOR UPDATE",
                                (event_id, uuid.UUID(payload["workflowId"]))).fetchone()
        if workflow is None:
            return
        run = conn.execute("SELECT * FROM runs WHERE id = %s", (workflow["run_id"],)).fetchone()
        assert run is not None
        now = run_now(run, self.wall)
        kind = payload["kind"]
        if kind == "coalesce":
            if workflow["state"] != "RECEIVED":
                return
            request_ids = pending_request_ids(conn, event_id, run["id"])
            job_id = enqueue(conn, event=event, run_id=run["id"], workflow_id=workflow["id"], request_ids=request_ids,
                             requested_by=None, now=now)
            transition(conn, workflow, "SOLVING", now, {"jobId": str(job_id)})
        elif kind == "proposal_expiry":
            expired = conn.execute("UPDATE proposals SET status = 'EXPIRED', decided_at = %s WHERE event_id = %s"
                                   " AND run_id = %s AND status = 'READY' AND expires_at <= %s RETURNING id",
                                   (now, event_id, run["id"], now)).fetchall()
            left = conn.execute("SELECT min(expires_at) AS next FROM proposals WHERE event_id = %s AND run_id = %s"
                                " AND status = 'READY'", (event_id, run["id"])).fetchone()
            if left is not None and left["next"] is not None:
                schedule_timer(conn, event_id=event_id, workflow_id=workflow["id"], kind="proposal_expiry",
                               clock="run", due_at=left["next"])
            elif workflow["state"] == "REVIEW" and expired:
                transition(conn, workflow, "RECEIVED", now, {"expired": [str(r["id"]) for r in expired]})
                raise_alert(conn, event_id=event_id, run_id=run["id"], kind="PROPOSALS_EXPIRED",
                            ref=str(workflow["id"]), severity="warning", params={"count": len(expired)}, at=now)
        elif kind == "ack_escalation":
            notifications.escalate(conn, event_id=event_id, run=run, workflow=workflow, now=now,
                                   revision=int(payload["revision"]))
        else:
            raise ValueError(f"unknown timer kind {kind}")

    def review(self, conn: psycopg.Connection[Row], envelope: dict[str, Any]) -> None:
        """ProposalReady opens Review."""
        event_id, _ = _ids(envelope)
        lock_event(conn, event_id)
        workflow = self._workflow(conn, event_id, envelope)
        if workflow is None or workflow["state"] != "SOLVING":
            return  # stale result: the workflow moved on
        run = conn.execute("SELECT * FROM runs WHERE id = %s", (workflow["run_id"],)).fetchone()
        assert run is not None
        now = run_now(run, self.wall)
        transition(conn, workflow, "REVIEW", now, {"proposals": envelope["payload"].get("proposalIds", [])})
        resolve_alerts(conn, event_id=event_id, kind="PLAN_BLOCKED", ref=None, at=now)
        nxt = conn.execute("SELECT min(expires_at) AS next FROM proposals WHERE event_id = %s AND run_id = %s"
                           " AND status = 'READY'", (event_id, workflow["run_id"])).fetchone()
        if nxt is not None and nxt["next"] is not None:
            schedule_timer(conn, event_id=event_id, workflow_id=workflow["id"], kind="proposal_expiry", clock="run",
                           due_at=nxt["next"])

    def blocked(self, conn: psycopg.Connection[Row], envelope: dict[str, Any]) -> None:
        """Proven infeasibility (or unknown result) leaves a visible blocker for a human decision."""
        event_id, run_id = _ids(envelope)
        lock_event(conn, event_id)
        workflow = self._workflow(conn, event_id, envelope)
        if workflow is None or workflow["state"] != "SOLVING":
            return
        run = conn.execute("SELECT * FROM runs WHERE id = %s", (workflow["run_id"],)).fetchone()
        assert run is not None
        now = run_now(run, self.wall)
        outcome = envelope["payload"].get("outcome")
        if outcome == "INFEASIBLE" or outcome == "INVALID_INPUT":
            transition(conn, workflow, "BLOCKED", now, {"jobId": envelope["payload"].get("jobId")})
            raise_alert(conn, event_id=event_id, run_id=run_id, kind="PLAN_BLOCKED", ref=str(workflow["id"]),
                        severity="critical", params={"jobId": envelope["payload"].get("jobId"),
                                                     "outcome": outcome}, at=now)
        else:  # UNKNOWN: retry or manual review, nothing is published
            transition(conn, workflow, "RECEIVED", now, {"unknownJob": envelope["payload"].get("jobId")})
            raise_alert(conn, event_id=event_id, run_id=run_id, kind="SOLVER_UNKNOWN", ref=str(workflow["id"]),
                        severity="warning", params={"jobId": envelope["payload"].get("jobId")}, at=now)

    def rejected(self, conn: psycopg.Connection[Row], envelope: dict[str, Any]) -> None:
        """Rejection closes that proposal; the workflow closes when nothing is left to review."""
        event_id, _ = _ids(envelope)
        lock_event(conn, event_id)
        workflow = self._workflow(conn, event_id, envelope)
        if workflow is None or workflow["state"] != "REVIEW":
            return
        left = conn.execute("SELECT count(*) AS n FROM proposals WHERE event_id = %s AND run_id = %s"
                            " AND status = 'READY'", (event_id, workflow["run_id"])).fetchone()
        if left is not None and left["n"] == 0:
            run = conn.execute("SELECT * FROM runs WHERE id = %s", (workflow["run_id"],)).fetchone()
            assert run is not None
            transition(conn, workflow, "CLOSED", run_now(run, self.wall), {"outcome": "rejected"})

    def notify(self, conn: psycopg.Connection[Row], envelope: dict[str, Any]) -> None:
        notifications.on_published(conn, envelope, self.wall)

    def acknowledge(self, conn: psycopg.Connection[Row], envelope: dict[str, Any]) -> None:
        notifications.on_acknowledged(conn, envelope, self.wall)

    @staticmethod
    def _workflow(conn: psycopg.Connection[Row], event_id: uuid.UUID, envelope: dict[str, Any]) -> Row | None:
        wf = envelope["payload"].get("workflowId")
        if not wf:
            return None
        return conn.execute("SELECT * FROM workflows WHERE event_id = %s AND id = %s FOR UPDATE",
                            (event_id, uuid.UUID(wf))).fetchone()
