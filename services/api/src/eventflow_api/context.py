"""Request context: session authentication, CSRF and origin checks, membership and idempotency."""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, cast

import psycopg
from fastapi import Request
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool

from eventflow_store.clock import WallClock
from eventflow_store.db import Row, transaction

from .errors import ApiError, forbidden, not_found
from .security import token_hash
from .settings import Settings

SESSION_COOKIE = "ef_session"
CSRF_COOKIE = "ef_csrf"
CSRF_HEADER = "x-csrf-token"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
ROLES = ("coordinator", "contributor", "observer")


@dataclass(frozen=True)
class User:
    id: uuid.UUID
    email: str
    display_name: str
    locale: str
    csrf_token: str
    session_id: uuid.UUID


@dataclass(frozen=True)
class Membership:
    event_id: uuid.UUID
    user_id: uuid.UUID
    role: str
    resource_id: uuid.UUID | None

    @property
    def is_coordinator(self) -> bool:
        return self.role == "coordinator"


def pool(request: Request) -> ConnectionPool:
    return request.app.state.pool


@contextmanager
def read_conn(request: Request) -> Iterator[psycopg.Connection[Row]]:
    """Connection for read-only requests (autocommit off, rolled back on exit)."""
    with pool(request).connection() as conn:
        yield cast(psycopg.Connection[Row], conn)


def settings(request: Request) -> Settings:
    return request.app.state.settings


def wall(request: Request) -> WallClock:
    return request.app.state.wall


def check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin not in settings(request).allowed_origins:
        raise ApiError(403, "ORIGIN_REJECTED", "Request origin is not allowed")


def lookup_session(conn: psycopg.Connection[Row], token: str | None, now: datetime) -> User | None:
    if not token:
        return None
    row = conn.execute(
        "SELECT s.id AS session_id, s.csrf_token, u.id, u.email, u.display_name, u.locale FROM sessions s"
        " JOIN users u ON u.id = s.user_id WHERE s.token_hash = %s AND s.revoked_at IS NULL AND s.expires_at > %s",
        (token_hash(token), now),
    ).fetchone()
    if row is None:
        return None
    return User(row["id"], row["email"], row["display_name"], row["locale"], row["csrf_token"], row["session_id"])


def current_user(request: Request) -> User:
    """FastAPI dependency: authenticated user; enforces origin and CSRF on unsafe methods."""
    with pool(request).connection() as conn:
        user = lookup_session(cast(psycopg.Connection[Row], conn), request.cookies.get(SESSION_COOKIE),
                              wall(request)())
    if user is None:
        raise ApiError(401, "UNAUTHENTICATED", "Sign in required")
    if request.method in UNSAFE:
        check_origin(request)
        sent = request.headers.get(CSRF_HEADER, "")
        if not hmac.compare_digest(sent.encode(), user.csrf_token.encode()):
            raise ApiError(403, "CSRF_FAILED", "Missing or invalid CSRF token")
    return user


def membership(conn: psycopg.Connection[Row], event_id: uuid.UUID, user: User) -> Membership:
    """The caller's membership. Non-members get 404 so event IDs do not leak."""
    row = conn.execute("SELECT event_id, user_id, role, resource_id FROM memberships WHERE event_id = %s"
                       " AND user_id = %s", (event_id, user.id)).fetchone()
    if row is None:
        raise not_found("Event")
    return Membership(row["event_id"], row["user_id"], row["role"], row["resource_id"])


def require_role(m: Membership, *roles: str) -> None:
    if m.role not in roles:
        raise forbidden()


def idempotency_key(request: Request) -> str:
    key = request.headers.get("idempotency-key", "")
    if not 8 <= len(key) <= 128:
        raise ApiError(422, "IDEMPOTENCY_KEY_REQUIRED", "Idempotency-Key header (8-128 characters) is required",
                       {"Idempotency-Key": "required"})
    return key


def request_hash(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


Command = Callable[[psycopg.Connection[Row]], tuple[int, dict[str, Any]]]


def run_command(request: Request, user: User, *, route: str, payload: Any, event_id: uuid.UUID | None,
                command: Command) -> JSONResponse:
    """Execute a mutation exactly once per (actor, route, Idempotency-Key) in one transaction.

    A repeated identical request replays the stored response. The same key with a different body is a
    409. Failed commands roll back together with their idempotency record.
    """
    key = idempotency_key(request)
    digest = request_hash(payload)
    with transaction(pool(request)) as conn:
        inserted = conn.execute(
            "INSERT INTO idempotency (actor_id, route, key, event_id, request_hash) VALUES (%s,%s,%s,%s,%s)"
            " ON CONFLICT DO NOTHING RETURNING key", (user.id, route, key, event_id, digest)).fetchone()
        if inserted is None:
            prior = conn.execute("SELECT request_hash, status_code, response FROM idempotency WHERE actor_id = %s"
                                 " AND route = %s AND key = %s", (user.id, route, key)).fetchone()
            assert prior is not None
            if prior["request_hash"] != digest:
                raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "Idempotency-Key was used with a different request")
            return JSONResponse(prior["response"], status_code=prior["status_code"],
                                headers={"Idempotent-Replayed": "true"})
        status, response = command(conn)
        conn.execute("UPDATE idempotency SET status_code = %s, response = %s WHERE actor_id = %s AND route = %s"
                     " AND key = %s", (status, json.dumps(response, default=str), user.id, route, key))
    return JSONResponse(json.loads(json.dumps(response, default=str)), status_code=status)
