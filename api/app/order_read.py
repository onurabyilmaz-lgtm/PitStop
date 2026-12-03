"""Read model of one service order: header, lines, running estimate, invoice, allowed actions.

The estimate is computed at read time with the D3 formula (every line rounded
to 2 decimals, tax rounded once) so it always equals the invoice that will be
issued from the same lines. Nothing here is stored (course rule: no derived values).
"""
from decimal import ROUND_HALF_UP, Decimal

from .crud import require
from .db import fetch_all, fetch_one

OPEN_STATUSES = ("Pending", "In Progress", "Testing", "Ready")
DEFAULT_TAX_RATE = Decimal("20.00")

# BR-03 transitions, as enforced by trg_serviceorder_bu.
NEXT_STATUS = {"Pending": "In Progress", "In Progress": "Testing", "Testing": "Ready", "Ready": "Delivered"}

SELECT_ORDER = """
SELECT o.*, v.plate_number, v.brand, v.model, v.model_year, v.vin_number, v.customer_id,
       c.customer_type, c.phone_number AS customer_phone,
       IF(c.customer_type = 'Fleet', c.company_name, CONCAT(c.first_name, ' ', c.last_name)) AS customer_name,
       CONCAT(t.first_name, ' ', t.last_name) AS lead_name, t.specialty AS lead_specialty,
       DATEDIFF(COALESCE(DATE(o.delivered_at), CURDATE()), DATE(o.check_in_at)) AS days_open,
       (o.estimated_delivery_date < CURDATE() AND o.status NOT IN ('Delivered', 'Cancelled')) AS is_overdue,
       i.invoice_id, i.invoice_number, i.payment_status
FROM ServiceOrder o
JOIN Vehicle    v ON v.vehicle_id    = o.vehicle_id
JOIN Customer   c ON c.customer_id   = v.customer_id
JOIN Technician t ON t.technician_id = o.lead_technician_id
LEFT JOIN Invoice i ON i.order_id    = o.order_id"""

CENT = Decimal("0.01")


def shape_order(row: dict) -> dict:
    row["is_overdue"] = bool(row["is_overdue"])
    return row


def allowed_transitions(status: str, invoice: dict | None) -> list[str]:
    out = []
    nxt = NEXT_STATUS.get(status)
    if nxt and (nxt != "Delivered" or (invoice and invoice["payment_status"] == "Paid")):
        out.append(nxt)
    if status in OPEN_STATUSES and invoice is None:  # D4: invoiced orders cannot be cancelled
        out.append("Cancelled")
    return out


def order_detail(order_id: int) -> dict:
    order = shape_order(require(fetch_one(SELECT_ORDER + " WHERE o.order_id = %s", (order_id,)), "Order"))
    labor = fetch_all(
        """SELECT l.*, CONCAT(t.first_name, ' ', t.last_name) AS technician_name,
                  ROUND(l.duration_hours * l.applied_hourly_rate * (1 - l.discount_rate / 100), 2) AS line_amount
           FROM OrderLabor l JOIN Technician t ON t.technician_id = l.technician_id
           WHERE l.order_id = %s ORDER BY l.labor_id""", (order_id,))
    parts = fetch_all(
        """SELECT u.*, p.part_code, p.part_name, p.category, p.stock_quantity,
                  ROUND(u.quantity_used * u.unit_sold_price, 2) AS line_amount
           FROM OrderPartUsage u JOIN SparePart p ON p.part_id = u.part_id
           WHERE u.order_id = %s ORDER BY u.usage_id""", (order_id,))
    invoice = fetch_one("SELECT * FROM v_invoice_summary WHERE order_id = %s", (order_id,))

    parts_total = sum((Decimal(p["line_amount"]) for p in parts), Decimal("0.00"))
    labor_total = sum((Decimal(l["line_amount"]) for l in labor), Decimal("0.00"))
    subtotal = parts_total + labor_total
    tax_rate = Decimal(invoice["tax_rate"]) if invoice else DEFAULT_TAX_RATE
    tax_amount = (subtotal * tax_rate / 100).quantize(CENT, rounding=ROUND_HALF_UP)

    return {
        "order": order,
        "labor": labor,
        "parts": parts,
        "estimate": {"parts_total": parts_total, "labor_total": labor_total, "subtotal": subtotal,
                     "tax_rate": tax_rate, "tax_amount": tax_amount, "grand_total": subtotal + tax_amount},
        "invoice": invoice,
        "editable": order["status"] in OPEN_STATUSES and invoice is None,
        "allowed_transitions": allowed_transitions(order["status"], invoice),
    }
