-- =============================================================================
-- PitStop: business-rule tests  (Phase 4, PLAN.md section 7)
-- sql/tests/test_business_rules.sql  (MySQL 8.0)
--
-- WARNING: this script EMPTIES every PitStop table (TRUNCATE) before and
-- after the tests. Run 02_data_seed.sql again afterwards if you need data.
-- TRUNCATE is used because orders and invoices cannot be deleted (D1, D10)
-- and TRUNCATE does not fire DELETE triggers.
--
-- Each rule has at least one valid and one invalid case.
--   zz_expect_ok     : the statement must succeed
--   zz_expect_error  : the statement must fail with a message LIKE the pattern
--                      (rule-coded errors start with BR-xx: or Dx:, CHECK-backed
--                      rules expect the named CHECK constraint)
--   zz_check         : a value must equal the expected value
-- Results are collected in zz_test_result and listed at the end.
-- All test rows use explicit ids so the run is fully deterministic.
-- =============================================================================

USE pitstop;

-- -----------------------------------------------------------------------------
-- 0. Start from empty tables
-- -----------------------------------------------------------------------------
SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE Invoice;
TRUNCATE TABLE OrderPartUsage;
TRUNCATE TABLE OrderLabor;
TRUNCATE TABLE ServiceOrder;
TRUNCATE TABLE Vehicle;
TRUNCATE TABLE SparePart;
TRUNCATE TABLE Technician;
TRUNCATE TABLE Customer;
SET FOREIGN_KEY_CHECKS = 1;

-- -----------------------------------------------------------------------------
-- 1. Test harness
-- -----------------------------------------------------------------------------
DROP TABLE IF EXISTS zz_test_result;
CREATE TABLE zz_test_result (
    test_no    INT AUTO_INCREMENT PRIMARY KEY,
    rule_code  VARCHAR(12)  NOT NULL,
    scenario   VARCHAR(200) NOT NULL,
    expected   VARCHAR(255) NOT NULL,
    actual     TEXT         NULL,
    result     ENUM('PASS','FAIL') NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP PROCEDURE IF EXISTS zz_run;
DROP PROCEDURE IF EXISTS zz_expect_ok;
DROP PROCEDURE IF EXISTS zz_expect_error;
DROP PROCEDURE IF EXISTS zz_check;

DELIMITER $$

-- Runs one statement and returns its first error message (NULL = success).
-- InnoDB rolls back a failed statement, including its trigger effects.
-- GET STACKED DIAGNOSTICS must be the first statement in the handler: any
-- other statement (even IF) clears the current diagnostics area first.
CREATE PROCEDURE zz_run(IN p_sql TEXT, OUT p_msg TEXT)
BEGIN
    DECLARE v_msg TEXT DEFAULT NULL;
    DECLARE v_err TEXT;
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION
    BEGIN
        GET STACKED DIAGNOSTICS CONDITION 1 v_err = MESSAGE_TEXT;
        IF v_msg IS NULL THEN
            SET v_msg = v_err;
        END IF;
    END;
    SET @zz_sql = p_sql;
    PREPARE zz_stmt FROM @zz_sql;
    EXECUTE zz_stmt;
    DEALLOCATE PREPARE zz_stmt;
    SET p_msg = v_msg;
END$$

CREATE PROCEDURE zz_expect_ok(IN p_rule VARCHAR(12), IN p_scenario VARCHAR(200), IN p_sql TEXT)
BEGIN
    DECLARE v_msg TEXT;
    CALL zz_run(p_sql, v_msg);
    INSERT INTO zz_test_result (rule_code, scenario, expected, actual, result)
    VALUES (p_rule, p_scenario, 'no error', COALESCE(v_msg, 'no error'),
            IF(v_msg IS NULL, 'PASS', 'FAIL'));
END$$

CREATE PROCEDURE zz_expect_error(IN p_rule VARCHAR(12), IN p_scenario VARCHAR(200),
                                 IN p_sql TEXT, IN p_pattern VARCHAR(200))
BEGIN
    DECLARE v_msg TEXT;
    CALL zz_run(p_sql, v_msg);
    INSERT INTO zz_test_result (rule_code, scenario, expected, actual, result)
    VALUES (p_rule, p_scenario, CONCAT('error LIKE ', p_pattern), COALESCE(v_msg, 'no error'),
            IF(v_msg IS NOT NULL AND v_msg LIKE p_pattern, 'PASS', 'FAIL'));
END$$

CREATE PROCEDURE zz_check(IN p_rule VARCHAR(12), IN p_scenario VARCHAR(200),
                          IN p_expected VARCHAR(255), IN p_actual VARCHAR(255))
BEGIN
    INSERT INTO zz_test_result (rule_code, scenario, expected, actual, result)
    VALUES (p_rule, p_scenario, CONCAT('value = ', p_expected), COALESCE(p_actual, 'NULL'),
            IF(p_actual <=> p_expected, 'PASS', 'FAIL'));
END$$

DELIMITER ;

-- -----------------------------------------------------------------------------
-- 2. Base data (fictional)
-- Technicians: 1 Engine 500, 2 Engine 450, 3 Electrical 400, 4 Bodywork 350,
--              5 Suspension 300 INACTIVE, 6 Suspension 320
-- Parts: 1 brake pads 850 (stock 5), 2 oil filter 120 (10), 3 engine oil 45.50 (20),
--        4 brake fluid 90 (2, threshold 2), 5 spark plug 33.33 (1)
-- -----------------------------------------------------------------------------
INSERT INTO Customer (customer_id, customer_type, first_name, last_name, company_name, phone_number, national_id_or_tax_no) VALUES
    (1, 'Individual', 'Test', 'Individual', NULL,             '0555 000 10 01', '10000000001'),
    (2, 'Fleet',      'Test', 'Fleet',      'Test Kurye Ltd', '0555 000 10 02', '1000000002');

INSERT INTO Technician (technician_id, first_name, last_name, specialty, hourly_rate, hire_date, is_active) VALUES
    (1, 'Test', 'EngineA',  'Engine',     500.00, '2020-01-01', TRUE),
    (2, 'Test', 'EngineB',  'Engine',     450.00, '2020-01-01', TRUE),
    (3, 'Test', 'Electric', 'Electrical', 400.00, '2020-01-01', TRUE),
    (4, 'Test', 'Body',     'Bodywork',   350.00, '2020-01-01', TRUE),
    (5, 'Test', 'SuspOld',  'Suspension', 300.00, '2015-01-01', FALSE),
    (6, 'Test', 'SuspNew',  'Suspension', 320.00, '2024-01-01', TRUE);

INSERT INTO SparePart (part_id, part_code, part_name, category, unit_price, stock_quantity, critical_stock_threshold) VALUES
    (1, 'T-BRK-001', 'Front brake pad set', 'Brake',      850.00,  5, 2),
    (2, 'T-FLT-001', 'Oil filter',          'Filter',     120.00, 10, 3),
    (3, 'T-OIL-001', 'Engine oil 1L',       'Fluid',       45.50, 20, 5),
    (4, 'T-FLD-001', 'Brake fluid',         'Fluid',       90.00,  2, 2),
    (5, 'T-SPK-001', 'Spark plug',          'Electrical',  33.33,  1, 0);

INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES
    (2, 2, '34 flt 001', 'VINTEST0000000002', 'Ford',    'Transit', 2021, 'Diesel'),
    (3, 2, '34 flt 002', 'VINTEST0000000003', 'Ford',    'Transit', 2021, 'Diesel'),
    (4, 2, '34 flt 003', 'VINTEST0000000004', 'Ford',    'Transit', 2021, 'Diesel'),
    (5, 2, '34 flt 004', 'VINTEST0000000005', 'Ford',    'Transit', 2022, 'Diesel'),
    (6, 2, '34 flt 005', 'VINTEST0000000006', 'Ford',    'Transit', 2022, 'Diesel'),
    (7, 2, '34 flt 006', 'VINTEST0000000007', 'Ford',    'Transit', 2022, 'Diesel'),
    (8, 1, '06 ind 008', 'VINTEST0000000008', 'Renault', 'Clio',    2018, 'Gasoline');

-- -----------------------------------------------------------------------------
-- 3. D9: plate normalization
-- -----------------------------------------------------------------------------
CALL zz_expect_ok('D9', 'plate normalized on insert',
    "INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES (1, 1, '34 abc 123', 'VINTEST0000000001', 'Fiat', 'Egea', 2020, 'Diesel')");
CALL zz_check('D9', 'stored plate has no spaces and is upper case', '34ABC123',
    (SELECT plate_number FROM Vehicle WHERE vehicle_id = 1));
CALL zz_expect_error('D9', 'same plate in another format is a duplicate',
    "INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES (99, 1, '34abc 123', 'VINTEST0000000099', 'Fiat', 'Egea', 2020, 'Diesel')",
    "Duplicate entry '34ABC123'%");
CALL zz_expect_ok('D9', 'plate normalized on update',
    "UPDATE Vehicle SET plate_number = ' 06 xyz 9 ' WHERE vehicle_id = 7");
CALL zz_check('D9', 'updated plate normalized', '06XYZ9',
    (SELECT plate_number FROM Vehicle WHERE vehicle_id = 7));

-- -----------------------------------------------------------------------------
-- 4. ServiceOrder insert: BR-13, BR-10, BR-03, BR-14, D6, BR-02
-- -----------------------------------------------------------------------------
CALL zz_expect_ok('BR-13', 'estimated delivery on the check-in day',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage) VALUES (1, 1, 1, 'Repair', '2026-11-01 09:00:00', '2026-11-01', 10000)");
CALL zz_expect_error('BR-13', 'estimated delivery before check-in',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage) VALUES (90, 2, 4, 'Repair', '2026-11-01 09:00:00', '2026-10-31', 5000)",
    "Check constraint 'chk_serviceorder_est_delivery'%");
CALL zz_expect_error('BR-10', 'Damage Repair without insurance data',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage) VALUES (90, 2, 4, 'Damage Repair', '2026-11-01 10:00:00', '2026-11-05', 5000)",
    "Check constraint 'chk_serviceorder_insurance'%");
CALL zz_expect_ok('BR-10', 'Damage Repair with insurer and claim number',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, insurance_company, insurance_claim_no) VALUES (2, 2, 4, 'Damage Repair', '2026-11-01 10:00:00', '2026-11-05', 5000, 'Test Sigorta', 'CLM-0001')");
CALL zz_expect_error('BR-03', 'new order must start as Pending',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, status) VALUES (90, 3, 2, 'Repair', '2026-11-01 11:00:00', '2026-11-03', 1000, 'In Progress')",
    'BR-03:%');
CALL zz_expect_error('BR-03', 'new order cannot have a delivery time',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, delivered_at) VALUES (90, 3, 2, 'Repair', '2026-11-01 11:00:00', '2026-11-03', 1000, '2026-11-02 10:00:00')",
    'BR-03:%');
CALL zz_expect_error('BR-14', 'second open order for the same vehicle',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage) VALUES (90, 1, 2, 'Repair', '2026-11-01 12:00:00', '2026-11-03', 10500)",
    'BR-14:%');
CALL zz_expect_error('D6', 'inactive technician cannot lead a new order',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage) VALUES (90, 3, 5, 'Repair', '2026-11-01 11:00:00', '2026-11-03', 1000)",
    'D6:%');
CALL zz_expect_ok('BR-02', 'second active order for one lead is allowed',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage) VALUES (3, 3, 1, 'Repair', '2026-11-01 11:00:00', '2026-11-03', 1000)");
CALL zz_expect_error('BR-02', 'third active order for one lead',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage) VALUES (90, 4, 1, 'Repair', '2026-11-01 12:00:00', '2026-11-03', 3000)",
    'BR-02:%');

-- -----------------------------------------------------------------------------
-- 5. OrderLabor on order 1: BR-09, D7, BR-08, D6, BR-11
-- Final labor lines of order 1: 2.00 h x 500 = 1000.00, 1.00 h x 999 = 999.00,
-- 1.00 h x 500 x 0.80 = 400.00  ->  labor_total 2399.00
-- -----------------------------------------------------------------------------
CALL zz_expect_ok('BR-09', 'specialty matches the operation category',
    "INSERT INTO OrderLabor (labor_id, order_id, technician_id, operation_name, operation_category, duration_hours) VALUES (1, 1, 1, 'Engine diagnosis', 'Engine', 1.50)");
CALL zz_check('D7', 'missing rate copied from technician', '500.00',
    (SELECT applied_hourly_rate FROM OrderLabor WHERE labor_id = 1));
CALL zz_expect_ok('D7', 'explicit rate is accepted',
    "INSERT INTO OrderLabor (labor_id, order_id, technician_id, operation_name, operation_category, duration_hours, applied_hourly_rate) VALUES (2, 1, 2, 'Timing belt', 'Engine', 1.00, 999.00)");
CALL zz_check('D7', 'explicit rate is not overwritten', '999.00',
    (SELECT applied_hourly_rate FROM OrderLabor WHERE labor_id = 2));
CALL zz_expect_ok('BR-08', 'discount at the 20 percent cap',
    "INSERT INTO OrderLabor (labor_id, order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate) VALUES (3, 1, 1, 'Valve check', 'Engine', 1.00, 20.00)");
CALL zz_expect_error('BR-08', 'discount above 20 percent',
    "INSERT INTO OrderLabor (labor_id, order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate) VALUES (90, 1, 1, 'Valve check', 'Engine', 1.00, 20.01)",
    "Check constraint 'chk_orderlabor_discount'%");
CALL zz_expect_error('BR-09', 'specialty does not match the category',
    "INSERT INTO OrderLabor (labor_id, order_id, technician_id, operation_name, operation_category, duration_hours) VALUES (90, 1, 3, 'Engine diagnosis', 'Engine', 1.00)",
    'BR-09:%');
CALL zz_expect_error('D6', 'inactive technician gets no labor line',
    "INSERT INTO OrderLabor (labor_id, order_id, technician_id, operation_name, operation_category, duration_hours) VALUES (90, 1, 5, 'Shock absorber', 'Suspension', 1.00)",
    'D6:%');
CALL zz_expect_ok('BR-11', 'labor line editable while the order is open',
    "UPDATE OrderLabor SET duration_hours = 2.00 WHERE labor_id = 1");
CALL zz_expect_error('BR-11', 'labor line cannot move to another order',
    "UPDATE OrderLabor SET order_id = 2 WHERE labor_id = 1",
    'BR-11:%');
CALL zz_expect_error('BR-09', 'technician change re-checks the specialty',
    "UPDATE OrderLabor SET technician_id = 3 WHERE labor_id = 1",
    'BR-09:%');

-- -----------------------------------------------------------------------------
-- 6. OrderPartUsage on order 1: BR-01, BR-05, D7, D2, BR-11
-- Final part lines of order 1: 1 x 850.00 + 3 x 45.50 = 986.50
-- -----------------------------------------------------------------------------
CALL zz_expect_ok('BR-05', 'part line added without a price',
    "INSERT INTO OrderPartUsage (usage_id, order_id, part_id, quantity_used) VALUES (1, 1, 1, 2)");
CALL zz_check('D7', 'missing price copied from the catalog', '850.00',
    (SELECT unit_sold_price FROM OrderPartUsage WHERE usage_id = 1));
CALL zz_check('BR-05', 'stock reduced by the quantity (5 - 2)', '3',
    (SELECT stock_quantity FROM SparePart WHERE part_id = 1));
CALL zz_expect_error('BR-01', 'quantity above stock',
    "INSERT INTO OrderPartUsage (usage_id, order_id, part_id, quantity_used) VALUES (90, 1, 5, 2)",
    'BR-01:%');
CALL zz_check('BR-01', 'rejected line leaves stock unchanged', '1',
    (SELECT stock_quantity FROM SparePart WHERE part_id = 5));
CALL zz_expect_ok('BR-01', 'last unit in stock can be used',
    "INSERT INTO OrderPartUsage (usage_id, order_id, part_id, quantity_used) VALUES (2, 1, 5, 1)");
CALL zz_check('BR-05', 'stock reaches zero', '0',
    (SELECT stock_quantity FROM SparePart WHERE part_id = 5));
CALL zz_expect_ok('D2', 'quantity increased (2 -> 3)',
    "UPDATE OrderPartUsage SET quantity_used = 3 WHERE usage_id = 1");
CALL zz_check('D2', 'stock follows the increase (3 - 1)', '2',
    (SELECT stock_quantity FROM SparePart WHERE part_id = 1));
CALL zz_expect_ok('D2', 'quantity decreased (3 -> 1)',
    "UPDATE OrderPartUsage SET quantity_used = 1 WHERE usage_id = 1");
CALL zz_check('D2', 'stock follows the decrease (2 + 2)', '4',
    (SELECT stock_quantity FROM SparePart WHERE part_id = 1));
CALL zz_expect_error('BR-01', 'quantity increase above stock',
    "UPDATE OrderPartUsage SET quantity_used = 10 WHERE usage_id = 1",
    'BR-01:%');
CALL zz_check('BR-01', 'rejected update leaves stock unchanged', '4',
    (SELECT stock_quantity FROM SparePart WHERE part_id = 1));
CALL zz_expect_error('BR-11', 'part of a line cannot be changed',
    "UPDATE OrderPartUsage SET part_id = 2 WHERE usage_id = 1",
    'BR-11:%');
CALL zz_expect_ok('D2', 'part line deleted',
    "DELETE FROM OrderPartUsage WHERE usage_id = 2");
CALL zz_check('D2', 'deleted quantity returned to stock', '1',
    (SELECT stock_quantity FROM SparePart WHERE part_id = 5));
CALL zz_expect_ok('BR-05', 'second part line',
    "INSERT INTO OrderPartUsage (usage_id, order_id, part_id, quantity_used) VALUES (3, 1, 3, 3)");
CALL zz_check('BR-05', 'stock reduced (20 - 3)', '17',
    (SELECT stock_quantity FROM SparePart WHERE part_id = 3));

-- -----------------------------------------------------------------------------
-- 7. BR-03 lifecycle of order 1, D8 in Ready, BR-02 counts only active orders
-- -----------------------------------------------------------------------------
CALL zz_expect_error('BR-03', 'a state cannot be skipped (Pending -> Testing)',
    "UPDATE ServiceOrder SET status = 'Testing' WHERE order_id = 1",
    'BR-03:%');
CALL zz_expect_ok('BR-03', 'Pending -> In Progress',
    "UPDATE ServiceOrder SET status = 'In Progress' WHERE order_id = 1");
CALL zz_expect_ok('BR-03', 'In Progress -> Testing',
    "UPDATE ServiceOrder SET status = 'Testing' WHERE order_id = 1");
CALL zz_expect_ok('BR-03', 'Testing -> Ready',
    "UPDATE ServiceOrder SET status = 'Ready' WHERE order_id = 1");
CALL zz_expect_error('BR-03', 'status cannot move backwards (Ready -> Testing)',
    "UPDATE ServiceOrder SET status = 'Testing' WHERE order_id = 1",
    'BR-03:%');
CALL zz_expect_error('BR-03', 'delivery without an invoice',
    "UPDATE ServiceOrder SET status = 'Delivered' WHERE order_id = 1",
    'BR-03:%');
CALL zz_expect_error('BR-03', 'check-in time is immutable',
    "UPDATE ServiceOrder SET check_in_at = '2026-10-01 09:00:00' WHERE order_id = 1",
    'BR-03:%');
CALL zz_expect_ok('D8', 'lines editable in Ready before the invoice',
    "UPDATE OrderLabor SET operation_name = 'Valve clearance check' WHERE labor_id = 3");
CALL zz_expect_ok('BR-02', 'a Ready order no longer counts as active',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage) VALUES (4, 4, 1, 'Repair', '2026-11-02 09:00:00', '2026-11-04', 3000)");

-- -----------------------------------------------------------------------------
-- 8. Invoice insert: BR-06, BR-03, D10; BR-11 lock; D4
-- -----------------------------------------------------------------------------
-- setup: order 3 reaches Ready without any line
UPDATE ServiceOrder SET status = 'In Progress' WHERE order_id = 3;
UPDATE ServiceOrder SET status = 'Testing'     WHERE order_id = 3;
UPDATE ServiceOrder SET status = 'Ready'       WHERE order_id = 3;

CALL zz_expect_error('BR-06', 'invoice for an order without lines',
    "INSERT INTO Invoice (invoice_id, order_id, invoice_number, issued_at) VALUES (90, 3, 'PS-TEST-0090', '2026-11-02 12:00:00')",
    'BR-06:%');
CALL zz_expect_error('BR-03', 'invoice for an order that is not Ready',
    "INSERT INTO Invoice (invoice_id, order_id, invoice_number, issued_at) VALUES (90, 2, 'PS-TEST-0090', '2026-11-02 12:00:00')",
    'BR-03:%');
CALL zz_expect_error('D10', 'paid invoice without payment method (insert)',
    "INSERT INTO Invoice (invoice_id, order_id, invoice_number, issued_at, payment_status) VALUES (90, 1, 'PS-TEST-0090', '2026-11-02 12:00:00', 'Paid')",
    'D10:%');
CALL zz_expect_ok('BR-03', 'invoice for a Ready order',
    "INSERT INTO Invoice (invoice_id, order_id, invoice_number, issued_at) VALUES (1, 1, 'PS-TEST-0001', '2026-11-02 12:00:00')");

CALL zz_expect_error('BR-11', 'no new labor line after the invoice',
    "INSERT INTO OrderLabor (labor_id, order_id, technician_id, operation_name, operation_category, duration_hours) VALUES (90, 1, 1, 'Extra work', 'Engine', 1.00)",
    'BR-11:%');
CALL zz_expect_error('BR-11', 'no labor change after the invoice',
    "UPDATE OrderLabor SET duration_hours = 3.00 WHERE labor_id = 1",
    'BR-11:%');
CALL zz_expect_error('BR-11', 'no labor delete after the invoice',
    "DELETE FROM OrderLabor WHERE labor_id = 1",
    'BR-11:%');
CALL zz_expect_error('BR-11', 'no new part line after the invoice',
    "INSERT INTO OrderPartUsage (usage_id, order_id, part_id, quantity_used) VALUES (90, 1, 2, 1)",
    'BR-11:%');
CALL zz_expect_error('BR-11', 'no part change after the invoice',
    "UPDATE OrderPartUsage SET quantity_used = 2 WHERE usage_id = 1",
    'BR-11:%');
CALL zz_expect_error('BR-11', 'no part delete after the invoice',
    "DELETE FROM OrderPartUsage WHERE usage_id = 1",
    'BR-11:%');
CALL zz_check('BR-11', 'locked lines leave stock unchanged', '4',
    (SELECT stock_quantity FROM SparePart WHERE part_id = 1));

CALL zz_expect_error('D4', 'invoiced order cannot be cancelled',
    "UPDATE ServiceOrder SET status = 'Cancelled' WHERE order_id = 1",
    'D4:%');
CALL zz_expect_ok('D4', 'Ready order without invoice can be cancelled',
    "UPDATE ServiceOrder SET status = 'Cancelled' WHERE order_id = 3");

-- -----------------------------------------------------------------------------
-- 9. D3 / BR-12: invoice 1 (3 labor + 2 part lines), hand-calculated
--    parts 986.50 + labor 2399.00 = 3385.50, tax 677.10, grand 4062.60
-- -----------------------------------------------------------------------------
CALL zz_check('D3', 'invoice 1 parts_total', '986.50',
    (SELECT parts_total FROM v_invoice_summary WHERE invoice_id = 1));
CALL zz_check('D3', 'invoice 1 labor_total', '2399.00',
    (SELECT labor_total FROM v_invoice_summary WHERE invoice_id = 1));
CALL zz_check('D3', 'invoice 1 subtotal', '3385.50',
    (SELECT subtotal FROM v_invoice_summary WHERE invoice_id = 1));
CALL zz_check('D3', 'invoice 1 tax_amount (20 percent)', '677.10',
    (SELECT tax_amount FROM v_invoice_summary WHERE invoice_id = 1));
CALL zz_check('D3', 'invoice 1 grand_total', '4062.60',
    (SELECT grand_total FROM v_invoice_summary WHERE invoice_id = 1));
CALL zz_check('BR-12', 'Invoice stores no total columns', '0',
    (SELECT COUNT(*) FROM information_schema.COLUMNS
     WHERE TABLE_SCHEMA = 'pitstop' AND TABLE_NAME = 'invoice' AND COLUMN_NAME LIKE '%total%'));

-- -----------------------------------------------------------------------------
-- 10. D10 on invoice 1, delivery, closed order, D8, D1
-- -----------------------------------------------------------------------------
CALL zz_expect_error('D10', 'tax rate is immutable',
    "UPDATE Invoice SET tax_rate = 18.00 WHERE invoice_id = 1",
    'D10:%');
CALL zz_expect_error('D10', 'invoice number is immutable',
    "UPDATE Invoice SET invoice_number = 'PS-TEST-9999' WHERE invoice_id = 1",
    'D10:%');
CALL zz_expect_error('D10', 'paid invoice without payment method (update)',
    "UPDATE Invoice SET payment_status = 'Paid' WHERE invoice_id = 1",
    'D10:%');
CALL zz_expect_ok('D10', 'payment recorded with a method',
    "UPDATE Invoice SET payment_status = 'Paid', payment_method = 'Cash' WHERE invoice_id = 1");
CALL zz_check('D10', 'paid_at filled automatically', '1',
    (SELECT paid_at IS NOT NULL FROM Invoice WHERE invoice_id = 1));
CALL zz_expect_error('D10', 'paid invoice cannot revert to Pending',
    "UPDATE Invoice SET payment_status = 'Pending' WHERE invoice_id = 1",
    'D10:%');
CALL zz_expect_error('D10', 'invoice cannot be deleted',
    "DELETE FROM Invoice WHERE invoice_id = 1",
    'D10:%');

CALL zz_expect_ok('BR-03', 'Ready -> Delivered after payment',
    "UPDATE ServiceOrder SET status = 'Delivered' WHERE order_id = 1");
CALL zz_check('BR-03', 'delivered_at filled automatically', '1',
    (SELECT delivered_at IS NOT NULL FROM ServiceOrder WHERE order_id = 1));
CALL zz_expect_error('BR-03', 'a delivered order is frozen',
    "UPDATE ServiceOrder SET customer_complaint = 'late edit' WHERE order_id = 1",
    'BR-03:%');
CALL zz_expect_error('BR-03', 'a delivered order cannot be cancelled',
    "UPDATE ServiceOrder SET status = 'Cancelled' WHERE order_id = 1",
    'BR-03:%');
CALL zz_expect_error('D8', 'lines of a delivered order are locked',
    "DELETE FROM OrderLabor WHERE labor_id = 2",
    'BR-11:%');
CALL zz_expect_error('D1', 'orders cannot be deleted',
    "DELETE FROM ServiceOrder WHERE order_id = 1",
    'D1:%');

-- -----------------------------------------------------------------------------
-- 11. BR-04 and BR-14 on vehicle 1 (order 1 delivered at 10000 km)
-- -----------------------------------------------------------------------------
CALL zz_expect_error('BR-04', 'new order with lower mileage',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage) VALUES (90, 1, 2, 'Repair', '2026-11-03 09:00:00', '2026-11-04', 9999)",
    'BR-04:%');
CALL zz_expect_ok('BR-04', 'new order with equal mileage',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage) VALUES (5, 1, 2, 'Repair', '2026-11-03 09:00:00', '2026-11-04', 10000)");
CALL zz_check('BR-14', 'new order allowed once the previous one is Delivered', '2',
    (SELECT COUNT(*) FROM ServiceOrder WHERE vehicle_id = 1));
CALL zz_expect_error('BR-04', 'mileage lowered on update',
    "UPDATE ServiceOrder SET intake_mileage = 9000 WHERE order_id = 5",
    'BR-04:%');
CALL zz_expect_ok('BR-04', 'mileage raised on update',
    "UPDATE ServiceOrder SET intake_mileage = 12000 WHERE order_id = 5");

-- -----------------------------------------------------------------------------
-- 12. BR-07, D8 on a cancelled order, D5
-- -----------------------------------------------------------------------------
-- setup: order 6 on vehicle 5 at 80000 km uses 2 oil filters (stock 10 -> 8)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage)
VALUES (6, 5, 2, 'Repair', '2026-11-03 10:00:00', '2026-11-05', 80000);
INSERT INTO OrderPartUsage (usage_id, order_id, part_id, quantity_used) VALUES (4, 6, 2, 2);

CALL zz_check('BR-07', 'stock before cancel (10 - 2)', '8',
    (SELECT stock_quantity FROM SparePart WHERE part_id = 2));
CALL zz_expect_ok('BR-07', 'order cancelled',
    "UPDATE ServiceOrder SET status = 'Cancelled' WHERE order_id = 6");
CALL zz_check('BR-07', 'parts returned to stock on cancel', '10',
    (SELECT stock_quantity FROM SparePart WHERE part_id = 2));
CALL zz_check('BR-07', 'usage lines kept for history', '1',
    (SELECT COUNT(*) FROM OrderPartUsage WHERE order_id = 6));
CALL zz_expect_error('D8', 'line of a cancelled order cannot be deleted',
    "DELETE FROM OrderPartUsage WHERE usage_id = 4",
    'BR-11:%');
CALL zz_check('D8', 'no second stock return', '10',
    (SELECT stock_quantity FROM SparePart WHERE part_id = 2));
CALL zz_expect_error('D8', 'line of a cancelled order cannot be changed',
    "UPDATE OrderPartUsage SET quantity_used = 1 WHERE usage_id = 4",
    'BR-11:%');
CALL zz_expect_error('D8', 'no new line on a cancelled order',
    "INSERT INTO OrderLabor (labor_id, order_id, technician_id, operation_name, operation_category, duration_hours) VALUES (90, 6, 2, 'Extra work', 'Engine', 1.00)",
    'BR-11:%');
CALL zz_expect_error('BR-03', 'a cancelled order is frozen',
    "UPDATE ServiceOrder SET customer_complaint = 'late edit' WHERE order_id = 6",
    'BR-03:%');
CALL zz_expect_ok('D5', 'cancelled mileage does not block a lower reading',
    "INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage) VALUES (7, 5, 3, 'Repair', '2026-11-04 09:00:00', '2026-11-06', 50000)");
CALL zz_check('D5', 'v_vehicle_mileage ignores the cancelled order', '50000',
    (SELECT current_mileage FROM v_vehicle_mileage WHERE vehicle_id = 5));
CALL zz_check('D5', 'v_vehicle_mileage keeps delivered and open orders', '12000',
    (SELECT current_mileage FROM v_vehicle_mileage WHERE vehicle_id = 1));

-- -----------------------------------------------------------------------------
-- 13. Lead changes (BR-02, D6), Technician BU (D6), fleet rounding (D3)
-- -----------------------------------------------------------------------------
-- setup: technician 2 leads orders 5 and 8 (2 active)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage)
VALUES (8, 6, 2, 'Repair', '2026-11-04 10:00:00', '2026-11-06', 100);

CALL zz_expect_error('BR-02', 'lead change to a technician with 2 active orders',
    "UPDATE ServiceOrder SET lead_technician_id = 2 WHERE order_id = 7",
    'BR-02:%');
CALL zz_expect_error('D6', 'lead change to an inactive technician (active order)',
    "UPDATE ServiceOrder SET lead_technician_id = 5 WHERE order_id = 7",
    'D6:%');

-- setup: order 2 (fleet, Damage Repair) gets fleet-discounted lines
--   1.00 h x 100.05 x 0.90 =  90.045   -> 90.05
--   1.25 h x 333.33 x 0.90 = 374.99625 -> 375.00
--   0.75 h x 350.00 x 0.90 = 236.25    -> 236.25
--   labor 701.30 + parts 120.00 = subtotal 821.30, tax 164.26, grand 985.56
INSERT INTO OrderLabor (labor_id, order_id, technician_id, operation_name, operation_category, duration_hours, applied_hourly_rate, discount_rate) VALUES
    (4, 2, 4, 'Panel repair', 'Bodywork', 1.00, 100.05, 10.00),
    (5, 2, 4, 'Paint prep',   'Bodywork', 1.25, 333.33, 10.00);
INSERT INTO OrderLabor (labor_id, order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate) VALUES
    (6, 2, 4, 'Bumper refit', 'Bodywork', 0.75, 10.00);
INSERT INTO OrderPartUsage (usage_id, order_id, part_id, quantity_used) VALUES (5, 2, 2, 1);
UPDATE ServiceOrder SET status = 'In Progress' WHERE order_id = 2;
UPDATE ServiceOrder SET status = 'Testing'     WHERE order_id = 2;
UPDATE ServiceOrder SET status = 'Ready'       WHERE order_id = 2;

CALL zz_expect_ok('BR-02', 'Ready order may get a lead with 2 active orders',
    "UPDATE ServiceOrder SET lead_technician_id = 2 WHERE order_id = 2");
CALL zz_expect_error('D6', 'Ready order rejects an inactive lead',
    "UPDATE ServiceOrder SET lead_technician_id = 5 WHERE order_id = 2",
    'D6:%');
CALL zz_expect_error('D6', 'technician with active orders cannot be deactivated',
    "UPDATE Technician SET is_active = FALSE WHERE technician_id = 2",
    'D6: reassign the technician%');
CALL zz_expect_ok('D6', 'technician without active orders can be deactivated',
    "UPDATE Technician SET is_active = FALSE WHERE technician_id = 6");
CALL zz_check('D6', 'deactivated technician is inactive', '0',
    (SELECT is_active FROM Technician WHERE technician_id = 6));
CALL zz_check('BR-02', 'v_technician_workload counts 2 active orders', '2',
    (SELECT active_lead_orders FROM v_technician_workload WHERE technician_id = 2));
CALL zz_check('BR-02', 'technician with 2 active orders is not available', '0',
    (SELECT is_available FROM v_technician_workload WHERE technician_id = 2));
CALL zz_check('D6', 'inactive technician is not available', '0',
    (SELECT is_available FROM v_technician_workload WHERE technician_id = 6));
CALL zz_check('BR-02', 'technician with 0 active orders is available', '1',
    (SELECT is_available FROM v_technician_workload WHERE technician_id = 4));

CALL zz_expect_ok('BR-03', 'invoice for the fleet order',
    "INSERT INTO Invoice (invoice_id, order_id, invoice_number, issued_at) VALUES (2, 2, 'PS-TEST-0002', '2026-11-05 12:00:00')");
CALL zz_check('D3', 'fleet invoice labor_total (sum of rounded lines)', '701.30',
    (SELECT labor_total FROM v_invoice_summary WHERE invoice_id = 2));
CALL zz_check('D3', 'fleet invoice parts_total', '120.00',
    (SELECT parts_total FROM v_invoice_summary WHERE invoice_id = 2));
CALL zz_check('D3', 'fleet invoice subtotal', '821.30',
    (SELECT subtotal FROM v_invoice_summary WHERE invoice_id = 2));
CALL zz_check('D3', 'fleet invoice tax_amount', '164.26',
    (SELECT tax_amount FROM v_invoice_summary WHERE invoice_id = 2));
CALL zz_check('D3', 'fleet invoice grand_total', '985.56',
    (SELECT grand_total FROM v_invoice_summary WHERE invoice_id = 2));
CALL zz_check('D3', 'fleet invoice: rounded lines add up to the subtotal', '1',
    (SELECT s.subtotal = (SELECT SUM(ROUND(duration_hours * applied_hourly_rate * (1 - discount_rate / 100), 2))
                          FROM OrderLabor WHERE order_id = 2)
                       + (SELECT SUM(ROUND(quantity_used * unit_sold_price, 2))
                          FROM OrderPartUsage WHERE order_id = 2)
     FROM v_invoice_summary s WHERE s.invoice_id = 2));
CALL zz_check('D3', 'fleet invoice: subtotal + tax = grand_total', '1',
    (SELECT subtotal + tax_amount = grand_total FROM v_invoice_summary WHERE invoice_id = 2));
CALL zz_expect_error('BR-03', 'delivery while the invoice is unpaid',
    "UPDATE ServiceOrder SET status = 'Delivered' WHERE order_id = 2",
    'BR-03:%');

-- -----------------------------------------------------------------------------
-- 14. D3 single-line rounding case (90.045) and D10 paid-on-insert
-- -----------------------------------------------------------------------------
INSERT INTO OrderLabor (labor_id, order_id, technician_id, operation_name, operation_category, duration_hours, applied_hourly_rate, discount_rate)
VALUES (7, 8, 3, 'Wiring repair', 'Electrical', 1.00, 100.05, 10.00);
UPDATE ServiceOrder SET status = 'In Progress' WHERE order_id = 8;
UPDATE ServiceOrder SET status = 'Testing'     WHERE order_id = 8;
UPDATE ServiceOrder SET status = 'Ready'       WHERE order_id = 8;

CALL zz_expect_ok('D10', 'invoice paid on insert with a method',
    "INSERT INTO Invoice (invoice_id, order_id, invoice_number, issued_at, payment_status, payment_method) VALUES (3, 8, 'PS-TEST-0003', '2026-11-05 13:00:00', 'Paid', 'Bank Transfer')");
CALL zz_check('D10', 'paid_at filled on insert', '1',
    (SELECT paid_at IS NOT NULL FROM Invoice WHERE invoice_id = 3));
CALL zz_check('D3', '90.045 line rounds to 90.05', '90.05',
    (SELECT labor_total FROM v_invoice_summary WHERE invoice_id = 3));
CALL zz_check('D3', '90.045 case tax_amount', '18.01',
    (SELECT tax_amount FROM v_invoice_summary WHERE invoice_id = 3));
CALL zz_check('D3', '90.045 case grand_total (90.05 + 18.01)', '108.06',
    (SELECT grand_total FROM v_invoice_summary WHERE invoice_id = 3));
CALL zz_check('D3', '90.045 case: subtotal + tax = grand_total', '1',
    (SELECT subtotal + tax_amount = grand_total FROM v_invoice_summary WHERE invoice_id = 3));

-- -----------------------------------------------------------------------------
-- 15. BR-06 valid case (parts only) and BR-05 critical-stock warning view
-- -----------------------------------------------------------------------------
INSERT INTO OrderPartUsage (usage_id, order_id, part_id, quantity_used) VALUES (6, 4, 3, 1);
UPDATE ServiceOrder SET status = 'In Progress' WHERE order_id = 4;
UPDATE ServiceOrder SET status = 'Testing'     WHERE order_id = 4;
UPDATE ServiceOrder SET status = 'Ready'       WHERE order_id = 4;

CALL zz_expect_ok('BR-06', 'invoice for an order with only part lines',
    "INSERT INTO Invoice (invoice_id, order_id, invoice_number, issued_at) VALUES (4, 4, 'PS-TEST-0004', '2026-11-05 14:00:00')");
CALL zz_check('BR-05', 'v_critical_stock lists stock = threshold', '1',
    (SELECT COUNT(*) FROM v_critical_stock WHERE part_id = 4));
CALL zz_check('BR-05', 'v_critical_stock skips stock above threshold', '0',
    (SELECT COUNT(*) FROM v_critical_stock WHERE part_id = 1));

-- -----------------------------------------------------------------------------
-- 16. Results
-- -----------------------------------------------------------------------------
SELECT COUNT(*) AS tests,
       SUM(result = 'PASS') AS passed,
       SUM(result = 'FAIL') AS failed
FROM zz_test_result;

SELECT test_no, rule_code, scenario, expected, actual, result
FROM zz_test_result
ORDER BY test_no;

-- -----------------------------------------------------------------------------
-- 17. Cleanup: empty the tables again and remove the harness
-- -----------------------------------------------------------------------------
SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE Invoice;
TRUNCATE TABLE OrderPartUsage;
TRUNCATE TABLE OrderLabor;
TRUNCATE TABLE ServiceOrder;
TRUNCATE TABLE Vehicle;
TRUNCATE TABLE SparePart;
TRUNCATE TABLE Technician;
TRUNCATE TABLE Customer;
SET FOREIGN_KEY_CHECKS = 1;

DROP PROCEDURE IF EXISTS zz_check;
DROP PROCEDURE IF EXISTS zz_expect_error;
DROP PROCEDURE IF EXISTS zz_expect_ok;
DROP PROCEDURE IF EXISTS zz_run;
DROP TABLE IF EXISTS zz_test_result;
