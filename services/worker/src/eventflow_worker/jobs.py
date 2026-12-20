"""Solve job runner (Task 04 adds the solver)."""

from __future__ import annotations

from psycopg_pool import ConnectionPool

from eventflow_store.clock import WallClock


def run_next_job(pool: ConnectionPool, wall: WallClock, seconds: float) -> bool:
    del pool, wall, seconds
    return False
