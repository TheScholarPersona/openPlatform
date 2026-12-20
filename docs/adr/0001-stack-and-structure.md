# ADR 0001: Stack, repository structure and module boundaries

Status: accepted (reversible after the pilot)

## Context

The blueprint (ARCHITECTURE.md) prescribes Next.js/TypeScript, FastAPI, PostgreSQL and OR-Tools CP-SAT in
a worker, run with Compose, with pinned lockfiles. It must be an independent implementation: no OpenWMS
code, modules or installation.

## Decision

* Python workspace managed by uv with one lockfile (`uv.lock`):
  * `packages/domain` (`eventflow_domain`): pure rules, no I/O: time, order states, the independent
    validator, forecast projection, plan format and fixture adapter.
  * `packages/store` (`eventflow_store`): PostgreSQL access shared by API and worker: migrations, facts and
    outbox, run clocks, input adapter (database to solver problem), readiness rules, logging.
  * `services/api` (`eventflow_api`): FastAPI HTTP/WebSocket API, sessions, commands.
  * `services/worker` (`eventflow_worker`): dispatcher, router, workflows, timers, CP-SAT solver.
* The solver lives only in the worker; the validator lives only in the domain package. The two share the
  typed problem model but no constraint logic.
* `apps/web`: Next.js 16 (App Router) with npm lockfile. The browser calls the API same-origin through a
  rewrite; the live channel connects to the API port directly (same site, so the session cookie applies).
* Plain SQL migrations with a small runner (checksums, advisory lock) instead of an ORM migration tool:
  the schema is the contract and stays readable.
* psycopg 3 with explicit SQL; no ORM.
* ESLint stays on 9.39 because the plugins bundled by `eslint-config-next` 16.5 do not support ESLint 10
  yet.

## Consequences

The worker depends on `eventflow_store`, not on the API package. Business commands that both sides need
(readiness evaluation, fact append) live in `eventflow_store`.
