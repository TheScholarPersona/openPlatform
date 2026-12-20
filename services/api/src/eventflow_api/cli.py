"""Command-line entry points: migrations and seed data."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from eventflow_store.clock import wall_now
from eventflow_store.db import connect, database_url
from eventflow_store.logs import configure
from eventflow_store.migrations import migrate

from .commands.seed import SEED_EVENT_NAME, seed_wedding

log = logging.getLogger("eventflow.cli")


def migrate_main() -> None:
    configure(os.environ.get("LOG_LEVEL", "INFO"))
    applied = migrate(database_url())
    log.info("migrations complete", extra={"applied": applied})


def _find_fixture() -> Path:
    env = os.environ.get("EVENTFLOW_FIXTURE")
    if env:
        return Path(env)
    for parent in [Path.cwd(), *Path(__file__).resolve().parents]:
        if (parent / "DEMO_WEDDING.json").is_file():
            return parent / "DEMO_WEDDING.json"
    raise SystemExit("DEMO_WEDDING.json not found; set EVENTFLOW_FIXTURE")


def seed_main(argv: list[str] | None = None) -> None:
    configure(os.environ.get("LOG_LEVEL", "INFO"))
    parser = argparse.ArgumentParser(description="Seed synthetic users and the reference wedding")
    parser.add_argument("--force", action="store_true", help="add another copy even if one exists")
    args = parser.parse_args(argv)
    password = os.environ.get("SEED_PASSWORD", "")
    if len(password) < 12:
        sys.exit("SEED_PASSWORD (at least 12 characters) must be set; run scripts/init-env.sh")
    with connect() as conn, conn.transaction():
        existing = conn.execute("SELECT id FROM events WHERE name = %s AND mode = 'live'",
                                (SEED_EVENT_NAME,)).fetchone()
        if existing and not args.force:
            log.info("seed already present", extra={"eventId": str(existing["id"])})
            print(existing["id"])
            return
        event_id = seed_wedding(conn, _find_fixture(), password, wall_now=wall_now())
    log.info("seeded reference wedding", extra={"eventId": str(event_id)})
    print(event_id)
