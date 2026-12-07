"""Service history of one vehicle or of all vehicles of a customer.

Built from business queries Q8a (visits) and Q8b (labor and part lines) in
sql/03_business_queries.sql, with the plate literal replaced by a parameter.
"""
import csv
import io
from decimal import Decimal

from .db import fetch_all

VISITS = """
SELECT v.plate_number, o.order_id, DATE(o.check_in_at) AS check_in_date, o.order_type, o.status,
       o.intake_mileage, o.customer_complaint, s.invoice_number, s.grand_total, s.payment_status,
       DATE(o.delivered_at) AS delivered_date
FROM Vehicle v
JOIN ServiceOrder o           ON o.vehicle_id = v.vehicle_id
LEFT JOIN v_invoice_summary s ON s.order_id   = o.order_id
WHERE {where}
ORDER BY v.plate_number, o.check_in_at"""

LINES = """
SELECT o.order_id, 'Labor' AS line_type, l.operation_name AS item,
       CONCAT(t.first_name, ' ', t.last_name) AS by_technician, l.duration_hours AS quantity,
       ROUND(l.duration_hours * l.applied_hourly_rate * (1 - l.discount_rate / 100), 2) AS line_amount
FROM Vehicle v
JOIN ServiceOrder o ON o.vehicle_id    = v.vehicle_id
JOIN OrderLabor   l ON l.order_id      = o.order_id
JOIN Technician   t ON t.technician_id = l.technician_id
WHERE {where}
UNION ALL
SELECT o.order_id, 'Part', p.part_name, NULL, u.quantity_used, ROUND(u.quantity_used * u.unit_sold_price, 2)
FROM Vehicle v
JOIN ServiceOrder   o ON o.vehicle_id = v.vehicle_id
JOIN OrderPartUsage u ON u.order_id   = o.order_id
JOIN SparePart      p ON p.part_id    = u.part_id
WHERE {where}
ORDER BY order_id, line_type, item"""

CSV_COLUMNS = ["plate_number", "order_id", "check_in_date", "order_type", "status", "intake_mileage",
               "invoice_number", "grand_total", "payment_status", "delivered_date",
               "line_type", "item", "by_technician", "quantity", "line_amount"]


def history(where: str, param) -> dict:
    """`where` is a fixed SQL condition on Vehicle v with one %s placeholder."""
    visits = fetch_all(VISITS.format(where=where), (param,))
    lines = fetch_all(LINES.format(where=where), (param, param))
    return {"visits": visits, "lines": lines}


def _excel_tr(value):
    """Turkish Excel reads ',' as the decimal mark."""
    if isinstance(value, (Decimal, float)):
        return f"{value:.2f}".replace(".", ",")
    return value


def history_csv(h: dict) -> bytes:
    """One row per line item, joined with its visit.

    Made for Excel with Turkish regional settings: ';' as separator, ',' as decimal mark,
    and UTF-8 with a BOM so İ, ş, ğ show correctly when the file is double-clicked.
    """
    by_order: dict[int, list[dict]] = {}
    for line in h["lines"]:
        by_order.setdefault(line["order_id"], []).append(line)
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=CSV_COLUMNS, extrasaction="ignore", lineterminator="\n", delimiter=";")
    w.writeheader()
    for visit in h["visits"]:
        for line in by_order.get(visit["order_id"]) or [{}]:
            row = {**visit, **{k: v for k, v in line.items() if k != "order_id"}}
            w.writerow({k: _excel_tr(v) for k, v in row.items()})
    return ("\ufeff" + out.getvalue()).encode("utf-8")
