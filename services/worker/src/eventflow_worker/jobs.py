"""Solve job runner.

1. Claim a queued job (or one whose lease expired) in a short transaction.
2. Read a consistent snapshot; discard the job as STALE if the revision or facts version moved.
3. Solve outside any transaction (the solver never sees expected outcomes; candidates are validated).
4. In one transaction under the event lock: re-check staleness, insert proposals, finish the job and
   append ProposalReady or ProposalBlocked. Nothing is ever published automatically.
"""

from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime, timedelta
from typing import Any

from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from eventflow_domain.proposal import build_payload, expires_at
from eventflow_domain.timeutil import iso_utc
from eventflow_store.clock import WallClock, run_now
from eventflow_store.db import Row, transaction
from eventflow_store.facts import append_fact, lock_event
from eventflow_store.problem import ProblemMapping, RunState, load_state, to_problem

from .solver import SolveResult, solve

log = logging.getLogger("eventflow.jobs")

LEASE_SECONDS = 30
MAX_ATTEMPTS = 3


def _ttl() -> int:
    return int(os.environ.get("PROPOSAL_TTL_SECONDS", "120"))


def _claim(pool: ConnectionPool, wall: datetime) -> Row | None:
    with transaction(pool) as conn:
        return conn.execute(
            "UPDATE jobs SET status = 'RUNNING', attempts = attempts + 1, leased_until = %s"
            " WHERE id = (SELECT id FROM jobs WHERE status = 'QUEUED' OR (status = 'RUNNING' AND leased_until < %s)"
            " ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING *",
            (wall + timedelta(seconds=LEASE_SECONDS), wall)).fetchone()


def _is_stale(event: Row, job: Row, run_id: uuid.UUID | None) -> bool:
    return (event["current_revision"] != job["base_revision"] or event["facts_version"] != job["facts_version"]
            or run_id != job["run_id"])


def _finish_stale(pool: ConnectionPool, job: Row, wall: datetime, why: str) -> None:
    with transaction(pool) as conn:
        conn.execute("UPDATE jobs SET status = 'STALE', finished_at = %s, result = %s WHERE id = %s"
                     " AND status = 'RUNNING'", (wall, Jsonb({"reason": why}), job["id"]))
    log.info("job discarded as stale", extra={"jobId": str(job["id"]), "reason": why})


def run_next_job(pool: ConnectionPool, wall: WallClock, seconds: float) -> bool:
    job = _claim(pool, wall())
    if job is None:
        return False
    if job["attempts"] > MAX_ATTEMPTS:
        _finish(pool, job, wall, None, None, SolveResult("UNKNOWN"), failed=True)
        return True
    with transaction(pool) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        try:
            state = load_state(conn, job["event_id"], wall)
        except LookupError:
            state = None
        if state is None or _is_stale(state.event, job, state.run["id"]):
            mapping = None
        else:
            try:
                problem, mapping = to_problem(state, job["request_ids"])
            except KeyError:  # a selected request is no longer pending
                mapping = None
    if state is None or mapping is None:
        _finish_stale(pool, job, wall(), "STATE_CHANGED")
        return True
    result = solve(problem, required=frozenset(mapping.request_ids), time_limit=seconds,
                   workers=int(os.environ.get("SOLVER_WORKERS", "1")))
    _finish(pool, job, wall, state, (problem, mapping), result)
    return True


def _refs(state: RunState, mapping: ProblemMapping) -> tuple[dict[str, str], dict[str, str]]:
    ids = {k: f"activity:{v}" for k, v in mapping.activity_ids.items()}
    ids.update({k: f"request:{v}" for k, v in mapping.request_ids.items()})
    titles = {a["key"]: a["title"] for a in state.activities.values()}
    titles.update({k: state.requests[v]["payload"]["title"] for k, v in mapping.request_ids.items()})
    return ids, titles


def _finish(pool: ConnectionPool, job: Row, wall: WallClock, state: RunState | None, solved: Any,
            result: SolveResult, failed: bool = False) -> None:
    with transaction(pool) as conn:
        event = lock_event(conn, job["event_id"])
        current = conn.execute("SELECT * FROM jobs WHERE id = %s FOR UPDATE", (job["id"],)).fetchone()
        if current is None or current["status"] != "RUNNING" or current["attempts"] != job["attempts"]:
            return  # another worker took over after the lease expired
        run = conn.execute("SELECT * FROM runs WHERE event_id = %s AND id = %s", (event["id"], job["run_id"])
                           ).fetchone()
        if not failed and (run is None or _is_stale(event, job, job["run_id"]) or run["status"] == "closed"):
            conn.execute("UPDATE jobs SET status = 'STALE', finished_at = %s, result = %s WHERE id = %s",
                         (wall(), Jsonb({"reason": "STATE_CHANGED"}), job["id"]))
            return
        assert run is not None
        now = run_now(run, wall)
        summary: dict[str, Any] = {
            "status": result.status, "optimal": result.optimal, "timedOut": result.timed_out,
            "elapsedMs": result.elapsed_ms, "rejectedByValidator": result.rejected_by_validator,
            "explanation": result.explanation, "explanationVerified": result.explanation_verified,
        }
        proposal_ids: list[str] = []
        if result.candidates and state is not None:
            problem, mapping = solved
            ids, titles = _refs(state, mapping)
            for rank, candidate in enumerate(result.candidates, start=1):
                payload = build_payload(problem, candidate.schedule, candidate.objective, candidate.optimal,
                                        to_instant=state.instant, ids=ids, titles=titles)
                payload["requestIds"] = [str(v) for v in mapping.request_ids.values()]
                payload["jobId"] = str(job["id"])
                pid = uuid.uuid4()
                conn.execute(
                    "INSERT INTO proposals (id, event_id, run_id, job_id, rank, base_revision, facts_version, status,"
                    " payload, expires_at, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,'READY',%s,%s,%s)",
                    (pid, event["id"], job["run_id"], job["id"], rank, job["base_revision"], job["facts_version"],
                     Jsonb(payload), expires_at(problem, candidate.schedule, now, _ttl(), state.instant), now))
                proposal_ids.append(str(pid))
        elif state is not None and solved is not None:
            _, mapping = solved
            ids, titles = _refs(state, mapping)
            for item in summary["explanation"]:
                item["titles"] = [titles.get(r) for r in item["refs"]]
                item["refIds"] = [ids.get(r) for r in item["refs"]]
                if "data" in item:
                    for k in ("fixedStart", "forecastEnd", "now", "horizon", "latestEnd"):
                        if isinstance(item["data"].get(k), int):
                            item["data"][k] = iso_utc(state.instant(item["data"][k]))
        summary["proposalIds"] = proposal_ids
        conn.execute("UPDATE jobs SET status = %s, outcome = %s, result = %s, finished_at = %s, leased_until = NULL"
                     " WHERE id = %s", ("FAILED" if failed else "DONE", result.status, Jsonb(summary), wall(),
                                        job["id"]))
        workflow_id = str(job["workflow_id"]) if job["workflow_id"] else None
        base = {"jobId": str(job["id"]), "workflowId": workflow_id, "baseRevision": job["base_revision"],
                "factsVersion": job["facts_version"]}
        if proposal_ids:
            append_fact(conn, event_id=event["id"], run_id=job["run_id"], type="ProposalReady",
                        payload={**base, "proposalIds": proposal_ids, "optimal": result.optimal},
                        occurred_at=now, actor_id=None)
        else:
            append_fact(conn, event_id=event["id"], run_id=job["run_id"], type="ProposalBlocked",
                        payload={**base, "outcome": result.status, "explanation": summary["explanation"],
                                 "verified": result.explanation_verified},
                        occurred_at=now, actor_id=None)
    log.info("job finished", extra={"jobId": str(job["id"]), "outcome": result.status,
                                     "elapsedMs": result.elapsed_ms, "proposals": len(proposal_ids)})

