# ADR 0006: Web client, live updates and pilot operations

Status: accepted (Task 06)

## Context

Coordinators work on a desktop in a dark control room; contributors work on phones, often on poor
connections; observers only read. UI_UX asks for responsive views, two locales, keyboard operation, JSON
import with preview, CSV export, a printed fallback and rehearsals. The server is the only source of truth
(ADR 0003), so the client must never act on stale state. The pilot runs locally without paid services.

## Decision

* **One Next.js app, role-specific views** on `/events/{id}`: control room (coordinator), mobile view
  (contributor, also on desktop) and observer view, selected from the snapshot's `role`. Plan view, print run
  sheet (`/events/{id}/print`), login, invitation and the event list complete it. All pages are client
  components on top of the REST API; there is no server-side data access in the web tier.
* **Same-origin API through a rewrite.** `/api/*` is rewritten to the API, so the session cookie
  (`HttpOnly`, `SameSite=Lax`, `Secure` outside local http) and the CSRF header work without CORS. Next.js fixes rewrites at build time,
  so `API_INTERNAL_URL` is a Docker build argument, not a runtime variable.
* **Live channel goes directly to the API** (`NEXT_PUBLIC_WS_BASE`, by default the page host on port 8000),
  because the rewrite does not proxy WebSockets. The API checks `Origin` and the session cookie on the upgrade.
* **Snapshot plus invalidation.** The client loads a snapshot, then listens for invalidations carrying a
  sequence number. Every invalidation or `resync` loads a fresh snapshot; the client never patches state
  itself. Writes are enabled only while the connection is `live`. Offline or reconnecting states disable
  them and show the time of the last sync. Reconnects use backoff.
* **Typed contract.** `apps/web/src/api/openapi.json` is exported from the FastAPI app (`make openapi`) and
  `schema.d.ts` is generated from it. A contract test fails when the committed spec differs from the code.
* **PWA shell only.** The manifest makes the app installable. The service worker caches the app shell and
  an offline page, and never caches `/api` or the live channel, so no outdated plan can be shown as current.
* **Localization in the client:** English and German dictionaries with the same keys, checked by
  TypeScript, plus `Intl` plural rules and time zone formatting in the event's zone. The chosen locale is
  stored on the user (`PUT /session/locale`). Error codes from the API map to translated messages.
* **Pilot operations through the public API.** Pausing dispatch, listing and replaying parked messages,
  rollback proposals, clock control for rehearsals, snapshot and plan exports are coordinator endpoints with
  audit records. `scripts/ops.py` calls them like the browser does and holds no extra rights. The runbook
  (`docs/RUNBOOK.md`) describes their use. A backup check (`make backup-check`) restores a dump into an
  isolated database and compares it.

## Consequences

* Changing the API address requires rebuilding the web image. Running the web dev server on the host
  (`make dev`) uses the default.
* The WebSocket port must be reachable from browsers. A production deployment would put one reverse proxy
  in front of both; that is out of scope for the pilot.
* Because the client always refetches, each invalidation costs one snapshot read. Measured on the 50-activity
  example: about 0.1 s (p95) from approval to the refreshed client (`evidence/perf-latest.json`).
* Some features exist only as API calls in the pilot (rollback, message replay). The UI shows their effects
  (alerts, proposals), and the runbook documents how to trigger them.

## Alternatives considered

* Server components and server actions: they would couple the web tier to the database or duplicate
  authorization. Rejected.
* Patching client state from event payloads: saves reads but duplicates domain logic in TypeScript and
  risks drift. Rejected.
* Caching snapshots in the service worker for offline reading: an outdated plan could be shown as current.
  The printed run sheet is the offline fallback instead.
