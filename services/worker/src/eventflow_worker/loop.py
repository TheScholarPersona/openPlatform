"""Processing loop. Each tick runs independent units of work, each in its own transaction."""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

from psycopg_pool import ConnectionPool

from eventflow_store.clock import WallClock, wall_now
from eventflow_store.db import create_pool, database_url

log = logging.getLogger("eventflow.worker")


class Worker:
    def __init__(self, pool: ConnectionPool, *, wall: WallClock = wall_now, idle_sleep: float = 0.1) -> None:
        self.pool = pool
        self.wall = wall
        self.idle_sleep = idle_sleep
        self._stop = threading.Event()

    @staticmethod
    def from_env() -> Worker:
        return Worker(create_pool(database_url(), min_size=1, max_size=4),
                      idle_sleep=float(os.environ.get("WORKER_IDLE_SLEEP", "0.1")))

    def stop(self) -> None:
        self._stop.set()

    def tick(self) -> int:
        """Run one round of work. Returns the number of processed units."""
        return 0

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
