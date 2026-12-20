# From a message to a decision

## Envelope

Every fact carries messageId, eventId, runId, sequence, type, schemaVersion, occurredAt, actorId, correlationId, causationId and payload. Allocate sequence under event lock. Example payload for ForecastUpdated is {"orderId":"shoot","remainingMinutes":45,"asOf":"16:45"}. In the API use full offset timestamps.

## Routing table

ForecastUpdated and ActivityRequested start or refresh Replan. OrderCompleted triggers EvaluateSuccessors and Replan if timing changed. ProposalReady opens Review. PlanPublished starts NotifyAssignments. InstructionAcknowledged closes one wait. TimerExpired escalates missing acknowledgements.

## Workflow path

RECEIVED → SOLVING → REVIEW → PUBLISHED → AWAITING_ACK → CLOSED. Branch to BLOCKED for proven infeasibility. Return to SOLVING after corrected inputs. Rejection closes that proposal, leaving the live conflict visible. Persist waits and due times so a restart resumes them.

## Concurrent changes

Increment facts_version for every scheduling-relevant change. Coalesce reports for 300 ms per run. Discard stale solver results. A fresh report during review invalidates that proposal. Expire proposals after 120 seconds or before the next affected start, whichever comes first. Recompute on demand.

## Failure handling

Use at-least-once delivery and a unique consumer/message inbox record committed with side effects. Lease outbox batches, preserve per-run ordering and retry after 1, 5, 30 and 120 seconds. Park exhausted or unknown messages with visible diagnostics. Replay using the original ID. Reconnect with a snapshot and cursor.
