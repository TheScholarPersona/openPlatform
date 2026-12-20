"""Run clocks.

A run uses either real time or a simulated clock: ``now = anchor_sim + (wall - anchor_real) * rate``
with ``rate`` 1 (moving) or 0 (frozen). Rehearsals and the reference wedding use simulated clocks;
tests freeze the clock and advance it explicitly instead of sleeping. Server receipt times always come
from this clock, never from the client.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

WallClock = Callable[[], datetime]


def wall_now() -> datetime:
    return datetime.now(UTC)


def run_now(run: dict[str, Any], wall: WallClock = wall_now) -> datetime:
    real = wall()
    if run["clock_mode"] == "real":
        return real
    rate = int(run["clock_rate"])
    anchor_sim: datetime = run["clock_anchor_sim"]
    anchor_real: datetime = run["clock_anchor_real"]
    return anchor_sim + (real - anchor_real) * rate
