# Local setup

EVENTFLOW runs entirely on your machine. There are no external services, no paid dependencies and no
real participants; all identities are synthetic (`*@eventflow.test`).

## Prerequisites

| Tool | Version | Used for |
|---|---|---|
| Docker Engine + Compose v2 | 24+ / 2.20+ | db, api, worker, web containers; integration tests |
| GNU make, bash | any recent | entry points |
| uv | 0.11+ | Python workspace (`uv.lock`) for tests and host development |
| Python | 3.13 | API, worker, tests (uv uses the system interpreter) |
| Node.js + npm | 22.12+ / 10+ | web app and browser tests (`package-lock.json`) |

Ports bind to `127.0.0.1` only: web 3000, API 8000, PostgreSQL 5433 (change in `.env`).

## First start

```bash
make env       # creates .env with random local credentials (never committed)
make up        # builds and starts db, migrate (one-shot), api, worker, web; waits for health
make seed      # synthetic users + reference wedding; prints the event id
open http://localhost:3000
```

Seed users: `coordinator@eventflow.test`, `photographer@…`, `bestman@…`, `dj@…`, `kitchen@…`, `father@…`,
`observer@…`. The shared password is `SEED_PASSWORD` in `.env`.

## Health probes

| Probe | Meaning |
|---|---|
| `GET /health/live` (API) | process is running |
| `GET /health/ready` (API) | database reachable and schema at the latest migration (503 otherwise) |
| `eventflow-worker --health` | worker loop heartbeat younger than 30 s |
| web `GET /` | Next.js server answers |

Compose uses these as container health checks; `make up` waits for all of them.

## Database roles

`db/init/01-roles.sh` creates `eventflow_app` on first volume creation. Migrations run as the owner
(`eventflow`); api and worker connect as `eventflow_app` with data access only, no DDL, and no
UPDATE/DELETE on the append-only `audit` and `facts` tables.

## Builds behind a TLS-inspecting proxy

Put the proxy CA bundle at `docker/certs/ca.crt` (ignored by Git) and pass proxy build arguments in a local
`docker-compose.override.yml` (also ignored). Without these files builds use the default trust store.

## Daily commands

`make test` (unit + PostgreSQL integration), `make lint`, `make e2e`, `make verify`, `make dev` (host
processes with reload), `make down`, `make clean` (removes the data volume).

## Browser tests, measurements and backups

* `make e2e` installs `tests/e2e` with `npm ci` and runs Playwright (desktop 1440 px and Pixel 7) against the
  running stack. It needs Chromium for Playwright: `npx playwright install chromium` once, or set
  `PLAYWRIGHT_BROWSERS_PATH` to an existing installation. Tests seed fresh copies of the reference wedding
  through `docker compose exec api eventflow-seed --force`.
* `make perf` runs 30 replans of a 50-activity, 15-resource example against the local database and writes
  `evidence/perf-latest.json` (p50/p95/max, timeouts, outcomes, host).
* `make backup-check` dumps the database to `backups/` (ignored by Git) and verifies a restore in an
  isolated database.

Operations (pause dispatch, replay, recovery, printed fallback): `docs/RUNBOOK.md`. Demo: `docs/DEMO.md`.
