# Four modules, one transaction boundary

## Deployment

Use Next.js with TypeScript for the PWA, FastAPI with Python for the API, PostgreSQL for durable state and OR-Tools CP-SAT in a worker. Keep API and worker in the same repository. Run web, api, worker and db with Compose. Pin compatible releases in lockfiles. Add a local mail sink only if needed.

## Order management

Own work orders, assignment, execution facts and transition guards. Keep order identity stable across plan versions. Planning owns time slots, proposals and the published revision. Neither the solver nor the browser may commit a revision.

## Messaging and routing

Write facts and an outbox row together. Dispatch by event type and schema version to named consumers. The router maps facts to workflow inputs without making schedule decisions. Start with PostgreSQL queues and a transport interface. Introduce an external broker only if measured load requires it.

## Workflow

Implement a persisted, versioned state machine with guards, timers and commands. Model BPMN concepts such as message waits, exclusive decisions and parallel joins explicitly. A full BPMN runtime is optional later. Keep approved process versions pinned for running instances.

## Reference points

OpenWMS.org TMS Routing documents message-driven workflow selection. TMS Transportation documents transport order coordination. The scheduling policy, UI, deployment and event vocabulary here are EVENTFLOW design choices.

https://openwms.github.io/org.openwms.tms.routing/

https://openwms.github.io/org.openwms.tms.transportation/
