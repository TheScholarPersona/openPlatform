# ADR 0004: Scheduling engine

Status: accepted (Task 04)

## Context

SCHEDULING_ENGINE.md asks for integer-minute inputs, hard constraints that are never relaxed, lexicographic
ranking, up to three alternatives, a two-second budget and explanations for infeasibility. Expected
outcomes from the fixture must never reach the solver. Results must be checked independently.

## Decision

* **Solver:** OR-Tools CP-SAT (Apache-2.0, `ortools` 9.15 from PyPI). The model lives in
  `services/worker/src/eventflow_worker/solver.py` and runs only in the worker. The API never solves.
* **Model:** each pending activity has optional interval variables (start, duration, end, presence).
  Requested and mandatory items are always present. Fixed starts are equalities. Durations are bounded by
  the minimum and the planned minutes. Starts are bounded by now and the earliest start; ends are bounded
  by the deadline and the horizon. DONE work is frozen at its actuals. ACTIVE work keeps its start and
  blocks its resources until `max(forecast, now)`. Precedence uses a lag. A present successor requires
  a present predecessor. Capacity 1 uses `NoOverlap`; pooled resources use `Cumulative`. Travel between
  zones is a reified pairwise ordering for mobile capacity-1 resources. Intervals are half-open, so
  abutting intervals are allowed.
* **Input checks before solving:** cycles, unknown resources or dependencies, demand above capacity, and
  missing travel paths. Any of these yields `INVALID_INPUT` with codes and no solve.
* **Ranking:** passes in the order dropped → shortened minutes → moved published items → absolute
  displacement → completion. Each pass pins the proven optimum (`==`). On a timeout the pass is
  bounded (`<=`) and the result is marked `optimal=false`. One search worker and a fixed seed keep
  results reproducible. Alternatives exclude earlier start/presence vectors (at least 5 minutes of shift
  or a different presence) and use the remaining budget.
* **Independent validation:** every candidate goes through `eventflow_domain.validator.validate`. It
  shares no code with the model. A rejected candidate is never shown; it is counted
  (`rejectedByValidator`).
* **Explanation:** a second model in which every relaxable group (FIXED_START, PRECEDENCE, NOW_BOUND,
  HORIZON, EARLIEST, DEADLINE, MIN_DURATION, ACTIVE_FORECAST, TRAVEL, REQUEST) has an assumption
  literal. CP-SAT returns a sufficient core. A deletion filter reduces it to a minimal set, and a final
  solve confirms it is still infeasible (`explanationVerified`). Capacity is not an assumption group:
  it is never up for negotiation and is part of every explanation.
* **Jobs:** the worker claims jobs with a 30 s lease (`SKIP LOCKED`). It reads the state in a
  REPEATABLE READ READ ONLY transaction and solves outside any transaction. The write transaction then
  checks again, under the event lock, the revision, facts version, run and its own lease. Stale results
  are marked `STALE` and leave no trace. Proposals and `ProposalReady`/`ProposalBlocked` are written
  atomically. After three attempts a job becomes `FAILED` with `UNKNOWN`. Nothing is published
  automatically.
* **Proposal expiry:** `PROPOSAL_TTL_SECONDS` (default 120) or before the next affected start,
  whichever comes first, on the run clock.

## Consequences

* Solutions for the reference wedding take about 20 ms. The budget only matters for larger plans.
* Explanations name constraint groups, not single variables. The UI translates them into words.
* Capacity conflicts without any other group cannot be explained by a core. They show up as
  `INVALID_INPUT` (demand above capacity) or, together with fixed starts or the horizon, as the
  conflict of those groups.
