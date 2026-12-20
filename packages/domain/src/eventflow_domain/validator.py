"""Independent plan validator.

Checks a complete schedule against the problem without using the solver: every interval, every hard
constraint. It is used on every solver candidate and again inside the publish transaction against live
data. Its logic must stay independent from the solver model (sweep lines and pairwise checks instead of
CP constraints).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import pairwise

from .model import ActivitySpec, ActivityStatus, Problem, Schedule, Slot, find_cycle, frozen_slot


@dataclass(frozen=True, slots=True)
class Violation:
    code: str
    refs: tuple[str, ...]
    detail: str
    data: dict[str, int | str | None] = field(default_factory=dict)


def validate(problem: Problem, schedule: Schedule, *, required: frozenset[str] | None = None) -> list[Violation]:
    """Return all violations; an empty list means the schedule is valid.

    ``required`` lists keys that must be present in addition to mandatory activities (e.g. included
    requests).
    """
    out: list[Violation] = []
    acts = problem.by_key()
    required = required or frozenset()
    keys = sorted(acts)

    cycle = find_cycle(keys, problem.edges)
    if cycle:
        out.append(Violation("CYCLIC_DEPENDENCY", tuple(cycle), "Dependencies contain a cycle"))
        return out

    for key in sorted(schedule.slots):
        if key not in acts:
            out.append(Violation("UNKNOWN_ACTIVITY", (key,), "Slot for an unknown activity"))

    effective: dict[str, Slot] = {}
    for key in keys:
        a = acts[key]
        slot = schedule.slots.get(key)
        frozen = frozen_slot(a, problem.now)
        if frozen is not None:
            if slot is None or not slot.present:
                out.append(Violation("FROZEN_MISSING", (key,), "Executed work must stay in the plan"))
                effective[key] = frozen
                continue
            if slot.start != frozen.start or (a.status is ActivityStatus.DONE and slot.end != frozen.end):
                out.append(Violation("FROZEN_CHANGED", (key,), "Actual start or end was changed",
                                     {"expectedStart": frozen.start, "start": slot.start}))
            if a.status is ActivityStatus.ACTIVE and slot.end < frozen.end:
                out.append(Violation("ACTIVE_TRUNCATED", (key,), "Active work ends before its forecast",
                                     {"forecastEnd": frozen.end, "end": slot.end}))
            effective[key] = Slot(frozen.start, max(slot.end, frozen.end))
            continue
        if slot is None or not slot.present:
            if not a.optional or key in required:
                out.append(Violation("MANDATORY_MISSING", (key,), "Mandatory activity is not scheduled"))
            continue
        _check_pending(problem, a, slot, out)
        effective[key] = slot

    for e in problem.edges:
        if e.after not in effective:
            continue
        before = effective.get(e.before)
        if before is None:
            out.append(Violation("PREDECESSOR_MISSING", (e.before, e.after), "Successor present without predecessor"))
            continue
        after = effective[e.after]
        if after.start < before.end + e.lag:
            out.append(Violation("PRECEDENCE", (e.before, e.after), "Successor starts before predecessor end plus lag",
                                 {"lag": e.lag, "earliest": before.end + e.lag, "start": after.start}))

    _check_capacity(problem, acts, effective, out)
    _check_travel(problem, acts, effective, out)
    return out


def _check_pending(problem: Problem, a: ActivitySpec, slot: Slot, out: list[Violation]) -> None:
    key = a.key
    if slot.end - slot.start < a.minimum or slot.end - slot.start > a.planned_minutes:
        out.append(Violation("DURATION", (key,), "Duration outside [minimum, planned]",
                             {"minutes": slot.end - slot.start, "min": a.minimum, "planned": a.planned_minutes}))
    if slot.start < problem.now:
        out.append(Violation("BACKDATED", (key,), "Pending work starts in the past",
                             {"start": slot.start, "now": problem.now}))
    if a.fixed_start is not None and slot.start != a.fixed_start:
        out.append(Violation("FIXED_START", (key,), "Fixed start was moved",
                             {"fixed": a.fixed_start, "start": slot.start}))
    if a.earliest is not None and slot.start < a.earliest:
        out.append(Violation("EARLIEST", (key,), "Starts before its earliest start",
                             {"earliest": a.earliest, "start": slot.start}))
    if a.latest_end is not None and slot.end > a.latest_end:
        out.append(Violation("DEADLINE", (key,), "Ends after its deadline",
                             {"latestEnd": a.latest_end, "end": slot.end}))
    if slot.end > problem.horizon:
        out.append(Violation("HORIZON", (key,), "Ends after the event window",
                             {"horizon": problem.horizon, "end": slot.end}))


def _check_capacity(problem: Problem, acts: dict[str, ActivitySpec], slots: dict[str, Slot],
                    out: list[Violation]) -> None:
    for res in sorted(problem.resources, key=lambda r: r.key):
        points: list[tuple[int, int, str]] = []
        for key, slot in slots.items():
            for d in acts[key].demands:
                if d.resource == res.key and slot.end > slot.start:
                    # half-open interval [start, end): release (-) sorts before acquire (+) at equal time
                    points.append((slot.start, d.units, key))
                    points.append((slot.end, -d.units, key))
        points.sort(key=lambda p: (p[0], p[1]))
        load = 0
        running: set[str] = set()
        reported: set[tuple[str, ...]] = set()
        for t, delta, key in points:
            load += delta
            if delta > 0:
                running.add(key)
            else:
                running.discard(key)
            if load > res.capacity:
                refs = tuple(sorted(running))
                if refs not in reported:
                    reported.add(refs)
                    out.append(Violation("CAPACITY", (res.key, *refs), "Resource capacity exceeded",
                                         {"at": t, "load": load, "capacity": res.capacity}))


def _check_travel(problem: Problem, acts: dict[str, ActivitySpec], slots: dict[str, Slot],
                  out: list[Violation]) -> None:
    for res in sorted(problem.resources, key=lambda r: r.key):
        if not res.mobile or res.capacity != 1:
            continue
        used = sorted(((s.start, s.end, k) for k, s in slots.items()
                       if res.key in acts[k].resources() and s.end > s.start))
        for (_s1, e1, k1), (s2, _e2, k2) in pairwise(used):
            minutes = problem.travel(res.key, acts[k1].zone, acts[k2].zone)
            if minutes is None:
                out.append(Violation("MISSING_TRAVEL_PATH", (res.key, k1, k2),
                                     "No travel estimate between zones",
                                     {"from": acts[k1].zone, "to": acts[k2].zone}))
            elif e1 + minutes > s2:
                out.append(Violation("TRAVEL", (res.key, k1, k2), "Not enough travel time",
                                     {"travel": minutes, "end": e1, "nextStart": s2}))
