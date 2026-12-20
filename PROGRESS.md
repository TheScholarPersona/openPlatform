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

## Task 04: Scheduling

Implemented (ADR 0004):

* `eventflow_worker.solver`: CP-SAT model with optional intervals, frozen actuals, active work blocking
  through its forecast, fixed equalities, precedence with lag, NoOverlap/Cumulative, reified travel for
  mobile resources, and present successors requiring present predecessors. Input checks
  (`CYCLIC_DEPENDENCY`, `UNKNOWN_RESOURCE`, `UNKNOWN_DEPENDENCY`, `DEMAND_EXCEEDS_CAPACITY`,
  `MISSING_TRAVEL_PATH`). Lexicographic passes with pinned optima, up to three distinct alternatives,
  timeout handling (`UNKNOWN` or `optimal=false`), and an assumption-group explanation that is minimised
  and re-verified.
* Each candidate is checked by the independent validator (`eventflow_domain.validator`) before it is
  stored.
* `eventflow_worker.jobs`: lease, stale check, solve outside the transaction, then an atomic write of
  proposals plus `ProposalReady` or `ProposalBlocked`. The existing consumers move the workflow to
  REVIEW (with an expiry timer) or BLOCKED (with a `PLAN_BLOCKED` alert).
* `eventflow_worker.proposals`: per-candidate payload with all slots, changes (reason, old/new, displaced
  minutes, resources), `requiresConsent` for omitted or shortened work, and a headline (delays,
  added/omitted/shortened items, fixed starts kept, slack before each fixed start). Expiry is the
  configured time or the next affected start.
* Solver input comes only from the database plan, facts and pending requests (`eventflow_store.problem`).
  `expectedStarts` from the fixture appears in assertions only.

Evidence:

```
$ uv run --locked pytest -q tests/unit/test_solver.py
22 passed in 0.46s
$ EVENTFLOW_TEST_DATABASE_URL=… uv run --locked pytest -q
93 passed in 13.05s
$ uv run --locked ruff check . && uv run --locked mypy
All checks passed! / Success: no issues found in 48 source files
```

* **T01** (`tests/unit/test_solver.py`, `tests/integration/test_scheduling.py`):
  * Without changes the baseline is valid and nothing has to move.
  * Forecast plus request: the best candidate matches `expectedStarts` exactly (shoot 16:00, group
    17:30, dinner 18:00, speech 19:30, extra 19:45, game 19:55, cake 20:25, dance 21:00).
  * It is optimal, nothing is dropped or shortened, there are 5 minutes of slack before the dance, and
    both fixed starts are kept.
  * The same holds end to end through the worker on PostgreSQL: the proposal stays READY, the workflow
    is in REVIEW, the revision is unchanged and nothing is published.
  * Blocked variant (lag 5 on group→dinner): INFEASIBLE with a verified explanation
    `{ACTIVE_FORECAST shoot, FIXED_START dinner, MIN_DURATION group, PRECEDENCE group>dinner lag 5}`.
  * A 50-minute overrun is INFEASIBLE through the worker: the workflow is BLOCKED, a `PLAN_BLOCKED`
    alert is open and there are no proposals. Corrected input returns the workflow to REVIEW and
    resolves the alert.
* **T02:**
  * A 5-minute couple transfer from garden to hall is INFEASIBLE (explanation includes `TRAVEL couple`
    and `FIXED_START dinner`).
  * With a 0-minute transfer, group and dinner abut exactly.
  * Capacity 1 never overlaps; a pool of 2 runs two items in parallel.
  * The concurrent-start race was already shown in Task 02.
* **T06:**
  * Missing travel path and cycles give `INVALID_INPUT`.
  * Unknown resource and excess demand are rejected.
  * Spring-forward and fall-back nights count elapsed minutes.
  * Crossing midnight keeps the order.
  * A 50-activity, 15-resource problem with a 50 ms budget yields `UNKNOWN` or a validated, non-optimal
    result, never an invalid one.
  * An impossible fixed start (before now, or past the horizon) is INFEASIBLE and never moved.
  * Active work is not truncated and done work stays frozen.
  * Optional work is dropped before mandatory work, and only with a dropped count.
  * Shortening happens only when needed and only down to the minimum.
  * A required request is never dropped silently (explanation `REQUEST`).
  * The solver does not mutate its input.
  * Cancellation with successors (`SUCCESSORS_REQUIRE_REVIEW`) was covered in Task 02. Acknowledgement
    expiry follows in Task 05 with the publish path.
* Stale results (`test_scheduling.py`): a newer report before the job finishes marks the job STALE and
  writes no proposals. A fresh report during review marks READY proposals STALE. An expired job lease
  lets a second worker finish exactly once (one `ProposalReady`).

Not yet verified: solver timing on the reference host (perf test in Task 06). The Compose images still
contain the Task 03 worker until the next `make up`.

## Task 05: Coordination

Implemented (ADR 0005), all under `/api/v1/events/{eventId}`:

* `POST /requests`: validated, stays `PENDING`, `ActivityRequested`. Open to coordinators and
  contributors.
* `POST /proposals`: on-demand recompute (202 + `jobId`), attached to the open replan workflow.
* `GET /jobs/{id}`: status, outcome, candidate IDs and explanation.
* `GET /proposals/{id}`: changes with reason and old/new times, consent list, headline, impacted
  assignments (contributors and their changed items) and expiry.
* `POST /proposals/{id}/approve`: the publish transaction with independent re-validation.
* `POST /proposals/{id}/reject`: reason required.
* `POST /notifications/{id}/ack`: recipient-only and idempotent.
* `POST /rollback`: forward-only, as a new validated proposal.
* `PUT /dependencies`: live rule change after a blocker. `PlanEdited` now routes to replan.
* Instructions are no longer created for running work. `lock_event` uses `FOR NO KEY UPDATE` (fixes a
  deadlock found by T04). The snapshot's `lastJob` breaks ties deterministically when the run clock is
  frozen.

Evidence:

```
$ EVENTFLOW_TEST_DATABASE_URL=… uv run --locked pytest -q
105 passed in 22.46s
$ uv run --locked ruff check . && uv run --locked mypy
All checks passed! / Success: no issues found in 50 source files
```

`tests/integration/test_coordination.py`:

* **Three-session walkthrough** (photographer reports, best man requests, coordinator approves; DJ,
  kitchen, father and best man acknowledge):
  * revision 2 matches `expectedStarts`;
  * nobody receives an instruction before approval;
  * each (recipient, order) receives exactly one instruction;
  * the kitchen only gets cake, and the 18:00 dinner instruction stands;
  * the same Idempotency-Key replays the approval; a new key gets 409;
  * acknowledging someone else's instruction is 403;
  * the workflow closes after the last acknowledgement;
  * the request becomes a planned order.
* **T04:**
  * Two proposals from the same revision approved in parallel give exactly `[200, 409]` and one
    revision increment. This was repeated five times; the first run found the deadlock fixed above.
  * A newer forecast before approval gives `409 STALE_STATE` with a refresh link, the proposal becomes
    STALE and nothing is published.
  * An error injected after `PlanPublished` but before commit leaves revision 1, no facts and no
    instructions; the proposal stays approvable.
* **Access:** observers and contributors cannot read or approve proposals (403). Rejection needs a
  reason. After rejecting all proposals the workflow is CLOSED, revision 1 still holds and the delay is
  still visible.
* **Consent:** a proposal with a shortened item needs explicit consent (422 without it, 200 with it).
* **Expiry:** after 120 s on the run clock the result is `409 PROPOSAL_EXPIRED`; the timer marks the
  proposal EXPIRED and raises a `PROPOSALS_EXPIRED` alert.
* **Acknowledgement expiry (T06):** after 2 minutes every unacknowledged instruction raises
  `ACK_MISSING` (fallback "manual contact"); an acknowledgement resolves its alert.
* **Crash:** a worker crash after the notification consumer commits, but before ack, creates no
  duplicate instructions after restart.
* **Blocked story:** a rule change "group 5 min before dinner" leads to BLOCKED with explanation
  `PRECEDENCE group>dinner lag 5`, a contributor may not change rules (403), correcting the rule leads
  back to REVIEW, and a cycle is rejected (422).
* **Rollback:**
  * While the shoot overruns, rolling back to revision 1 gives `409 ROLLBACK_INVALID`.
  * After the report is corrected, the rollback is a proposal; once approved it becomes revision 3 with
    the timing of revision 1, and revision 2 stays in the history.

Not verified here: the browser UI for these steps (Task 06).

## Task 06: Pilot

Implemented (ADR 0006):

* **Web app** (`apps/web`, Next.js 16, React 19, TypeScript strict with `noUncheckedIndexedAccess`):
  * login, invitation acceptance, event list with JSON import (preview with validation, then create);
  * dark control room for coordinators: running and next items with forecast chips, alerts,
    acknowledgement status of the published revision, blocked view with explanation and rule-change
    form, recompute, pending requests, "Dispatch paused" banner;
  * decision drawer: side-by-side diff, plain-language consequences, affected people, explicit consent,
    separate Preview / Publish / Reject, focus management and Esc;
  * mobile view for contributors: Start, +5/+15/+30 or custom remaining time with the resulting end
    shown before confirming, Done, instructions with acknowledgement, request form;
  * observer view (read-only);
  * plan view: zoomable timeline, resource matrix with collision marks, edit form, go-live,
    rehearsal copy, JSON/CSV export, printable run sheet (`/events/{id}/print`).
* **Live updates:** snapshot plus WebSocket invalidation, refetch on every invalidation or `resync`,
  writes only while live, offline detection and backoff reconnect.
* **PWA:** manifest, shell-only service worker (never `/api`), offline page.
* **Localization:** English and German with identical keys (type-checked), plural rules, event time
  zone, locale stored per user; API error codes are translated.
* **Typed API contract:** `make openapi` exports `apps/web/src/api/openapi.json` and generates
  `schema.d.ts`. `tests/contract/test_openapi_current.py` fails if the committed spec is outdated.
* **Operations:** `scripts/ops.py` (pause/resume dispatch, list and replay parked messages, rollback
  proposal, clock, snapshot and export), `scripts/backup-restore-check.sh` (`make backup-check`),
  `docs/RUNBOOK.md`, `docs/DEMO.md`. The snapshot now reports `dispatchPaused`.
* **Measurements:** `tests/perf/test_pipeline_perf.py` (`make perf`, marker `perf`, excluded from
  `make test`) writes `evidence/perf-latest.json`.
* Build: web rewrites are fixed at build time, so `API_INTERNAL_URL` and `NEXT_PUBLIC_WS_BASE` are
  Docker build arguments.

Defects found and fixed in this task:

* With a frozen run clock (rehearsals, demos) all workflows have the same `created_at`, and the
  snapshot could show an older CLOSED workflow instead of the open one. The perf run found this (28 of 30
  runs timed out). The snapshot now prefers the open workflow. Regression test:
  `test_snapshot_shows_the_open_workflow_when_a_frozen_clock_ties_creation_times` (fails without the
  fix).
* The decision drawer moved focus back to its heading on every parent render (the clock re-renders
  every second), so keyboard users could lose the Publish button. Focus now moves once on open and back
  once on close.
* The E2E locale test left the coordinator's stored locale on German when it failed, which broke every
  later test. The locale is now always restored.
* Log redaction had no test. `tests/unit/test_logs.py` now covers fields, nested headers, e-mail
  addresses in messages and in exception text.
* JSON import:
  * invalid JSON showed an untranslated "JSON";
  * a create retried after editing the text reused the idempotency key.

  Errors are now translated and name the invalid field, every text change gets a new key, and the E2E
  test covers invalid JSON, an unknown resource and the valid path.
* Rehearsal isolation had no test. `tests/integration/test_pilot.py` covers it: a copy with a simulated
  clock and new IDs; only the coordinator is a member; a full replan and publish in the rehearsal leaves the
  original's revision, facts, sequence and notifications unchanged and notifies nobody. Rehearsals,
  dispatch control, message listing and the clock are coordinator-only.

Evidence (final gate from a clean state on the committed code; `make clean` removes the data volume):

```
$ make clean && make verify && make perf && make backup-check
ruff: All checks passed! / mypy: Success: no issues found in 51 source files
web: ESLint and tsc clean; production build inside the web image (docker compose build)
pytest: 112 passed, 1 deselected (perf) in 21.94s
playwright: 20 passed, 4 skipped (35.5s)         # multi-session specs run only in the desktop project
verify: all gates passed
perf: 1 passed in 33.46s                          # evidence/perf-latest.json
backup-check: OK 28 tables, 1291 rows, migrations and fact sequences identical
exit=0

$ cd tests/e2e && npx playwright test --trace off --repeat-each=3     # stability, before the import fix
60 passed, 12 skipped (1.8m)                     # no flaky test in three repetitions
```

T05 (access and recovery) in the browser, `tests/e2e/specs/access.spec.ts`:

* a contributor cannot mutate another order (403);
* foreign events are not listed and not readable;
* expired and unknown invitations are rejected;
* going offline disables writes, a change made in another browser is visible after reconnecting (fresh
  snapshot);
* switching to German and approving with the keyboard only (Tab/Enter) works.

The observer case (no proposals, no write controls) is in the same file. `walkthrough.spec.ts` runs the
reference wedding with four sessions:

* exactly one instruction for the kitchen (cake, in German);
* published times equal `expectedStarts`;
* the coordinator sees the acknowledgement live.

The blocked case shows its explanation and offers no publish path. `views.spec.ts` covers:

* the plan view at 360/768/1440 px without horizontal page overflow;
* touch targets of at least 44 px on mobile;
* CSV export and the run sheet;
* the JSON import preview (invalid → errors; valid → create).

Performance (`evidence/perf-latest.json`, ACCEPTANCE_CRITERIA "Performance targets"; 30 runs, 50
activities, 15 resources, 1 solver thread, 4 CPUs in this container, local PostgreSQL in Docker):

| Measure | p50 | p95 | max | Target p95 |
|---|---|---|---|---|
| Forecast received → reviewable proposal | 0.575 s | 0.669 s | 0.695 s | < 3 s |
| Approval → connected client refreshed | 0.069 s | 0.115 s | 0.17 s | < 2 s |

Timeouts 0; outcomes FEASIBLE 30 (no infeasible run in this series). The first figure includes the 300 ms
coalescing window. Measured in-process (API app with a real WebSocket session and a worker thread, both
on the database in Docker), not through the browser.

Recovery, run by hand against the Compose stack:

* **Worker restart:** with the worker stopped, a +45 report was accepted (202) and shown as a
  forecast. The workflow stayed `RECEIVED` and the revision unchanged. After `docker compose start worker`
  the proposals were reviewable after 2.4 s.
* **Pause/resume and replay:** run through `scripts/ops.py`, and covered by integration tests.
* **Manual restore procedure (RUNBOOK):** run once into a scratch database. The app role could read it
  and was still denied `UPDATE` on `audit`.

Screenshots were checked during development and are not committed:

* control room;
* decision drawer;
* mobile view;
* plan view;
* control room with acknowledgements and the dispatch-paused banner.

### Known limitations and unverified behavior

* **No deployment:** nothing was deployed and no real person was contacted. Notifications exist only
  in the app; there is no e-mail, SMS or push. TLS, a reverse proxy for API and WebSocket on one origin, and
  secure cookies over HTTPS are documented but not run here (local http uses `COOKIE_SECURE=false`).
* **Measurements:** these are from a 4-CPU sandbox container. There was no browser in the measured
  path, and there are no measurements for larger events or for concurrent events.
* **Infeasible runs:** the solver time limit (2 s) caps the infeasible path, but its p95 was not
  measured separately because the perf series produced no infeasible case. Unit and integration tests
  cover infeasible explanations.
* **Missing UI:** rollback and message replay have no buttons. They are available through the API and
  `scripts/ops.py` (RUNBOOK).
* **Stale proposals in the drawer:** if a proposal becomes stale while the decision drawer is open, the
  drawer says so and blocks publishing, but does not switch to the newer proposals itself; close and
  reopen it.
* **Offline use:** the service worker caches only the shell. There is no offline reading of plans by
  design (ADR 0006); the printed run sheet is the fallback.
* **Accessibility:** checked through keyboard-only E2E paths, focus management, labels and contrast in
  screenshots. No automated axe audit and no screen-reader test were run.
* **Locales:** English and German only, without professional translation review.
* **Production readiness:** the blueprint does not certify production readiness, and neither does this
  pilot.

## Follow-up: UI component libraries

The web client now uses Tailwind CSS v4, shadcn/ui-style components on Radix UI, lucide-react and sonner
(ADR 0007, with licenses). Design tokens, test ids, accessible names and labels are unchanged.

Fixed on the way: a language chosen in the header while `GET /session` was still pending was replaced by
the stored locale when the session arrived (flaky `access.spec.ts` "locale switch and keyboard-only
approval"). `apps/web/src/lib/session.tsx` now keeps that choice and stores it with `PUT /session/locale`.
The test was not changed.

Commands and evidence:

* `cd apps/web && npm run typecheck && npm run lint && npm run build`: clean.
* `cd tests/e2e && npx playwright test --trace off --repeat-each=3`: 60 passed, 12 skipped (the skips are the
  desktop-only walkthroughs in the mobile project, as before).
* `make clean && make verify && make perf && make backup-check`: `verify: all gates passed`, perf 30/30
  feasible, backup check OK (28 tables, 1292 rows).
* `pytest -q`: 112 passed, 1 deselected.

Unverified at that point: no automated accessibility audit (see the next section).

## Follow-up: automated accessibility audit

`tests/e2e/specs/a11y.spec.ts` runs axe-core (`@axe-core/playwright`, WCAG 2.0/2.1 A and AA rules) on every
view in the state a user sees it: login, invitation, event list, control room (live and with a pending
review), decision drawer, plan view, run sheet, mobile view (also with a pending end time) and observer
view, at desktop and mobile width. It is part of `make verify`.

Findings and fixes:

* **Decision drawer tabs:** with several proposals, each tab's `aria-controls` pointed to a panel that was
  not in the DOM (critical, `aria-valid-attr-value`). The proposal detail now sits in Radix `TabsContent`
  panels; inactive panels stay mounted and hidden.
* **Tab order:** Radix makes a tab panel a tab stop by default. The first run of the full suite showed that
  this put an extra stop before the approval controls (`access.spec.ts`, keyboard-only approval). The
  panel is now `tabIndex=-1`, so Tab goes from the tab list straight to the consents and buttons, as
  before. The test was not changed.

Commands and evidence:

* `cd tests/e2e && npx playwright test --trace off specs/access.spec.ts specs/a11y.spec.ts --repeat-each=3`:
  39 passed, 9 skipped (desktop-only tests in the mobile project).
* `make clean && make verify && make perf && make backup-check`: `verify: all gates passed` (E2E 25 passed,
  5 skipped), perf passed, backup check OK (28 tables, 1662 rows).

Still unverified: axe checks only what rules can detect. There was no screen-reader test and no manual
review by people who rely on assistive technology.
