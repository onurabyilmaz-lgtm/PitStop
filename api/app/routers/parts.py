from fastapi import APIRouter, Depends, Response

from ..auth import User, current_user, require_roles
from ..crud import insert_row, lock_row, require, update_row
from ..db import fetch_all, fetch_one, transaction
from ..schemas import PartCategory, PartIn, PartPatch, StockIn

router = APIRouter(prefix="/parts", tags=["parts"])
WRITE = require_roles("warehouse")

SELECT_PART = """
SELECT p.*, (p.stock_quantity <= p.critical_stock_threshold) AS is_critical,
       (SELECT COUNT(*) FROM OrderPartUsage u WHERE u.part_id = p.part_id) AS times_used
FROM SparePart p"""


def _shape(row: dict) -> dict:
    row["is_critical"] = bool(row["is_critical"])
    return row


def get_part(part_id: int) -> dict:
    return _shape(require(fetch_one(SELECT_PART + " WHERE p.part_id = %s", (part_id,)), "Part"))


@router.get("")
def list_parts(q: str = "", category: PartCategory | None = None, critical: bool = False,
               _: User = Depends(current_user)) -> list[dict]:
    where, params = ["(p.part_code LIKE %s OR p.part_name LIKE %s)"], [f"%{q.strip()}%"] * 2
    if category:
        where.append("p.category = %s")
        params.append(category)
    if critical:  # BR-05 warning list, same condition as v_critical_stock
        where.append("p.part_id IN (SELECT part_id FROM v_critical_stock)")
    sql = SELECT_PART + " WHERE " + " AND ".join(where) + " ORDER BY p.category, p.part_name"
    return [_shape(r) for r in fetch_all(sql, params)]


@router.get("/{part_id}")
def read_part(part_id: int, _: User = Depends(current_user)) -> dict:
    return get_part(part_id)


@router.post("", status_code=201)
def create_part(body: PartIn, _: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        new_id = insert_row(cur, "SparePart", body.model_dump())
    return get_part(new_id)


@router.patch("/{part_id}")
def patch_part(part_id: int, body: PartPatch, _: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        lock_row(cur, "SparePart", "part_id", part_id, "Part")
        update_row(cur, "SparePart", "part_id", part_id, body.model_dump(exclude_unset=True))
    return get_part(part_id)


@router.post("/{part_id}/stock-in")
def stock_in(part_id: int, body: StockIn, _: User = Depends(WRITE)) -> dict:
    """Locks the part row, so a stock-in cannot clash with an order taking the same part."""
    with transaction() as cur:
        lock_row(cur, "SparePart", "part_id", part_id, "Part")
        cur.execute("UPDATE SparePart SET stock_quantity = stock_quantity + %s WHERE part_id = %s",
                    (body.quantity, part_id))
    return get_part(part_id)


@router.delete("/{part_id}", status_code=204)
def delete_part(part_id: int, _: User = Depends(WRITE)) -> Response:
    """Only a part that was never used: OrderPartUsage.part_id is ON DELETE RESTRICT (-> 409)."""
    with transaction() as cur:
        lock_row(cur, "SparePart", "part_id", part_id, "Part")
        cur.execute("DELETE FROM SparePart WHERE part_id = %s", (part_id,))
    return Response(status_code=204)
