"""Timer firing and periodic sweeps.

Due timers become ``TimerExpired`` facts, so their effects run through the same durable router, inbox
and retries as every other message. ``clock = 'real'`` timers use wall time (coalescing); ``'run'`` timers
use the run clock (expiry, escalation), so simulated rehearsals behave like live events.
"""

from __future__ import annotations

from psycopg_pool import ConnectionPool

from eventflow_domain.timeutil import iso_utc
from eventflow_store.clock import WallClock, run_now
from eventflow_store.db import transaction
from eventflow_store.facts import append_fact, lock_event, notify, raise_alert

_RUN_NOW_SQL = ("CASE WHEN r.clock_mode = 'real' THEN %(wall)s"
                " ELSE r.clock_anchor_sim + (%(wall)s - r.clock_anchor_real) * r.clock_rate END")


def fire_due(pool: ConnectionPool, wall: WallClock, limit: int = 50) -> int:
    now = wall()
    with transaction(pool) as conn:
        due = conn.execute(
            "SELECT t.id, t.event_id FROM timers t JOIN workflows w ON w.id = t.workflow_id JOIN runs r"
            " ON r.id = w.run_id WHERE t.fired_at IS NULL AND NOT t.cancelled AND ((t.clock = 'real'"
            f" AND t.due_at <= %(wall)s) OR (t.clock = 'run' AND t.due_at <= {_RUN_NOW_SQL}))"
            " ORDER BY t.due_at LIMIT %(limit)s", {"wall": now, "limit": limit}).fetchall()
    fired = 0
    for row in due:
        timer_id, event_id = row["id"], row["event_id"]
        with transaction(pool) as conn:
            lock_event(conn, event_id)  # event first: same lock order as API and consumers
            timer = conn.execute("SELECT t.*, w.run_id, w.correlation_id FROM timers t JOIN workflows w"
                                 " ON w.id = t.workflow_id WHERE t.id = %s AND t.fired_at IS NULL AND NOT t.cancelled"
                                 " FOR UPDATE OF t SKIP LOCKED", (timer_id,)).fetchone()
            if timer is None:
                continue
            conn.execute("UPDATE timers SET fired_at = %s WHERE id = %s", (now, timer_id))
            run = conn.execute("SELECT * FROM runs WHERE id = %s", (timer["run_id"],)).fetchone()
            assert run is not None
            append_fact(conn, event_id=event_id, run_id=timer["run_id"], type="TimerExpired",
                        payload={"timerId": str(timer_id), "kind": timer["kind"],
                                 "workflowId": str(timer["workflow_id"]), "dueAt": iso_utc(timer["due_at"]),
                                 **timer["payload"]},
                        occurred_at=run_now(run, wall), actor_id=None, correlation_id=timer["correlation_id"])
            fired += 1
    return fired


def sweep_missed_commitments(pool: ConnectionPool, wall: WallClock) -> int:
    """A fixed start that passes without a start is a missed commitment: alert and escalate, never fake
    attendance."""
    raised = 0
    with transaction(pool) as conn:
        rows = conn.execute(
            "SELECT a.event_id, a.run_id, a.key, a.fixed_start, o.state FROM activities a JOIN orders o"
            " ON o.event_id = a.event_id AND o.activity_id = a.id JOIN runs r ON r.id = a.run_id"
            " WHERE r.status = 'live' AND a.fixed_start IS NOT NULL AND o.state IN ('PLANNED', 'READY', 'HOLD')"
            f" AND a.fixed_start < {_RUN_NOW_SQL}"
            " AND NOT EXISTS (SELECT 1 FROM alerts x WHERE x.event_id = a.event_id AND x.kind = 'MISSED_COMMITMENT'"
            " AND x.ref = a.key)", {"wall": wall()}).fetchall()
        for r in rows:
            event = lock_event(conn, r["event_id"])
            run = conn.execute("SELECT * FROM runs WHERE id = %s", (r["run_id"],)).fetchone()
            assert run is not None
            if raise_alert(conn, event_id=r["event_id"], run_id=r["run_id"], kind="MISSED_COMMITMENT", ref=r["key"],
                           severity="critical", params={"fixedStart": iso_utc(r["fixed_start"]), "state": r["state"]},
                           at=run_now(run, wall)):
                raised += 1
                notify(conn, r["event_id"], event["last_seq"], "Alert")
    return raised


