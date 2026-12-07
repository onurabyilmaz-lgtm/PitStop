"""Small helpers shared by the routers."""
from typing import Any

from .errors import ApiError


def insert_row(cur, table: str, fields: dict[str, Any]) -> int:
    cols = ", ".join(fields)
    marks = ", ".join(["%s"] * len(fields))
    cur.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(fields.values()))
    return cur.lastrowid


def update_row(cur, table: str, pk_col: str, pk: int, fields: dict[str, Any]) -> None:
    """UPDATE only the given columns. Table/column names come from code, never from input."""
    if not fields:
        return
    sets = ", ".join(f"{c} = %s" for c in fields)
    cur.execute(f"UPDATE {table} SET {sets} WHERE {pk_col} = %s", (*fields.values(), pk))


def lock_row(cur, table: str, pk_col: str, pk: int, what: str) -> dict:
    """SELECT ... FOR UPDATE; 404 when the row does not exist."""
    cur.execute(f"SELECT * FROM {table} WHERE {pk_col} = %s FOR UPDATE", (pk,))
    row = cur.fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", f"{what} not found.")
    return row


def require(row: dict | None, what: str) -> dict:
    if row is None:
        raise ApiError(404, "NOT_FOUND", f"{what} not found.")
    return row
