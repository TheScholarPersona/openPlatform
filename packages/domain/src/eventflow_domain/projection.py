"""Forecast timeline (DOMAIN_MODEL.md "Three timelines").

The forecast combines execution facts, pending requests and the current published plan. It does not
reorder or optimise: pending work keeps its published sequence and is pushed later by actual and
forecast ends, precedence and capacity. It shows overruns even when the published end is still earlier,
and it marks fixed starts that the projection cannot meet. Decisions remain with the solver and the
coordinator.
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import ActivityStatus, Problem, frozen_slot


@dataclass(frozen=True, slots=True)
class ProjectedItem:
    key: str
    start: int
    end: int
    published_start: int | None
    published_end: int | None
    delay: int  # projected start minus published start (0 for unpublished work)
    fixed_at_risk: bool  # fixed start cannot be met under the current plan order
    requested: bool


def project(problem: Problem) -> list[ProjectedItem]:
    acts = problem.by_key()
    capacity = {r.key: r.capacity for r in problem.resources}
    preds: dict[str, list[tuple[str, int]]] = {k: [] for k in acts}
    for e in problem.edges:
        if e.after in preds and e.before in acts:
            preds[e.after].append((e.before, e.lag))

    end: dict[str, int] = {}
    start: dict[str, int] = {}
    free_at: dict[str, int] = {}  # earliest free minute per capacity-one resource
    result: list[ProjectedItem] = []

    for a in sorted(acts.values(), key=lambda x: (x.actual_start if x.actual_start is not None else -1)):
        frozen = frozen_slot(a, problem.now)
        if frozen is None:
            continue
        start[a.key], end[a.key] = frozen.start, frozen.end
        for d in a.demands:
            if capacity.get(d.resource, 1) == 1:
                free_at[d.resource] = max(free_at.get(d.resource, frozen.end), frozen.end)
        result.append(ProjectedItem(a.key, frozen.start, frozen.end, a.published_start, a.published_end,
                                    0 if a.published_start is None else frozen.start - a.published_start,
                                    False, a.requested))

    pending = [a for a in acts.values() if a.status is ActivityStatus.PENDING]
    # published order first, then new requests in dependency order; stable by key
    order = sorted(pending, key=lambda a: (a.published_start is None,
                                           a.published_start if a.published_start is not None else 0, a.key))
    remaining = list(order)
    guard = 0
    while remaining and guard < len(order) * len(order) + 1:
        guard += 1
        progressed = False
        waiting = {x.key for x in remaining}
        for a in list(remaining):
            if any(p in waiting for p, _ in preds[a.key]):
                continue
            s = max(problem.now, a.published_start if a.published_start is not None else problem.now)
            for p, lag in preds[a.key]:
                if p in end:
                    s = max(s, end[p] + lag)
            for d in a.demands:
                if capacity.get(d.resource, 1) == 1 and d.resource in free_at:
                    s = max(s, free_at[d.resource])
            at_risk = a.fixed_start is not None and s > a.fixed_start
            if a.fixed_start is not None and not at_risk:
                s = a.fixed_start
            finish = s + a.planned_minutes
            start[a.key], end[a.key] = s, finish
            for d in a.demands:
                if capacity.get(d.resource, 1) == 1:
                    free_at[d.resource] = max(free_at.get(d.resource, finish), finish)
            result.append(ProjectedItem(a.key, s, finish, a.published_start, a.published_end,
                                        0 if a.published_start is None else s - a.published_start,
                                        at_risk, a.requested))
            remaining.remove(a)
            progressed = True
            break
        if not progressed:
            break  # cyclic or dangling dependencies: leave the rest unprojected
    result.sort(key=lambda i: (i.start, i.key))
    return result
