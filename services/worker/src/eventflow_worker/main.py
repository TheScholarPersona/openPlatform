"""Worker entry point: runs the processing loop and exposes a heartbeat-based health check."""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import time
from pathlib import Path

log = logging.getLogger("eventflow.worker")
HEARTBEAT = Path(os.environ.get("WORKER_HEARTBEAT_FILE", "/tmp/eventflow-worker.heartbeat"))  # noqa: S108
HEARTBEAT_MAX_AGE = 30.0


def health() -> int:
    try:
        age = time.time() - HEARTBEAT.stat().st_mtime
    except FileNotFoundError:
        return 1
    return 0 if age < HEARTBEAT_MAX_AGE else 1


def run(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="EVENTFLOW worker")
    parser.add_argument("--health", action="store_true", help="exit 0 if the loop is alive")
    parser.add_argument("--once", action="store_true", help="process available work once and exit")
    args = parser.parse_args(argv)
    if args.health:
        sys.exit(health())

    from eventflow_store.logs import configure

    configure(os.environ.get("LOG_LEVEL", "INFO"))
    from .loop import Worker

    worker = Worker.from_env()
    signal.signal(signal.SIGTERM, lambda *_: worker.stop())
    signal.signal(signal.SIGINT, lambda *_: worker.stop())
    if args.once:
        worker.tick()
        return
    worker.run_forever(heartbeat=HEARTBEAT)
