"""Solver tests T01, T02 and T06 (TEST_CASES.md).

The fixture's expectedStarts are only ever used in assertions; ``fixture_problem`` builds solver input from the
plan, the clock and the two changes. Every candidate is re-checked by the independent validator here as well.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from eventflow_domain.model import (
    ActivitySpec,
    ActivityStatus,
    Demand,
    EdgeSpec,
    Problem,
    ResourceSpec,
    TransferSpec,
)
from eventflow_domain.timeutil import from_minutes, local_text, parse_instant, to_minutes
from eventflow_domain.validator import validate
from eventflow_worker.solver import solve
from tests.helpers import fixture_problem, hhmm

REQUIRED = frozenset({"extra"})


def _starts(plan, schedule):
    return {k: hhmm(plan, s.start) for k, s in schedule.slots.items() if s.present}


def _assert_all_valid(problem, result, required=frozenset()):
    for c in result.candidates:
        assert validate(problem, c.schedule, required=required) == []


def _codes(result):
    return {(e["code"], tuple(e["refs"])) for e in result.explanation}


# T01 -------------------------------------------------------------------------------------------------------------

def test_t01_baseline_is_valid_without_changes(fixture_data):
    problem, _plan, _ = fixture_problem(fixture_data, apply_changes=False)
    result = solve(problem)
    assert result.status == "FEASIBLE" and result.optimal
    best = result.candidates[0]
    assert best.objective["moved"] == 0  # nothing has to move before the changes arrive
    _assert_all_valid(problem, result)


def test_t01_reference_trace_matches_expected_projection(fixture_data):
    problem, plan, _ = fixture_problem(fixture_data, apply_changes=True)
    assert all(not hasattr(a, "expected") for a in problem.activities)
    result = solve(problem, required=REQUIRED)
    assert result.status == "FEASIBLE" and result.optimal and not result.timed_out
    assert result.rejected_by_validator == 0
    _assert_all_valid(problem, result, REQUIRED)
    best = result.candidates[0]
    assert _starts(plan, best.schedule) == fixture_data["expectedStarts"]
    assert best.objective["dropped"] == 0 and best.objective["shortenedMinutes"] == 0
    # five minutes of slack before the fixed dance, both fixed starts kept
    assert best.schedule.slots["dance"].start - best.schedule.slots["cake"].end == 5
    assert hhmm(plan, best.schedule.slots["dinner"].start) == "18:00"
    assert hhmm(plan, best.schedule.slots["dance"].start) == "21:00"


def test_t01_alternatives_are_distinct_and_ranked(fixture_data):
    problem, _plan, _ = fixture_problem(fixture_data, apply_changes=True)
    result = solve(problem, required=REQUIRED)
    assert 1 <= len(result.candidates) <= 3
    vectors = [tuple(sorted(c.schedule.slots.items())) for c in result.candidates]
    assert len(set(vectors)) == len(vectors)
    keys = [tuple(c.objective[k] for k in ("dropped", "shortenedMinutes", "moved", "displacementMinutes",
                                           "completion")) for c in result.candidates]
    assert keys == sorted(keys)


def test_t01_blocked_variant_is_infeasible_with_verified_explanation(fixture_data):
    problem, _, _ = fixture_problem(fixture_data, apply_changes=True, blocked=True)
    result = solve(problem, required=REQUIRED)
    assert result.status == "INFEASIBLE" and result.candidates == []
    assert result.explanation_verified
    codes = _codes(result)
    assert ("FIXED_START", ("dinner",)) in codes
    assert ("PRECEDENCE", ("group", "dinner")) in codes
    lag = next(e for e in result.explanation if e["code"] == "PRECEDENCE")["data"]["lagMinutes"]
    assert lag == 5


def test_t01_longer_overrun_blocks_and_never_moves_dinner(fixture_data):
    problem, _, _ = fixture_problem(fixture_data, apply_changes=True, remaining=50)
    result = solve(problem, required=REQUIRED)
    assert result.status == "INFEASIBLE"
    assert ("FIXED_START", ("dinner",)) in _codes(result)
    assert ("ACTIVE_FORECAST", ("shoot",)) in _codes(result)


# T02 -------------------------------------------------------------------------------------------------------------

def _zoned(problem: Problem, transfer: int | None) -> Problem:
    acts = tuple(replace(a, zone="garden" if a.key in {"shoot", "group"} else "hall") for a in problem.activities)
    resources = tuple(replace(r, mobile=True) if r.key == "couple" else r for r in problem.resources)
    transfers = ()
    if transfer is not None:
        transfers = (TransferSpec("couple", "garden", "hall", transfer), TransferSpec("couple", "hall", "garden",
                                                                                     transfer))
    return replace(problem, activities=acts, resources=resources, transfers=transfers)


def test_t02_five_minute_transfer_after_group_photos_is_infeasible(fixture_data):
    problem, _, _ = fixture_problem(fixture_data, apply_changes=True)
    result = solve(_zoned(problem, 5), required=REQUIRED)
    assert result.status == "INFEASIBLE"
    assert ("TRAVEL", ("couple",)) in _codes(result)
    assert ("FIXED_START", ("dinner",)) in _codes(result)


def test_t02_zero_transfer_allows_exactly_abutting_intervals(fixture_data):
    problem, _, _ = fixture_problem(fixture_data, apply_changes=True)
    zoned = _zoned(problem, 0)
    result = solve(zoned, required=REQUIRED)
    assert result.status == "FEASIBLE"
    _assert_all_valid(zoned, result, REQUIRED)
    slots = result.candidates[0].schedule.slots
    assert slots["group"].end == slots["dinner"].start  # half-open intervals may touch


def test_t02_capacity_one_never_overlaps_and_pooled_capacity_does():
    acts = (ActivitySpec("a", 30, (Demand("r"),)), ActivitySpec("b", 30, (Demand("r"),)),
            ActivitySpec("c", 30, (Demand("pool"),)), ActivitySpec("d", 30, (Demand("pool"),)))
    problem = Problem(now=0, horizon=120, activities=acts,
                      resources=(ResourceSpec("r", 1), ResourceSpec("pool", 2)))
    slots = solve(problem).candidates[0].schedule.slots
    a, b = sorted([slots["a"], slots["b"]], key=lambda s: s.start)
    assert a.end <= b.start
    assert slots["c"].start == slots["d"].start == 0


# T06 -------------------------------------------------------------------------------------------------------------

def test_t06_missing_travel_path_is_invalid_input(fixture_data):
    problem, _, _ = fixture_problem(fixture_data, apply_changes=True)
    result = solve(_zoned(problem, None), required=REQUIRED)
    assert result.status == "INVALID_INPUT" and not result.candidates
    assert ("MISSING_TRAVEL_PATH", ("couple", "garden", "hall")) in _codes(result)


def test_t06_cyclic_dependencies_are_rejected_before_solving():
    acts = (ActivitySpec("a", 10), ActivitySpec("b", 10), ActivitySpec("c", 10))
    edges = (EdgeSpec("a", "b"), EdgeSpec("b", "c"), EdgeSpec("c", "a"))
    result = solve(Problem(now=0, horizon=100, activities=acts, edges=edges))
    assert result.status == "INVALID_INPUT"
    assert result.explanation[0]["code"] == "CYCLIC_DEPENDENCY"


def test_t06_unknown_resource_and_excess_demand_are_invalid_input():
    acts = (ActivitySpec("a", 10, (Demand("ghost"),)), ActivitySpec("b", 10, (Demand("r", 2),)))
    result = solve(Problem(now=0, horizon=100, activities=acts, resources=(ResourceSpec("r", 1),)))
    assert {e["code"] for e in result.explanation} == {"UNKNOWN_RESOURCE", "DEMAND_EXCEEDS_CAPACITY"}


@pytest.mark.parametrize(("day", "start", "expected_end"), [
    ("2027-03-28", "01:30", "03:30"),  # spring forward: a 60-minute item ends at 03:30 CEST
    ("2027-10-31", "02:00", "02:00"),  # fall back is ambiguous at 02:00, so the plan anchors before it
])
def test_t06_daylight_saving_uses_elapsed_minutes(day, start, expected_end):
    zone = "Europe/Berlin"
    origin = parse_instant(f"{day}T00:00", zone)
    if start == "02:00":  # 02:00-03:00 exists twice; the earlier activity runs 01:00-02:00 CEST, then 60 minutes
        first = to_minutes(origin, parse_instant(f"{day}T01:00", zone))
    else:
        first = to_minutes(origin, parse_instant(f"{day}T{start}", zone))
    acts = (ActivitySpec("a", 60, (Demand("r"),), earliest=first), ActivitySpec("b", 60, (Demand("r"),)))
    problem = Problem(now=0, horizon=24 * 60, activities=acts, edges=(EdgeSpec("a", "b"),),
                      resources=(ResourceSpec("r"),))
    result = solve(problem)
    _assert_all_valid(problem, result)
    slots = result.candidates[0].schedule.slots
    a_end = from_minutes(origin, slots["a"].end)
    assert local_text(a_end, zone)[11:16] == expected_end
    assert slots["b"].start - slots["a"].end == 0  # exactly 60 elapsed minutes, never 0 or 120


def test_t06_midnight_crossing_keeps_order():
    zone = "Europe/Berlin"
    origin = parse_instant("2027-06-12T22:00", zone)
    horizon = to_minutes(origin, parse_instant("2027-06-13T02:00", zone))
    acts = (ActivitySpec("party", 90), ActivitySpec("late", 60, fixed_start=to_minutes(
        origin, parse_instant("2027-06-13T00:30", zone))), ActivitySpec("cleanup", 30))
    edges = (EdgeSpec("party", "late"), EdgeSpec("late", "cleanup"))
    problem = Problem(now=0, horizon=horizon, activities=acts, edges=edges)
    result = solve(problem)
    assert result.status == "FEASIBLE"
    slots = result.candidates[0].schedule.slots
    assert local_text(from_minutes(origin, slots["cleanup"].start), zone).startswith("2027-06-13T01:30")


def test_t06_timeout_reports_unknown_or_non_optimal_never_invalid():
    acts, edges = [], []
    for i in range(50):
        acts.append(ActivitySpec(f"a{i:02d}", 10 + (i * 7) % 25, (Demand(f"r{i % 15}"), Demand(f"r{(i * 3) % 15}"))
                                 if i % 15 != (i * 3) % 15 else (Demand(f"r{i % 15}"),),
                                 published_start=(i * 11) % 300))
        if i % 4:
            edges.append(EdgeSpec(f"a{i - 1:02d}", f"a{i:02d}"))
    problem = Problem(now=0, horizon=2000, activities=tuple(acts), edges=tuple(edges),
                      resources=tuple(ResourceSpec(f"r{i}") for i in range(15)))
    result = solve(problem, time_limit=0.05)
    assert result.status in {"FEASIBLE", "UNKNOWN"}
    if result.status == "FEASIBLE":
        assert result.timed_out == (not result.optimal)
        _assert_all_valid(problem, result)
    else:
        assert result.timed_out and not result.candidates


def test_t06_impossible_fixed_start_is_never_relaxed():
    acts = (ActivitySpec("late", 30, fixed_start=10),)
    result = solve(Problem(now=20, horizon=100, activities=acts))
    assert result.status == "INFEASIBLE" and result.explanation_verified
    assert {e["code"] for e in result.explanation} == {"FIXED_START", "NOW_BOUND"}


def test_t06_fixed_start_past_horizon_is_infeasible():
    acts = (ActivitySpec("a", 30, fixed_start=90),)
    result = solve(Problem(now=0, horizon=100, activities=acts))
    assert result.status == "INFEASIBLE"
    # the item cannot be shortened below its minimum either; all three groups form the conflict
    assert {e["code"] for e in result.explanation} == {"FIXED_START", "HORIZON", "MIN_DURATION"}


def test_t06_active_work_is_never_truncated_and_done_is_frozen():
    acts = (ActivitySpec("done", 20, (Demand("r"),), status=ActivityStatus.DONE, actual_start=0, actual_end=25),
            ActivitySpec("run", 30, (Demand("r"),), status=ActivityStatus.ACTIVE, actual_start=25, forecast_end=70),
            ActivitySpec("next", 20, (Demand("r"),)))
    problem = Problem(now=40, horizon=200, activities=acts, resources=(ResourceSpec("r"),))
    slots = solve(problem).candidates[0].schedule.slots
    assert (slots["done"].start, slots["done"].end) == (0, 25)
    assert (slots["run"].start, slots["run"].end) == (25, 70)
    assert slots["next"].start == 70  # capacity blocked through the forecast, never before now


def test_t06_optional_work_is_dropped_before_mandatory_work_and_reported():
    acts = (ActivitySpec("must", 60, (Demand("r"),), fixed_start=0),
            ActivitySpec("nice", 30, (Demand("r"),), optional=True, published_start=60))
    problem = Problem(now=0, horizon=80, activities=acts, resources=(ResourceSpec("r"),))
    best = solve(problem).candidates[0]
    assert not best.schedule.slots["nice"].present and best.schedule.slots["must"].present
    assert best.objective["dropped"] == 1


def test_t06_shortening_only_to_the_minimum_and_only_when_needed():
    acts = (ActivitySpec("a", 40, (Demand("r"),), min_minutes=25), ActivitySpec("b", 30, (Demand("r"),),
                                                                                fixed_start=30))
    problem = Problem(now=0, horizon=60, activities=acts, resources=(ResourceSpec("r"),))
    best = solve(problem).candidates[0]
    assert best.objective["shortenedMinutes"] == 10
    assert best.schedule.slots["a"].end - best.schedule.slots["a"].start == 30
    relaxed = solve(replace(problem, horizon=200, activities=(acts[0], replace(acts[1], fixed_start=None))))
    assert relaxed.candidates[0].objective["shortenedMinutes"] == 0


def test_t06_required_request_is_never_silently_dropped():
    acts = (ActivitySpec("fixed", 60, (Demand("r"),), fixed_start=0),
            ActivitySpec("ask", 30, (Demand("r"),), requested=True))
    result = solve(Problem(now=0, horizon=70, activities=acts, resources=(ResourceSpec("r"),)),
                   required=frozenset({"ask"}))
    assert result.status == "INFEASIBLE"
    assert "REQUEST" in {e["code"] for e in result.explanation}


def test_t06_input_is_not_mutated(fixture_data):
    problem, _, _ = fixture_problem(fixture_data, apply_changes=True)
    snapshot = repr(problem)
    solve(problem, required=REQUIRED)
    assert repr(problem) == snapshot
