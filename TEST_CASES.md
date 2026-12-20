# Prove the system under pressure

## T01 / Reference trace

Load DEMO_WEDDING.json at its simulated clock. Assert baseline validity, apply both changes, solve and independently validate every interval. Under the given dependencies the earliest optimum matches the expected projection. The fixture verifier checks arithmetic only. Implement solver integration tests separately.

## T02 / Capacity and transfer

Set travel after group photos to five minutes. Expect infeasibility. With no transfer expect exactly abutting intervals to be allowed. Race two orders for a capacity-one resource and verify only one start succeeds.

## T03 / Duplicate delivery and restart

Replay the same forecast key twice. Expect one fact and one version increment. Kill worker after dispatch before acknowledgement. Restart and verify no duplicate order transition or notification. Replay an unknown schema into quarantine.

## T04 / Stale decisions

Generate two proposals from the same revision. Approve concurrently. Expect exactly one revision increment and one conflict. Repeat with a newer forecast before approval and expect zero publishes. Simulate rollback before commit and verify no notification escapes.

## T05 / Access and recovery

Contributor cannot publish or mutate another order. Observer cannot read proposals. Cross-event IDs and expired invitations fail. Disconnect, change the plan in another browser, reconnect and verify a correct fresh snapshot. Switch locales and test keyboard-only approval.

## T06 / Boundaries

Check missing travel paths, cyclic dependencies, daylight-saving transitions, midnight, solver timeout, impossible fixed starts, cancellation with successors and acknowledgement expiry. Confirm no false completion or silent hard-constraint relaxation.
