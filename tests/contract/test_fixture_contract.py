"""Contract: the reference fixture and its arithmetic, checked by the independent validator.

expectedStarts is read here only to assert; it is never given to the solver.
"""

from dataclasses import replace

from eventflow_domain.model import Schedule, Slot
from eventflow_domain.plan_format import export_plan, fixture_to_plan, parse_plan
from eventflow_domain.validator import validate
from tests.helpers import at_minutes, fixture_problem


def _schedule(problem, starts: dict[str, int]) -> Schedule:
    acts = problem.by_key()
    slots = {}
    for k, s in starts.items():
        a = acts[k]
        end = a.forecast_end if a.forecast_end is not None and a.actual_start is not None else s + a.planned_minutes
        slots[k] = Slot(s, end)
    return Schedule(slots)


def test_fixture_adapter_ignores_expected_starts(fixture_data):
    plan, scenario = fixture_to_plan(fixture_data)
    assert "expectedStarts" not in str(export_plan(plan))
    assert scenario.request.key == "extra" and scenario.request.before == ("game",)
    assert {a.key for a in plan.activities} == {"shoot", "group", "speech", "dinner", "game", "cake", "dance"}


def test_plan_roundtrip(fixture_data):
    plan, _ = fixture_to_plan(fixture_data)
    assert parse_plan(export_plan(plan)) == plan


def test_baseline_is_valid(fixture_data):
    problem, _plan, _ = fixture_problem(fixture_data, apply_changes=False)
    # baseline check at the start of the event (nothing has happened yet)
    problem = replace(problem, now=0, activities=tuple(replace(a, status=a.status.PENDING, actual_start=None)
                                                       for a in problem.activities))
    starts = {a.key: a.published_start for a in problem.activities}
    assert validate(problem, _schedule(problem, starts)) == []


def test_expected_revision_is_valid(fixture_data):
    problem, plan, _ = fixture_problem(fixture_data, apply_changes=True)
    starts = {k: at_minutes(plan, v, fixture_data["date"]) for k, v in fixture_data["expectedStarts"].items()}
    assert validate(problem, _schedule(problem, starts), required=frozenset({"extra"})) == []
    s = _schedule(problem, starts).slots
    assert s["dance"].start - s["cake"].end == 5


def test_validator_detects_blocked_variant(fixture_data):
    problem, plan, _ = fixture_problem(fixture_data, apply_changes=True, blocked=True)
    starts = {k: at_minutes(plan, v, fixture_data["date"]) for k, v in fixture_data["expectedStarts"].items()}
    codes = {v.code for v in validate(problem, _schedule(problem, starts))}
    assert "PRECEDENCE" in codes


def test_validator_detects_moved_fixed_start_and_overlap(fixture_data):
    problem, plan, _ = fixture_problem(fixture_data, apply_changes=True)
    starts = {k: at_minutes(plan, v, fixture_data["date"]) for k, v in fixture_data["expectedStarts"].items()}
    starts["dinner"] += 5
    starts["group"] = starts["shoot"] + 30  # overlaps the active shoot
    codes = {v.code for v in validate(problem, _schedule(problem, starts))}
    assert {"FIXED_START", "CAPACITY", "PRECEDENCE"} <= codes
