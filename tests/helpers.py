"""Test helpers: build domain problems from the reference fixture (no expected outcomes as input)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from eventflow_domain.model import ActivitySpec, ActivityStatus, Demand, EdgeSpec, Problem, ResourceSpec
from eventflow_domain.plan_format import FixtureScenario, PlanDocument, fixture_to_plan
from eventflow_domain.timeutil import parse_instant, to_minutes


def minutes_of(plan: PlanDocument, instant: datetime) -> int:
    return to_minutes(plan.window_start, instant)


def fixture_problem(fixture: dict, *, apply_changes: bool, blocked: bool = False,
                    remaining: int | None = None) -> tuple[Problem, PlanDocument, FixtureScenario]:
    """Problem at the fixture clock. With ``apply_changes`` the forecast and the request are applied."""
    plan, scenario = fixture_to_plan(fixture)
    now = minutes_of(plan, scenario.now)
    active = {f.key: f for f in plan.active}
    acts = []
    for a in plan.activities:
        start = minutes_of(plan, a.start)
        spec = ActivitySpec(key=a.key, title=a.title, planned_minutes=a.minutes, min_minutes=a.min_minutes,
                            demands=a.demands, fixed_start=start if a.fixed else None, published_start=start,
                            published_end=start + a.minutes)
        if a.key in active:
            fe = None
            if apply_changes:
                fe = now + (scenario.remaining_minutes if remaining is None else remaining)
            spec = replace(spec, status=ActivityStatus.ACTIVE,
                           actual_start=minutes_of(plan, active[a.key].actual_start), forecast_end=fe)
        acts.append(spec)
    edges = [e for a in plan.activities for e in a.after]
    if blocked:
        u, v, lag = scenario.blocked_edge
        edges = [EdgeSpec(e.before, e.after, lag) if (e.before, e.after) == (u, v) else e for e in edges]
    if apply_changes:
        r = scenario.request
        acts.append(ActivitySpec(key=r.key, title=r.title, planned_minutes=r.minutes,
                                 demands=tuple(Demand(x) for x in r.resources), requested=True))
        edges += [EdgeSpec(p, r.key) for p in r.after] + [EdgeSpec(r.key, s) for s in r.before]
    problem = Problem(now=now, horizon=minutes_of(plan, plan.window_end), activities=tuple(acts), edges=tuple(edges),
                      resources=tuple(ResourceSpec(r.key, r.capacity, r.mobile) for r in plan.resources))
    return problem, plan, scenario


def hhmm(plan: PlanDocument, minutes: int) -> str:
    """Local wall time HH:MM of a minute offset."""
    return (plan.window_start + timedelta(minutes=minutes)).astimezone(ZoneInfo(plan.timezone)).strftime("%H:%M")


def at_minutes(plan: PlanDocument, hhmm_text: str, day: str) -> int:
    return minutes_of(plan, parse_instant(f"{day}T{hhmm_text}", plan.timezone))
