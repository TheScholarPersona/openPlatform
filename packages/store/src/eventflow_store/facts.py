"""Facts, outbox and audit.

A fact is written together with its outbox row in the caller's transaction. The caller must hold the
event row lock (``lock_event``); the sequence is allocated under that lock so it is gap-free and ordered
per event. ``pg_notify`` is delivered on commit only, so a rolled-back transaction emits nothing.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

import psycopg

from eventflow_domain.timeutil import iso_utc

from .db import Row

NOTIFY_CHANNEL = "eventflow"

# Known fact types and their current schema versions. Anything else is parked by the dispatcher.
FACT_SCHEMAS: dict[str, frozenset[int]] = {
    "ForecastUpdated": frozenset({1}),
    "ActivityRequested": frozenset({1}),
    "OrderReady": frozenset({1}),
    "OrderStarted": frozenset({1}),
    "OrderCompleted": frozenset({1}),
    "OrderHeld": frozenset({1}),
    "OrderResumed": frozenset({1}),
    "OrderCancelled": frozenset({1}),
    "PlanEdited": frozenset({1}),
    "RunStarted": frozenset({1}),
    "ClockChanged": frozenset({1}),
    "ReplanRequested": frozenset({1}),
    "ProposalReady": frozenset({1}),
    "ProposalBlocked": frozenset({1}),
    "ProposalRejected": frozenset({1}),
    "PlanPublished": frozenset({1}),
    "InstructionAcknowledged": frozenset({1}),
    "TimerExpired": frozenset({1}),
}

# Facts that change scheduling inputs increment facts_version.
SCHEDULING_RELEVANT = frozenset({
    "ForecastUpdated", "ActivityRequested", "OrderStarted", "OrderCompleted", "OrderHeld", "OrderResumed",
    "OrderCancelled", "PlanEdited", "ClockChanged", "PlanPublished",
})


class EventNotFound(LookupError):
    pass


def lock_event(conn: psycopg.Connection[Row], event_id: uuid.UUID) -> Row:
    # NO KEY UPDATE serialises all writers of the event but does not conflict with the KEY SHARE locks that
    # foreign keys (e.g. the idempotency record) take on the event row, which would otherwise deadlock.
    row = conn.execute("SELECT * FROM events WHERE id = %s FOR NO KEY UPDATE", (event_id,)).fetchone()
    if row is None:
        raise EventNotFound(str(event_id))
    return row


def append_fact(
    conn: psycopg.Connection[Row],
    *,
    event_id: uuid.UUID,
    run_id: uuid.UUID | None,
    type: str,
    payload: dict[str, Any],
    occurred_at: datetime,
    actor_id: uuid.UUID | None,
    correlation_id: uuid.UUID | None = None,
    causation_id: uuid.UUID | None = None,
    schema_version: int = 1,
    message_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Append a fact plus outbox row. Returns the envelope. Requires the event row lock."""
    relevant = type in SCHEDULING_RELEVANT
    row = conn.execute(
        "UPDATE events SET last_seq = last_seq + 1,"
        " facts_version = facts_version + CASE WHEN %s THEN 1 ELSE 0 END"
        " WHERE id = %s RETURNING last_seq, facts_version",
        (relevant, event_id),
    ).fetchone()
    assert row is not None
    message_id = message_id or uuid.uuid4()
    correlation_id = correlation_id or message_id
    envelope = {
        "messageId": str(message_id),
        "eventId": str(event_id),
        "runId": str(run_id) if run_id else None,
        "sequence": row["last_seq"],
        "type": type,
        "schemaVersion": schema_version,
        "occurredAt": iso_utc(occurred_at),
        "actorId": str(actor_id) if actor_id else None,
        "correlationId": str(correlation_id),
        "causationId": str(causation_id) if causation_id else None,
        "factsVersion": row["facts_version"],
        "payload": payload,
    }
    conn.execute(
        "INSERT INTO facts (message_id, event_id, run_id, seq, type, schema_version, occurred_at, actor_id,"
        " correlation_id, causation_id, payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (message_id, event_id, run_id, row["last_seq"], type, schema_version, occurred_at, actor_id,
         correlation_id, causation_id, json.dumps(payload)),
    )
    conn.execute(
        "INSERT INTO outbox (id, event_id, seq, kind, schema_version, envelope) VALUES (%s,%s,%s,%s,%s,%s)",
        (message_id, event_id, row["last_seq"], type, schema_version, json.dumps(envelope)),
    )
    notify(conn, event_id, row["last_seq"], type)
    return envelope


def notify(conn: psycopg.Connection[Row], event_id: uuid.UUID, seq: int, kind: str) -> None:
    """Invalidate connected clients of the event (delivered on commit)."""
    conn.execute("SELECT pg_notify(%s, %s)",
                 (NOTIFY_CHANNEL, json.dumps({"eventId": str(event_id), "seq": seq, "kind": kind})))


def audit(
    conn: psycopg.Connection[Row],
    *,
    event_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    action: str,
    entity: str,
    entity_id: str | uuid.UUID | None,
    data: dict[str, Any] | None = None,
    correlation_id: uuid.UUID | None = None,
    at: datetime | None = None,
) -> None:
    conn.execute(
        "INSERT INTO audit (event_id, actor_id, action, entity, entity_id, data, correlation_id, at)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s, COALESCE(%s, now()))",
        (event_id, actor_id, action, entity, str(entity_id) if entity_id else None, json.dumps(data or {}),
         correlation_id, at),
    )


def raise_alert(conn: psycopg.Connection[Row], *, event_id: uuid.UUID, run_id: uuid.UUID | None, kind: str,
                ref: str, severity: str, params: dict[str, Any], at: datetime) -> bool:
    """Open an alert once per (event, kind, ref). Returns True if newly opened."""
    row = conn.execute(
        "INSERT INTO alerts (id, event_id, run_id, kind, ref, severity, params, created_at)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (event_id, kind, ref) WHERE status = 'OPEN' DO NOTHING"
        " RETURNING id",
        (uuid.uuid4(), event_id, run_id, kind, ref, severity, json.dumps(params), at),
    ).fetchone()
    return row is not None


def resolve_alerts(conn: psycopg.Connection[Row], *, event_id: uuid.UUID, kind: str, ref: str | None,
                   at: datetime) -> int:
    cur = conn.execute(
        "UPDATE alerts SET status = 'RESOLVED', resolved_at = %s WHERE event_id = %s AND kind = %s"
        " AND status = 'OPEN' AND (%s::text IS NULL OR ref = %s)",
        (at, event_id, kind, ref, ref),
    )
    return cur.rowcount


def replay_message(conn: psycopg.Connection[Row], event_id: uuid.UUID, message_id: uuid.UUID, now: datetime) -> bool:
    """Requeue a parked message with its original ID (consumers stay idempotent through the inbox)."""
    row = conn.execute("UPDATE outbox SET status = 'PENDING', attempts = 0, next_attempt_at = %s, leased_until = NULL"
                       " WHERE event_id = %s AND id = %s AND status = 'PARKED' RETURNING id",
                       (now, event_id, message_id)).fetchone()
    if row is not None:
        resolve_alerts(conn, event_id=event_id, kind="MESSAGE_PARKED", ref=str(message_id), at=now)
    return row is not None
