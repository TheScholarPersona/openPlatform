"""Connection handling. Configuration comes from the environment only (no credentials in code)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, cast

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

Row = dict[str, Any]


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set (see .env.example)")
    return url


def connect(url: str | None = None, *, autocommit: bool = False) -> psycopg.Connection[Row]:
    return psycopg.connect(url or database_url(), row_factory=dict_row, autocommit=autocommit)


def create_pool(url: str | None = None, *, min_size: int = 1, max_size: int = 10) -> ConnectionPool[Any]:
    return ConnectionPool(url or database_url(), min_size=min_size, max_size=max_size, open=True,
                          kwargs={"row_factory": dict_row}, name="eventflow")


@contextmanager
def transaction(pool: ConnectionPool) -> Iterator[psycopg.Connection[Row]]:
    """One transaction: commit on success, roll back every effect on failure."""
    with pool.connection() as conn, conn.transaction():
        yield cast(psycopg.Connection[Row], conn)
