"""API settings from environment variables only (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str
    allowed_origins: tuple[str, ...] = ("http://localhost:3000",)
    cookie_secure: bool = True
    session_ttl_hours: int = 12
    invite_ttl_hours: int = 72
    early_start_minutes: int = 15
    proposal_ttl_seconds: int = 120
    log_level: str = "INFO"
    extra: dict[str, str] = field(default_factory=dict)

    @staticmethod
    def from_env() -> Settings:
        url = os.environ.get("DATABASE_URL")
        if not url:
            raise RuntimeError("DATABASE_URL is not set (see .env.example)")
        origins = tuple(o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
                        if o.strip())
        return Settings(
            database_url=url,
            allowed_origins=origins,
            cookie_secure=_bool("COOKIE_SECURE", True),
            session_ttl_hours=int(os.environ.get("SESSION_TTL_HOURS", "12")),
            invite_ttl_hours=int(os.environ.get("INVITE_TTL_HOURS", "72")),
            early_start_minutes=int(os.environ.get("EARLY_START_MINUTES", "15")),
            proposal_ttl_seconds=int(os.environ.get("PROPOSAL_TTL_SECONDS", "120")),
            log_level=os.environ.get("LOG_LEVEL", "INFO"),
        )
