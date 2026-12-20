"""Outbox dispatcher and router (EVENT_ENGINE.md "Routing table", "Failure handling").

* Leases batches with ``FOR UPDATE SKIP LOCKED``; only the lowest pending sequence per event is eligible,
  which preserves per-event (and therefore per-run) ordering.
* Routes by type and schema version to named consumers. Each consumer runs in its own transaction that
  first inserts ``inbox(consumer, message_id)``; a duplicate delivery finds the row and skips the effects.
* Failures retry after 1, 5, 30 and 120 seconds, then the message is parked with diagnostics. Unknown
  types or schema versions are parked immediately (quarantine). Parked messages do not block later ones.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import psycopg
from psycopg_pool import ConnectionPool

from eventflow_store.clock import WallClock
from eventflow_store.db import Row, transaction
from eventflow_store.facts import FACT_SCHEMAS, raise_alert

log = logging.getLogger("eventflow.dispatcher")

RETRY_DELAYS = (1.0, 5.0, 30.0, 120.0)
LEASE_SECONDS = 30.0

Consumer = Callable[[psycopg.Connection[Row], dict[str, Any]], None]

# fact type -> consumer names (the router makes no schedule decisions; consumers map facts to workflow input)
ROUTES: dict[str, tuple[str, ...]] = {
    "ForecastUpdated": ("replan",),
    "ActivityRequested": ("replan",),
    "OrderCompleted": ("successors", "replan"),
    "OrderCancelled": ("replan",),
    "OrderResumed": ("replan",),
    "ClockChanged": ("replan",),
    "PlanEdited": ("replan",),
    "ProposalReady": ("review",),
    "ProposalBlocked": ("blocked",),
    "ProposalRejected": ("rejected",),
    "PlanPublished": ("notify",),
    "InstructionAcknowledged": ("acknowledge",),
    "TimerExpired": ("timer",),
}


@dataclass
class Dispatcher:
    pool: ConnectionPool
    consumers: dict[str, Consumer]
    wall: WallClock
    retry_delays: tuple[float, ...] = RETRY_DELAYS
    batch: int = 20
    # test hook: called after consumers committed, before the outbox row is acknowledged
    before_ack: Callable[[dict[str, Any]], None] | None = None
    stats: dict[str, int] = field(default_factory=lambda: {"done": 0, "retried": 0, "parked": 0})

    def lease(self) -> list[Row]:
        now = self.wall()
        with transaction(self.pool) as conn:
            return conn.execute(
                """
                WITH next AS (
                  SELECT o.id FROM outbox o JOIN events e ON e.id = o.event_id
                  WHERE o.status = 'PENDING' AND o.next_attempt_at <= %(now)s
                    AND (o.leased_until IS NULL OR o.leased_until < %(now)s)
                    AND NOT e.dispatch_paused
                    AND NOT EXISTS (SELECT 1 FROM outbox p WHERE p.event_id = o.event_id AND p.status = 'PENDING'
                                    AND p.seq < o.seq)
                  ORDER BY o.created_at, o.seq
                  LIMIT %(batch)s
                  FOR UPDATE OF o SKIP LOCKED)
                UPDATE outbox SET leased_until = %(lease)s, attempts = outbox.attempts + 1
                FROM next WHERE outbox.id = next.id
                RETURNING outbox.*
                """,
                {"now": now, "batch": self.batch, "lease": now + timedelta(seconds=LEASE_SECONDS)},
            ).fetchall()

    def run_once(self) -> int:
        messages = self.lease()
        for message in messages:
            self.process(message)
        return len(messages)

    def process(self, message: Row) -> None:
        envelope: dict[str, Any] = message["envelope"]
        kind, version = message["kind"], message["schema_version"]
        if kind not in FACT_SCHEMAS or version not in FACT_SCHEMAS[kind]:
            self._park(message, f"UNKNOWN_SCHEMA: no consumer for {kind} v{version}")
            return
        for name in ROUTES.get(kind, ()):
            consumer = self.consumers.get(name)
            if consumer is None:
                self._park(message, f"UNKNOWN_CONSUMER: {name}")
                return
            try:
                with transaction(self.pool) as conn:
                    fresh = conn.execute("INSERT INTO inbox (consumer, message_id, event_id) VALUES (%s,%s,%s)"
                                         " ON CONFLICT DO NOTHING RETURNING message_id",
                                         (name, message["id"], message["event_id"])).fetchone()
                    if fresh is None:
                        continue  # already applied by an earlier delivery
                    consumer(conn, envelope)
            except Exception as exc:
                log.warning("consumer failed", extra={"consumer": name, "messageId": str(message["id"]),
                                                      "type": kind, "error": repr(exc)[:300]})
                self._retry(message, f"{name}: {exc!r}"[:1000])
                return
        if self.before_ack is not None:
            self.before_ack(envelope)
        with transaction(self.pool) as conn:
            conn.execute("UPDATE outbox SET status = 'DONE', done_at = %s, leased_until = NULL, last_error = NULL"
                         " WHERE id = %s", (self.wall(), message["id"]))
        self.stats["done"] += 1

    def _retry(self, message: Row, error: str) -> None:
        attempts = message["attempts"]
        if attempts > len(self.retry_delays):
            self._park(message, f"EXHAUSTED after {attempts} attempts: {error}")
            return
        delay = self.retry_delays[attempts - 1]
        with transaction(self.pool) as conn:
            conn.execute("UPDATE outbox SET next_attempt_at = %s, leased_until = NULL, last_error = %s WHERE id = %s",
                         (self.wall() + timedelta(seconds=delay), error, message["id"]))
        self.stats["retried"] += 1

    def _park(self, message: Row, error: str) -> None:
        now = self.wall()
        with transaction(self.pool) as conn:
            conn.execute("UPDATE outbox SET status = 'PARKED', leased_until = NULL, last_error = %s WHERE id = %s",
                         (error, message["id"]))
            raise_alert(conn, event_id=message["event_id"], run_id=None, kind="MESSAGE_PARKED",
                        ref=str(message["id"]), severity="warning",
                        params={"type": message["kind"], "sequence": message["seq"], "error": error[:300]}, at=now)
        log.error("message parked", extra={"messageId": str(message["id"]), "type": message["kind"], "error": error})
        self.stats["parked"] += 1

