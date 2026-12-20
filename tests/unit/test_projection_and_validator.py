from eventflow_domain.model import (
    ActivitySpec,
    ActivityStatus,
    Demand,
    EdgeSpec,
    Problem,
    ResourceSpec,
    Schedule,
    Slot,
    TransferSpec,
    find_cycle,
)
from eventflow_domain.projection import project
from eventflow_domain.validator import validate
from tests.helpers import fixture_problem, hhmm


def test_projection_shows_overrun_and_fixed_risk(fixture_data):
    problem, plan, _ = fixture_problem(fixture_data, apply_changes=True)
    items = {i.key: i for i in project(problem)}
    assert hhmm(plan, items["shoot"].end) == "17:30"
    assert hhmm(plan, items["group"].start) == "17:30" and items["group"].delay == 30
    assert items["dinner"].fixed_at_risk  # following the published order, the speech pushes dinner
    assert items["extra"].requested


def test_projection_without_changes_matches_published_plan(fixture_data):
    problem, _, _ = fixture_problem(fixture_data, apply_changes=False)
    for item in project(problem):
        assert item.delay == 0 and not item.fixed_at_risk


def _two(zone_a="hall", zone_b="garden", transfers=(), gap=0):
    acts = (ActivitySpec("a", 30, (Demand("p"),), zone=zone_a),
            ActivitySpec("b", 30, (Demand("p"),), zone=zone_b))
    problem = Problem(now=0, horizon=200, activities=acts, resources=(ResourceSpec("p", 1, mobile=True),),
                      transfers=tuple(transfers))
    return problem, Schedule({"a": Slot(0, 30), "b": Slot(30 + gap, 60 + gap)})


def test_abutting_intervals_are_allowed_without_travel():
    problem, schedule = _two(zone_a=None, zone_b=None)
    assert validate(problem, schedule) == []


def test_missing_travel_path_is_rejected():
    problem, schedule = _two()
    assert [v.code for v in validate(problem, schedule)] == ["MISSING_TRAVEL_PATH"]


def test_travel_time_is_enforced():
    t = [TransferSpec("p", "hall", "garden", 5)]
    problem, schedule = _two(transfers=t)
    assert [v.code for v in validate(problem, schedule)] == ["TRAVEL"]
    problem, schedule = _two(transfers=t, gap=5)
    assert validate(problem, schedule) == []


def test_cumulative_capacity():
    acts = tuple(ActivitySpec(k, 30, (Demand("crew", 2),)) for k in "abc")
    problem = Problem(now=0, horizon=100, activities=acts, resources=(ResourceSpec("crew", 4),))
    ok = Schedule({"a": Slot(0, 30), "b": Slot(0, 30), "c": Slot(30, 60)})
    assert validate(problem, ok) == []
    bad = Schedule({"a": Slot(0, 30), "b": Slot(0, 30), "c": Slot(10, 40)})
    assert [v.code for v in validate(problem, bad)] == ["CAPACITY"]


def test_cycle_detection():
    edges = (EdgeSpec("a", "b"), EdgeSpec("b", "c"), EdgeSpec("c", "a"))
    assert find_cycle(["a", "b", "c"], edges) == ["a", "b", "c", "a"]
    problem = Problem(now=0, horizon=100, activities=tuple(ActivitySpec(k, 10) for k in "abc"), edges=edges)
    assert validate(problem, Schedule({}))[0].code == "CYCLIC_DEPENDENCY"


def test_active_work_cannot_be_truncated_or_backdated():
    acts = (ActivitySpec("a", 30, status=ActivityStatus.ACTIVE, actual_start=0, forecast_end=50),
            ActivitySpec("b", 10))
    problem = Problem(now=20, horizon=100, activities=acts)
    codes = {v.code for v in validate(problem, Schedule({"a": Slot(0, 40), "b": Slot(10, 20)}))}
    assert codes == {"ACTIVE_TRUNCATED", "BACKDATED"}


def test_optional_may_be_dropped_but_mandatory_not():
    acts = (ActivitySpec("a", 10, optional=True), ActivitySpec("b", 10))
    problem = Problem(now=0, horizon=100, activities=acts)
    assert [v.code for v in validate(problem, Schedule({"b": Slot(0, 10)}))] == []
    assert [v.code for v in validate(problem, Schedule({"a": Slot(0, 10)}))] == ["MANDATORY_MISSING"]
