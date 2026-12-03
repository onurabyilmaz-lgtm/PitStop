from fastapi import APIRouter, Depends

from ..access import check_can_read, check_is_lead
from ..auth import User, require_roles
from ..crud import insert_row, lock_row, update_row
from ..db import fetch_all, transaction
from ..errors import ApiError
from ..order_read import SELECT_ORDER, order_detail, shape_order
from ..schemas import LeadIn, OrderIn, OrderPatch, OrderStatus, StatusIn

router = APIRouter(prefix="/orders", tags=["orders"])
READ = require_roles("advisor", "accountant", "technician")
WRITE = require_roles("advisor")
STATUS = require_roles("advisor", "technician")
TECHNICIAN_TARGETS = {"In Progress", "Testing", "Ready"}


def _check_mileage(cur, vehicle_id: int, mileage: int, exclude_order: int = 0) -> None:
    """BR-04 pre-check with the number in the message; the trigger stays the final check."""
    cur.execute("""SELECT MAX(intake_mileage) AS last FROM ServiceOrder
                   WHERE vehicle_id = %s AND status <> 'Cancelled' AND order_id <> %s""",
                (vehicle_id, exclude_order))
    last = cur.fetchone()["last"]
    if last is not None and mileage < last:
        raise ApiError(409, "BR-04", f"Mileage cannot be lower than {last:,} km (last recorded).")


@router.get("")
def list_orders(status: OrderStatus | None = None, technician_id: int | None = None,
                vehicle_id: int | None = None, mine: bool = False, q: str = "",
                user: User = Depends(READ)) -> list[dict]:
    where, params = [], []
    if status:
        where.append("o.status = %s")
        params.append(status)
    if technician_id is not None:
        where.append("o.lead_technician_id = %s")
        params.append(technician_id)
    if vehicle_id is not None:
        where.append("o.vehicle_id = %s")
        params.append(vehicle_id)
    if mine or user.role == "technician":
        tid = user.technician_id or 0
        where.append("""(o.lead_technician_id = %s OR EXISTS (SELECT 1 FROM OrderLabor l
                         WHERE l.order_id = o.order_id AND l.technician_id = %s))""")
        params += [tid, tid]
    if q.strip():
        where.append("(v.plate_number LIKE %s OR c.company_name LIKE %s "
                     "OR CONCAT(c.first_name, ' ', c.last_name) LIKE %s)")
        params += [f"%{q.replace(' ', '').upper()}%", f"%{q.strip()}%", f"%{q.strip()}%"]
    sql = (SELECT_ORDER + (" WHERE " + " AND ".join(where) if where else "")
           + " ORDER BY FIELD(o.status, 'Pending','In Progress','Testing','Ready','Delivered','Cancelled'),"
             " o.check_in_at DESC")
    return [shape_order(r) for r in fetch_all(sql, params)]


@router.get("/{order_id}")
def read_order(order_id: int, user: User = Depends(READ)) -> dict:
    detail = order_detail(order_id)
    check_can_read(user, order_id)
    return detail


@router.post("", status_code=201)
def open_order(body: OrderIn, _: User = Depends(WRITE)) -> dict:
    """Lab 2 4.5: lock Vehicle and Technician, check BR-04, insert; BR-02/10/13/14 from the DB."""
    with transaction() as cur:
        lock_row(cur, "Vehicle", "vehicle_id", body.vehicle_id, "Vehicle")
        lock_row(cur, "Technician", "technician_id", body.lead_technician_id, "Technician")
        _check_mileage(cur, body.vehicle_id, body.intake_mileage)
        new_id = insert_row(cur, "ServiceOrder", body.model_dump())
    return order_detail(new_id)


@router.patch("/{order_id}")
def patch_order(order_id: int, body: OrderPatch, _: User = Depends(WRITE)) -> dict:
    fields = body.model_dump(exclude_unset=True)
    with transaction() as cur:
        order = lock_row(cur, "ServiceOrder", "order_id", order_id, "Order")
        if "intake_mileage" in fields:
            _check_mileage(cur, order["vehicle_id"], fields["intake_mileage"], exclude_order=order_id)
        update_row(cur, "ServiceOrder", "order_id", order_id, fields)
    return order_detail(order_id)


@router.patch("/{order_id}/status")
def change_status(order_id: int, body: StatusIn, user: User = Depends(STATUS)) -> dict:
    with transaction() as cur:
        order = lock_row(cur, "ServiceOrder", "order_id", order_id, "Order")
        if user.role == "technician":
            check_is_lead(user, order)
            if body.status not in TECHNICIAN_TARGETS:
                raise ApiError(403, "FORBIDDEN", "Only the service advisor can deliver or cancel an order.")
        if body.status == "Delivered":
            cur.execute("UPDATE ServiceOrder SET status = %s, delivered_at = NOW() WHERE order_id = %s",
                        (body.status, order_id))
        else:
            cur.execute("UPDATE ServiceOrder SET status = %s WHERE order_id = %s", (body.status, order_id))
    return order_detail(order_id)


@router.patch("/{order_id}/lead")
def change_lead(order_id: int, body: LeadIn, _: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        lock_row(cur, "ServiceOrder", "order_id", order_id, "Order")
        lock_row(cur, "Technician", "technician_id", body.technician_id, "Technician")
        cur.execute("UPDATE ServiceOrder SET lead_technician_id = %s WHERE order_id = %s",
                    (body.technician_id, order_id))
    return order_detail(order_id)
