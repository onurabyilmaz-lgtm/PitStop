"""Database access: one connection per request, explicit transactions.

Every session uses Türkiye time so that BR-13 (estimated delivery date not
before the check-in date) is evaluated on the same calendar day as the
workshop (DEVIATIONS.md, section 4).
"""
from contextlib import contextmanager
from typing import Any, Iterator

import pymysql
from pymysql.cursors import DictCursor

from .config import get_settings


def connect() -> pymysql.connections.Connection:
    s = get_settings()
    return pymysql.connect(
        host=s.db_host, port=s.db_port, user=s.db_user, password=s.db_password,
        database=s.db_name, charset="utf8mb4", cursorclass=DictCursor,
        autocommit=False, init_command="SET time_zone = '+03:00'",
    )


@contextmanager
def transaction() -> Iterator[DictCursor]:
    """START TRANSACTION ... COMMIT; any exception rolls back and is re-raised."""
    conn = connect()
    try:
        conn.begin()
        with conn.cursor() as cur:
            yield cur
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetch_all(sql: str, params: Any = None) -> list[dict]:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())
    finally:
        conn.close()


def fetch_one(sql: str, params: Any = None) -> dict | None:
    rows = fetch_all(sql, params)
    return rows[0] if rows else None
