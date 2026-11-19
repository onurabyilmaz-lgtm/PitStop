-- =============================================================================
-- PitStop: business queries  (Phase 6, PLAN.md section 8)
-- sql/03_business_queries.sql  (MySQL 8.0)
--
-- Answers the questions from report 1.3 ("which technician brought in the
-- most revenue, which parts run out fastest, how many vans of the courier
-- company are still inside") and the daily needs of the personas in
-- report 1.2.
--
-- Conventions
--   * Money comes from v_invoice_summary or uses the same line formula
--     ROUND(duration_hours x applied_hourly_rate x (1 - discount_rate/100), 2),
--     so every figure matches the printed invoices (D3).
--   * Cancelled orders never count as revenue or consumption.
--   * "Today" is CURDATE(). The seed data assumes today = 2026-11-19.
-- =============================================================================

USE pitstop;

-- -----------------------------------------------------------------------------
-- Q1. Which technician brings in the most labor revenue?
--     Labor revenue per technician for the last 30 days and for all time,
--     counting invoiced labor lines only (the technician who did the work,
--     not the lead). Technicians without invoiced work are listed with 0.
-- -----------------------------------------------------------------------------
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
ORDER BY labor_revenue_all_time DESC, t.technician_id;

-- -----------------------------------------------------------------------------
-- Q2. Which parts run out fastest?
--     Top 10 parts by units used, cancelled orders excluded (their parts went
--     back to stock, BR-07).
-- -----------------------------------------------------------------------------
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
LIMIT 10;

-- -----------------------------------------------------------------------------
-- Q3. How many vehicles of each fleet customer are in the workshop now?
--     "In the workshop" = an open order (not Delivered, not Cancelled).
--     BR-14 guarantees at most one open order per vehicle.
-- -----------------------------------------------------------------------------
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
ORDER BY vehicles_in_workshop DESC, c.company_name;

-- -----------------------------------------------------------------------------
-- Q4. Monthly revenue (paid invoices only)
--     Grouped by the month the payment was received (paid_at).
-- -----------------------------------------------------------------------------
SELECT DATE_FORMAT(paid_at, '%Y-%m') AS month,
       COUNT(*)                      AS paid_invoices,
       SUM(subtotal)                 AS net_revenue,
       SUM(tax_amount)               AS vat,
       SUM(grand_total)              AS gross_revenue
FROM v_invoice_summary
WHERE payment_status = 'Paid'
GROUP BY month
ORDER BY month;

-- -----------------------------------------------------------------------------
-- Q5. Which parts are at or below their critical stock level?  (BR-05 warning)
-- -----------------------------------------------------------------------------
SELECT part_code,
       part_name,
       category,
       stock_quantity,
       critical_stock_threshold,
       critical_stock_threshold - stock_quantity AS units_below_threshold
FROM v_critical_stock
ORDER BY stock_quantity - critical_stock_threshold, part_code;

-- -----------------------------------------------------------------------------
-- Q6. Open orders, with the overdue ones first
--     Open = not Delivered and not Cancelled.
--     Overdue = estimated_delivery_date earlier than today.
-- -----------------------------------------------------------------------------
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
ORDER BY is_overdue DESC, days_overdue DESC, o.order_id;

-- -----------------------------------------------------------------------------
-- Q7. Technician workload and availability  (BR-02, v_technician_workload)
--     Available = fewer than 2 active lead orders and still employed.
-- -----------------------------------------------------------------------------
SELECT technician_id,
       CONCAT(first_name, ' ', last_name) AS technician,
       specialty,
       is_active,
       active_lead_orders,
       is_available
FROM v_technician_workload
ORDER BY is_available DESC, active_lead_orders, technician_id;

-- -----------------------------------------------------------------------------
-- Q8. Full service history of one vehicle, looked up by plate
--     Change the plate literal below. It may be typed with spaces or in
--     lower case: it is normalized the same way as D9 stores plates.
-- -----------------------------------------------------------------------------
-- Q8a. Visits
SELECT o.order_id,
       DATE(o.check_in_at)  AS check_in_date,
       o.order_type,
       o.status,
       o.intake_mileage,
       o.customer_complaint,
       s.invoice_number,
       s.grand_total,
       s.payment_status,
       DATE(o.delivered_at) AS delivered_date
FROM Vehicle v
JOIN ServiceOrder o           ON o.vehicle_id = v.vehicle_id
LEFT JOIN v_invoice_summary s ON s.order_id   = o.order_id
WHERE v.plate_number = UPPER(REPLACE('34 kzg 001', ' ', ''))
ORDER BY o.check_in_at;

-- Q8b. Work done on each visit (labor and part lines)
SELECT o.order_id,
       'Labor'                                   AS line_type,
       l.operation_name                          AS item,
       CONCAT(t.first_name, ' ', t.last_name)    AS by_technician,
       l.duration_hours                          AS quantity,
       ROUND(l.duration_hours * l.applied_hourly_rate
             * (1 - l.discount_rate / 100), 2)   AS line_amount
FROM Vehicle v
JOIN ServiceOrder o ON o.vehicle_id    = v.vehicle_id
JOIN OrderLabor   l ON l.order_id      = o.order_id
JOIN Technician   t ON t.technician_id = l.technician_id
WHERE v.plate_number = UPPER(REPLACE('34 kzg 001', ' ', ''))
UNION ALL
SELECT o.order_id,
       'Part',
       p.part_name,
       NULL,
       u.quantity_used,
       ROUND(u.quantity_used * u.unit_sold_price, 2)
FROM Vehicle v
JOIN ServiceOrder   o ON o.vehicle_id = v.vehicle_id
JOIN OrderPartUsage u ON u.order_id   = o.order_id
JOIN SparePart      p ON p.part_id    = u.part_id
WHERE v.plate_number = UPPER(REPLACE('34 kzg 001', ' ', ''))
ORDER BY order_id, line_type, item;

-- -----------------------------------------------------------------------------
-- Q9. Unpaid invoices and the total amount still to be collected
-- -----------------------------------------------------------------------------
-- Q9a. Each unpaid invoice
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
ORDER BY s.issued_at;

-- Q9b. Total outstanding
SELECT COUNT(*)                     AS unpaid_invoices,
       COALESCE(SUM(grand_total), 0) AS total_outstanding
FROM v_invoice_summary
WHERE payment_status = 'Pending';

-- -----------------------------------------------------------------------------
-- Q10. Insured work (Damage Repair) per insurance company
--      Cancelled orders excluded. Open claims = no invoice yet.
-- -----------------------------------------------------------------------------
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
ORDER BY invoiced_total DESC, o.insurance_company;

-- -----------------------------------------------------------------------------
-- Q11. (extra) Historical prices: lines whose stored rate or price differs
--      from the current catalog. Shows that a later rate or price change never
--      rewrites old invoices (report 2.6, D7).
-- -----------------------------------------------------------------------------
SELECT 'Labor rate'                              AS kind,
       CONCAT(t.first_name, ' ', t.last_name)    AS item,
       o.order_id,
       DATE(o.check_in_at)                       AS check_in_date,
       l.applied_hourly_rate                     AS stored_on_line,
       t.hourly_rate                             AS current_value
FROM OrderLabor l
JOIN Technician   t ON t.technician_id = l.technician_id
JOIN ServiceOrder o ON o.order_id      = l.order_id
WHERE l.applied_hourly_rate <> t.hourly_rate
UNION ALL
SELECT 'Part price',
       p.part_name,
       o.order_id,
       DATE(o.check_in_at),
       u.unit_sold_price,
       p.unit_price
FROM OrderPartUsage u
JOIN SparePart    p ON p.part_id  = u.part_id
JOIN ServiceOrder o ON o.order_id = u.order_id
WHERE u.unit_sold_price <> p.unit_price
ORDER BY kind, order_id;
