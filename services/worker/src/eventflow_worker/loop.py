"""Processing loop. Each unit of work runs in its own transaction; the loop never holds locks while idle."""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

from psycopg_pool import ConnectionPool

from eventflow_store.clock import WallClock, wall_now
from eventflow_store.db import create_pool, database_url

from .consumers import Consumers
from .dispatcher import RETRY_DELAYS, Dispatcher
from .timers import fire_due, sweep_missed_commitments

log = logging.getLogger("eventflow.worker")


class Worker:
    def __init__(self, pool: ConnectionPool, *, wall: WallClock = wall_now, idle_sleep: float = 0.1,
                 retry_delays: tuple[float, ...] = RETRY_DELAYS, solver_seconds: float = 2.0) -> None:
        self.pool = pool
        self.wall = wall
        self.idle_sleep = idle_sleep
        self.consumers = Consumers(wall)
        self.dispatcher = Dispatcher(pool, self.consumers.as_dict(), wall, retry_delays=retry_delays)
        self.solver_seconds = solver_seconds
        self._stop = threading.Event()
        self._last_sweep = 0.0

    @staticmethod
    def from_env() -> Worker:
        return Worker(create_pool(database_url(), min_size=1, max_size=4),
                      idle_sleep=float(os.environ.get("WORKER_IDLE_SLEEP", "0.1")),
                      solver_seconds=float(os.environ.get("SOLVER_TIME_LIMIT_SECONDS", "2.0")))

    def stop(self) -> None:
        self._stop.set()

    def tick(self) -> int:
        """Run one round of work. Returns the number of processed units."""
        done = fire_due(self.pool, self.wall)
        done += self.dispatcher.run_once()
        done += self.run_jobs()
        if time.monotonic() - self._last_sweep > 1.0:
            self._last_sweep = time.monotonic()
            done += sweep_missed_commitments(self.pool, self.wall)
        return done

    def run_jobs(self) -> int:
        from .jobs import run_next_job

        return 1 if run_next_job(self.pool, self.wall, self.solver_seconds) else 0

    def drain(self, max_rounds: int = 50) -> int:
        """Process until idle (tests and one-shot runs)."""
        total = 0
        for _ in range(max_rounds):
            n = self.tick()
            total += n
            if n == 0:
                break
        return total

    def run_forever(self, heartbeat: Path | None = None) -> None:
        log.info("worker started")
        while not self._stop.is_set():
            try:
                done = self.tick()
            except Exception:
                log.exception("worker tick failed")
                done = 0
            if heartbeat is not None:
                heartbeat.touch()
            if done == 0:
                time.sleep(self.idle_sleep)
        log.info("worker stopped")
