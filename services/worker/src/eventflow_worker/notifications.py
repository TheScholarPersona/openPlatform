"""In-app instructions after publication, acknowledgements and escalation (RESOURCE_MANAGEMENT.md
"Staff response").

* One instruction per recipient, order and revision (unique key), with old and new time; created only by
  the consumer of the committed PlanPublished fact, so a rolled-back approval can never notify anyone.
* Older unacknowledged instructions for the same recipient and order are superseded (no stale reminders).
* Escalate after two minutes, or at the new start time if that is sooner; manual contact is the fallback.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

import psycopg

from eventflow_domain.timeutil import iso_utc
from eventflow_store.clock import WallClock, run_now
from eventflow_store.db import Row
from eventflow_store.facts import lock_event, notify, raise_alert, resolve_alerts
from eventflow_store.workflow import cancel_timer, schedule_timer, transition

ACK_WINDOW = timedelta(minutes=2)


def changed_assignments(conn: psycopg.Connection[Row], event_id: uuid.UUID, revision: int,
                        previous: int) -> list[Row]:
    return conn.execute(
        """
        SELECT n.activity_id, n.start_at AS new_start, n.end_at AS new_end, o.start_at AS old_start,
               o.end_at AS old_end, ord.id AS order_id, a.key
        FROM slots n
        JOIN activities a ON a.id = n.activity_id
        JOIN orders ord ON ord.event_id = n.event_id AND ord.activity_id = n.activity_id
        LEFT JOIN slots o ON o.event_id = n.event_id AND o.revision = %(prev)s AND o.activity_id = n.activity_id
        WHERE n.event_id = %(event)s AND n.revision = %(rev)s AND ord.state NOT IN ('ACTIVE', 'DONE', 'CANCELLED')
          AND (o.activity_id IS NULL OR o.start_at <> n.start_at OR o.end_at <> n.end_at)
        ORDER BY n.start_at, a.key
        """, {"event": event_id, "rev": revision, "prev": previous}).fetchall()


def on_published(conn: psycopg.Connection[Row], envelope: dict[str, Any], wall: WallClock) -> None:
    event_id = uuid.UUID(envelope["eventId"])
    payload = envelope["payload"]
    revision, previous = int(payload["revision"]), int(payload["previousRevision"])
    event = lock_event(conn, event_id)
    workflow = conn.execute("SELECT * FROM workflows WHERE event_id = %s AND id = %s FOR UPDATE",
                            (event_id, uuid.UUID(payload["workflowId"]))).fetchone()
    run = conn.execute("SELECT * FROM runs WHERE event_id = %s AND id = %s", (event_id,
                                                                             uuid.UUID(envelope["runId"]))).fetchone()
    assert run is not None
    now = run_now(run, wall)
    created = 0
    first_due: datetime | None = None
    for change in changed_assignments(conn, event_id, revision, previous):
        recipients = conn.execute(
            "SELECT DISTINCT m.user_id FROM memberships m JOIN demands d ON d.event_id = m.event_id"
            " AND d.resource_id = m.resource_id WHERE m.event_id = %s AND d.activity_id = %s AND m.role = 'contributor'"
            " ORDER BY m.user_id", (event_id, change["activity_id"])).fetchall()
        for r in recipients:
            due = min(now + ACK_WINDOW, max(change["new_start"], now))
            row = conn.execute(
                "INSERT INTO notifications (id, event_id, run_id, recipient_id, revision, order_id, old_start, old_end,"
                " new_start, new_end, status, sent_at, due_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'SENT',%s,%s)"
                " ON CONFLICT (event_id, recipient_id, revision, order_id) DO NOTHING RETURNING id",
                (uuid.uuid4(), event_id, run["id"], r["user_id"], revision, change["order_id"], change["old_start"],
                 change["old_end"], change["new_start"], change["new_end"], now, due)).fetchone()
            if row is not None:
                created += 1
                first_due = due if first_due is None else min(first_due, due)
            conn.execute("UPDATE notifications SET status = 'SUPERSEDED' WHERE event_id = %s AND recipient_id = %s"
                         " AND order_id = %s AND revision < %s AND status = 'SENT'",
                         (event_id, r["user_id"], change["order_id"], revision))
    if workflow is not None and workflow["state"] == "PUBLISHED":
        if created:
            workflow = transition(conn, workflow, "AWAITING_ACK", now, {"instructions": created})
            assert first_due is not None
            schedule_timer(conn, event_id=event_id, workflow_id=workflow["id"], kind="ack_escalation", clock="run",
                           due_at=first_due, payload={"revision": revision})
        else:
            transition(conn, workflow, "CLOSED", now, {"instructions": 0})
    notify(conn, event_id, event["last_seq"], "NotificationsCreated")


def on_acknowledged(conn: psycopg.Connection[Row], envelope: dict[str, Any], wall: WallClock) -> None:
    event_id = uuid.UUID(envelope["eventId"])
    payload = envelope["payload"]
    lock_event(conn, event_id)
    revision = int(payload["revision"])
    open_count = conn.execute("SELECT count(*) AS n FROM notifications WHERE event_id = %s AND revision = %s"
                              " AND status = 'SENT'", (event_id, revision)).fetchone()
    workflow = conn.execute("SELECT * FROM workflows WHERE event_id = %s AND state = 'AWAITING_ACK'"
                            " AND (context->>'revision')::int = %s FOR UPDATE", (event_id, revision)).fetchone()
    if open_count is not None and open_count["n"] == 0 and workflow is not None:
        run = conn.execute("SELECT * FROM runs WHERE id = %s", (workflow["run_id"],)).fetchone()
        assert run is not None
        now = run_now(run, wall)
        cancel_timer(conn, workflow["id"], "ack_escalation")
        transition(conn, workflow, "CLOSED", now, {"outcome": "acknowledged"})
    if payload.get("notificationId"):
        run = conn.execute("SELECT * FROM runs WHERE event_id = %s AND id = %s",
                           (event_id, uuid.UUID(envelope["runId"]))).fetchone()
        if run is not None:
            resolve_alerts(conn, event_id=event_id, kind="ACK_MISSING", ref=payload["notificationId"],
                           at=run_now(run, wall))


def escalate(conn: psycopg.Connection[Row], *, event_id: uuid.UUID, run: Row, workflow: Row, now: datetime,
             revision: int) -> None:
    rows = conn.execute(
        "UPDATE notifications n SET escalated_at = %s FROM orders o, activities a, users u"
        " WHERE n.event_id = %s AND n.revision = %s AND n.status = 'SENT' AND n.escalated_at IS NULL"
        " AND n.due_at <= %s AND o.id = n.order_id AND a.id = o.activity_id AND u.id = n.recipient_id"
        " RETURNING n.id, a.key, u.display_name, n.new_start",
        (now, event_id, revision, now)).fetchall()
    for r in rows:
        raise_alert(conn, event_id=event_id, run_id=run["id"], kind="ACK_MISSING", ref=str(r["id"]),
                    severity="critical", params={"activity": r["key"], "recipient": r["display_name"],
                                                 "newStart": iso_utc(r["new_start"]), "fallback": "manual contact"},
                    at=now)
    nxt = conn.execute("SELECT min(due_at) AS next FROM notifications WHERE event_id = %s AND revision = %s"
                       " AND status = 'SENT' AND escalated_at IS NULL", (event_id, revision)).fetchone()
    if nxt is not None and nxt["next"] is not None and workflow["state"] == "AWAITING_ACK":
        schedule_timer(conn, event_id=event_id, workflow_id=workflow["id"], kind="ack_escalation", clock="run",
                       due_at=nxt["next"], payload={"revision": revision})
    event = conn.execute("SELECT last_seq FROM events WHERE id = %s", (event_id,)).fetchone()
    assert event is not None
    notify(conn, event_id, event["last_seq"], "Escalated")
