"""Versioned SQL migrations ``V<n>__<description>.sql``.

Applied migrations are recorded with a SHA-256 checksum; a changed migration aborts the run so that
released migrations are never edited. A PostgreSQL advisory lock serialises concurrent runners.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path

import psycopg

log = logging.getLogger("eventflow.migrations")
_PATTERN = re.compile(r"^V(\d{3,})__([a-z0-9_]+)\.sql$")
_LOCK_ID = 0x45564E54  # "EVNT"


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    path: Path

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.path.read_bytes()).hexdigest()


class MigrationError(RuntimeError):
    pass


def default_dir() -> Path:
    env = os.environ.get("EVENTFLOW_MIGRATIONS_DIR")
    if env:
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "db" / "migrations"
        if candidate.is_dir():
            return candidate
    raise MigrationError("Migration directory not found; set EVENTFLOW_MIGRATIONS_DIR")


def discover(directory: Path) -> list[Migration]:
    found: list[Migration] = []
    for path in sorted(directory.iterdir()):
        m = _PATTERN.match(path.name)
        if m:
            found.append(Migration(int(m.group(1)), m.group(2), path))
        elif path.suffix == ".sql":
            raise MigrationError(f"Invalid migration file name: {path.name}")
    versions = [m.version for m in found]
    if len(versions) != len(set(versions)):
        raise MigrationError("Duplicate migration versions")
    return found


def migrate(url: str, directory: Path | None = None) -> list[int]:
    """Apply pending migrations. Returns the versions applied in this run."""
    migrations = discover(directory or default_dir())
    applied_now: list[int] = []
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (_LOCK_ID,))
        try:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations (version integer PRIMARY KEY, name text NOT NULL,"
                " checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())")
            applied = {row[0]: row[1] for row in conn.execute("SELECT version, checksum FROM schema_migrations")}
            for m in migrations:
                if m.version in applied:
                    if applied[m.version] != m.checksum:
                        raise MigrationError(f"Migration V{m.version:03d} was changed after it was applied")
                    continue
                with conn.transaction():
                    conn.execute(m.path.read_text(encoding="utf-8"))
                    conn.execute("INSERT INTO schema_migrations (version, name, checksum) VALUES (%s, %s, %s)",
                                 (m.version, m.name, m.checksum))
                log.info("applied migration", extra={"version": m.version, "migration": m.name})
                applied_now.append(m.version)
            unknown = set(applied) - {m.version for m in migrations}
            if unknown:
                raise MigrationError(f"Database has migrations unknown to this build: {sorted(unknown)}")
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (_LOCK_ID,))
    return applied_now
