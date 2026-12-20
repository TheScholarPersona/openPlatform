"""Solve jobs. A job pins the revision and facts version it was created from; stale results are discarded."""

from __future__ import annotations

import uuid
from datetime import datetime

import psycopg

from .db import Row


def enqueue(conn: psycopg.Connection[Row], *, event: Row, run_id: uuid.UUID, workflow_id: uuid.UUID | None,
            request_ids: list[uuid.UUID], requested_by: uuid.UUID | None, now: datetime) -> uuid.UUID:
    job_id = uuid.uuid4()
    conn.execute(
        "INSERT INTO jobs (id, event_id, run_id, workflow_id, base_revision, facts_version, request_ids, requested_by,"
        " status, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'QUEUED',%s)",
        (job_id, event["id"], run_id, workflow_id, event["current_revision"], event["facts_version"], request_ids,
         requested_by, now))
    return job_id


def pending_request_ids(conn: psycopg.Connection[Row], event_id: uuid.UUID, run_id: uuid.UUID) -> list[uuid.UUID]:
    rows = conn.execute("SELECT id FROM requests WHERE event_id = %s AND run_id = %s AND status = 'PENDING'"
                        " ORDER BY created_at, id", (event_id, run_id)).fetchall()
    return [r["id"] for r in rows]
