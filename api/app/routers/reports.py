"""Manager dashboard reports: business queries Q1-Q4, Q6, Q9, Q10 (read only).
Revenue counts Paid invoices only (Q4)."""
from fastapi import APIRouter, Depends

from .. import queries as Q
from ..auth import User, require_roles
from ..db import fetch_all, fetch_one

router = APIRouter(prefix="/reports", tags=["reports"])
MANAGER = require_roles("manager")
MONEY = require_roles("accountant")


@router.get("/technicians")
def technician_revenue(_: User = Depends(MANAGER)) -> list[dict]:
    return fetch_all(Q.TECHNICIAN_REVENUE)


@router.get("/parts")
def parts_consumption(_: User = Depends(MANAGER)) -> list[dict]:
    return fetch_all(Q.PARTS_CONSUMPTION)


@router.get("/fleet")
def fleet_in_workshop(_: User = Depends(MANAGER)) -> list[dict]:
    return fetch_all(Q.FLEET_IN_WORKSHOP)


@router.get("/revenue")
def monthly_revenue(_: User = Depends(MANAGER)) -> list[dict]:
    return fetch_all(Q.MONTHLY_REVENUE)


@router.get("/open-orders")
def open_orders(_: User = Depends(MANAGER)) -> list[dict]:
    rows = fetch_all(Q.OPEN_ORDERS)
    for r in rows:
        r["is_overdue"] = bool(r["is_overdue"])
    return rows


@router.get("/insurance")
def insurance(_: User = Depends(MANAGER)) -> list[dict]:
    return fetch_all(Q.INSURANCE)


@router.get("/unpaid")
def unpaid(_: User = Depends(MONEY)) -> dict:
    return {"invoices": fetch_all(Q.UNPAID_INVOICES), "total": fetch_one(Q.UNPAID_TOTAL)}


@router.get("/summary")
def summary(_: User = Depends(MANAGER)) -> dict:
    """KPI tiles for the dashboard; every figure is calculated now, nothing is stored."""
    orders = fetch_one("""
        SELECT SUM(status NOT IN ('Delivered', 'Cancelled')) AS open_orders,
               SUM(status NOT IN ('Delivered', 'Cancelled') AND estimated_delivery_date < CURDATE()) AS overdue_orders,
               SUM(status = 'Ready') AS ready_for_pickup
        FROM ServiceOrder""")
    revenue = fetch_one("""
        SELECT COALESCE(SUM(grand_total), 0) AS revenue_this_month FROM v_invoice_summary
        WHERE payment_status = 'Paid' AND paid_at >= DATE_FORMAT(CURDATE(), '%Y-%m-01')""")
    return {
        "open_orders": int(orders["open_orders"] or 0),
        "overdue_orders": int(orders["overdue_orders"] or 0),
        "ready_for_pickup": int(orders["ready_for_pickup"] or 0),
        "unpaid_total": fetch_one(Q.UNPAID_TOTAL)["total_outstanding"],
        "revenue_this_month": revenue["revenue_this_month"],
        "critical_parts": fetch_one("SELECT COUNT(*) AS n FROM v_critical_stock")["n"],
    }
