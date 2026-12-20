# Design for a busy coordinator

## Plan view

Use a bright timeline with adjustable zoom and a parallel Gantt view. Show durations, location, responsible person, padlock and remaining slack. Drag edits go through the same preview and validation as keyboard edits. A resource matrix reveals collisions and transfer gaps.

## Live control room

Use a dark display. Put local time, last sync, published revision and next fixed start at the top. Show active work with estimated end, upcoming tasks and unresolved alerts. Keep visible a direct path from any alert to a side-by-side proposal comparison.

## Decision drawer

Lead with the operational consequence. Example copy: “Dinner stays at 18:00. Move both speeches after dinner. Five minutes remain before the first dance.” Show affected staff and before/after slots. Separate Preview, Publish and Reject. Disable stale approvals. Announce conflicts accessibly.

## Mobile view

Show one current assignment and the next one. Offer Start, +5, +15, +30, custom remaining time and Done. Additive delays extend the latest forecast, while custom remaining time counts from now. Display the resulting end time before confirmation. Give acknowledgement its own button.

## Recovery

Cache the app shell only. Keep a disconnected view of already loaded data in memory with a prominent timestamp and disabled writes. On reconnect reconcile versions before enabling edits. Provide a printable run sheet for venue connectivity failures.
