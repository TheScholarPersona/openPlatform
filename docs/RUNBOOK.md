# Runbook (pilot)

Operational procedures for a local pilot. Every action below uses the same API, authorization, CSRF and
idempotency checks as the web app: `scripts/ops.py` is a thin, dependency-free client and has no extra
rights. Only coordinators can run these operations; every one is written to the `audit` table.

```bash
set -a; . ./.env; set +a
export EVENTFLOW_PASSWORD="$SEED_PASSWORD"   # or leave unset and type it at the prompt
scripts/ops.py events                        # event ids you coordinate
scripts/ops.py status EVENT_ID               # revision, facts version, workflow, last job, alerts, dispatch
```

`EVENTFLOW_API` (default `http://127.0.0.1:8000`), `EVENTFLOW_ORIGIN` (default `http://localhost:3000`) and
`EVENTFLOW_EMAIL` (default the seed coordinator) select another installation or account.

## What keeps working when something fails

| Failure | Still works | Stops |
|---|---|---|
| Worker down | Reports, requests, snapshots, live view (facts are committed by the API) | Recomputation, proposals, notifications, timers |
| Dispatch paused | Same as worker down, for that event only | Same, for that event only |
| API down | Nothing online; the installed shell shows the offline page | All writes |
| One browser offline | Others are unaffected; it shows "Offline", disables writes and resyncs on return | Its writes |
| Database down | Nothing; API readiness reports 503 | Everything; follow "Switch to the printed schedule" |

Nothing is ever published without a coordinator approval, so no failure above can change the published plan.

## Health

```bash
docker compose ps                                 # all services healthy, migrate exited 0
curl -s 127.0.0.1:8000/health/ready               # {"status":"UP","schema":3}
docker compose exec worker eventflow-worker --health && echo worker-ok   # heartbeat younger than 30 s
docker compose logs --since 10m worker | grep -E '"level": ?"(ERROR|WARNING)"'
```

Logs are structured JSON with correlation IDs; passwords, tokens and cookies are redacted.

## Pause dispatch

Use when a consumer misbehaves (wrong notifications, a loop) and you need to stop side effects for one
event without stopping intake.

```bash
scripts/ops.py pause EVENT_ID     # {"paused": true}
```

Effects: facts (reports, requests) are still accepted and appear in snapshots; the outbox keeps them as
`PENDING` in sequence order. Recomputation, notifications and timer effects for this event wait. Solver jobs
already queued still finish, but their results are again only facts. The control room shows a "Dispatch
paused" banner. Resume:

```bash
scripts/ops.py resume EVENT_ID
```

Messages are then delivered in their original per-event order; consumers skip what they already applied
(inbox), so nothing is duplicated. Evidence: `tests/integration/test_messaging.py::test_paused_dispatch_holds_messages`.

## Inspect failed messages and replay them

A message is retried after 1, 5, 30 and 120 seconds. After the fifth failure, or immediately for an unknown
schema version, it is `PARKED`, later messages of the same event wait behind it, and a `MESSAGE_PARKED`
alert appears in the control room.

```bash
scripts/ops.py messages EVENT_ID            # parked: id, sequence, type, attempts, lastError
scripts/ops.py messages EVENT_ID PENDING    # what is waiting behind it
```

Fix the cause first (a deployment with the missing consumer, a data correction through the API). Then:

```bash
scripts/ops.py replay EVENT_ID MESSAGE_ID   # back to PENDING under its original message ID
```

Replays keep the message ID, so consumers that already applied it skip it. The alert is resolved on replay.
Never edit `outbox` or `facts` rows by hand; `facts` is append-only for the application role.
Evidence: `tests/integration/test_messaging.py` (parking, retry delays, replay with the original ID).

## Restart the worker

```bash
docker compose restart worker
```

Safe at any time. Outbox leases and solver job leases expire after 30 seconds and are picked up again;
consumers are idempotent (inbox) and a solve result is only stored if its job lease, plan revision and facts
version are still current. A job whose lease expired more than three times is marked failed and reported as
blocked with outcome `UNKNOWN`; the coordinator sees it in the control room and can recompute.

Measured in Compose (Task 06): with the worker stopped, a photographer reported 45 more minutes. The report
was accepted (202) and visible as a forecast; the workflow stayed `RECEIVED`. After `docker compose start
worker` the proposals were ready for review 2.4 s later, and nothing was published (revision unchanged).

## Recover a snapshot

The snapshot is a projection of committed facts and the published revision; it is recomputed on every read
and never stored, so there is nothing to repair on the server.

* **One client shows stale data:** the connection bar shows "Reconnecting" or "Offline" and writes are
  disabled. Reload the page or wait: on reconnect the client sends its last sequence; if the server cannot
  replay from there it answers `resync` and the client fetches a fresh snapshot. Evidence:
  `tests/e2e/specs/access.spec.ts` (disconnect, change in another browser, reconnect).
* **A write fails with 409 (stale revision or facts):** the error body has `refresh` with the snapshot URL;
  the UI reloads it. Re-check and repeat the action.
* **Keep a copy before risky operations:**
  `scripts/ops.py snapshot EVENT_ID snapshot-$(date +%H%M).json` and `scripts/ops.py export EVENT_ID plan.json`.
* **Wrong plan published:** `scripts/ops.py rollback EVENT_ID REVISION` proposes an earlier revision again.
  It is validated against current facts (work already done or running is kept) and appears in the control
  room for approval like any proposal; approving it publishes a new revision (forward-only; history is kept).
  The web app has no rollback button yet.
* **Database lost:** restore the last dump (below) into a new database, point `DATABASE_URL` at it, and
  restart api and worker. Clients resync automatically.

## Back up and restore

```bash
make backup-check        # ./scripts/backup-restore-check.sh
```

Dumps the live database (`pg_dump`, custom format) to `backups/` (ignored by Git), restores it into the
isolated database `eventflow_restore_check`, compares row counts of every table, the applied migrations with
checksums and the fact sequence of every event, then drops the isolated database. The live database is only
read. `KEEP_DUMP=0` deletes the dump afterwards.

To restore for real (pilot only, after stopping api and worker; checked once in Task 06 against a scratch
database, including that the app role still cannot change `audit`):

```bash
docker compose stop api worker
docker compose exec -T db psql -U eventflow -d postgres -c "CREATE DATABASE eventflow_restored"
docker compose exec -T db pg_restore -U eventflow -d eventflow_restored --no-owner --exit-on-error < backups/FILE.dump
docker compose exec -T db psql -U eventflow -d eventflow_restored -c \
  "GRANT USAGE ON SCHEMA public TO eventflow_app; GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO eventflow_app; REVOKE UPDATE, DELETE ON audit, facts FROM eventflow_app; REVOKE INSERT, UPDATE, DELETE ON schema_migrations FROM eventflow_app; GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO eventflow_app; GRANT CONNECT ON DATABASE eventflow_restored TO eventflow_app"
# then set the database name in DATABASE_URL (docker-compose.yml or an override) and:
docker compose up -d --wait api worker
```

## Switch to the printed schedule

Decide early: if the API or database cannot be recovered within a few minutes, run the event from paper.

1. While anything still works, print the run sheet: plan view → "Print run sheet"
   (`/events/EVENT_ID/print`, published revision, local times, fixed starts marked, resources per item), or
   save `scripts/ops.py export EVENT_ID plan.csv`. Print it before the event starts as a habit.
2. Announce by phone or in person that the printed revision number is the plan of record.
3. Write deviations on the sheet with the time. Fixed starts on the sheet do not move.
4. After recovery, enter what happened as reports (start/finish/remaining time) so facts match reality, then
   recompute and publish a new revision. Contributors acknowledge it as usual.

## Rehearsals and the simulated clock

Rehearsal copies (plan view → "Start rehearsal") are separate events with a simulated clock. Only the
coordinator who starts one is a member; it shares no state with the original, and its notifications stay
inside the app like all others. The clock can be moved or frozen:

```bash
scripts/ops.py clock EVENT_ID 2027-06-12T16:45 0    # local time, rate 0 = frozen, 1 = running
```

Real-time runs reject clock changes (`CLOCK_NOT_SIMULATED`).
