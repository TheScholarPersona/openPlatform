# ADR 0003: PostgreSQL outbox, inbox and a hand-written workflow engine

Status: accepted (revisit with measured load)

## Context

ARCHITECTURE.md asks for facts plus an outbox written together, dispatch by type and schema version,
PostgreSQL queues behind a transport interface, and a persisted, versioned state machine with timers.
OpenWMS TMS Routing separates message-driven workflow selection from transport order handling; EVENTFLOW
adopts the separation, not the code.

## Decision

* `facts` is the append-only log; `outbox` carries dispatch state; `inbox(consumer, message_id)` makes each
  consumer idempotent. At-least-once delivery, leases, per-event ordering, fixed retry schedule
  (1/5/30/120 s), then parking with a visible alert.
* The router is a static table from fact type to consumer names; consumers translate facts into workflow
  inputs and execution rules. They never compute schedules.
* The workflow engine is a small transition table per version (`replan@1`) stored with each instance, plus
  persisted timers. Timer expiry is itself a fact. A BPMN runtime was not introduced (optional per
  ARCHITECTURE.md); the states map one-to-one to BPMN message waits, an exclusive gateway after solving and
  timer boundary events.
* Technical delays (coalescing) use wall time; domain deadlines (expiry, escalation) use the run clock so
  rehearsals with simulated time behave like live events.
* Live updates use PostgreSQL LISTEN/NOTIFY to invalidate clients, who re-read the role-filtered snapshot.

## Consequences

No external broker to operate. Throughput is limited by PostgreSQL and per-event serialisation, which is
far above pilot needs. Replacing the transport means replacing `Dispatcher.lease` and the notify call.
