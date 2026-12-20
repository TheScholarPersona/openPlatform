# ADR 0002: Sessions, CSRF, idempotency and authorization

Status: accepted

## Decision

* Server-side sessions with opaque random tokens in HttpOnly cookies; only SHA-256 hashes are stored.
  No JWTs: revocation must be immediate during a live event.
* CSRF protection by double-submit token plus an origin allow-list. Login and invitation redemption have no
  session yet and rely on the origin check and JSON-only bodies.
* Every mutation requires an `Idempotency-Key`. The key, the request hash and the response are stored in the
  same transaction as the effects; failures roll back the key as well.
* Authorization is evaluated per event membership on the server for every request. Inaccessible objects are
  404, denied actions 403, invalid input 422, conflicts 409 (API.md).
* The event row is locked first by every write that touches scheduling facts. This serialises decisions per
  event (the pilot load is small) and allocates the fact sequence without gaps. Resource rows are locked
  afterwards in stable ID order.

## Consequences

Per-event write throughput is bounded by one transaction at a time. Revisit if measured load requires
finer locks.
