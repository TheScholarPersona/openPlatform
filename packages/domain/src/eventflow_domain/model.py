"""Scheduling problem and schedule in integer minutes from the run origin.

This is the typed interface shared by the input adapter (database or plan file), the solver and the
independent validator. It never contains expected outcomes: only facts, the published plan, pending
requests and constraints.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class ActivityStatus(StrEnum):
    PENDING = "pending"  # PLANNED, READY or HOLD: still to be scheduled
    ACTIVE = "active"  # started, end is a forecast
    DONE = "done"  # finished, frozen


@dataclass(frozen=True, slots=True)
class ResourceSpec:
    key: str
    capacity: int = 1
    mobile: bool = False


@dataclass(frozen=True, slots=True)
class TransferSpec:
    resource: str
    from_zone: str
    to_zone: str
    minutes: int


@dataclass(frozen=True, slots=True)
class Demand:
    resource: str
    units: int = 1


@dataclass(frozen=True, slots=True)
class ActivitySpec:
    key: str
    planned_minutes: int
    demands: tuple[Demand, ...] = ()
    title: str = ""
    min_minutes: int | None = None
    zone: str | None = None
    fixed_start: int | None = None
    earliest: int | None = None
    latest_end: int | None = None
    optional: bool = False
    status: ActivityStatus = ActivityStatus.PENDING
    actual_start: int | None = None
    actual_end: int | None = None
    forecast_end: int | None = None
    published_start: int | None = None
    published_end: int | None = None
    requested: bool = False  # new item from a pending request; mandatory once included

    @property
    def minimum(self) -> int:
        return self.planned_minutes if self.min_minutes is None else self.min_minutes

    def resources(self) -> set[str]:
        return {d.resource for d in self.demands}


@dataclass(frozen=True, slots=True)
class EdgeSpec:
    before: str
    after: str
    lag: int = 0


@dataclass(frozen=True, slots=True)
class Problem:
    now: int
    horizon: int
    activities: tuple[ActivitySpec, ...]
    edges: tuple[EdgeSpec, ...] = ()
    resources: tuple[ResourceSpec, ...] = ()
    transfers: tuple[TransferSpec, ...] = ()

    def activity(self, key: str) -> ActivitySpec:
        for a in self.activities:
            if a.key == key:
                return a
        raise KeyError(key)

    def by_key(self) -> dict[str, ActivitySpec]:
        return {a.key: a for a in self.activities}

    def resource_map(self) -> dict[str, ResourceSpec]:
        return {r.key: r for r in self.resources}

    def travel(self, resource: str, from_zone: str | None, to_zone: str | None) -> int | None:
        """Travel minutes for ``resource`` between zones; ``None`` when no path is known."""
        if from_zone is None or to_zone is None or from_zone == to_zone:
            return 0
        for t in self.transfers:
            if t.resource == resource and t.from_zone == from_zone and t.to_zone == to_zone:
                return t.minutes
        return None


def active_end(activity: ActivitySpec, now: int) -> int:
    """End used for an active order: the forecast, at least ``now``.

    An active order blocks its resources through the forecast; once the forecast is exceeded it blocks
    at least until now (overrun stays visible, work is never truncated).
    """
    assert activity.actual_start is not None
    planned_end = activity.actual_start + activity.planned_minutes
    end = activity.forecast_end if activity.forecast_end is not None else planned_end
    return max(end, now)


@dataclass(frozen=True, slots=True)
class Slot:
    start: int
    end: int
    present: bool = True

    @property
    def minutes(self) -> int:
        return self.end - self.start


@dataclass(frozen=True, slots=True)
class Schedule:
    slots: dict[str, Slot] = field(default_factory=dict)

    def present(self) -> dict[str, Slot]:
        return {k: s for k, s in self.slots.items() if s.present}


def frozen_slot(activity: ActivitySpec, now: int) -> Slot | None:
    """Slot implied by execution facts, or ``None`` for pending work."""
    if activity.status is ActivityStatus.DONE:
        assert activity.actual_start is not None and activity.actual_end is not None
        return Slot(activity.actual_start, activity.actual_end)
    if activity.status is ActivityStatus.ACTIVE:
        assert activity.actual_start is not None
        return Slot(activity.actual_start, active_end(activity, now))
    return None


def find_cycle(keys: list[str], edges: tuple[EdgeSpec, ...] | list[EdgeSpec]) -> list[str] | None:
    """Return one dependency cycle as a key list, or ``None``. Deterministic (sorted traversal)."""
    graph: dict[str, list[str]] = {k: [] for k in keys}
    for e in edges:
        graph.setdefault(e.before, []).append(e.after)
        graph.setdefault(e.after, [])
    for succ in graph.values():
        succ.sort()
    white, grey, black = 0, 1, 2
    color = dict.fromkeys(graph, white)
    stack: list[str] = []

    def visit(node: str) -> list[str] | None:
        color[node] = grey
        stack.append(node)
        for nxt in graph[node]:
            if color[nxt] == grey:
                return [*stack[stack.index(nxt) :], nxt]
            if color[nxt] == white:
                found = visit(nxt)
                if found:
                    return found
        stack.pop()
        color[node] = black
        return None

    for node in sorted(graph):
        if color[node] == white:
            found = visit(node)
            if found:
                return found
    return None
