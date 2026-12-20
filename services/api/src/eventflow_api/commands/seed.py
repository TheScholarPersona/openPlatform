"""Seed: synthetic users and the reference wedding (DEMO_WEDDING.json) through the plan importer.

Identities use the reserved ``.test`` domain. The shared seed password comes from ``SEED_PASSWORD``
(generated into .env by scripts/init-env.sh); nothing secret is stored in the repository.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

import psycopg

from eventflow_domain.plan_format import fixture_to_plan
from eventflow_store.db import Row

from ..security import hash_password
from .events import create_event

SEED_EVENT_NAME = "Reference wedding"

# (email local part, display name, role, resource key)
SEED_USERS: tuple[tuple[str, str, str, str | None], ...] = (
    ("coordinator", "Coordinator Casey", "coordinator", None),
    ("photographer", "Photographer Pat", "contributor", "photo"),
    ("bestman", "Best man Ben", "contributor", "bestman"),
    ("dj", "DJ Dana", "contributor", "dj"),
    ("kitchen", "Kitchen lead Kim", "contributor", "kitchen"),
    ("father", "Father Frank", "contributor", "father"),
    ("observer", "Venue observer Olu", "observer", None),
)
SEED_DOMAIN = "eventflow.test"


def seed_email(local: str) -> str:
    return f"{local}@{SEED_DOMAIN}"


def ensure_user(conn: psycopg.Connection[Row], email: str, name: str, password_hash: str | None,
                locale: str = "en") -> uuid.UUID:
    row = conn.execute("SELECT id FROM users WHERE email = %s", (email,)).fetchone()
    if row:
        return row["id"]
    uid = uuid.uuid4()
    conn.execute("INSERT INTO users (id, email, display_name, password_hash, locale) VALUES (%s,%s,%s,%s,%s)",
                 (uid, email, name, password_hash, locale))
    return uid


def seed_wedding(conn: psycopg.Connection[Row], fixture_path: Path, password: str, *, wall_now: datetime,
                 name: str = SEED_EVENT_NAME) -> uuid.UUID:
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    plan, _scenario = fixture_to_plan(fixture, name=name)  # the scenario (changes) is applied in the demo, not here
    pw = hash_password(password)
    users = {local: ensure_user(conn, seed_email(local), display, pw, "de" if local == "kitchen" else "en")
             for local, display, _role, _res in SEED_USERS}
    event_id = create_event(conn, plan, actor_id=users["coordinator"], wall_now=wall_now)
    resources = {r["key"]: r["id"] for r in conn.execute("SELECT id, key FROM resources WHERE event_id = %s",
                                                          (event_id,))}
    for local, _display, role, res in SEED_USERS:
        if role == "coordinator":
            continue
        conn.execute("INSERT INTO memberships (event_id, user_id, role, resource_id) VALUES (%s,%s,%s,%s)",
                     (event_id, users[local], role, resources.get(res) if res else None))
    return event_id
