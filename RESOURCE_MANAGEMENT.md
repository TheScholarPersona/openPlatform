# Reserve people, places and equipment

## Capacity

Model indivisible people as capacity one. A group resource can support several units concurrently. Use half-open intervals [start, end) including setup and teardown. End at 18:00 and start at 18:00 are compatible only when no other time is required.

## Travel

For mobile resources of capacity one, enforce end plus teardown, route time and next setup before the next start. Check consecutive assignments, including the last actual location. Disallow missing inter-zone paths unless an authorized travel estimate is entered. Use one zone and zero overhead in the reference fixture.

## Execution locks

Acquire resource rows in stable ID order. Recheck actual occupancy, then record all allocations or none in the same transaction as ACTIVE. Release only on completion or an audited recovery decision. A forecast does not release a lock. Two concurrent starts cannot both reserve the same person.

## Staff response

Each changed assignment gets one in-app instruction per recipient, order and revision, with old and new time. Persist sent and acknowledged separately. Escalate after two minutes or at start time if sooner. Suppress superseded reminders. Show manual contact as a fallback.

## Example

The couple and photographer finish portraits at 17:30. Group photos require both until 18:00. Dinner needs the couple at 18:00. Adding five minutes of transfer time makes this arrangement impossible. Surface the conflicting route, deadline and minimum duration. Never silently remove the transfer.
