# ADR 0005: Approval, notification and rollback

Status: accepted (Task 05)

## Context

No timing change may reach anyone without a human approval (USER_STORIES "Live change"). Two proposals
from the same revision must not both publish. A newer fact must invalidate older decisions. A failed
approval must not notify anybody.

## Decision

* **Approval is one transaction** under the event lock (`POST /events/{id}/proposals/{pid}/approve`).
  It checks the following, in order:
  1. Role.
  2. Proposal status `READY`.
  3. `baseRevision`/`factsVersion` of the request equal those of the proposal and of the event
     (otherwise `409 STALE_STATE` with `refresh`).
  4. Expiry on the run clock.
  5. Explicit consent for every entry in `requiresConsent` (`422 CONSENT_REQUIRED`).
  6. The replan workflow that created the job is in `REVIEW`.
  7. **Re-validation** of the stored schedule against the current state with the independent validator
     (`409 PROPOSAL_INVALID`).

  Only after these checks does it:
  * write revision n+1 with its slots;
  * create activities, demands, edges and orders for the approved requests;
  * cancel omitted work and shorten consented work;
  * supersede competing proposals;
  * move the workflow to `PUBLISHED` (context `revision`);
  * write an audit record and append `PlanPublished`.
* **Notifications only after commit:** instructions are created by the consumer of `PlanPublished`
  (unique per recipient, order and revision). A rollback before commit therefore leaves no notification
  (test with an injected error after `PlanPublished`). Running or completed work gets no instruction.
* **Lock mode:** `lock_event` uses `SELECT … FOR NO KEY UPDATE`. `FOR UPDATE` deadlocked with the
  `FOR KEY SHARE` locks that foreign keys (idempotency record → events) take. `NO KEY UPDATE` still
  serialises all writers of an event.
* **Rejection** closes only that proposal (`ProposalRejected`). The workflow closes once nothing is left
  to review. The live conflict (forecast, delay) stays visible.
* **Forward-only rollback** (`POST /events/{id}/rollback`): the timing of an earlier revision becomes a
  new, validated proposal. It is checked against the current facts (frozen actuals, no backdating) and
  needs an approval like any other. It creates revision n+1; nothing is rewritten.
* **Live rule change** (`PUT /events/{id}/dependencies`): coordinators change or remove an explicit
  rule after a blocker. This is a `PlanEdited` fact and starts a replan, but publishes nothing.
* **Read access:** proposals and jobs are visible to coordinators only. Contributors see published
  instructions; observers see the redacted published plan.

## Consequences

* Concurrent approvals produce exactly one revision increment and one `409`.
* After approval, the client keeps a fresh snapshot via WebSocket invalidation; it does not need a
  separate notification transport.
