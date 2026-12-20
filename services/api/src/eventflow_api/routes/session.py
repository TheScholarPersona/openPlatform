"""Session login, logout, current user and one-use invitations."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from eventflow_domain.timeutil import iso_utc
from eventflow_store.db import transaction
from eventflow_store.facts import audit

from ..context import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    User,
    check_origin,
    current_user,
    lookup_session,
    membership,
    pool,
    read_conn,
    require_role,
    run_command,
    settings,
    wall,
)
from ..errors import ApiError, current_correlation, invalid
from ..security import hash_password, new_token, token_hash, verify_password

router = APIRouter(tags=["session"])


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class SessionOut(BaseModel):
    userId: str
    displayName: str
    locale: str
    csrfToken: str
    memberships: list[dict[str, str | None]]


def _memberships(request: Request, user_id: uuid.UUID) -> list[dict[str, str | None]]:
    with read_conn(request) as conn:
        rows = conn.execute(
            "SELECT e.id, e.name, e.mode, m.role, r.key AS resource FROM memberships m JOIN events e"
            " ON e.id = m.event_id LEFT JOIN resources r ON r.event_id = m.event_id AND r.id = m.resource_id"
            " WHERE m.user_id = %s ORDER BY e.created_at DESC", (user_id,)).fetchall()
    return [{"eventId": str(r["id"]), "name": r["name"], "mode": r["mode"], "role": r["role"],
             "resource": r["resource"]} for r in rows]


def _open_session(request: Request, response: Response, conn, user_id: uuid.UUID) -> str:  # type: ignore[no-untyped-def]
    cfg = settings(request)
    token, csrf = new_token(), new_token()
    now = wall(request)()
    conn.execute("INSERT INTO sessions (id, user_id, token_hash, csrf_token, created_at, expires_at)"
                 " VALUES (%s,%s,%s,%s,%s,%s)", (uuid.uuid4(), user_id, token_hash(token), csrf, now,
                                                 now + timedelta(hours=cfg.session_ttl_hours)))
    max_age = cfg.session_ttl_hours * 3600
    response.set_cookie(SESSION_COOKIE, token, max_age=max_age, httponly=True, secure=cfg.cookie_secure,
                        samesite="lax", path="/")
    response.set_cookie(CSRF_COOKIE, csrf, max_age=max_age, httponly=False, secure=cfg.cookie_secure,
                        samesite="lax", path="/")
    return csrf


@router.post("/session", response_model=SessionOut)
def login(body: LoginIn, request: Request, response: Response) -> SessionOut:
    check_origin(request)
    with transaction(pool(request)) as conn:
        user = conn.execute("SELECT * FROM users WHERE email = %s", (body.email.strip().lower(),)).fetchone()
        if not verify_password(body.password, user["password_hash"] if user else None) or user is None:
            raise ApiError(401, "INVALID_CREDENTIALS", "Email or password is incorrect")
        csrf = _open_session(request, response, conn, user["id"])
        audit(conn, event_id=None, actor_id=user["id"], action="session.login", entity="user", entity_id=user["id"],
              at=wall(request)())
    return SessionOut(userId=str(user["id"]), displayName=user["display_name"], locale=user["locale"],
                      csrfToken=csrf, memberships=_memberships(request, user["id"]))


@router.get("/session", response_model=SessionOut)
def me(request: Request, user: Annotated[User, Depends(current_user)]) -> SessionOut:
    return SessionOut(userId=str(user.id), displayName=user.display_name, locale=user.locale,
                      csrfToken=user.csrf_token, memberships=_memberships(request, user.id))


@router.delete("/session", status_code=204)
def logout(request: Request, response: Response, user: Annotated[User, Depends(current_user)]) -> Response:
    with transaction(pool(request)) as conn:
        conn.execute("UPDATE sessions SET revoked_at = %s WHERE id = %s", (wall(request)(), user.session_id))
    out = Response(status_code=204)
    out.delete_cookie(SESSION_COOKIE, path="/")
    out.delete_cookie(CSRF_COOKIE, path="/")
    return out


class LocaleIn(BaseModel):
    locale: Literal["en", "de"]


@router.put("/session/locale", status_code=204)
def set_locale(body: LocaleIn, request: Request, user: Annotated[User, Depends(current_user)]) -> Response:
    with transaction(pool(request)) as conn:
        conn.execute("UPDATE users SET locale = %s WHERE id = %s", (body.locale, user.id))
    return Response(status_code=204)


class InvitationIn(BaseModel):
    role: Literal["coordinator", "contributor", "observer"]
    displayName: str = Field(min_length=1, max_length=120)
    resourceId: uuid.UUID | None = None


@router.post("/events/{event_id}/invitations", status_code=201)
def invite(event_id: uuid.UUID, body: InvitationIn, request: Request,
           user: Annotated[User, Depends(current_user)]):  # type: ignore[no-untyped-def]
    cfg = settings(request)

    def command(conn):  # type: ignore[no-untyped-def]
        member = membership(conn, event_id, user)
        require_role(member, "coordinator")
        if body.role == "contributor" and body.resourceId is None:
            raise invalid("INVALID_INPUT", "Contributors are linked to a resource", {"resourceId": "required"})
        if body.resourceId is not None and conn.execute(
                "SELECT 1 FROM resources WHERE event_id = %s AND id = %s",
                (event_id, body.resourceId)).fetchone() is None:
            raise invalid("INVALID_INPUT", "Unknown resource", {"resourceId": "unknown"})
        token = new_token()
        now = wall(request)()
        expires = now + timedelta(hours=cfg.invite_ttl_hours)
        invitation_id = uuid.uuid4()
        conn.execute("INSERT INTO invitations (id, event_id, role, resource_id, display_name, token_hash, expires_at,"
                     " created_by, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                     (invitation_id, event_id, body.role, body.resourceId, body.displayName, token_hash(token), expires,
                      user.id, now))
        audit(conn, event_id=event_id, actor_id=user.id, action="invitation.create", entity="invitation",
              entity_id=invitation_id, data={"role": body.role}, at=now)
        # The token is returned once; only its hash is stored.
        return 201, {"invitationId": str(invitation_id), "token": token, "expiresAt": iso_utc(expires),
                     "link": f"/join#{token}"}

    return run_command(request, user, route=f"POST /events/{event_id}/invitations",
                       payload=body.model_dump(mode="json"), event_id=event_id, command=command)


class AcceptIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    displayName: str | None = Field(default=None, max_length=120)
    password: str | None = Field(default=None, min_length=12, max_length=256)


@router.post("/invitations/accept", response_model=SessionOut)
def accept(body: AcceptIn, request: Request, response: Response) -> SessionOut:
    """Redeem a one-use invitation. Signed-in users join with their account; others get a new synthetic one."""
    check_origin(request)
    now = wall(request)()
    with transaction(pool(request)) as conn:
        inv = conn.execute("UPDATE invitations SET used_at = %s WHERE token_hash = %s AND used_at IS NULL"
                           " AND expires_at > %s RETURNING *", (now, token_hash(body.token), now)).fetchone()
        if inv is None:
            raise ApiError(410, "INVITATION_INVALID", "The invitation is unknown, used or expired")
        existing = lookup_session(conn, request.cookies.get(SESSION_COOKIE), now)
        if existing is not None:
            user_id = existing.id
        else:
            user_id = uuid.uuid4()
            conn.execute("INSERT INTO users (id, email, display_name, password_hash) VALUES (%s,%s,%s,%s)",
                         (user_id, f"guest-{user_id.hex[:12]}@eventflow.test", body.displayName or inv["display_name"],
                          hash_password(body.password) if body.password else None))
        conn.execute("INSERT INTO memberships (event_id, user_id, role, resource_id) VALUES (%s,%s,%s,%s)"
                     " ON CONFLICT (event_id, user_id) DO NOTHING",
                     (inv["event_id"], user_id, inv["role"], inv["resource_id"]))
        conn.execute("UPDATE invitations SET used_by = %s WHERE id = %s", (user_id, inv["id"]))
        audit(conn, event_id=inv["event_id"], actor_id=user_id, action="invitation.accept", entity="invitation",
              entity_id=inv["id"], data={"role": inv["role"]}, correlation_id=current_correlation(), at=now)
        csrf = _open_session(request, response, conn, user_id) if existing is None else existing.csrf_token
        user = conn.execute("SELECT * FROM users WHERE id = %s", (user_id,)).fetchone()
        assert user is not None
    return SessionOut(userId=str(user_id), displayName=user["display_name"], locale=user["locale"], csrfToken=csrf,
                      memberships=_memberships(request, user_id))


@router.get("/events/{event_id}/members")
def members(event_id: uuid.UUID, request: Request,
            user: Annotated[User, Depends(current_user)]) -> list[dict[str, str | None]]:
    with read_conn(request) as conn:
        member = membership(conn, event_id, user)
        require_role(member, "coordinator")
        rows = conn.execute(
            "SELECT u.id, u.display_name, m.role, r.key AS resource FROM memberships m JOIN users u ON u.id = m.user_id"
            " LEFT JOIN resources r ON r.event_id = m.event_id AND r.id = m.resource_id WHERE m.event_id = %s"
            " ORDER BY m.role, u.display_name", (event_id,)).fetchall()
    return [{"userId": str(r["id"]), "displayName": r["display_name"], "role": r["role"], "resource": r["resource"]}
            for r in rows]
