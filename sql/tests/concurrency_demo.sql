-- =============================================================================
-- PitStop: concurrency demo - "the last set of brake pads"  (report 3.4)
-- sql/tests/concurrency_demo.sql  (MySQL 8.0, for MySQL Workbench)
--
-- HOW TO USE
--   * Open TWO query tabs in Workbench on the same server: TAB A and TAB B.
--     Each tab has its own connection, so each one is a separate "advisor".
--   * Run ONE step at a time with Ctrl+Enter (execute current statement),
--     in the tab named in the step header. Do not run the whole file.
--   * A "waiting" statement shows the spinning icon in Workbench. That is the
--     expected lock wait, not a hang. Continue with the next step in the
--     OTHER tab. InnoDB gives up after innodb_lock_wait_timeout (50 s by
--     default), so do the next step within ~50 seconds.
--
-- DATA
--   The demo creates its own rows with ids 9001+ (customer, technician, two
--   vehicles, two Pending orders, one part with stock = 1). Run it on a
--   database where those ids are free (for example right after
--   02_data_seed.sql). Orders cannot be deleted (D1), so to remove the demo
--   rows afterwards run 02_data_seed.sql again (it starts with TRUNCATE).
--
-- WHAT IT SHOWS
--   Scenario 1: the API pattern from the report. Both advisors lock the part
--               row with SELECT ... FOR UPDATE. Advisor B waits, then sees
--               stock = 0 and gets BR-01.
--   Scenario 2: a client that skips the lock. Advisor B reads stock = 1 with a
--               plain SELECT (the race in the report table), but the BR-01
--               trigger reads the row with FOR UPDATE, so B still waits and
--               is still rejected. No double allocation in either case.
--   Scenario 3: two advisors issue an invoice at the same moment (D23). The
--               invoice trigger locks the year's InvoiceSequence row, so
--               advisor B waits until A commits and then gets A's number + 1.
--               If A rolls back instead, B gets the number A would have had:
--               no gap and no duplicate.
-- =============================================================================


-- =============================================================================
-- SETUP  (TAB A, run once)
-- =============================================================================

-- [TAB A] Step 0.1 - select the database (run this in TAB B as well)
USE pitstop;

-- [TAB A] Step 0.2 - demo master data
-- Expected: 1 row each, no error.
INSERT INTO Customer (customer_id, customer_type, first_name, last_name, phone_number, national_id_or_tax_no)
VALUES (9001, 'Individual', 'Demo', 'Customer', '0555 000 90 01', '90000000001');

INSERT INTO Technician (technician_id, first_name, last_name, specialty, hourly_rate, hire_date, is_active)
VALUES (9001, 'Demo', 'Mechanic', 'Suspension', 500.00, '2020-01-01', TRUE);

INSERT INTO SparePart (part_id, part_code, part_name, category, unit_price, stock_quantity, critical_stock_threshold)
VALUES (9001, 'DEMO-BRK-042', 'Front brake pad set (demo)', 'Brake', 850.00, 1, 1);

INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES
    (9001, 9001, '34 DEM 001', 'DEMOVIN0000009001', 'Fiat', 'Egea', 2020, 'Diesel'),
    (9002, 9001, '34 DEM 002', 'DEMOVIN0000009002', 'Fiat', 'Egea', 2021, 'Diesel');

-- [TAB A] Step 0.3 - two open orders: 9001 for advisor A, 9002 for advisor B
-- Expected: 2 rows, both Pending.
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (9001, 9001, 9001, 'Repair', CURDATE() + INTERVAL 1 DAY, 40000, 'Front brakes squeal'),
       (9002, 9002, 9001, 'Repair', CURDATE() + INTERVAL 1 DAY, 52000, 'Front brakes worn');

-- [TAB A] Step 0.4 - starting point
-- Expected: stock_quantity = 1, no usage lines yet.
SELECT part_id, part_code, stock_quantity FROM SparePart WHERE part_id = 9001;
SELECT * FROM OrderPartUsage WHERE part_id = 9001;


-- =============================================================================
-- SCENARIO 1: both advisors lock the part row (report 3.4 pattern)
-- =============================================================================

-- [TAB A] Step 1.1 - advisor A starts and locks the part row
-- Expected: returns stock_quantity = 1 immediately. TAB A now holds the lock.
START TRANSACTION;
SELECT stock_quantity, unit_price FROM SparePart WHERE part_id = 9001 FOR UPDATE;

-- [TAB B] Step 1.2 - advisor B tries to lock the same row
-- Expected: the SELECT does NOT return. It WAITS (spinner) because TAB A
-- holds the row lock. Leave it waiting and go to TAB A.
START TRANSACTION;
SELECT stock_quantity, unit_price FROM SparePart WHERE part_id = 9001 FOR UPDATE;

-- [TAB A] Step 1.3 - advisor A adds the part (stock 1 >= 1, BR-01 passes)
-- Expected: 1 row inserted. The AFTER INSERT trigger (BR-05) lowers the stock.
-- Inside TAB A the stock is now 0. TAB B is still waiting.
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (9001, 9001, 1);
SELECT stock_quantity FROM SparePart WHERE part_id = 9001;

-- [TAB A] Step 1.4 - advisor A commits
-- Expected: COMMIT succeeds. At this moment the waiting SELECT in TAB B
-- returns, and it shows stock_quantity = 0 (the real, committed value).
COMMIT;

-- [TAB B] Step 1.5 - advisor B (the API) would now see stock = 0 and stop.
-- To show the database guard as well, try the insert anyway:
-- Expected: ERROR 1644 (45000): BR-01: insufficient stock
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (9002, 9001, 1);

-- [TAB B] Step 1.6 - advisor B ends the transaction
-- Expected: ROLLBACK succeeds.
ROLLBACK;

-- [TAB A] Step 1.7 - result of scenario 1
-- Expected: stock_quantity = 0 and exactly ONE usage line (order 9001).
SELECT part_id, stock_quantity FROM SparePart WHERE part_id = 9001;
SELECT usage_id, order_id, part_id, quantity_used, unit_sold_price FROM OrderPartUsage WHERE part_id = 9001;


-- =============================================================================
-- RESET between the scenarios  (TAB A)
-- =============================================================================

-- [TAB A] Step R.1 - remove advisor A's line. Order 9001 is still Pending, so
-- the line may be deleted (BR-11/D8), and D2 returns the unit to stock.
-- Expected: 1 row deleted, stock_quantity back to 1.
DELETE FROM OrderPartUsage WHERE order_id = 9001 AND part_id = 9001;
SELECT part_id, stock_quantity FROM SparePart WHERE part_id = 9001;


-- =============================================================================
-- SCENARIO 2: advisor B skips the lock (a careless client)
-- =============================================================================

-- [TAB A] Step 2.1 - advisor A adds the part without an explicit lock.
-- The BR-01 trigger itself reads the part row with SELECT ... FOR UPDATE,
-- so TAB A now holds the row lock until it commits.
-- Expected: 1 row inserted, stock inside TAB A = 0.
START TRANSACTION;
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (9001, 9001, 1);
SELECT stock_quantity FROM SparePart WHERE part_id = 9001;

-- [TAB B] Step 2.2 - advisor B reads the stock with a plain SELECT
-- Expected: returns immediately with stock_quantity = 1. A plain read does
-- not wait and sees the last committed value. This is exactly the moment in
-- the report table where both advisors believe there is enough stock.
START TRANSACTION;
SELECT stock_quantity FROM SparePart WHERE part_id = 9001;

-- [TAB B] Step 2.3 - advisor B adds the part anyway
-- Expected: the INSERT WAITS (spinner). The BR-01 trigger tries to lock the
-- part row and must wait for TAB A. Go to TAB A.
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (9002, 9001, 1);

-- [TAB A] Step 2.4 - advisor A commits
-- Expected: COMMIT succeeds. The waiting INSERT in TAB B now continues, its
-- trigger reads the committed stock = 0 and TAB B shows:
--   ERROR 1644 (45000): BR-01: insufficient stock
COMMIT;

-- [TAB B] Step 2.5 - advisor B ends the transaction
-- Expected: ROLLBACK succeeds.
ROLLBACK;

-- [TAB A] Step 2.6 - result of scenario 2
-- Expected: stock_quantity = 0 (never -1) and exactly ONE usage line.
SELECT part_id, stock_quantity FROM SparePart WHERE part_id = 9001;
SELECT usage_id, order_id, part_id, quantity_used FROM OrderPartUsage WHERE part_id = 9001;


-- =============================================================================
-- CLEANUP  (TAB A, optional)
-- =============================================================================

-- [TAB A] Step C.1 - cancel both demo orders. BR-07 returns order 9001's
-- part to stock, so stock_quantity goes back to 1.
-- Expected: 2 rows updated, stock_quantity = 1.
-- The demo rows stay in the tables (orders are never deleted, D1).
-- Run 02_data_seed.sql to remove them completely.
UPDATE ServiceOrder SET status = 'Cancelled' WHERE order_id IN (9001, 9002);
SELECT part_id, stock_quantity FROM SparePart WHERE part_id = 9001;


-- =============================================================================
-- SCENARIO 3: two advisors issue an invoice at the same moment (D23)
-- Needs the master data from step 0.2 (customer 9001). Independent of
-- scenarios 1 and 2.
-- =============================================================================

-- [TAB A] Step 3.0 - four Ready orders (9003-9006) with one labor line each,
-- led by a second demo technician. Ready orders do not count for BR-02.
-- Expected: no error; four orders in Ready.
INSERT INTO Technician (technician_id, first_name, last_name, specialty, hourly_rate, hire_date, is_active)
VALUES (9002, 'Demo', 'EngineMechanic', 'Engine', 500.00, '2020-01-01', TRUE);
INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES
    (9003, 9001, '34 DEM 003', 'DEMOVIN0000009003', 'Fiat', 'Egea', 2020, 'Diesel'),
    (9004, 9001, '34 DEM 004', 'DEMOVIN0000009004', 'Fiat', 'Egea', 2020, 'Diesel'),
    (9005, 9001, '34 DEM 005', 'DEMOVIN0000009005', 'Fiat', 'Egea', 2020, 'Diesel'),
    (9006, 9001, '34 DEM 006', 'DEMOVIN0000009006', 'Fiat', 'Egea', 2020, 'Diesel');
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, estimated_delivery_date, intake_mileage)
VALUES (9003, 9003, 9002, 'Repair', CURDATE() + INTERVAL 1 DAY, 10000),
       (9004, 9004, 9002, 'Repair', CURDATE() + INTERVAL 1 DAY, 10000);
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours)
VALUES (9003, 9002, 'Demo service', 'Engine', 1.00), (9004, 9002, 'Demo service', 'Engine', 1.00);
UPDATE ServiceOrder SET status = 'In Progress' WHERE order_id IN (9003, 9004);
UPDATE ServiceOrder SET status = 'Testing'     WHERE order_id IN (9003, 9004);
UPDATE ServiceOrder SET status = 'Ready'       WHERE order_id IN (9003, 9004);
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, estimated_delivery_date, intake_mileage)
VALUES (9005, 9005, 9002, 'Repair', CURDATE() + INTERVAL 1 DAY, 10000),
       (9006, 9006, 9002, 'Repair', CURDATE() + INTERVAL 1 DAY, 10000);
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours)
VALUES (9005, 9002, 'Demo service', 'Engine', 1.00), (9006, 9002, 'Demo service', 'Engine', 1.00);
UPDATE ServiceOrder SET status = 'In Progress' WHERE order_id IN (9005, 9006);
UPDATE ServiceOrder SET status = 'Testing'     WHERE order_id IN (9005, 9006);
UPDATE ServiceOrder SET status = 'Ready'       WHERE order_id IN (9005, 9006);

-- [TAB A] Step 3.1 - starting point: the last number of this year
-- Expected: for example last_no = 33 right after 02_data_seed.sql.
SELECT seq_year, last_no FROM InvoiceSequence WHERE seq_year = YEAR(NOW());

-- --- 3a: both advisors commit -----------------------------------------------

-- [TAB A] Step 3.2 - advisor A issues an invoice and does not commit yet
-- Expected: 1 row; TAB A sees its number, e.g. PS2026000034. TAB A now holds
-- the lock on this year's InvoiceSequence row.
START TRANSACTION;
INSERT INTO Invoice (order_id) VALUES (9003);
SELECT invoice_number FROM Invoice WHERE order_id = 9003;

-- [TAB B] Step 3.3 - advisor B issues an invoice for another order
-- Expected: the INSERT WAITS (spinner): trg_invoice_bi needs the same
-- sequence row. Go to TAB A.
START TRANSACTION;
INSERT INTO Invoice (order_id) VALUES (9004);

-- [TAB A] Step 3.4 - advisor A commits
-- Expected: COMMIT succeeds and the INSERT in TAB B returns at once.
COMMIT;

-- [TAB B] Step 3.5 - advisor B sees A's number + 1 and commits
-- Expected: e.g. PS2026000035.
SELECT invoice_number FROM Invoice WHERE order_id = 9004;
COMMIT;

-- --- 3b: advisor A rolls back -----------------------------------------------

-- [TAB A] Step 3.6 - advisor A issues an invoice (e.g. PS2026000036), no commit
START TRANSACTION;
INSERT INTO Invoice (order_id) VALUES (9005);
SELECT invoice_number FROM Invoice WHERE order_id = 9005;

-- [TAB B] Step 3.7 - advisor B issues an invoice
-- Expected: the INSERT WAITS. Go to TAB A.
START TRANSACTION;
INSERT INTO Invoice (order_id) VALUES (9006);

-- [TAB A] Step 3.8 - advisor A cancels: ROLLBACK
-- Expected: ROLLBACK succeeds; the sequence returns to A's starting value and
-- the INSERT in TAB B returns at once.
ROLLBACK;

-- [TAB B] Step 3.9 - advisor B gets the number A gave back and commits
-- Expected: the number shown in step 3.6 (e.g. PS2026000036).
SELECT invoice_number FROM Invoice WHERE order_id = 9006;
COMMIT;

-- [TAB A] Step 3.10 - result of scenario 3
-- Expected: three invoices with consecutive numbers (9003, 9004, 9006),
-- none for 9005, last_no = the last of them, and the audit view returns
-- 0 rows (no gap, no duplicate, numbers in date order).
SELECT order_id, invoice_number, issued_at FROM Invoice WHERE order_id BETWEEN 9003 AND 9006 ORDER BY invoice_number;
SELECT seq_year, last_no FROM InvoiceSequence WHERE seq_year = YEAR(NOW());
SELECT COUNT(*) AS audit_rows FROM v_invoice_numbering_audit;
