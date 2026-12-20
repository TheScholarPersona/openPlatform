# Contracts for web and mobile

## API conventions

Use /api/v1/events/{eventId} as base. Publish OpenAPI and generate a typed client. Create events via POST /api/v1/events. Require an authenticated session, role checks, scoped records and CSRF protection for writes. Require Idempotency-Key on mutations. Reuse with different body returns 409. Return {code, message, fields, correlationId} on errors.

## Read and execute

GET /snapshot returns revision, factsVersion, sequence, published slots, actuals, alerts and pending approvals filtered by role. POST /orders/{id}/forecast accepts {"remainingMinutes":45,"orderVersion":2}. Server timestamps receipt and returns 202 with factsVersion. POST /orders/{id}/start and /complete accept orderVersion.

## Plan and decide

POST /requests accepts title, durationMinutes, earliestStart, resourceIds and predecessorIds. POST /proposals accepts baseRevision, factsVersion and requestIds. Return 202 plus jobId. GET /jobs/{id} returns status and candidate IDs. GET /proposals/{id} returns changed slots, reasons, impacted assignments and expiry.

POST /proposals/{id}/approve takes baseRevision, factsVersion and explicit consents. Return 200 with revision. Reject stale state with 409 and refresh link. POST /proposals/{id}/reject requires reason. POST /notifications/{id}/ack is recipient-only.

## Live channel

Connect to /ws/events/{eventId} with authenticated cookies and validated origin. Subscribe after snapshot sequence. Push scoped invalidations with cursor. On gaps fetch a fresh snapshot. Show connection state. Return 403 for denied actions, 404 for inaccessible objects and 422 for invalid input.
