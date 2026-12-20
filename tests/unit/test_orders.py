import pytest

from eventflow_domain.orders import Command, OrderState, TransitionError, transition


def test_happy_path():
    s = transition(OrderState.PLANNED, Command.MAKE_READY)
    s = transition(s, Command.START)
    assert transition(s, Command.FORECAST) is OrderState.ACTIVE
    assert transition(s, Command.COMPLETE) is OrderState.DONE


@pytest.mark.parametrize("state", [OrderState.PLANNED, OrderState.READY, OrderState.HOLD])
def test_completion_requires_start(state):
    with pytest.raises(TransitionError) as exc:
        transition(state, Command.COMPLETE)
    assert exc.value.code == "ORDER_NOT_STARTED"


@pytest.mark.parametrize("state", [OrderState.DONE, OrderState.CANCELLED])
def test_terminal_states(state):
    for command in Command:
        with pytest.raises(TransitionError):
            transition(state, command)


def test_active_work_cannot_be_held_or_cancelled():
    for command in (Command.HOLD, Command.CANCEL):
        with pytest.raises(TransitionError):
            transition(OrderState.ACTIVE, command)


def test_forecast_never_completes():
    assert transition(OrderState.ACTIVE, Command.FORECAST) is OrderState.ACTIVE


def test_resume_returns_to_planned_for_readiness_check():
    assert transition(OrderState.HOLD, Command.RESUME) is OrderState.PLANNED


def test_start_requires_ready():
    with pytest.raises(TransitionError) as exc:
        transition(OrderState.PLANNED, Command.START)
    assert exc.value.code == "ORDER_NOT_READY"
