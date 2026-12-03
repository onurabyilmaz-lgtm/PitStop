"""Report SQL copied from sql/03_business_queries.sql (the source file is not edited).

Run without parameters (params=None), so the % signs in DATE_FORMAT stay literal.
"""

TECHNICIAN_REVENUE = """
SELECT t.technician_id,
       CONCAT(t.first_name, ' ', t.last_name)                       AS technician,
       t.specialty,
       t.is_active,
       COALESCE(SUM(CASE WHEN li.issued_at >= CURDATE() - INTERVAL 30 DAY
                         THEN li.line_amount END), 0)               AS labor_revenue_last_30_days,
       COALESCE(SUM(li.line_amount), 0)                             AS labor_revenue_all_time,
       COALESCE(SUM(li.duration_hours), 0)                          AS invoiced_hours_all_time
FROM Technician t
LEFT JOIN (SELECT l.technician_id,
                  l.duration_hours,
                  i.issued_at,
                  ROUND(l.duration_hours * l.applied_hourly_rate
                        * (1 - l.discount_rate / 100), 2) AS line_amount
           FROM OrderLabor l
           JOIN Invoice i ON i.order_id = l.order_id) li
       ON li.technician_id = t.technician_id
GROUP BY t.technician_id
ORDER BY labor_revenue_all_time DESC, t.technician_id
"""

PARTS_CONSUMPTION = """
SELECT p.part_code,
       p.part_name,
       p.category,
       SUM(u.quantity_used)        AS units_used,
       COUNT(DISTINCT u.order_id)  AS orders,
       p.stock_quantity            AS stock_now,
       p.critical_stock_threshold
FROM OrderPartUsage u
JOIN ServiceOrder o ON o.order_id = u.order_id
JOIN SparePart    p ON p.part_id  = u.part_id
WHERE o.status <> 'Cancelled'
GROUP BY p.part_id
ORDER BY units_used DESC, p.part_code
LIMIT 10
"""

FLEET_IN_WORKSHOP = """
SELECT c.customer_id,
       c.company_name,
       (SELECT COUNT(*) FROM Vehicle fv WHERE fv.customer_id = c.customer_id) AS fleet_size,
       COUNT(o.order_id)                                                       AS vehicles_in_workshop,
       GROUP_CONCAT(CONCAT(v.plate_number, ' (', o.status, ')')
                    ORDER BY v.plate_number SEPARATOR ', ')                     AS vehicles
FROM Customer c
LEFT JOIN Vehicle      v ON v.customer_id = c.customer_id
LEFT JOIN ServiceOrder o ON o.vehicle_id  = v.vehicle_id
                        AND o.status NOT IN ('Delivered','Cancelled')
WHERE c.customer_type = 'Fleet'
GROUP BY c.customer_id
ORDER BY vehicles_in_workshop DESC, c.company_name
"""

MONTHLY_REVENUE = """
SELECT DATE_FORMAT(paid_at, '%Y-%m') AS month,
       COUNT(*)                      AS paid_invoices,
       SUM(subtotal)                 AS net_revenue,
       SUM(tax_amount)               AS vat,
       SUM(grand_total)              AS gross_revenue
FROM v_invoice_summary
WHERE payment_status = 'Paid'
GROUP BY month
ORDER BY month
"""

OPEN_ORDERS = """
SELECT o.order_id,
       v.plate_number,
       COALESCE(c.company_name, CONCAT(c.first_name, ' ', c.last_name)) AS customer,
       o.order_type,
       o.status,
       DATE(o.check_in_at)                                              AS check_in_date,
       o.estimated_delivery_date,
       (o.estimated_delivery_date < CURDATE())                          AS is_overdue,
       GREATEST(DATEDIFF(CURDATE(), o.estimated_delivery_date), 0)      AS days_overdue,
       CONCAT(t.first_name, ' ', t.last_name)                           AS lead_technician
FROM ServiceOrder o
JOIN Vehicle    v ON v.vehicle_id    = o.vehicle_id
JOIN Customer   c ON c.customer_id   = v.customer_id
JOIN Technician t ON t.technician_id = o.lead_technician_id
WHERE o.status NOT IN ('Delivered','Cancelled')
ORDER BY is_overdue DESC, days_overdue DESC, o.order_id
"""

UNPAID_INVOICES = """
SELECT s.invoice_number,
       s.order_id,
       v.plate_number,
       COALESCE(c.company_name, CONCAT(c.first_name, ' ', c.last_name)) AS customer,
       DATE(s.issued_at)                                                AS issued_date,
       DATEDIFF(CURDATE(), DATE(s.issued_at))                           AS days_open,
       s.grand_total
FROM v_invoice_summary s
JOIN ServiceOrder o ON o.order_id    = s.order_id
JOIN Vehicle      v ON v.vehicle_id  = o.vehicle_id
JOIN Customer     c ON c.customer_id = v.customer_id
WHERE s.payment_status = 'Pending'
ORDER BY s.issued_at
"""

UNPAID_TOTAL = """
SELECT COUNT(*)                     AS unpaid_invoices,
       COALESCE(SUM(grand_total), 0) AS total_outstanding
FROM v_invoice_summary
WHERE payment_status = 'Pending'
"""

INSURANCE = """
SELECT o.insurance_company,
       COUNT(*)                                                         AS damage_orders,
       SUM(s.invoice_id IS NOT NULL)                                    AS invoiced_orders,
       COALESCE(SUM(s.grand_total), 0)                                  AS invoiced_total,
       COALESCE(SUM(CASE WHEN s.payment_status = 'Paid'
                         THEN s.grand_total END), 0)                    AS paid_total,
       SUM(s.invoice_id IS NULL)                                        AS open_claims
FROM ServiceOrder o
LEFT JOIN v_invoice_summary s ON s.order_id = o.order_id
WHERE o.order_type = 'Damage Repair'
  AND o.status <> 'Cancelled'
GROUP BY o.insurance_company
ORDER BY invoiced_total DESC, o.insurance_company
"""
