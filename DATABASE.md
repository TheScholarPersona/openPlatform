# Persistence and concurrency

## Core tables

Use UUID primary keys. Every event-scoped relation carries event_id with composite foreign keys to prevent cross-event links. Store UTC instants plus IANA event timezone. Reject ambiguous local input unless an offset is supplied. Use migrations with a tested clean install.

events(id, org_id, timezone, current_revision, facts_version), memberships(event_id, user_id, role), runs(id, event_id, mode, workflow_version), activities(id, run_id, title, fixed_start, earliest, latest_end, min_minutes, planned_minutes, optional).

## Operational tables

orders(id, activity_id, state, actual_start, actual_end, forecast_end, row_version), edges(before_id, after_id, lag_minutes), resources(id, capacity), demands(activity_id, resource_id, units), transfers(resource_id, from_zone, to_zone, minutes).

plans(event_id, revision, approved_by, approved_at), slots(revision, activity_id, start_at, end_at), proposals(id, base_revision, facts_version, status, payload, expires_at), requests(id, status, payload), workflows(id, state, version, deadline, correlation_id).

## Reliability tables

Keep outbox(id, event_id, seq, kind, payload, attempts, leased_until), inbox(consumer, message_id), idempotency(actor, route, key, request_hash, result), notifications(recipient, revision, order_id, status) and append-only audit records. Include event scope in unique keys.

## Publish transaction

Lock event row. Verify role, base revision, facts version, validity and expiry. Revalidate all constraints against live data. Insert immutable slots, update current revision, decide requests, supersede competing proposals and append audit plus outbox. Commit once. Roll back all effects on failure.
