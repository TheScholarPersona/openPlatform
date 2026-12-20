"""CP-SAT scheduling model (SCHEDULING_ENGINE.md, RESOURCE_MANAGEMENT.md).

Inputs are integer minutes from the run origin. Hard constraints are never relaxed to manufacture a
solution: fixed starts are equalities, completed actuals and active starts are frozen, active work blocks
its resources through the forecast, nothing pending starts before now.

Ranking is lexicographic in passes, pinning each proven optimum before the next objective:
1. dropped optional items, 2. minutes shortened, 3. moved published items, 4. total absolute start
displacement, 5. completion time. Up to three distinct alternatives are produced by excluding earlier
start/presence vectors. Infeasibility is explained with assumption groups; the core is minimised and
re-verified.

The solver never sees expected outcomes. Results are checked by the independent validator before use.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from ortools.sat.python import cp_model

from eventflow_domain.model import ActivitySpec, ActivityStatus, Problem, Schedule, Slot, active_end, find_cycle
from eventflow_domain.validator import validate

OBJECTIVES = ("dropped", "shortenedMinutes", "moved", "displacementMinutes", "completion")


@dataclass
class Candidate:
    schedule: Schedule
    objective: dict[str, int]
    optimal: bool


@dataclass
class SolveResult:
    status: str  # FEASIBLE | INFEASIBLE | UNKNOWN | INVALID_INPUT
    candidates: list[Candidate] = field(default_factory=list)
    explanation: list[dict[str, Any]] = field(default_factory=list)
    explanation_verified: bool = False
    optimal: bool = False
    timed_out: bool = False
    elapsed_ms: int = 0
    rejected_by_validator: int = 0


class _Builder:
    """Builds one CP-SAT model. In ``explain`` mode every relaxable group gets an assumption literal."""

    def __init__(self, problem: Problem, required: frozenset[str], explain: bool = False,
                 exclude: list[Schedule] | None = None, min_shift: int = 5) -> None:
        self.p = problem
        self.explain = explain
        self.m = cp_model.CpModel()
        self.groups: dict[str, cp_model.IntVar] = {}
        acts = problem.by_key()
        self.pending = sorted(k for k, a in acts.items() if a.status is ActivityStatus.PENDING)
        big = problem.horizon + sum(a.planned_minutes for a in acts.values()) + 1440
        lo = min([0, *(a.actual_start for a in acts.values() if a.actual_start is not None)])
        self.start: dict[str, Any] = {}
        self.end: dict[str, Any] = {}
        self.dur: dict[str, Any] = {}
        self.present: dict[str, Any] = {}
        self.interval: dict[str, Any] = {}
        self.optional: set[str] = set()  # keys whose presence is a decision (or an explanation assumption)
        m = self.m

        for key in sorted(acts):
            a = acts[key]
            if a.status is ActivityStatus.PENDING:
                s = m.new_int_var(lo, big, f"s_{key}")
                e = m.new_int_var(lo, big, f"e_{key}")
                d = m.new_int_var(0 if explain else a.minimum, a.planned_minutes, f"d_{key}")
                mandatory = (not a.optional) or a.requested or key in required
                if mandatory and not (explain and a.requested):
                    p: Any = m.new_constant(1)
                else:
                    p = m.new_bool_var(f"p_{key}")
                    self.optional.add(key)
                    if mandatory:  # requested item included in this candidate: presence is an assumption
                        m.add(p == 1).only_enforce_if(self._lit(f"REQUEST:{key}"))
                iv = m.new_optional_interval_var(s, d, e, p, f"i_{key}")
                m.add(d >= a.minimum).only_enforce_if(self._lits(f"MIN_DURATION:{key}"))
                if key in self.optional:
                    m.add(d == a.planned_minutes).only_enforce_if(p.negated())
                pl = [p] if key in self.optional else []
                m.add(s >= problem.now).only_enforce_if([*self._lits(f"NOW_BOUND:{key}"), *pl])
                m.add(e <= problem.horizon).only_enforce_if([*self._lits(f"HORIZON:{key}"), *pl])
                if a.fixed_start is not None:
                    m.add(s == a.fixed_start).only_enforce_if([*self._lits(f"FIXED_START:{key}"), *pl])
                if a.earliest is not None:
                    m.add(s >= a.earliest).only_enforce_if([*self._lits(f"EARLIEST:{key}"), *pl])
                if a.latest_end is not None:
                    m.add(e <= a.latest_end).only_enforce_if([*self._lits(f"DEADLINE:{key}"), *pl])
            else:
                assert a.actual_start is not None
                s = m.new_constant(a.actual_start)
                p = m.new_constant(1)
                if a.status is ActivityStatus.DONE:
                    assert a.actual_end is not None
                    e = m.new_constant(a.actual_end)
                    d = m.new_constant(a.actual_end - a.actual_start)
                    iv = m.new_interval_var(s, d, e, f"i_{key}")
                else:
                    fe = active_end(a, problem.now)
                    e = m.new_int_var(a.actual_start, big, f"e_{key}")
                    d = m.new_int_var(0, big, f"d_{key}")
                    iv = m.new_interval_var(s, d, e, f"i_{key}")
                    # active work blocks resources through the forecast; it is never truncated
                    m.add(e == fe).only_enforce_if(self._lits(f"ACTIVE_FORECAST:{key}"))
            self.start[key], self.end[key], self.dur[key], self.present[key], self.interval[key] = s, e, d, p, iv

        for edge in problem.edges:
            if edge.before not in acts or edge.after not in acts:
                continue
            b, a2 = edge.before, edge.after
            lits = [*self._lits(f"PRECEDENCE:{b}>{a2}"), *self._pres(a2)]
            m.add(self.start[a2] >= self.end[b] + edge.lag).only_enforce_if(lits)
            # a present successor requires a present predecessor
            if b in self.optional:
                if a2 in self.optional:
                    m.add_implication(self.present[a2], self.present[b])
                else:
                    m.add(self.present[b] == 1)

        res_map = problem.resource_map()
        for res in sorted(res_map.values(), key=lambda r: r.key):
            users = [k for k in sorted(acts) if res.key in acts[k].resources()]
            if not users:
                continue
            if res.capacity == 1:
                m.add_no_overlap([self.interval[k] for k in users])
            else:
                m.add_cumulative([self.interval[k] for k in users],
                                 [next(d.units for d in acts[k].demands if d.resource == res.key) for k in users],
                                 res.capacity)
            if res.mobile and res.capacity == 1:
                self._travel(res.key, users, acts)

        if exclude:
            self._exclude(exclude, min_shift)

    def _lit(self, name: str) -> Any:
        if name not in self.groups:
            self.groups[name] = self.m.new_bool_var(f"g_{name}")
        return self.groups[name]

    def _pres(self, key: str) -> list[Any]:
        """Presence as an enforcement literal; empty for activities that are always present."""
        return [self.present[key]] if key in self.optional else []

    def _lits(self, name: str) -> list[Any]:
        return [self._lit(name)] if self.explain else []

    def _travel(self, resource: str, users: list[str], acts: dict[str, ActivitySpec]) -> None:
        m = self.m
        for i, ki in enumerate(users):
            for kj in users[i + 1:]:
                zi, zj = acts[ki].zone, acts[kj].zone
                if zi is None or zj is None or zi == zj:
                    continue
                tij, tji = self.p.travel(resource, zi, zj), self.p.travel(resource, zj, zi)
                order = m.new_bool_var(f"o_{resource}_{ki}_{kj}")
                both = [*self._pres(ki), *self._pres(kj), *self._lits(f"TRAVEL:{resource}")]
                if tij is None:
                    m.add(order == 0)
                else:
                    m.add(self.start[kj] >= self.end[ki] + tij).only_enforce_if([order, *both])
                if tji is None:
                    m.add(order == 1)
                else:
                    m.add(self.start[ki] >= self.end[kj] + tji).only_enforce_if([order.negated(), *both])

    def _exclude(self, previous: list[Schedule], min_shift: int) -> None:
        m = self.m
        for prev in previous:
            options = []
            for key in self.pending:
                slot = prev.slots.get(key)
                present_before = slot is not None and slot.present
                p = self.present[key]
                if present_before:
                    assert slot is not None
                    up, down = m.new_bool_var(""), m.new_bool_var("")
                    m.add(self.start[key] >= slot.start + min_shift).only_enforce_if(up)
                    m.add(self.start[key] <= slot.start - min_shift).only_enforce_if(down)
                    options += [up, down]
                    if key in self.optional:
                        options.append(p.negated())
                elif key in self.optional:
                    options.append(p)
            if options:
                m.add_bool_or(options)
            else:
                m.add_bool_or([])  # nothing can differ: no further alternative exists

    # objectives -----------------------------------------------------------------------------------

    def objectives(self) -> dict[str, Any]:
        m, acts = self.m, self.p.by_key()
        dropped, shortened, moved, displacement = [], [], [], []
        mk = m.new_int_var(0, self.p.horizon + 100000, "makespan")
        for key in self.pending:
            a = acts[key]
            p = self.present[key]
            if key in self.optional:
                dropped.append(1 - p)
            shortened.append(a.planned_minutes - self.dur[key])
            if a.published_start is not None:
                mv = m.new_bool_var(f"mv_{key}")
                m.add(self.start[key] == a.published_start).only_enforce_if(mv.negated())
                if key in self.optional:
                    m.add_implication(mv.negated(), p)
                moved.append(mv)
                dev = m.new_int_var(0, self.p.horizon + 100000, f"dev_{key}")
                m.add_abs_equality(dev, self.start[key] - a.published_start)
                displacement.append(dev)
            if key in self.optional:
                m.add(mk >= self.end[key]).only_enforce_if(p)
            else:
                m.add(mk >= self.end[key])
        for key, a in acts.items():
            if a.status is not ActivityStatus.PENDING:
                m.add(mk >= self.end[key])
        return {"dropped": sum(dropped), "shortenedMinutes": sum(shortened), "moved": sum(moved),
                "displacementMinutes": sum(displacement), "completion": mk}

    def schedule(self, solver: cp_model.CpSolver) -> Schedule:
        slots = {}
        for key in self.start:
            present = bool(solver.value(self.present[key]))
            slots[key] = Slot(int(solver.value(self.start[key])), int(solver.value(self.end[key])), present)
        return Schedule(slots)


def _solver(seconds: float, workers: int, seed: int) -> cp_model.CpSolver:
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = max(seconds, 0.01)
    s.parameters.num_workers = workers
    s.parameters.random_seed = seed
    return s


def _input_errors(problem: Problem) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    acts = problem.by_key()
    cycle = find_cycle(sorted(acts), problem.edges)
    if cycle:
        errors.append({"code": "CYCLIC_DEPENDENCY", "refs": cycle, "detail": "Dependencies form a cycle"})
    res = problem.resource_map()
    for a in acts.values():
        for d in a.demands:
            if d.resource not in res:
                errors.append({"code": "UNKNOWN_RESOURCE", "refs": [a.key, d.resource], "detail": "Unknown resource"})
            elif d.units > res[d.resource].capacity:
                errors.append({"code": "DEMAND_EXCEEDS_CAPACITY", "refs": [a.key, d.resource],
                               "detail": "Demand exceeds resource capacity"})
    for e in problem.edges:
        if e.before not in acts or e.after not in acts:
            errors.append({"code": "UNKNOWN_DEPENDENCY", "refs": [e.before, e.after], "detail": "Unknown activity"})
    for r in res.values():
        if not r.mobile or r.capacity != 1:
            continue
        zones = sorted({a.zone for a in acts.values() if r.key in a.resources() and a.zone})
        for i, z1 in enumerate(zones):
            for z2 in zones[i + 1:]:
                if problem.travel(r.key, z1, z2) is None and problem.travel(r.key, z2, z1) is None:
                    errors.append({"code": "MISSING_TRAVEL_PATH", "refs": [r.key, z1, z2],
                                   "detail": "No authorized travel estimate between zones"})
    return errors


def solve(problem: Problem, *, required: frozenset[str] = frozenset(), time_limit: float = 2.0,
          max_alternatives: int = 3, alternative_min_shift: int = 5, workers: int = 1, seed: int = 0) -> SolveResult:
    t0 = time.monotonic()
    deadline = t0 + time_limit

    def remaining() -> float:
        return deadline - time.monotonic()

    def done(result: SolveResult) -> SolveResult:
        result.elapsed_ms = int((time.monotonic() - t0) * 1000)
        return result

    errors = _input_errors(problem)
    if errors:
        return done(SolveResult("INVALID_INPUT", explanation=errors))

    result = SolveResult("UNKNOWN")
    previous: list[Schedule] = []
    for alt in range(max_alternatives):
        if remaining() <= 0.05:
            result.timed_out = result.timed_out or alt == 0
            break
        candidate, status = _solve_lexicographic(problem, required, previous, alternative_min_shift, remaining,
                                                 workers, seed)
        if candidate is None:
            if alt == 0:
                if status == "INFEASIBLE":
                    result.status = "INFEASIBLE"
                    result.explanation, result.explanation_verified = _explain(problem, required, remaining,
                                                                               seed)
                else:
                    result.timed_out = True
            break
        violations = validate(problem, candidate.schedule, required=required)
        if violations:
            result.rejected_by_validator += 1  # never surface a candidate the validator rejects
            previous.append(candidate.schedule)
            continue
        result.candidates.append(candidate)
        previous.append(candidate.schedule)
        if alt == 0:
            result.optimal = candidate.optimal
            result.timed_out = not candidate.optimal
    if result.candidates:
        result.status = "FEASIBLE"
    elif result.status != "INFEASIBLE":
        result.status = "UNKNOWN"
    return done(result)


def _solve_lexicographic(problem: Problem, required: frozenset[str], exclude: list[Schedule], min_shift: int,
                         remaining: Any, workers: int, seed: int) -> tuple[Candidate | None, str]:
    b = _Builder(problem, required, exclude=exclude, min_shift=min_shift)
    objectives = b.objectives()
    values: dict[str, int] = {}
    optimal = True
    best: Schedule | None = None
    for name in OBJECTIVES:
        if remaining() <= 0.01:
            optimal = False
            break
        b.m.clear_objective()
        b.m.minimize(objectives[name])
        solver = _solver(remaining(), workers, seed)
        status = solver.solve(b.m)
        if status == cp_model.INFEASIBLE:
            return None, "INFEASIBLE"
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            if best is None:
                return None, "UNKNOWN"
            optimal = False
            break
        value = round(solver.objective_value)
        values[name] = value
        best = b.schedule(solver)
        b.m.clear_hints()
        for key in sorted(b.start):
            b.m.add_hint(b.start[key], solver.value(b.start[key]))
        if status == cp_model.OPTIMAL:
            b.m.add(objectives[name] == value)  # pin the proven optimum
        else:
            b.m.add(objectives[name] <= value)
            optimal = False
            break
    assert best is not None
    return Candidate(best, values, optimal and len(values) == len(OBJECTIVES)), "FEASIBLE"


def _explain(problem: Problem, required: frozenset[str], remaining: Any, seed: int) -> tuple[list[dict[str, Any]],
                                                                                            bool]:
    """Minimal set of constraint groups that cannot hold together, verified by re-solving."""
    b = _Builder(problem, required, explain=True)
    names = sorted(b.groups)
    lits = [b.groups[n] for n in names]

    def infeasible(subset: list[str]) -> bool | None:
        b.m.clear_assumptions()
        b.m.add_assumptions([b.groups[n] for n in subset])
        solver = _solver(max(min(remaining(), 0.5), 0.05), 1, seed)
        status = solver.solve(b.m)
        if status == cp_model.INFEASIBLE:
            return True
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return False
        return None

    b.m.add_assumptions(lits)
    solver = _solver(max(remaining(), 0.2), 1, seed)
    if solver.solve(b.m) != cp_model.INFEASIBLE:
        return [], False
    index_to_name = {lit.index: n for n, lit in b.groups.items()}
    core = sorted(index_to_name[i] for i in solver.sufficient_assumptions_for_infeasibility() if i in index_to_name)
    if not core:
        core = names
    # deletion filter: drop groups that are not needed for the conflict
    for name in list(core):
        if remaining() <= 0.1:
            break
        trial = [n for n in core if n != name]
        if infeasible(trial) is True:
            core = trial
    verified = infeasible(core) is True
    return [_describe(problem, name) for name in core], verified


def _describe(problem: Problem, group: str) -> dict[str, Any]:
    code, _, ref = group.partition(":")
    acts = problem.by_key()
    item: dict[str, Any] = {"code": code, "refs": ref.split(">") if code == "PRECEDENCE" else [ref]}
    if code == "FIXED_START":
        item["data"] = {"fixedStart": acts[ref].fixed_start}
    elif code == "MIN_DURATION":
        item["data"] = {"minMinutes": acts[ref].minimum}
    elif code == "ACTIVE_FORECAST":
        item["data"] = {"forecastEnd": active_end(acts[ref], problem.now)}
    elif code == "PRECEDENCE":
        before, after = ref.split(">")
        lag = next((e.lag for e in problem.edges if e.before == before and e.after == after), 0)
        item["data"] = {"lagMinutes": lag}
    elif code == "NOW_BOUND":
        item["data"] = {"now": problem.now}
    elif code == "HORIZON":
        item["data"] = {"horizon": problem.horizon}
    elif code == "DEADLINE":
        item["data"] = {"latestEnd": acts[ref].latest_end}
    elif code == "TRAVEL":
        item["data"] = {"transfers": [{"from": t.from_zone, "to": t.to_zone, "minutes": t.minutes}
                                      for t in problem.transfers if t.resource == ref]}
    # shared resources of the conflicting activities (capacity is never relaxed, but it is part of the story)
    return item
