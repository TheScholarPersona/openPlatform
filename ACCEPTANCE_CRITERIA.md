# Release gate

## Functional evidence

From a clean checkout run the documented setup and make verify. Load the reference wedding, report the delay, add a speech and publish from the coordinator view. Verify both fixed starts, five minutes of slack, no duplicate instructions and a new revision. Repeat the blocked case.

## Engineering evidence

Require domain unit tests, migration and transaction tests on PostgreSQL, worker restart tests and browser tests at desktop and mobile widths. Seed synthetic data only. No hardcoded candidate schedules or simulated persistence in the acceptance path.

## Performance targets for the pilot

On a recorded reference host measure 30 runs of a 50-activity, 15-resource example. Target a p95 under three seconds from forecast receipt to reviewable result and under two seconds from approval to connected client refresh. Report timeouts and feasibility separately.

## Operational safeguards

Configure secure cookies, expiring hashed invite tokens, origin checks, least privilege and redacted structured logs. Test a backup restore into an isolated database. Document how to pause dispatch, inspect failed messages, recover a snapshot and switch to a printed schedule.

## Handoff

Provide a runnable repository, example configuration without credentials, architecture decision records, test output, known limitations and a five-minute demo script. Record failed or unrun checks explicitly. The blueprint does not certify production readiness.
