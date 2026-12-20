"""Persisted, versioned replan workflow (EVENT_ENGINE.md "Workflow path").

RECEIVED -> SOLVING -> REVIEW -> PUBLISHED -> AWAITING_ACK -> CLOSED, with BLOCKED for proven
infeasibility. BPMN concepts are explicit: message waits (facts routed in), an exclusive decision after
solving (feasible / infeasible / unknown), timers (coalescing, proposal expiry, acknowledgement
escalation). Running instances keep the version they started with; an unknown version is an error.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

import psycopg

from .db import Row

KIND = "replan"
OPEN_STATES = ("RECEIVED", "SOLVING", "REVIEW", "BLOCKED")

# version -> allowed transitions
VERSIONS: dict[str, dict[str, frozenset[str]]] = {
    "replan@1": {
        "RECEIVED": frozenset({"SOLVING", "CLOSED"}),
        "SOLVING": frozenset({"REVIEW", "BLOCKED", "RECEIVED", "CLOSED"}),
        "REVIEW": frozenset({"PUBLISHED", "RECEIVED", "CLOSED"}),
        "BLOCKED": frozenset({"RECEIVED", "SOLVING", "CLOSED"}),
        "PUBLISHED": frozenset({"AWAITING_ACK", "CLOSED"}),
        "AWAITING_ACK": frozenset({"CLOSED"}),
        "CLOSED": frozenset(),
    }
}

COALESCE_MS = 300


class WorkflowError(RuntimeError):
    pass


def open_workflow(conn: psycopg.Connection[Row], run_id: uuid.UUID) -> Row | None:
    return conn.execute("SELECT * FROM workflows WHERE run_id = %s AND kind = %s AND state = ANY(%s) FOR UPDATE",
                        (run_id, KIND, list(OPEN_STATES))).fetchone()


def start_or_get(conn: psycopg.Connection[Row], *, event_id: uuid.UUID, run: Row,
                 correlation_id: uuid.UUID | None, now: datetime) -> tuple[Row, bool]:
    existing = open_workflow(conn, run["id"])
    if existing is not None:
        return existing, False
    wf_id = uuid.uuid4()
    row = conn.execute(
        "INSERT INTO workflows (id, event_id, run_id, kind, version, state, correlation_id, created_at, updated_at)"
        " VALUES (%s,%s,%s,%s,%s,'RECEIVED',%s,%s,%s) RETURNING *",
        (wf_id, event_id, run["id"], KIND, run["workflow_version"], correlation_id or wf_id, now, now)).fetchone()
    assert row is not None
    return row, True


def transition(conn: psycopg.Connection[Row], workflow: Row, target: str, now: datetime,
               context: dict[str, Any] | None = None) -> Row:
    version = VERSIONS.get(workflow["version"])
    if version is None:
        raise WorkflowError(f"Unknown workflow version {workflow['version']}")
    if workflow["state"] == target:
        return workflow
    if target not in version[workflow["state"]]:
        raise WorkflowError(f"{workflow['state']} -> {target} is not allowed in {workflow['version']}")
    row = conn.execute("UPDATE workflows SET state = %s, updated_at = %s, context = context || %s::jsonb"
                       " WHERE id = %s RETURNING *",
                       (target, now, json.dumps(context or {}), workflow["id"])).fetchone()
    assert row is not None
    if target in ("CLOSED", "PUBLISHED"):
        conn.execute("UPDATE timers SET cancelled = true WHERE workflow_id = %s AND fired_at IS NULL"
                     " AND kind IN ('coalesce', 'proposal_expiry')", (workflow["id"],))
    return row


def schedule_timer(conn: psycopg.Connection[Row], *, event_id: uuid.UUID, workflow_id: uuid.UUID, kind: str,
                   clock: str, due_at: datetime, payload: dict[str, Any] | None = None) -> None:
    """Create or move the pending timer of this kind for the workflow."""
    conn.execute(
        "INSERT INTO timers (id, event_id, workflow_id, kind, clock, due_at, payload) VALUES (%s,%s,%s,%s,%s,%s,%s)"
        " ON CONFLICT (workflow_id, kind) WHERE fired_at IS NULL AND NOT cancelled"
        " DO UPDATE SET due_at = EXCLUDED.due_at, payload = EXCLUDED.payload",
        (uuid.uuid4(), event_id, workflow_id, kind, clock, due_at, json.dumps(payload or {})))


def cancel_timer(conn: psycopg.Connection[Row], workflow_id: uuid.UUID, kind: str) -> None:
    conn.execute("UPDATE timers SET cancelled = true WHERE workflow_id = %s AND kind = %s AND fired_at IS NULL",
                 (workflow_id, kind))
