# Implementation backlog

## 01 / Foundation

Create apps/web, services/api, services/worker, packages/domain and tests. Provide .env.example, migrations, seed command and Makefile. Targets: up, migrate, seed, dev, lint, test, e2e, verify. Document platform prerequisites and health probes. Validate a clean local setup.

## 02 / Identity and state

Build session login, membership checks, one-use invitations, activity editor, order transitions, resource locks and an audit trail. Test denied access and concurrent starts before allowing live mode.

## 03 / Messaging

Add outbox, consumer inbox, persisted workflow and timers. Implement a forecast command, snapshot endpoint and WebSocket invalidation. Demonstrate T03 on a real PostgreSQL instance.

## 04 / Scheduling

Implement input adapters, constraints, ranking, timeout handling and explanation codes. Keep expected fixture data out of solver inputs. Build an independent validator. Run T01, T02 and T06.

## 05 / Coordination

Ship plan comparison, approval transaction, notification list and escalation. Run T04 and the three-session walkthrough. Add safe rejection and forward-only rollback via a newly validated proposal.

## 06 / Pilot

Complete responsive views, PWA manifest, localization, JSON preview/import and CSV export, rehearsal isolation, end-to-end tests and recovery guide. Run T05 and the complete gate. Record evidence and limitations in PROGRESS.md.
