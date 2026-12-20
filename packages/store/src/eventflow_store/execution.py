"""Execution rules shared by API and worker. Callers hold the event row lock."""

from __future__ import annotations

import uuid
from datetime import datetime

import psycopg

from .db import Row
from .facts import append_fact, audit


def evaluate_readiness(conn: psycopg.Connection[Row], *, event_id: uuid.UUID, run_id: uuid.UUID, now: datetime,
                       actor_id: uuid.UUID | None = None, causation_id: uuid.UUID | None = None,
                       correlation_id: uuid.UUID | None = None) -> list[uuid.UUID]:
    """PLANNED -> READY when the run is live, the order has a slot in the active revision and every
    predecessor is DONE. Idempotent: already READY orders are untouched."""
    rows = conn.execute(
        """
        UPDATE orders o SET state = 'READY', row_version = row_version + 1, updated_at = %(now)s
        WHERE o.event_id = %(event)s AND o.run_id = %(run)s AND o.state = 'PLANNED'
          AND EXISTS (SELECT 1 FROM runs r WHERE r.id = o.run_id AND r.status = 'live')
          AND EXISTS (SELECT 1 FROM slots s JOIN events ev ON ev.id = s.event_id AND s.revision = ev.current_revision
                      WHERE s.event_id = o.event_id AND s.activity_id = o.activity_id)
          AND NOT EXISTS (SELECT 1 FROM edges e JOIN orders p ON p.event_id = e.event_id AND p.activity_id = e.before_id
                          WHERE e.event_id = o.event_id AND e.after_id = o.activity_id AND p.state <> 'DONE')
        RETURNING o.id, o.activity_id
        """,
        {"now": now, "event": event_id, "run": run_id},
    ).fetchall()
    for r in sorted(rows, key=lambda x: str(x["id"])):
        append_fact(conn, event_id=event_id, run_id=run_id, type="OrderReady",
                    payload={"orderId": str(r["id"]), "activityId": str(r["activity_id"])}, occurred_at=now,
                    actor_id=actor_id, causation_id=causation_id, correlation_id=correlation_id)
        audit(conn, event_id=event_id, actor_id=actor_id, action="order.ready", entity="order", entity_id=r["id"],
              correlation_id=correlation_id, at=now)
    return [r["id"] for r in rows]
