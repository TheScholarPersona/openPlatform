# Decide what can move

## Solver inputs

Use integer minutes from the run origin. Each pending activity has start, duration, end and presence. End equals start plus duration. Require presence for mandatory items and requests included in a candidate. Fixed means equality. Bound starts by now and availability, ends by deadline and horizon. Reject cyclic dependencies before solving.

## Hard constraints

Freeze completed actuals and active starts. Block capacity through the active forecast. Never backdate future actions. Use precedence with lag, NoOverlap for exclusive resources and Cumulative for pooled resources. Reify travel and ordering for mobile resources. Require present predecessors for present successors.

## Ranking

Optimize lexicographically in passes. First minimize dropped optional items, then minutes shortened, then count of moved published items, then total absolute start displacement, then completion time. Pin proven optima between passes. Tie-break by stable ID. Gaps absorb overruns without creating work orders.

## Alternatives and explanations

Return up to three distinct feasible schedules. Exclude prior start/presence vectors and rerun with remaining budget. Label changes with reason, old/new time, displaced minutes and affected roles. Obtain explicit consent for omitted or shortened work. Never relax a fixed start to manufacture a solution.

## Runtime

Budget two seconds per solve request on the pilot host. Return validated FEASIBLE results with an optimality flag when time runs out. UNKNOWN requires retry or manual review. INFEASIBLE requires a conflict explanation using assumption groups or a verified constraint trace. Do not publish any of these results automatically.
