"""Labor and part lines of an order (Technician Work Screen).

Every write follows Lab 2 section 4.5 in one transaction:
lock the order (stop if it is no longer editable, BR-11), lock the part row
(stop if the stock is too low, BR-01), write the line, commit. The triggers
copy the rate/price snapshot (D7), move stock (BR-05, D2) and re-check every rule.
"""
from decimal import Decimal

from fastapi import APIRouter, Depends

from ..access import check_is_lead
from ..auth import User, require_roles
from ..crud import insert_row, lock_row, update_row
from ..db import fetch_one, transaction
from ..errors import ApiError
from ..order_read import OPEN_STATUSES, order_detail
from ..schemas import LaborIn, LaborPatch, PartLineIn, PartLinePatch

router = APIRouter(prefix="/orders/{order_id}", tags=["order lines"])
WRITE = require_roles("advisor", "technician")
FLEET_DEFAULT_DISCOUNT = Decimal("10")


def _lock_editable_order(cur, order_id: int, user: User) -> dict:
    order = lock_row(cur, "ServiceOrder", "order_id", order_id, "Order")
    check_is_lead(user, order)
    cur.execute("SELECT 1 AS ok FROM Invoice WHERE order_id = %s", (order_id,))
    if order["status"] not in OPEN_STATUSES or cur.fetchone():
        raise ApiError(409, "BR-11", "Lines are locked once an order is invoiced, delivered or cancelled.")
    return order


def _lock_line(cur, table: str, pk_col: str, pk: int, order_id: int) -> dict:
    cur.execute(f"SELECT * FROM {table} WHERE {pk_col} = %s FOR UPDATE", (pk,))
    line = cur.fetchone()
    if line is None or line["order_id"] != order_id:
        raise ApiError(404, "NOT_FOUND", "Line not found on this order.")
    return line


def _lock_part_with_stock(cur, part_id: int, needed: int) -> dict:
    part = lock_row(cur, "SparePart", "part_id", part_id, "Part")
    if needed > 0 and part["stock_quantity"] < needed:
        raise ApiError(409, "BR-01", f"Not enough stock ({part['stock_quantity']} left)")
    return part


def _stock_warning(part_id: int) -> str | None:
    """BR-05 warning after the stock moved: at or below the critical threshold."""
    p = fetch_one("SELECT part_name, stock_quantity, critical_stock_threshold FROM SparePart WHERE part_id = %s",
                  (part_id,))
    if p and p["stock_quantity"] <= p["critical_stock_threshold"]:
        return (f"{p['part_name']} is down to {p['stock_quantity']} in stock "
                f"(critical level {p['critical_stock_threshold']}).")
    return None


# --- Labor -------------------------------------------------------------------
@router.post("/labor", status_code=201)
def add_labor(order_id: int, body: LaborIn, user: User = Depends(WRITE)) -> dict:
    fields = body.model_dump()
    with transaction() as cur:
        _lock_editable_order(cur, order_id, user)
        lock_row(cur, "Technician", "technician_id", body.technician_id, "Technician")
        if fields["discount_rate"] is None:  # BR-08: fleet customers get 10% by default
            cur.execute("""SELECT c.customer_type FROM ServiceOrder o JOIN Vehicle v ON v.vehicle_id = o.vehicle_id
                           JOIN Customer c ON c.customer_id = v.customer_id WHERE o.order_id = %s""", (order_id,))
            fleet = cur.fetchone()["customer_type"] == "Fleet"
            fields["discount_rate"] = FLEET_DEFAULT_DISCOUNT if fleet else Decimal("0")
        insert_row(cur, "OrderLabor", {"order_id": order_id, **fields, "applied_hourly_rate": None})
    return order_detail(order_id)


@router.patch("/labor/{labor_id}")
def edit_labor(order_id: int, labor_id: int, body: LaborPatch, user: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        _lock_editable_order(cur, order_id, user)
        _lock_line(cur, "OrderLabor", "labor_id", labor_id, order_id)
        if body.technician_id is not None:
            lock_row(cur, "Technician", "technician_id", body.technician_id, "Technician")
        update_row(cur, "OrderLabor", "labor_id", labor_id, body.model_dump(exclude_unset=True))
    return order_detail(order_id)


@router.delete("/labor/{labor_id}")
def remove_labor(order_id: int, labor_id: int, user: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        _lock_editable_order(cur, order_id, user)
        _lock_line(cur, "OrderLabor", "labor_id", labor_id, order_id)
        cur.execute("DELETE FROM OrderLabor WHERE labor_id = %s", (labor_id,))
    return order_detail(order_id)


# --- Parts -------------------------------------------------------------------
@router.post("/parts", status_code=201)
def add_part(order_id: int, body: PartLineIn, user: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        _lock_editable_order(cur, order_id, user)                       # lock order first,
        _lock_part_with_stock(cur, body.part_id, body.quantity_used)   # then the part (Lab 2 4.5)
        insert_row(cur, "OrderPartUsage", {"order_id": order_id, "part_id": body.part_id,
                                           "quantity_used": body.quantity_used, "unit_sold_price": None})
    return {**order_detail(order_id), "warning": _stock_warning(body.part_id)}


@router.patch("/parts/{usage_id}")
def edit_part(order_id: int, usage_id: int, body: PartLinePatch, user: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        _lock_editable_order(cur, order_id, user)
        line = _lock_line(cur, "OrderPartUsage", "usage_id", usage_id, order_id)
        _lock_part_with_stock(cur, line["part_id"], body.quantity_used - line["quantity_used"])
        cur.execute("UPDATE OrderPartUsage SET quantity_used = %s WHERE usage_id = %s",
                    (body.quantity_used, usage_id))
    return {**order_detail(order_id), "warning": _stock_warning(line["part_id"])}


@router.delete("/parts/{usage_id}")
def remove_part(order_id: int, usage_id: int, user: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        _lock_editable_order(cur, order_id, user)
        line = _lock_line(cur, "OrderPartUsage", "usage_id", usage_id, order_id)
        lock_row(cur, "SparePart", "part_id", line["part_id"], "Part")
        cur.execute("DELETE FROM OrderPartUsage WHERE usage_id = %s", (usage_id,))
    return order_detail(order_id)
