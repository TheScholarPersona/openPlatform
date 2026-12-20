# Separate plans from actual work

## Event and activity

Event owns timezone, operating window, members and current revision. An activity describes an intended program item. A work order is its executable instance with assignees and resource demands. In v1 use one order per activity per live run. Rehearsals use separate run IDs.

## Execution states

PLANNED becomes READY after required predecessors complete and release guards pass. READY becomes ACTIVE on a valid start. ACTIVE becomes DONE on completion. Record actual start and end from the server clock. Forecast updates never complete an order. Reject completion before start. Repeated identical commands replay their original response.

## Holds and cancellations

A coordinator can put PLANNED or READY work on HOLD with reason. Resume by evaluating readiness again. Only pending work can be cancelled, with explicit approval and a dependency review. Treat DONE and CANCELLED as terminal. Never auto-cancel or truncate active work.

## Three timelines

Baseline is immutable after go-live. Published is the latest accepted instruction set. Forecast is a projection combining execution facts, pending requests and the current plan. Show an overrun even when the published end is still earlier. Preserve actuals when approving or reverting.

## Release guards

Require the active revision, an allowed start window, satisfied dependencies, real capacity and transfer time. Recheck in a transaction. A fixed start is a scheduling constraint, never permission to declare an absent person present. If the time passes, mark a missed commitment and escalate.
