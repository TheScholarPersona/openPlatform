"""Plan and decide: requests, on-demand proposals, approval (publish), rejection, acknowledgement,
forward-only rollback and live rule changes (API.md "Plan and decide", EVENT_ENGINE.md).

Approval is the only way a timing change reaches anyone. It runs in one transaction under the event
lock. It re-checks role, revision, facts version, expiry and explicit consents, and it re-validates the
schedule with the independent validator against the state at that moment. Notifications are created
later, by the consumer of the committed PlanPublished fact, so a rolled-back approval notifies nobody.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from eventflow_domain.model import EdgeSpec, Schedule, Slot, find_cycle
from eventflow_domain.proposal import build_payload, expires_at
from eventflow_domain.timeutil import TimeInputError, iso_utc, parse_instant
from eventflow_domain.validator import validate
from eventflow_store.clock import WallClock, run_now
from eventflow_store.db import Row
from eventflow_store.execution import evaluate_readiness
from eventflow_store.facts import append_fact, audit, lock_event
from eventflow_store.jobs import enqueue
from eventflow_store.problem import current_run, load_state, request_key, to_problem
from eventflow_store.workflow import cancel_timer, open_workflow, schedule_timer, start_or_get, transition

from ..context import Membership, require_role
from ..errors import conflict, forbidden, invalid, not_found

PROPOSAL_TTL_SECONDS = 120


def _live_run(conn: psycopg.Connection[Row], event_id: uuid.UUID) -> Row:
    run = current_run(conn, event_id)
    if run is None or run["status"] != "live":
        raise conflict("RUN_NOT_LIVE", "The event is not live")
    return run


def _refresh(event_id: uuid.UUID) -> str:
    return f"/api/v1/events/{event_id}/snapshot"


def _check_current(event: Row, base_revision: int, facts_version: int) -> None:
    if event["current_revision"] != base_revision or event["facts_version"] != facts_version:
        raise conflict("STALE_STATE", "The plan changed since this view was loaded",
                       currentRevision=event["current_revision"], factsVersion=event["facts_version"],
                       refresh=_refresh(event["id"]))


def _activity_ids(conn: psycopg.Connection[Row], event_id: uuid.UUID, run_id: uuid.UUID) -> dict[uuid.UUID, Row]:
    return {r["id"]: r for r in conn.execute(
        "SELECT a.id, a.key, o.state FROM activities a JOIN orders o ON o.activity_id = a.id"
        " WHERE a.event_id = %s AND a.run_id = %s", (event_id, run_id))}


# --- requests ---------------------------------------------------------------------------------------

def create_request(conn: psycopg.Connection[Row], event_id: uuid.UUID, member: Membership, body: dict[str, Any], *,
                   wall: WallClock, correlation_id: uuid.UUID | None) -> dict[str, Any]:
    """A pending request changes nothing until a proposal that includes it is approved."""
    require_role(member, "coordinator", "contributor")
    event = lock_event(conn, event_id)
    run = _live_run(conn, event_id)
    now = run_now(run, wall)
    fields: dict[str, str] = {}
    resources = {str(r["id"]) for r in conn.execute("SELECT id FROM resources WHERE event_id = %s", (event_id,))}
    for rid in body["resourceIds"]:
        if rid not in resources:
            fields["resourceIds"] = f"Unknown resource {rid}"
    acts = _activity_ids(conn, event_id, run["id"])
    for name in ("predecessorIds", "successorIds"):
        for aid in body.get(name) or []:
            row = acts.get(uuid.UUID(aid))
            if row is None or row["state"] == "CANCELLED":
                fields[name] = f"Unknown activity {aid}"
            elif name == "successorIds" and row["state"] in ("ACTIVE", "DONE"):
                fields[name] = f"Activity {row['key']} has already started"
    earliest = None
    if body.get("earliestStart"):
        try:
            earliest = iso_utc(parse_instant(body["earliestStart"], event["timezone"]))
        except TimeInputError as exc:
            fields["earliestStart"] = exc.code
    if fields:
        raise invalid("INVALID_REQUEST", "The request is not valid", fields)
    payload = {"title": body["title"], "durationMinutes": body["durationMinutes"], "earliestStart": earliest,
               "resourceIds": sorted(set(body["resourceIds"])), "predecessorIds": body.get("predecessorIds") or [],
               "successorIds": body.get("successorIds") or [], "zone": body.get("zone")}
    request_id = uuid.uuid4()
    conn.execute("INSERT INTO requests (id, event_id, run_id, requested_by, status, payload, created_at)"
                 " VALUES (%s,%s,%s,%s,'PENDING',%s,%s)",
                 (request_id, event_id, run["id"], member.user_id, Jsonb(payload), now))
    audit(conn, event_id=event_id, actor_id=member.user_id, action="request.created", entity="request",
          entity_id=request_id, data=payload, correlation_id=correlation_id, at=now)
    envelope = append_fact(conn, event_id=event_id, run_id=run["id"], type="ActivityRequested",
                           payload={"requestId": str(request_id), **payload}, occurred_at=now,
                           actor_id=member.user_id, correlation_id=correlation_id)
    return {"requestId": str(request_id), "key": request_key(request_id), "status": "PENDING",
            "factsVersion": envelope["factsVersion"]}


# --- proposals --------------------------------------------------------------------------------------

def request_proposals(conn: psycopg.Connection[Row], event_id: uuid.UUID, member: Membership, *, base_revision: int,
                      facts_version: int, request_ids: list[uuid.UUID], wall: WallClock,
                      correlation_id: uuid.UUID | None) -> dict[str, Any]:
    """Recompute on demand. The job is attached to the open replan workflow."""
    require_role(member, "coordinator")
    event = lock_event(conn, event_id)
    run = _live_run(conn, event_id)
    _check_current(event, base_revision, facts_version)
    pending = {r["id"] for r in conn.execute("SELECT id FROM requests WHERE event_id = %s AND run_id = %s"
                                             " AND status = 'PENDING'", (event_id, run["id"]))}
    unknown = [str(r) for r in request_ids if r not in pending]
    if unknown:
        raise invalid("UNKNOWN_REQUEST", "Requests are not pending", {"requestIds": ", ".join(unknown)})
    now = run_now(run, wall)
    workflow, _ = start_or_get(conn, event_id=event_id, run=run, correlation_id=correlation_id, now=now)
    cancel_timer(conn, workflow["id"], "coalesce")
    if workflow["state"] == "REVIEW":
        workflow = transition(conn, workflow, "RECEIVED", now, {"recompute": True})
    job_id = enqueue(conn, event=event, run_id=run["id"], workflow_id=workflow["id"],
                     request_ids=sorted(set(request_ids)), requested_by=member.user_id, now=now)
    transition(conn, workflow, "SOLVING", now, {"jobId": str(job_id)})
    audit(conn, event_id=event_id, actor_id=member.user_id, action="proposals.requested", entity="job",
          entity_id=job_id, data={"requestIds": [str(r) for r in request_ids]}, correlation_id=correlation_id, at=now)
    return {"jobId": str(job_id), "status": "QUEUED", "workflowId": str(workflow["id"])}


def job_vo(conn: psycopg.Connection[Row], event_id: uuid.UUID, job_id: uuid.UUID, member: Membership
           ) -> dict[str, Any]:
    require_role(member, "coordinator")
    job = conn.execute("SELECT * FROM jobs WHERE event_id = %s AND id = %s", (event_id, job_id)).fetchone()
    if job is None:
        raise not_found("Job")
    result = job["result"] or {}
    return {"jobId": str(job["id"]), "status": job["status"], "outcome": job["outcome"],
            "proposalIds": result.get("proposalIds", []), "explanation": result.get("explanation", []),
            "explanationVerified": result.get("explanationVerified", False), "optimal": result.get("optimal"),
            "timedOut": result.get("timedOut"), "elapsedMs": result.get("elapsedMs"),
            "baseRevision": job["base_revision"], "factsVersion": job["facts_version"],
            "createdAt": iso_utc(job["created_at"]), "finishedAt": iso_utc(job["finished_at"])}


def proposal_vo(conn: psycopg.Connection[Row], event_id: uuid.UUID, proposal_id: uuid.UUID, member: Membership
                ) -> dict[str, Any]:
    require_role(member, "coordinator")
    p = conn.execute("SELECT * FROM proposals WHERE event_id = %s AND id = %s", (event_id, proposal_id)).fetchone()
    if p is None:
        raise not_found("Proposal")
    payload = p["payload"]
    changed = {c["key"]: c for c in payload.get("changes", [])}
    impacted: dict[str, dict[str, Any]] = {}
    for m in conn.execute("SELECT m.user_id, u.display_name, r.key FROM memberships m JOIN users u ON u.id = m.user_id"
                          " JOIN resources r ON r.id = m.resource_id WHERE m.event_id = %s AND m.role = 'contributor'"
                          " ORDER BY u.display_name", (event_id,)):
        keys = sorted(k for k, c in changed.items() if m["key"] in c["resources"])
        if keys:
            impacted[str(m["user_id"])] = {"userId": str(m["user_id"]), "displayName": m["display_name"],
                                           "resource": m["key"], "changes": keys}
    return {"proposalId": str(p["id"]), "status": p["status"], "rank": p["rank"], "jobId": str(p["job_id"]),
            "baseRevision": p["base_revision"], "factsVersion": p["facts_version"],
            "expiresAt": iso_utc(p["expires_at"]), "createdAt": iso_utc(p["created_at"]), "reason": p["reason"],
            "decidedAt": iso_utc(p["decided_at"]), **payload, "impactedAssignments": list(impacted.values())}


def _lock_proposal(conn: psycopg.Connection[Row], event_id: uuid.UUID, proposal_id: uuid.UUID) -> Row:
    p = conn.execute("SELECT * FROM proposals WHERE event_id = %s AND id = %s FOR UPDATE",
                     (event_id, proposal_id)).fetchone()
    if p is None:
        raise not_found("Proposal")
    if p["status"] != "READY":
        raise conflict("PROPOSAL_NOT_READY", f"The proposal is {p['status'].lower()}", status=p["status"],
                       refresh=_refresh(event_id))
    return p


def approve(conn: psycopg.Connection[Row], event_id: uuid.UUID, proposal_id: uuid.UUID, member: Membership, *,
            base_revision: int, facts_version: int, consents: list[str], wall: WallClock,
            correlation_id: uuid.UUID | None) -> dict[str, Any]:
    require_role(member, "coordinator")
    event = lock_event(conn, event_id)
    run = _live_run(conn, event_id)
    proposal = _lock_proposal(conn, event_id, proposal_id)
    if proposal["run_id"] != run["id"]:
        raise conflict("PROPOSAL_NOT_READY", "The proposal belongs to another run", refresh=_refresh(event_id))
    if base_revision != proposal["base_revision"] or facts_version != proposal["facts_version"]:
        raise conflict("STALE_STATE", "The proposal does not match the reviewed state", refresh=_refresh(event_id))
    _check_current(event, base_revision, facts_version)
    now = run_now(run, wall)
    if now >= proposal["expires_at"]:
        raise conflict("PROPOSAL_EXPIRED", "The proposal expired; request a fresh one", refresh=_refresh(event_id))
    payload = proposal["payload"]
    needed = {c["ref"] for c in payload.get("requiresConsent", [])}
    missing = sorted(needed - set(consents))
    if missing:
        raise invalid("CONSENT_REQUIRED", "Omitted or shortened work needs explicit consent",
                      {"consents": ", ".join(missing)})
    job = conn.execute("SELECT * FROM jobs WHERE event_id = %s AND id = %s", (event_id, proposal["job_id"])).fetchone()
    assert job is not None
    workflow = open_workflow(conn, run["id"])
    if workflow is None or workflow["id"] != job["workflow_id"] or workflow["state"] != "REVIEW":
        raise conflict("WORKFLOW_BUSY", "A newer computation is running for this event", refresh=_refresh(event_id))

    # independent re-validation against the state at approval time
    request_ids = [uuid.UUID(r) for r in payload.get("requestIds", [])]
    state = load_state(conn, event_id, wall)
    try:
        problem, mapping = to_problem(state, request_ids)
    except KeyError as exc:
        raise conflict("STALE_STATE", "A request in this proposal is no longer pending",
                       refresh=_refresh(event_id)) from exc
    slots = {s["key"]: s for s in payload["slots"]}
    schedule = Schedule({k: Slot(state.minutes(datetime.fromisoformat(s["start"])) or 0,
                                 state.minutes(datetime.fromisoformat(s["end"])) or 0, s["present"])
                         for k, s in slots.items()})
    violations = validate(problem, schedule, required=frozenset(mapping.request_ids))
    if violations:
        raise conflict("PROPOSAL_INVALID", "The proposal no longer satisfies the plan rules",
                       violations=[{"code": v.code, "refs": list(v.refs), "detail": v.detail} for v in violations],
                       refresh=_refresh(event_id))

    revision = event["current_revision"] + 1
    conn.execute("INSERT INTO plans (event_id, revision, run_id, kind, proposal_id, approved_by, approved_at)"
                 " VALUES (%s,%s,%s,'published',%s,%s,%s)",
                 (event_id, revision, run["id"], proposal_id, member.user_id, now))
    activity_of = dict(mapping.activity_ids)
    for key, request_id in mapping.request_ids.items():
        activity_of[key] = _create_requested_activity(conn, event_id, run["id"], key, state.requests[request_id],
                                                      member.user_id, now)
    added, omitted, shortened = [], [], []
    for key, slot in schedule.slots.items():
        aid = activity_of[key]
        spec = problem.by_key()[key]
        if not slot.present:
            conn.execute("UPDATE orders SET state = 'CANCELLED', hold_reason = %s, row_version = row_version + 1,"
                         " updated_at = %s WHERE event_id = %s AND activity_id = %s AND state IN"
                         " ('PLANNED', 'READY', 'HOLD')", ("Omitted with consent", now, event_id, aid))
            omitted.append(key)
            continue
        if slot.end <= slot.start:
            continue
        if spec.requested:
            added.append(key)
        elif spec.status.value == "pending" and slot.end - slot.start < spec.planned_minutes:
            conn.execute("UPDATE activities SET planned_minutes = %s, min_minutes = LEAST(min_minutes, %s)"
                         " WHERE id = %s", (slot.end - slot.start, slot.end - slot.start, aid))
            shortened.append(key)
        conn.execute("INSERT INTO slots (event_id, revision, activity_id, start_at, end_at) VALUES (%s,%s,%s,%s,%s)",
                     (event_id, revision, aid, state.instant(slot.start), state.instant(slot.end)))
    conn.execute("UPDATE events SET current_revision = %s WHERE id = %s", (revision, event_id))
    conn.execute("UPDATE proposals SET status = 'APPROVED', decided_by = %s, decided_at = %s WHERE id = %s",
                 (member.user_id, now, proposal_id))
    conn.execute("UPDATE proposals SET status = 'SUPERSEDED', reason = 'OTHER_PROPOSAL_APPROVED', decided_at = %s"
                 " WHERE event_id = %s AND run_id = %s AND status = 'READY'", (now, event_id, run["id"]))
    transition(conn, workflow, "PUBLISHED", now, {"revision": revision, "proposalId": str(proposal_id)})
    data = {"revision": revision, "previousRevision": revision - 1, "workflowId": str(workflow["id"]),
            "proposalId": str(proposal_id), "added": added, "omitted": omitted, "shortened": shortened,
            "consents": sorted(consents)}
    audit(conn, event_id=event_id, actor_id=member.user_id, action="proposal.approved", entity="proposal",
          entity_id=proposal_id, data=data, correlation_id=correlation_id, at=now)
    envelope = append_fact(conn, event_id=event_id, run_id=run["id"], type="PlanPublished", payload=data,
                           occurred_at=now, actor_id=member.user_id, correlation_id=correlation_id)
    evaluate_readiness(conn, event_id=event_id, run_id=run["id"], now=now, actor_id=member.user_id,
                       correlation_id=correlation_id)
    return {"revision": revision, "proposalId": str(proposal_id), "factsVersion": envelope["factsVersion"],
            "publishedAt": iso_utc(now)}


def _create_requested_activity(conn: psycopg.Connection[Row], event_id: uuid.UUID, run_id: uuid.UUID, key: str,
                               request: Row, actor_id: uuid.UUID, now: datetime) -> uuid.UUID:
    p = request["payload"]
    aid = uuid.uuid4()
    minutes = int(p["durationMinutes"])
    conn.execute("INSERT INTO activities (id, event_id, run_id, key, title, zone, earliest, min_minutes,"
                 " planned_minutes) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                 (aid, event_id, run_id, key, p["title"], p.get("zone"), p.get("earliestStart"), minutes, minutes))
    for rid in p.get("resourceIds", []):
        conn.execute("INSERT INTO demands (event_id, activity_id, resource_id, units) VALUES (%s,%s,%s,1)",
                     (event_id, aid, uuid.UUID(rid)))
    for pred in p.get("predecessorIds", []):
        conn.execute("INSERT INTO edges (event_id, before_id, after_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                     (event_id, uuid.UUID(pred), aid))
    for succ in p.get("successorIds", []):
        conn.execute("INSERT INTO edges (event_id, before_id, after_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                     (event_id, aid, uuid.UUID(succ)))
    conn.execute("INSERT INTO orders (id, event_id, run_id, activity_id, state, updated_at) VALUES"
                 " (%s,%s,%s,%s,'PLANNED',%s)", (uuid.uuid4(), event_id, run_id, aid, now))
    conn.execute("UPDATE requests SET status = 'APPROVED', activity_id = %s, decided_at = %s, decided_by = %s"
                 " WHERE id = %s", (aid, now, actor_id, request["id"]))
    return aid


def reject(conn: psycopg.Connection[Row], event_id: uuid.UUID, proposal_id: uuid.UUID, member: Membership, *,
           reason: str, wall: WallClock, correlation_id: uuid.UUID | None) -> dict[str, Any]:
    """Rejection closes that proposal only; the live conflict stays visible."""
    require_role(member, "coordinator")
    lock_event(conn, event_id)
    run = _live_run(conn, event_id)
    proposal = _lock_proposal(conn, event_id, proposal_id)
    now = run_now(run, wall)
    conn.execute("UPDATE proposals SET status = 'REJECTED', reason = %s, decided_by = %s, decided_at = %s"
                 " WHERE id = %s", (reason, member.user_id, now, proposal_id))
    job = conn.execute("SELECT workflow_id FROM jobs WHERE id = %s", (proposal["job_id"],)).fetchone()
    workflow_id = str(job["workflow_id"]) if job and job["workflow_id"] else None
    audit(conn, event_id=event_id, actor_id=member.user_id, action="proposal.rejected", entity="proposal",
          entity_id=proposal_id, data={"reason": reason}, correlation_id=correlation_id, at=now)
    append_fact(conn, event_id=event_id, run_id=run["id"], type="ProposalRejected",
                payload={"proposalId": str(proposal_id), "workflowId": workflow_id, "reason": reason},
                occurred_at=now, actor_id=member.user_id, correlation_id=correlation_id)
    return {"proposalId": str(proposal_id), "status": "REJECTED"}


# --- acknowledgements -------------------------------------------------------------------------------

def acknowledge(conn: psycopg.Connection[Row], event_id: uuid.UUID, notification_id: uuid.UUID,
                member: Membership, *, wall: WallClock, correlation_id: uuid.UUID | None) -> dict[str, Any]:
    lock_event(conn, event_id)
    n = conn.execute("SELECT * FROM notifications WHERE event_id = %s AND id = %s FOR UPDATE",
                     (event_id, notification_id)).fetchone()
    if n is None:
        raise not_found("Notification")
    if n["recipient_id"] != member.user_id:
        raise forbidden("Only the recipient can acknowledge this instruction")
    if n["status"] == "SUPERSEDED":
        raise conflict("NOTIFICATION_SUPERSEDED", "A newer instruction replaced this one", refresh=_refresh(event_id))
    if n["status"] == "ACKNOWLEDGED":
        return {"notificationId": str(n["id"]), "status": "ACKNOWLEDGED", "acknowledgedAt": iso_utc(n["acked_at"])}
    run = conn.execute("SELECT * FROM runs WHERE event_id = %s AND id = %s", (event_id, n["run_id"])).fetchone()
    assert run is not None
    now = run_now(run, wall)
    conn.execute("UPDATE notifications SET status = 'ACKNOWLEDGED', acked_at = %s WHERE id = %s", (now, n["id"]))
    audit(conn, event_id=event_id, actor_id=member.user_id, action="instruction.acknowledged", entity="notification",
          entity_id=n["id"], data={"revision": n["revision"]}, correlation_id=correlation_id, at=now)
    append_fact(conn, event_id=event_id, run_id=run["id"], type="InstructionAcknowledged",
                payload={"notificationId": str(n["id"]), "revision": n["revision"], "orderId": str(n["order_id"])},
                occurred_at=now, actor_id=member.user_id, correlation_id=correlation_id)
    return {"notificationId": str(n["id"]), "status": "ACKNOWLEDGED", "acknowledgedAt": iso_utc(now)}


# --- forward-only rollback and live rule changes --------------------------------------------------------

def rollback(conn: psycopg.Connection[Row], event_id: uuid.UUID, member: Membership, *, target_revision: int,
             base_revision: int, facts_version: int, wall: WallClock, correlation_id: uuid.UUID | None
             ) -> dict[str, Any]:
    """Propose the timing of an earlier revision as a new revision. Nothing is rewritten in place; the
    candidate is validated against the current facts (work that started stays frozen, nothing is
    backdated) and still needs an approval."""
    require_role(member, "coordinator")
    event = lock_event(conn, event_id)
    run = _live_run(conn, event_id)
    _check_current(event, base_revision, facts_version)
    if not 1 <= target_revision < event["current_revision"]:
        raise invalid("INVALID_REVISION", "Choose an earlier published revision", {"targetRevision": "out of range"})
    state = load_state(conn, event_id, wall)
    problem, mapping = to_problem(state)
    old = {r["activity_id"]: r for r in conn.execute("SELECT * FROM slots WHERE event_id = %s AND revision = %s",
                                                     (event_id, target_revision))}
    slots: dict[str, Slot] = {}
    for spec in problem.activities:
        aid = mapping.activity_ids[spec.key]
        if spec.status.value == "pending":
            src = old.get(aid) or state.slots.get(aid)
            if src is None:
                raise conflict("ROLLBACK_INVALID", f"{spec.key} has no slot to restore")
            start = state.minutes(src["start_at"]) or 0
            slots[spec.key] = Slot(start, state.minutes(src["end_at"]) or 0, True)
        else:
            start = spec.actual_start or 0
            end = spec.actual_end if spec.actual_end is not None else max(spec.forecast_end or 0, problem.now,
                                                                          start + spec.planned_minutes)
            slots[spec.key] = Slot(start, end, True)
    schedule = Schedule(slots)
    violations = validate(problem, schedule)
    if violations:
        raise conflict("ROLLBACK_INVALID", "The earlier timing is no longer feasible",
                       violations=[{"code": v.code, "refs": list(v.refs), "detail": v.detail} for v in violations])
    now = run_now(run, wall)
    workflow, _ = start_or_get(conn, event_id=event_id, run=run, correlation_id=correlation_id, now=now)
    cancel_timer(conn, workflow["id"], "coalesce")
    for target in {"RECEIVED": ("SOLVING", "REVIEW"), "BLOCKED": ("SOLVING", "REVIEW"),
                   "SOLVING": ("REVIEW",)}.get(workflow["state"], ()):
        workflow = transition(conn, workflow, target, now, {"rollbackTo": target_revision})
    job_id = enqueue(conn, event=event, run_id=run["id"], workflow_id=workflow["id"], request_ids=[],
                     requested_by=member.user_id, now=now)
    ids = {k: f"activity:{v}" for k, v in mapping.activity_ids.items()}
    titles = {a["key"]: a["title"] for a in state.activities.values()}
    payload = build_payload(problem, schedule, {"targetRevision": target_revision}, True, to_instant=state.instant,
                            ids=ids, titles=titles)
    payload.update({"requestIds": [], "jobId": str(job_id), "rollbackTo": target_revision})
    proposal_id = uuid.uuid4()
    expiry = expires_at(problem, schedule, now, PROPOSAL_TTL_SECONDS, state.instant)
    conn.execute("UPDATE jobs SET status = 'DONE', outcome = 'FEASIBLE', finished_at = %s, result = %s WHERE id = %s",
                 (now, Jsonb({"status": "FEASIBLE", "kind": "rollback",
                                                 "proposalIds": [str(proposal_id)]}), job_id))
    conn.execute("INSERT INTO proposals (id, event_id, run_id, job_id, rank, base_revision, facts_version, status,"
                 " payload, expires_at, created_at) VALUES (%s,%s,%s,%s,1,%s,%s,'READY',%s,%s,%s)",
                 (proposal_id, event_id, run["id"], job_id, event["current_revision"], event["facts_version"],
                  Jsonb(payload), expiry, now))
    schedule_timer(conn, event_id=event_id, workflow_id=workflow["id"], kind="proposal_expiry", clock="run",
                   due_at=expiry)
    audit(conn, event_id=event_id, actor_id=member.user_id, action="rollback.proposed", entity="proposal",
          entity_id=proposal_id, data={"targetRevision": target_revision}, correlation_id=correlation_id, at=now)
    append_fact(conn, event_id=event_id, run_id=run["id"], type="ProposalReady",
                payload={"jobId": str(job_id), "workflowId": str(workflow["id"]), "proposalIds": [str(proposal_id)],
                         "baseRevision": event["current_revision"], "factsVersion": event["facts_version"],
                         "optimal": True, "rollbackTo": target_revision},
                occurred_at=now, actor_id=member.user_id, correlation_id=correlation_id)
    return {"proposalId": str(proposal_id), "jobId": str(job_id), "expiresAt": iso_utc(expiry)}


def change_dependency(conn: psycopg.Connection[Row], event_id: uuid.UUID, member: Membership, *,
                      before_id: uuid.UUID, after_id: uuid.UUID, lag_minutes: int | None, reason: str,
                      wall: WallClock, correlation_id: uuid.UUID | None) -> dict[str, Any]:
    """A human changes an explicit rule (e.g. after a blocker). ``lag_minutes=None`` removes the rule.
    The change is a scheduling-relevant fact and starts a replan; it does not publish anything."""
    require_role(member, "coordinator")
    lock_event(conn, event_id)
    run = _live_run(conn, event_id)
    acts = _activity_ids(conn, event_id, run["id"])
    if before_id not in acts or after_id not in acts or before_id == after_id:
        raise invalid("INVALID_DEPENDENCY", "Unknown activities", {"beforeId": str(before_id),
                                                                   "afterId": str(after_id)})
    existing = conn.execute("SELECT * FROM edges WHERE event_id = %s AND before_id = %s AND after_id = %s FOR UPDATE",
                            (event_id, before_id, after_id)).fetchone()
    if lag_minutes is None:
        if existing is None:
            raise not_found("Dependency")
        conn.execute("DELETE FROM edges WHERE event_id = %s AND before_id = %s AND after_id = %s",
                     (event_id, before_id, after_id))
    else:
        edges = [EdgeSpec(acts[e["before_id"]]["key"], acts[e["after_id"]]["key"]) for e in conn.execute(
            "SELECT before_id, after_id FROM edges WHERE event_id = %s", (event_id,))
            if e["before_id"] in acts and e["after_id"] in acts]
        edges.append(EdgeSpec(acts[before_id]["key"], acts[after_id]["key"]))
        cycle = find_cycle(sorted(a["key"] for a in acts.values()), edges)
        if cycle:
            raise invalid("CYCLIC_DEPENDENCY", "Dependencies would form a cycle", {"afterId": " > ".join(cycle)})
        conn.execute("INSERT INTO edges (event_id, before_id, after_id, lag_minutes) VALUES (%s,%s,%s,%s)"
                     " ON CONFLICT (event_id, before_id, after_id) DO UPDATE SET lag_minutes = EXCLUDED.lag_minutes",
                     (event_id, before_id, after_id, lag_minutes))
    now = run_now(run, wall)
    data = {"kind": "dependency", "before": acts[before_id]["key"], "after": acts[after_id]["key"],
            "beforeId": str(before_id), "afterId": str(after_id), "lagMinutes": lag_minutes,
            "previousLagMinutes": existing["lag_minutes"] if existing else None, "reason": reason}
    audit(conn, event_id=event_id, actor_id=member.user_id, action="dependency.changed", entity="edge",
          entity_id=f"{before_id}>{after_id}", data=data, correlation_id=correlation_id, at=now)
    envelope = append_fact(conn, event_id=event_id, run_id=run["id"], type="PlanEdited", payload=data,
                           occurred_at=now, actor_id=member.user_id, correlation_id=correlation_id)
    return {**data, "factsVersion": envelope["factsVersion"]}

