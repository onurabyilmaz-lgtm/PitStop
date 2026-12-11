"""Invoices are legal records (D10): issued once, amounts only from v_invoice_summary (BR-12),
and only the payment fields can change afterwards."""
from typing import Literal

from fastapi import APIRouter, Depends

from ..auth import User, require_roles
from ..crud import lock_row, require
from ..db import fetch_all, fetch_one, transaction
from ..errors import ApiError
from ..order_read import order_detail
from ..schemas import PaymentIn

router = APIRouter(tags=["invoices"])
ISSUE = require_roles("advisor")  # spec 6: advisor issues, accounting collects
READ = require_roles("advisor", "accountant")
PAY = require_roles("accountant")

SELECT_INVOICE = """
SELECT s.*, v.plate_number, v.brand, v.model, o.status AS order_status, o.order_type,
       IF(c.customer_type = 'Fleet', c.company_name, CONCAT(c.first_name, ' ', c.last_name)) AS customer_name,
       c.customer_type, DATEDIFF(CURDATE(), DATE(s.issued_at)) AS days_since_issue
FROM v_invoice_summary s
JOIN ServiceOrder o ON o.order_id    = s.order_id
JOIN Vehicle      v ON v.vehicle_id  = o.vehicle_id
JOIN Customer     c ON c.customer_id = v.customer_id"""


def get_invoice(invoice_id: int) -> dict:
    return require(fetch_one(SELECT_INVOICE + " WHERE s.invoice_id = %s", (invoice_id,)), "Invoice")


@router.post("/orders/{order_id}/invoice", status_code=201)
def issue_invoice(order_id: int, _: User = Depends(ISSUE)) -> dict:
    """Lock the order; BR-03 (Ready only) and BR-06 (has lines) come from trg_invoice_bi.
    The invoice number is not sent: trg_invoice_bi assigns the next gap-free number
    of the year (D23) and returns it with the invoice. UNIQUE(order_id) turns a
    double click into 409."""
    with transaction() as cur:
        lock_row(cur, "ServiceOrder", "order_id", order_id, "Order")
        cur.execute("INSERT INTO Invoice (order_id) VALUES (%s)", (order_id,))
        invoice_id = cur.lastrowid
    return get_invoice(invoice_id)


@router.get("/invoices")
def list_invoices(status: Literal["Pending", "Paid"] | None = None, q: str = "",
                  _: User = Depends(READ)) -> list[dict]:
    where, params = [], []
    if status:
        where.append("s.payment_status = %s")
        params.append(status)
    if q.strip():
        where.append("(s.invoice_number LIKE %s OR v.plate_number LIKE %s OR c.company_name LIKE %s "
                     "OR CONCAT(c.first_name, ' ', c.last_name) LIKE %s)")
        like = f"%{q.strip()}%"
        params += [like, f"%{q.replace(' ', '').upper()}%", like, like]
    sql = SELECT_INVOICE + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY s.issued_at DESC"
    return fetch_all(sql, params)


@router.get("/invoices/{invoice_id}")
def read_invoice(invoice_id: int, _: User = Depends(READ)) -> dict:
    inv = get_invoice(invoice_id)
    detail = order_detail(inv["order_id"])
    return {**detail, "invoice": inv}


@router.patch("/invoices/{invoice_id}/payment")
def record_payment(invoice_id: int, body: PaymentIn, _: User = Depends(PAY)) -> dict:
    with transaction() as cur:
        inv = lock_row(cur, "Invoice", "invoice_id", invoice_id, "Invoice")
        if inv["payment_status"] == "Paid":
            raise ApiError(409, "ALREADY_PAID", "This invoice is already paid.")
        cur.execute("""UPDATE Invoice SET payment_status = 'Paid', payment_method = %s, paid_at = NOW()
                       WHERE invoice_id = %s""", (body.payment_method, invoice_id))
    return get_invoice(invoice_id)
