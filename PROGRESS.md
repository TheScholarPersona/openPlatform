# EVENTFLOW implementation progress

This file records what was actually implemented, the commands that were run and their results. Blueprint
files (README, PRD, ARCHITECTURE, …, DEMO_WEDDING.json, verify_demo.py) are kept unchanged as the
contract. Decisions are in `docs/adr/`. Anything not verified is listed as such.

Environment of record: Linux container, Docker 29 (local daemon), Python 3.13.18, uv 0.14.0,
Node 22.23.5, npm 10.9.9. Date: 2026-12-20.

## Pre-flight

```
$ python3 verify_demo.py
Baseline valid
Revised valid
Blocked variant misses dinner by 5 minutes
```

The previous repository README (title line only) was replaced by the blueprint README, as the kit
instructs ("Extract the archive at the root of a fresh project").

## Task 01: Foundation

Implemented:

* Layout: `apps/web`, `services/api`, `services/worker`, `packages/domain`, `packages/store`, `tests`,
  `db/migrations`, `docker/`, `scripts/`, `docs/`.
* Lockfiles: `uv.lock` (Python workspace), `apps/web/package-lock.json`.
* Versioned migrations `V001__core_schema.sql` (all tables from DATABASE.md with UUID keys, composite
  event-scoped foreign keys, append-only triggers on `audit` and `facts`) and `V002__app_role_privileges.sql`.
  The runner records SHA-256 checksums and refuses edited migrations.
* Compose stack `db`, `migrate` (one-shot), `api`, `worker`, `web`, ports bound to 127.0.0.1, health checks.
  Least privilege: runtime role `eventflow_app` without DDL and without UPDATE/DELETE on audit and facts.
* `.env.example` without credentials; `scripts/init-env.sh` generates random local values into `.env`.
* Seed command: synthetic users (`*@eventflow.test`) and the reference wedding through the plan importer.
  The fixture adapter drops `expectedStarts`.
* Makefile targets: `up`, `migrate`, `seed`, `dev`, `lint`, `test`, `e2e`, `verify` (plus `perf`,
  `backup-check`, `openapi`, `down`, `clean`).
* Health probes: `/health/live`, `/health/ready` (schema version check), worker heartbeat, web.
* Prerequisites and probes documented in `docs/SETUP.md`; ADR 0001.

Evidence:

```
$ uv run --locked ruff check . && uv run --locked mypy
All checks passed!
Success: no issues found in 30 source files

$ EVENTFLOW_TEST_DATABASE_URL=… uv run --locked pytest -q
38 passed

$ make up            # clean build of all images
Container eventflow-db-1 Healthy / migrate-1 Exited (0) / api-1 Healthy / web-1 Healthy / worker-1 Healthy
$ make seed          # twice: second run reports the existing event (idempotent)
$ curl -s localhost:8000/health/ready
{"status":"UP","schema":2}
$ psql -U eventflow_app -c "UPDATE audit SET action='x'"   -> ERROR: permission denied for table audit
$ psql -U eventflow_app -c "CREATE TABLE x(i int)"         -> ERROR: permission denied for schema public
```

Tests added: time conversion incl. DST gap/fold and midnight, order transitions, validator (capacity,
travel, missing paths, cycles, frozen actuals), projection, fixture contract (expected revision valid,
blocked variant invalid), migrations (clean install, idempotent rerun, edited migration rejected), seed,
composite keys against cross-event links, append-only logs, health probes.

## Task 02: Identity and state

Implemented:

* Sessions: `POST/GET/DELETE /api/v1/session`. Opaque token in an HttpOnly, SameSite=Lax cookie (Secure by
  default; local http setup sets `COOKIE_SECURE=false`); only its SHA-256 hash is stored. Passwords use
  scrypt. CSRF: double-submit token (`X-CSRF-Token`) on every unsafe method, plus an origin allow-list.
* Membership checks on every event route: non-members get 404 (no ID probing), wrong roles 403.
  Contributors may act only on orders that demand their linked resource; observers cannot write.
* One-use invitations: random token returned once, hashed at rest, expiry (`INVITE_TTL_HOURS`, default
  72 h), redeemed by an atomic `UPDATE … WHERE used_at IS NULL AND expires_at > now`.
* Idempotency on all mutations (`Idempotency-Key` required): stored with the request hash in the same
  transaction; identical retries replay the original response, a reused key with another body is 409.
* Activity/resource editor for the planning phase (edits revision 1 in place, rejects cycles, ambiguous
  local times and activities outside the window; returns validator findings). After go-live the baseline
  is frozen (`409 BASELINE_FROZEN`).
* Order transitions start/complete/forecast/hold/resume/cancel with release guards re-checked in the
  transaction: active revision slot, start window (`EARLY_START_MINUTES`, default 15), completed
  predecessors, capacity and travel time. Resource rows are locked in stable ID order; allocations are
  written in the same transaction as ACTIVE and released only on completion. Optimistic order versions.
  Cancellation needs explicit approval and a review of pending successors.
* Audit trail for every command (append-only table).
* Simulated run clocks (`POST /events/{id}/clock`, simulated runs only) and isolated rehearsal copies.

Evidence:

```
$ EVENTFLOW_TEST_DATABASE_URL=… uv run --locked pytest -q
54 passed
```

Key tests (`tests/integration/test_identity_state.py`): wrong password, revoked session, cookie flags,
missing CSRF/foreign origin/missing idempotency key, non-member and cross-event IDs (404), contributor on
another order and observer writes (403), forecast replay (one fact), stale order version (409), completion
before start, concurrent starts of two orders on a capacity-one person (exactly one 200, one
`RESOURCE_BUSY`, one open lock), start window, travel time between zones, invitation reuse and expiry,
editor before/after go-live, cancellation review, hold/resume, audit records.

## Task 03: Messaging

Implemented:

* Facts are appended with their outbox row in the command transaction under the event lock (gap-free
  per-event sequence, `facts_version` incremented for scheduling-relevant types). `pg_notify` is emitted
  in the same transaction, so rolled-back commands never notify.
* Worker dispatcher: leases batches with `FOR UPDATE SKIP LOCKED`, only the lowest pending sequence per
  event is eligible (ordering), routes by type and schema version to named consumers, records
  `inbox(consumer, message_id)` in each consumer transaction, retries after 1/5/30/120 s and then parks
  with an alert; unknown types/schema versions are parked immediately (quarantine) without blocking later
  messages. Coordinators can pause dispatch, list parked messages and replay with the original ID.
* Persisted, versioned workflow `replan@1` (RECEIVED → SOLVING → REVIEW → PUBLISHED → AWAITING_ACK →
  CLOSED, BLOCKED) with explicit transition table; timers persisted in `timers` (wall clock for the
  300 ms coalescing, run clock for proposal expiry and acknowledgement escalation). Due timers become
  `TimerExpired` facts and go through the same router. A fresh report during review or solving marks
  ready proposals STALE and returns the workflow to RECEIVED.
* Snapshot endpoint (`GET /events/{id}/snapshot`) in a repeatable-read transaction: revision, facts
  version, sequence, baseline/published/forecast timelines, actuals, alerts, requests, instructions and
  pending approvals, filtered by role.
* Live channel `/ws/events/{id}`: session cookie, origin and membership checked before accept; one
  LISTEN connection per API process fans out cursor invalidations; stale cursors get `resync`.
* Missed fixed starts raise a `MISSED_COMMITMENT` alert (never mark absent people present).
* Migration `V003` makes new outbox rows available independent of the database clock.

Evidence (T03 on PostgreSQL 17.7):

```
$ EVENTFLOW_TEST_DATABASE_URL=… uv run --locked pytest -q
65 passed
```

`tests/integration/test_messaging.py`: forecast → workflow → coalescing timer → one queued job pinned to
revision and facts version; two reports within 300 ms produce one job; replaying the same forecast key
gives one fact and one version increment; a worker that dies after the consumers committed but before
acknowledging is restarted after the lease expires and produces no duplicate order transition (one
`OrderReady`, row version incremented once); unknown type and future schema version are parked and do not
block later messages, then replayed by ID; retries after exactly 1, 5, 30, 120 s, parked after the fifth
attempt; paused dispatch; per-event order; role-filtered snapshots; persisted timers fire after a worker
restart; WebSocket invalidation with cursor, resync for a stale cursor, rejection of foreign origins
(4403) and inaccessible events (4404).
