"""Work order execution states and transition guards (DOMAIN_MODEL.md).

PLANNED -> READY -> ACTIVE -> DONE, plus HOLD (from PLANNED or READY) and CANCELLED (pending only).
DONE and CANCELLED are terminal. Forecasts never complete an order. Completion requires a start.
"""

from __future__ import annotations

from enum import StrEnum


class OrderState(StrEnum):
    PLANNED = "PLANNED"
    READY = "READY"
    ACTIVE = "ACTIVE"
    DONE = "DONE"
    HOLD = "HOLD"
    CANCELLED = "CANCELLED"


PENDING_STATES = frozenset({OrderState.PLANNED, OrderState.READY, OrderState.HOLD})
TERMINAL_STATES = frozenset({OrderState.DONE, OrderState.CANCELLED})


class Command(StrEnum):
    MAKE_READY = "make_ready"
    START = "start"
    COMPLETE = "complete"
    HOLD = "hold"
    RESUME = "resume"
    CANCEL = "cancel"
    FORECAST = "forecast"


class TransitionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


_ALLOWED: dict[Command, frozenset[OrderState]] = {
    Command.MAKE_READY: frozenset({OrderState.PLANNED}),
    Command.START: frozenset({OrderState.READY}),
    Command.COMPLETE: frozenset({OrderState.ACTIVE}),
    Command.HOLD: frozenset({OrderState.PLANNED, OrderState.READY}),
    Command.RESUME: frozenset({OrderState.HOLD}),
    Command.CANCEL: PENDING_STATES,
    Command.FORECAST: frozenset({OrderState.ACTIVE}),
}

_TARGET: dict[Command, OrderState | None] = {
    Command.MAKE_READY: OrderState.READY,
    Command.START: OrderState.ACTIVE,
    Command.COMPLETE: OrderState.DONE,
    Command.HOLD: OrderState.HOLD,
    Command.RESUME: OrderState.PLANNED,  # readiness is evaluated again after resume
    Command.CANCEL: OrderState.CANCELLED,
    Command.FORECAST: None,  # state is unchanged
}


def transition(state: OrderState, command: Command) -> OrderState:
    """Return the target state or raise :class:`TransitionError`."""
    if state in TERMINAL_STATES:
        raise TransitionError("ORDER_TERMINAL", f"Order is {state} and cannot change")
    if state not in _ALLOWED[command]:
        if command is Command.COMPLETE:
            raise TransitionError("ORDER_NOT_STARTED", "Completion requires a started order")
        if command is Command.START and state is OrderState.PLANNED:
            raise TransitionError("ORDER_NOT_READY", "Predecessors or release guards are not satisfied")
        if command is Command.START and state is OrderState.ACTIVE:
            raise TransitionError("ORDER_ALREADY_ACTIVE", "Order is already active")
        raise TransitionError("INVALID_TRANSITION", f"Cannot {command} an order in state {state}")
    target = _TARGET[command]
    return state if target is None else target
