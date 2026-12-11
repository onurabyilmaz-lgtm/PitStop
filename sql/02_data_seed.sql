-- =============================================================================
-- PitStop: sample data  (Phase 5, PLAN.md section 8)
-- sql/02_data_seed.sql  (MySQL 8.0)
--
-- All people, companies, plates, VINs, ID numbers and phone numbers are
-- FICTIONAL. Phone numbers use the 0555 000 xx xx pattern.
--
-- Re-runnable: the script empties all PitStop tables (TRUNCATE) and loads
-- the same data again. TRUNCATE is used because orders and invoices cannot
-- be deleted (D1, D10) and TRUNCATE does not fire DELETE triggers.
--
-- Every order follows the real lifecycle through the triggers:
--   INSERT as Pending -> add lines -> In Progress -> Testing -> Ready
--   -> invoice -> Paid -> Delivered
-- No FOREIGN_KEY_CHECKS bypass during loading and no direct status writes.
-- The helper procedures zz_seed_* only call the normal UPDATE / INSERT
-- statements one step at a time and are dropped at the end.
--
-- Dates are fixed (2026-05-20 .. 2026-11-18, today = 2026-11-19) and always
-- satisfy check_in_at <= issued_at <= paid_at <= delivered_at.
--
-- Invoice numbers are not given: trg_invoice_bi assigns PS<year><6 digits>
-- from InvoiceSequence (D23). Invoices are issued in issued_at order (D24), so
-- orders 13, 21 and 29 wait in Ready until the next order's invoice is issued.
--
-- Contents: 12 customers (3 fleets), 25 vehicles, 8 technicians (2 per
-- specialty, 1 inactive), 30 parts (5 categories, 4 at or below the critical
-- threshold), 40 orders (31 Delivered, 3 Cancelled, 2 Ready with an unpaid
-- invoice, 1 Testing, 1 In Progress, 2 Pending), 5 Damage Repair orders.
-- =============================================================================

USE pitstop;

-- -----------------------------------------------------------------------------
-- 0. Empty the tables
-- -----------------------------------------------------------------------------
SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE InvoiceSequence;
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
-- 1. Helper procedures (lifecycle steps through the normal triggers)
-- -----------------------------------------------------------------------------
DROP PROCEDURE IF EXISTS zz_seed_advance;
DROP PROCEDURE IF EXISTS zz_seed_invoice;
DROP PROCEDURE IF EXISTS zz_seed_pay;
DROP PROCEDURE IF EXISTS zz_seed_deliver;
DROP PROCEDURE IF EXISTS zz_seed_finish;
DROP PROCEDURE IF EXISTS zz_seed_complete;

DELIMITER $$

-- Moves an order forward one legal step at a time until it reaches p_target
-- (In Progress, Testing or Ready). Each step is a normal UPDATE (BR-03 trigger).
CREATE PROCEDURE zz_seed_advance(IN p_order INT, IN p_target VARCHAR(20))
BEGIN
    DECLARE v_status VARCHAR(20);
    step_loop: LOOP
        SET v_status = (SELECT status FROM ServiceOrder WHERE order_id = p_order);
        IF v_status = p_target THEN
            LEAVE step_loop;
        END IF;
        CASE v_status
            WHEN 'Pending'     THEN UPDATE ServiceOrder SET status = 'In Progress' WHERE order_id = p_order;
            WHEN 'In Progress' THEN UPDATE ServiceOrder SET status = 'Testing'     WHERE order_id = p_order;
            WHEN 'Testing'     THEN UPDATE ServiceOrder SET status = 'Ready'       WHERE order_id = p_order;
            ELSE SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SEED: cannot advance this order';
        END CASE;
    END LOOP;
END$$

-- Issues the invoice at p_issued. The number comes from trg_invoice_bi (D23).
CREATE PROCEDURE zz_seed_invoice(IN p_order INT, IN p_issued DATETIME)
BEGIN
    IF p_issued < (SELECT check_in_at FROM ServiceOrder WHERE order_id = p_order) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SEED: issued_at before check_in_at';
    END IF;
    INSERT INTO Invoice (order_id, issued_at) VALUES (p_order, p_issued);
END$$

-- Records the payment at p_paid.
CREATE PROCEDURE zz_seed_pay(IN p_order INT, IN p_method VARCHAR(20), IN p_paid DATETIME)
BEGIN
    IF p_paid < (SELECT issued_at FROM Invoice WHERE order_id = p_order) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SEED: paid_at before issued_at';
    END IF;
    UPDATE Invoice
       SET payment_status = 'Paid', payment_method = p_method, paid_at = p_paid
     WHERE order_id = p_order;
END$$

-- Hands the vehicle back at p_delivered (BR-03 requires a paid invoice).
CREATE PROCEDURE zz_seed_deliver(IN p_order INT, IN p_delivered DATETIME)
BEGIN
    IF p_delivered < (SELECT paid_at FROM Invoice WHERE order_id = p_order) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'SEED: delivered_at before paid_at';
    END IF;
    UPDATE ServiceOrder
       SET status = 'Delivered', delivered_at = p_delivered
     WHERE order_id = p_order;
END$$

-- Finishes a Ready order: invoice -> Paid -> Delivered.
CREATE PROCEDURE zz_seed_finish(IN p_order INT, IN p_issued DATETIME, IN p_paid DATETIME,
                                IN p_method VARCHAR(20), IN p_delivered DATETIME)
BEGIN
    CALL zz_seed_invoice(p_order, p_issued);
    CALL zz_seed_pay(p_order, p_method, p_paid);
    CALL zz_seed_deliver(p_order, p_delivered);
END$$

-- Full path for a finished job: Ready -> invoice -> Paid -> Delivered.
CREATE PROCEDURE zz_seed_complete(IN p_order INT, IN p_issued DATETIME, IN p_paid DATETIME,
                                  IN p_method VARCHAR(20), IN p_delivered DATETIME)
BEGIN
    CALL zz_seed_advance(p_order, 'Ready');
    CALL zz_seed_finish(p_order, p_issued, p_paid, p_method, p_delivered);
END$$

DELIMITER ;

-- -----------------------------------------------------------------------------
-- 2. Customers (9 individuals, 3 fleets)
-- -----------------------------------------------------------------------------
INSERT INTO Customer (customer_id, customer_type, first_name, last_name, company_name, phone_number, email, national_id_or_tax_no, created_at) VALUES
    ( 1, 'Individual', 'Elif',   'Yalçınkaya',  NULL, '0555 000 01 01', 'elif.yalcinkaya@example.com', '38417265094', '2026-05-02 10:15:00'),
    ( 2, 'Individual', 'Murat',  'Kocabaş',     NULL, '0555 000 01 02', NULL,                          '52906183746', '2026-05-03 11:40:00'),
    ( 3, 'Individual', 'Zeynep', 'Arıkan',      NULL, '0555 000 01 03', 'zeynep.arikan@example.com',   '27165390418', '2026-05-05 09:05:00'),
    ( 4, 'Individual', 'Hakan',  'Tunçel',      NULL, '0555 000 01 04', NULL,                          '64093817205', '2026-05-06 14:20:00'),
    ( 5, 'Individual', 'Selin',  'Özkara',      NULL, '0555 000 01 05', 'selin.ozkara@example.com',    '19583026471', '2026-05-08 16:00:00'),
    ( 6, 'Individual', 'Burak',  'Eryılmaz',    NULL, '0555 000 01 06', 'burak.eryilmaz@example.com',  '73850214966', '2026-05-09 10:30:00'),
    ( 7, 'Individual', 'Deniz',  'Aksoylu',     NULL, '0555 000 01 07', NULL,                          '45128697030', '2026-05-11 12:10:00'),
    ( 8, 'Individual', 'Cem',    'Taşdelen',    NULL, '0555 000 01 08', 'cem.tasdelen@example.com',    '81376045922', '2026-05-12 15:45:00'),
    ( 9, 'Individual', 'Gizem',  'Uçar',        NULL, '0555 000 01 09', 'gizem.ucar@example.com',      '30694851278', '2026-05-14 09:50:00'),
    (10, 'Fleet', 'Serkan', 'Doğru',      'Kuzgun Kurye Lojistik A.Ş.',      '0555 000 02 01', 'filo@kuzgunkurye.example.com', '4820917365', '2026-05-04 09:00:00'),
    (11, 'Fleet', 'Nihan',  'Çelikkaya',  'Mavi Yol Araç Kiralama Ltd. Şti.', '0555 000 02 02', 'servis@maviyol.example.com',   '7315064829', '2026-05-07 10:00:00'),
    (12, 'Fleet', 'Okan',   'Yeter',      'Tepe Dağıtım Taşımacılık A.Ş.',   '0555 000 02 03', 'araclar@tepedagitim.example.com', '2947185630', '2026-05-10 11:00:00');

-- -----------------------------------------------------------------------------
-- 3. Technicians (2 per specialty, technician 6 is deactivated at the end)
-- -----------------------------------------------------------------------------
INSERT INTO Technician (technician_id, first_name, last_name, specialty, hourly_rate, hire_date, is_active) VALUES
    (1, 'Kemal',    'Sarıgül',     'Engine',     600.00, '2016-03-01', TRUE),
    (2, 'Emre',     'Kılıçarslan', 'Engine',     520.00, '2021-09-15', TRUE),
    (3, 'Volkan',   'Erdem',       'Electrical', 580.00, '2018-06-01', TRUE),
    (4, 'Merve',    'Gündoğdu',    'Electrical', 500.00, '2022-02-01', TRUE),
    (5, 'Ali Rıza', 'Toprak',      'Bodywork',   560.00, '2015-04-20', TRUE),
    (6, 'İsmail',   'Kurt',        'Bodywork',   540.00, '2019-01-10', TRUE),
    (7, 'Tolga',    'Şenses',      'Suspension', 540.00, '2017-11-01', TRUE),
    (8, 'Can',      'Aydemir',     'Suspension', 480.00, '2023-05-15', TRUE);

-- -----------------------------------------------------------------------------
-- 4. Spare parts (30 parts, 6 per category)
-- -----------------------------------------------------------------------------
INSERT INTO SparePart (part_id, part_code, part_name, category, unit_price, stock_quantity, critical_stock_threshold) VALUES
    ( 1, 'BRK-FP-001',  'Front brake pad set',          'Brake',       850.00,  8,  3),
    ( 2, 'BRK-RP-001',  'Rear brake pad set',           'Brake',       720.00,  6,  2),
    ( 3, 'BRK-DS-001',  'Front brake disc (pair)',      'Brake',      2400.00,  4,  2),
    ( 4, 'BRK-DS-002',  'Rear brake disc (pair)',       'Brake',      1950.00,  3,  1),
    ( 5, 'BRK-HS-001',  'Brake hose',                   'Brake',       310.00, 10,  3),
    ( 6, 'BRK-CL-001',  'Brake caliper',                'Brake',      3200.00,  2,  1),
    ( 7, 'FLT-OIL-001', 'Oil filter (car)',             'Filter',      180.00, 20,  5),
    ( 8, 'FLT-AIR-001', 'Air filter (car)',             'Filter',      260.00, 12,  4),
    ( 9, 'FLT-CAB-001', 'Cabin filter',                 'Filter',      220.00, 10,  3),
    (10, 'FLT-FUE-001', 'Fuel filter (diesel)',         'Filter',      340.00,  6,  2),
    (11, 'FLT-OIL-002', 'Oil filter (van)',             'Filter',      240.00,  8,  3),
    (12, 'FLT-AIR-002', 'Air filter (van)',             'Filter',      390.00,  8,  3),
    (13, 'FLD-OIL-530', 'Engine oil 5W-30, 1 L',        'Fluid',       290.00, 40, 12),
    (14, 'FLD-OIL-140', 'Engine oil 10W-40, 1 L',       'Fluid',       240.00, 45, 12),
    (15, 'FLD-BRK-DT4', 'Brake fluid DOT 4, 1 L',       'Fluid',       210.00, 12,  4),
    (16, 'FLD-CLN-001', 'Coolant, 1 L',                 'Fluid',       160.00, 20,  6),
    (17, 'FLD-WSH-001', 'Washer fluid, 2 L',            'Fluid',        90.00, 24,  6),
    (18, 'FLD-ATF-001', 'Automatic transmission fluid, 1 L', 'Fluid',  380.00,  8,  2),
    (19, 'ELC-BAT-060', 'Battery 60 Ah',                'Electrical', 3400.00,  4,  2),
    (20, 'ELC-BAT-090', 'Battery 90 Ah',                'Electrical', 4800.00,  3,  1),
    (21, 'ELC-SPK-001', 'Spark plug',                   'Electrical',  210.00, 24,  8),
    (22, 'ELC-BLB-H07', 'Headlight bulb H7',            'Electrical',  150.00, 10,  4),
    (23, 'ELC-ALT-001', 'Alternator',                   'Electrical', 7800.00,  2,  1),
    (24, 'ELC-STR-001', 'Starter motor',                'Electrical', 6900.00,  3,  1),
    (25, 'BDY-MIR-001', 'Side mirror',                  'Body',       2100.00,  4,  1),
    (26, 'BDY-BMP-001', 'Bumper cover',                 'Body',       5600.00,  4,  1),
    (27, 'BDY-HDL-001', 'Headlight unit',               'Body',       4300.00,  3,  1),
    (28, 'BDY-WIP-001', 'Wiper blade set',              'Body',        340.00, 15,  4),
    (29, 'BDY-FND-001', 'Front fender',                 'Body',       3100.00,  3,  1),
    (30, 'BDY-DRH-001', 'Door handle',                  'Body',        650.00,  6,  2);

-- -----------------------------------------------------------------------------
-- 5. Vehicles (plates are entered with spaces, D9 stores them normalized)
-- -----------------------------------------------------------------------------
INSERT INTO Vehicle (vehicle_id, customer_id, plate_number, vin_number, brand, model, model_year, fuel_type) VALUES
    ( 1,  1, '34 KLM 482', 'PSV26000000000001', 'Fiat',     'Egea',          2019, 'Diesel'),
    ( 2,  2, '34 RTA 915', 'PSV26000000000002', 'Renault',  'Clio',          2017, 'Gasoline'),
    ( 3,  3, '34 ZYB 207', 'PSV26000000000003', 'Toyota',   'Corolla',       2020, 'Hybrid'),
    ( 4,  4, '34 HTN 664', 'PSV26000000000004', 'Volkswagen','Golf',         2016, 'Gasoline'),
    ( 5,  5, '34 SOZ 350', 'PSV26000000000005', 'Hyundai',  'i20',           2021, 'Gasoline'),
    ( 6,  6, '34 BER 781', 'PSV26000000000006', 'Ford',     'Focus',         2018, 'Diesel'),
    ( 7,  7, '34 DAK 129', 'PSV26000000000007', 'Dacia',    'Duster',        2022, 'LPG'),
    ( 8,  7, '34 DAK 530', 'PSV26000000000008', 'Honda',    'Civic',         2015, 'LPG'),
    ( 9,  8, '34 CTS 846', 'PSV26000000000009', 'Peugeot',  '3008',          2023, 'Diesel'),
    (10,  9, '34 GUC 101', 'PSV26000000000010', 'Togg',     'T10X',          2024, 'Electric'),
    (11,  9, '34 GUC 772', 'PSV26000000000011', 'Opel',     'Corsa',         2019, 'Gasoline'),
    (12, 10, '34 KZG 001', 'PSV26000000000012', 'Ford',     'Transit Custom', 2021, 'Diesel'),
    (13, 10, '34 KZG 002', 'PSV26000000000013', 'Ford',     'Transit Custom', 2021, 'Diesel'),
    (14, 10, '34 KZG 003', 'PSV26000000000014', 'Fiat',     'Doblo',         2022, 'Diesel'),
    (15, 10, '34 KZG 004', 'PSV26000000000015', 'Fiat',     'Doblo',         2022, 'Diesel'),
    (16, 10, '34 KZG 005', 'PSV26000000000016', 'Ford',     'Transit Custom', 2023, 'Diesel'),
    (17, 11, '34 MVY 101', 'PSV26000000000017', 'Fiat',     'Egea',          2023, 'Gasoline'),
    (18, 11, '34 MVY 102', 'PSV26000000000018', 'Renault',  'Megane',        2023, 'Diesel'),
    (19, 11, '34 MVY 103', 'PSV26000000000019', 'Toyota',   'Corolla',       2022, 'Hybrid'),
    (20, 11, '34 MVY 104', 'PSV26000000000020', 'Renault',  'Megane',        2024, 'Diesel'),
    (21, 11, '34 MVY 105', 'PSV26000000000021', 'Fiat',     'Egea',          2024, 'Gasoline'),
    (22, 12, '34 TPD 501', 'PSV26000000000022', 'Mercedes-Benz', 'Sprinter', 2020, 'Diesel'),
    (23, 12, '34 TPD 502', 'PSV26000000000023', 'Mercedes-Benz', 'Sprinter', 2020, 'Diesel'),
    (24, 12, '34 TPD 503', 'PSV26000000000024', 'Iveco',    'Daily',         2019, 'Diesel'),
    (25, 12, '34 TPD 504', 'PSV26000000000025', 'Iveco',    'Daily',         2022, 'Diesel');

-- -----------------------------------------------------------------------------
-- 6. Service orders in check-in order
-- Labor lines omit applied_hourly_rate and part lines omit unit_sold_price:
-- the triggers copy the current rate and price (D7). Fleet orders carry the
-- 10% labor discount (BR-08, application rule applied by the seed).
-- -----------------------------------------------------------------------------

-- Order 1 - fleet van, 30,000 km service (the Monday story)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (1, 12, 1, 'Periodic Maintenance', '2026-05-20 08:30:00', '2026-05-20', 30120, '30,000 km service');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate)
VALUES (1, 1, 'Periodic maintenance', 'Engine', 1.50, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (1, 11, 1), (1, 14, 6), (1, 12, 1);
CALL zz_seed_complete(1, '2026-05-20 16:00:00', '2026-05-20 16:30:00', 'Bank Transfer', '2026-05-20 17:00:00');

-- Order 2 - squeaking front brakes
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (2, 1, 7, 'Repair', '2026-05-22 09:10:00', '2026-05-23', 48210, 'Squeaking front brakes');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours)
VALUES (2, 7, 'Front brake pad replacement', 'Suspension', 1.20);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (2, 1, 1), (2, 15, 1);
CALL zz_seed_complete(2, '2026-05-23 11:00:00', '2026-05-23 11:20:00', 'Credit Card', '2026-05-23 11:30:00');

-- Order 3 - car does not start
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (3, 3, 3, 'Repair', '2026-05-27 10:00:00', '2026-05-28', 61540, 'Car does not start in the morning');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours) VALUES
    (3, 3, 'Battery and charging test', 'Electrical', 0.50),
    (3, 3, 'Battery replacement',       'Electrical', 0.50);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (3, 19, 1);
CALL zz_seed_complete(3, '2026-05-28 10:00:00', '2026-05-28 10:15:00', 'Cash', '2026-05-28 10:30:00');

-- Order 4 - rental car service
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (4, 17, 2, 'Periodic Maintenance', '2026-06-03 09:00:00', '2026-06-03', 15030, '15,000 km service');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate)
VALUES (4, 2, 'Periodic maintenance', 'Engine', 1.00, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (4, 7, 1), (4, 13, 4), (4, 9, 1);
CALL zz_seed_complete(4, '2026-06-03 15:00:00', '2026-06-03 15:30:00', 'Bank Transfer', '2026-06-03 16:00:00');

-- Order 5 - Damage Repair, rear-end collision (insurer pays a week later)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint, insurance_company, insurance_claim_no)
VALUES (5, 5, 5, 'Damage Repair', '2026-06-08 08:45:00', '2026-06-12', 22310, 'Rear-end collision, bumper damage', 'Pusula Sigorta', 'PSL-2026-004512');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours) VALUES
    (5, 5, 'Rear bumper replacement', 'Bodywork', 3.00),
    (5, 5, 'Paint and finish',        'Bodywork', 4.00),
    (5, 6, 'Tail light alignment',    'Bodywork', 0.50);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (5, 26, 1);
CALL zz_seed_complete(5, '2026-06-12 14:00:00', '2026-06-19 10:00:00', 'Bank Transfer', '2026-06-19 11:00:00');

-- Order 6 - distribution van, engine warning light
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (6, 22, 1, 'Repair', '2026-06-15 08:00:00', '2026-06-16', 112400, 'Engine warning light, rough idle');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate) VALUES
    (6, 1, 'Engine diagnosis',       'Engine', 1.00, 10),
    (6, 1, 'Fuel filter replacement','Engine', 0.80, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (6, 10, 1), (6, 12, 1);
CALL zz_seed_complete(6, '2026-06-16 12:00:00', '2026-06-16 12:30:00', 'Bank Transfer', '2026-06-16 13:00:00');

-- Order 7 - periodic maintenance with spark plugs
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (7, 2, 2, 'Periodic Maintenance', '2026-06-20 10:30:00', '2026-06-20', 98700, '100,000 km service');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours)
VALUES (7, 2, 'Periodic maintenance', 'Engine', 1.00);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (7, 7, 1), (7, 14, 4), (7, 8, 1), (7, 21, 4);
CALL zz_seed_complete(7, '2026-06-20 15:00:00', '2026-06-20 15:10:00', 'Cash', '2026-06-20 15:30:00');

-- Order 8 - courier van, soft brake pedal
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (8, 13, 7, 'Repair', '2026-06-24 09:00:00', '2026-06-25', 41250, 'Brake pedal feels soft');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate) VALUES
    (8, 7, 'Brake system inspection',              'Suspension', 0.50, 10),
    (8, 7, 'Front brake disc and pad replacement', 'Suspension', 2.00, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (8, 3, 1), (8, 1, 1), (8, 15, 2);
CALL zz_seed_complete(8, '2026-06-25 13:00:00', '2026-06-25 13:30:00', 'Bank Transfer', '2026-06-25 14:00:00');

-- Order 9 - rental car, headlight
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (9, 18, 4, 'Repair', '2026-06-29 11:00:00', '2026-06-30', 23900, 'Headlight not working');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate) VALUES
    (9, 4, 'Lighting circuit check',     'Electrical', 0.50, 10),
    (9, 4, 'Headlight bulb replacement', 'Electrical', 0.30, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (9, 22, 2);
CALL zz_seed_complete(9, '2026-06-30 10:00:00', '2026-06-30 10:10:00', 'Bank Transfer', '2026-06-30 10:30:00');

-- Order 10 - mileage typed wrong (1,345,000) and cancelled at once (D5)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (10, 4, 1, 'Repair', '2026-07-02 09:30:00', '2026-07-03', 1345000, 'Oil leak under the engine');
UPDATE ServiceOrder SET status = 'Cancelled' WHERE order_id = 10;

-- Order 11 - same visit re-entered with the correct mileage
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (11, 4, 1, 'Repair', '2026-07-02 09:45:00', '2026-07-04', 134500, 'Oil leak under the engine (re-entered with corrected mileage)');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours) VALUES
    (11, 1, 'Oil leak diagnosis',          'Engine', 1.00),
    (11, 1, 'Oil pan gasket replacement',  'Engine', 2.50);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (11, 14, 5), (11, 7, 1);
CALL zz_seed_complete(11, '2026-07-04 16:00:00', '2026-07-04 16:20:00', 'Credit Card', '2026-07-04 16:30:00');

-- Order 12 - courier van, alternator
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (12, 14, 3, 'Repair', '2026-07-07 08:30:00', '2026-07-07', 58800, 'Battery warning light');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate) VALUES
    (12, 3, 'Charging system test',   'Electrical', 0.50, 10),
    (12, 3, 'Alternator replacement', 'Electrical', 2.00, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (12, 23, 1);
CALL zz_seed_complete(12, '2026-07-07 17:00:00', '2026-07-07 17:30:00', 'Bank Transfer', '2026-07-07 18:00:00');

-- Order 13 - Damage Repair, parking-lot side impact
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint, insurance_company, insurance_claim_no)
VALUES (13, 9, 5, 'Damage Repair', '2026-07-10 09:00:00', '2026-07-15', 8400, 'Side impact in a parking lot, mirror and door', 'Martı Sigorta', 'MRT-26-118734');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours) VALUES
    (13, 5, 'Front door panel repair', 'Bodywork', 3.50),
    (13, 6, 'Side mirror replacement', 'Bodywork', 0.70),
    (13, 5, 'Paint and finish',        'Bodywork', 3.00);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (13, 25, 1), (13, 30, 1);
-- Ready now; invoiced after order 14 (D24: invoices in date order)
CALL zz_seed_advance(13, 'Ready');

-- Order 14 - second visit of vehicle 1
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (14, 1, 2, 'Periodic Maintenance', '2026-07-14 10:00:00', '2026-07-14', 55030, 'Yearly service');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours)
VALUES (14, 2, 'Periodic maintenance', 'Engine', 1.00);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (14, 7, 1), (14, 13, 4), (14, 9, 1);
CALL zz_seed_complete(14, '2026-07-14 14:00:00', '2026-07-14 14:05:00', 'Cash', '2026-07-14 14:30:00');
-- Order 13 is invoiced now, after order 14's earlier-dated invoice
CALL zz_seed_finish(13, '2026-07-15 12:00:00', '2026-07-22 09:30:00', 'Bank Transfer', '2026-07-22 10:00:00');

-- Order 15 - rental car, suspension noise (labor only)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (15, 19, 8, 'Repair', '2026-07-18 09:00:00', '2026-07-19', 31100, 'Knocking noise from the front suspension');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate) VALUES
    (15, 8, 'Suspension inspection',        'Suspension', 0.50, 10),
    (15, 8, 'Stabilizer link replacement',  'Suspension', 1.50, 10);
CALL zz_seed_complete(15, '2026-07-19 11:00:00', '2026-07-19 11:30:00', 'Bank Transfer', '2026-07-19 12:00:00');

-- Order 16 - starter motor
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (16, 6, 4, 'Repair', '2026-07-23 13:00:00', '2026-07-24', 87650, 'Starter clicks, engine does not crank');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours)
VALUES (16, 4, 'Starter motor replacement', 'Electrical', 1.50);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (16, 24, 1);
CALL zz_seed_complete(16, '2026-07-24 15:00:00', '2026-07-24 15:10:00', 'Credit Card', '2026-07-24 15:30:00');

-- Order 17 - second visit of courier van 12, overheating
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (17, 12, 1, 'Repair', '2026-07-28 08:30:00', '2026-07-29', 41980, 'Coolant loss and overheating');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate) VALUES
    (17, 1, 'Cooling system pressure test', 'Engine', 0.80, 10),
    (17, 1, 'Water pump replacement',       'Engine', 3.00, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (17, 16, 5);
CALL zz_seed_complete(17, '2026-07-29 17:00:00', '2026-07-29 17:30:00', 'Bank Transfer', '2026-07-29 18:00:00');

-- Order 18 - distribution van, rear brakes
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (18, 23, 7, 'Repair', '2026-08-03 08:00:00', '2026-08-04', 98000, 'Grinding noise when braking');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate)
VALUES (18, 7, 'Rear brake disc and pad replacement', 'Suspension', 2.00, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (18, 4, 1), (18, 2, 1), (18, 15, 1);
CALL zz_seed_complete(18, '2026-08-04 12:00:00', '2026-08-04 12:30:00', 'Bank Transfer', '2026-08-04 13:00:00');

-- Order 19 - cancelled after diagnosis, the bulb goes back to stock (BR-07)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (19, 7, 3, 'Repair', '2026-08-06 11:00:00', '2026-08-06', 18750, 'Dashboard lights flicker');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours)
VALUES (19, 3, 'Electrical diagnosis', 'Electrical', 1.00);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (19, 22, 1);
CALL zz_seed_advance(19, 'In Progress');
UPDATE ServiceOrder SET status = 'Cancelled', customer_complaint = 'Dashboard lights flicker (customer took the car to the dealer under warranty)'
 WHERE order_id = 19;

-- Order 20 - electric car, yearly inspection
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (20, 10, 4, 'Periodic Maintenance', '2026-08-11 10:00:00', '2026-08-11', 12400, 'Yearly inspection');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours) VALUES
    (20, 4, 'High-voltage system check',   'Electrical', 1.00),
    (20, 8, 'Tyre and suspension check',   'Suspension', 0.50);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (20, 9, 1), (20, 17, 1), (20, 28, 1);
CALL zz_seed_complete(20, '2026-08-11 15:00:00', '2026-08-11 15:05:00', 'Credit Card', '2026-08-11 15:30:00');

-- Order 21 - Damage Repair, rental car front collision
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint, insurance_company, insurance_claim_no)
VALUES (21, 20, 5, 'Damage Repair', '2026-08-14 09:30:00', '2026-08-20', 27650, 'Front collision, bumper, headlight and fender', 'Çınar Sigorta', 'CNR-2026-55021');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate) VALUES
    (21, 5, 'Front bumper replacement',   'Bodywork', 2.50, 10),
    (21, 6, 'Front fender replacement',   'Bodywork', 3.00, 10),
    (21, 5, 'Headlight unit replacement', 'Bodywork', 1.00, 10),
    (21, 5, 'Paint and finish',           'Bodywork', 5.00, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (21, 26, 1), (21, 29, 1), (21, 27, 1);
-- Ready now; invoiced after order 22 (D24: invoices in date order)
CALL zz_seed_advance(21, 'Ready');

-- Order 22 - courier van service
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (22, 15, 2, 'Periodic Maintenance', '2026-08-18 08:30:00', '2026-08-18', 60200, '60,000 km service');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate)
VALUES (22, 2, 'Periodic maintenance', 'Engine', 1.50, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (22, 11, 1), (22, 14, 6), (22, 12, 1), (22, 10, 1);
CALL zz_seed_complete(22, '2026-08-18 16:00:00', '2026-08-18 16:30:00', 'Bank Transfer', '2026-08-18 17:00:00');
-- Order 21 is invoiced now, after order 22's earlier-dated invoice
CALL zz_seed_finish(21, '2026-08-20 16:00:00', '2026-08-28 10:00:00', 'Bank Transfer', '2026-08-28 11:00:00');

-- Order 23 - misfire
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (23, 8, 1, 'Repair', '2026-08-25 09:00:00', '2026-08-26', 143200, 'Misfire at idle');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours) VALUES
    (23, 1, 'Engine diagnosis',         'Engine', 1.00),
    (23, 1, 'Spark plug replacement',   'Engine', 0.80);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (23, 21, 4);
CALL zz_seed_complete(23, '2026-08-26 11:00:00', '2026-08-26 11:10:00', 'Cash', '2026-08-26 11:30:00');

-- 1 September 2026: new labor rate and a supplier price change. Earlier lines
-- keep their snapshots (applied_hourly_rate 600.00, unit_sold_price 290.00).
UPDATE Technician SET hourly_rate = 650.00 WHERE technician_id = 1;
UPDATE SparePart  SET unit_price  = 320.00 WHERE part_id = 13;

-- Order 24 - second visit of vehicle 3
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (24, 3, 2, 'Periodic Maintenance', '2026-09-02 10:00:00', '2026-09-02', 70120, '70,000 km service');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours)
VALUES (24, 2, 'Periodic maintenance', 'Engine', 1.00);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (24, 7, 1), (24, 13, 4), (24, 8, 1);
CALL zz_seed_complete(24, '2026-09-02 15:00:00', '2026-09-02 15:10:00', 'Credit Card', '2026-09-02 15:30:00');

-- Order 25 - courier van battery
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (25, 16, 3, 'Repair', '2026-09-08 08:00:00', '2026-09-08', 35500, 'Van does not start');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate)
VALUES (25, 3, 'Battery replacement', 'Electrical', 0.50, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (25, 20, 1);
CALL zz_seed_complete(25, '2026-09-08 11:00:00', '2026-09-08 11:30:00', 'Bank Transfer', '2026-09-08 12:00:00');

-- Order 26 - distribution van service (new rate 650 for technician 1)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (26, 24, 1, 'Periodic Maintenance', '2026-09-12 08:00:00', '2026-09-12', 150200, '150,000 km service');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate)
VALUES (26, 1, 'Periodic maintenance', 'Engine', 2.00, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (26, 11, 1), (26, 14, 7), (26, 12, 1), (26, 10, 1);
CALL zz_seed_complete(26, '2026-09-12 16:00:00', '2026-09-12 16:30:00', 'Bank Transfer', '2026-09-12 17:00:00');

-- Order 27 - alignment (labor only)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (27, 11, 8, 'Repair', '2026-09-17 14:00:00', '2026-09-18', 76300, 'Car pulls to the left');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours) VALUES
    (27, 8, 'Wheel alignment',          'Suspension', 1.00),
    (27, 8, 'Tie rod end replacement',  'Suspension', 1.20);
CALL zz_seed_complete(27, '2026-09-18 12:00:00', '2026-09-18 12:10:00', 'Cash', '2026-09-18 12:30:00');

-- Order 28 - second visit of rental car 17
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (28, 17, 2, 'Repair', '2026-09-22 09:00:00', '2026-09-23', 29800, 'Engine check light, rough running');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate) VALUES
    (28, 2, 'Engine diagnosis',          'Engine', 1.00, 10),
    (28, 2, 'Ignition coil replacement', 'Engine', 0.80, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (28, 21, 4);
CALL zz_seed_complete(28, '2026-09-23 14:00:00', '2026-09-23 14:30:00', 'Bank Transfer', '2026-09-23 15:00:00');

-- Order 29 - Damage Repair, kerb strike (second visit of vehicle 2)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint, insurance_company, insurance_claim_no)
VALUES (29, 2, 7, 'Damage Repair', '2026-09-29 10:00:00', '2026-10-03', 104300, 'Hit a kerb, front suspension and bumper damage', 'Pusula Sigorta', 'PSL-2026-009871');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours) VALUES
    (29, 8, 'Lower control arm replacement', 'Suspension', 2.00),
    (29, 5, 'Front bumper repair and paint', 'Bodywork',   3.00);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (29, 17, 1);
-- Ready now; invoiced after order 30 (D24: invoices in date order)
CALL zz_seed_advance(29, 'Ready');

-- Order 30 - second visit of courier van 13
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (30, 13, 1, 'Periodic Maintenance', '2026-10-02 08:30:00', '2026-10-02', 63400, '60,000 km service');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate)
VALUES (30, 1, 'Periodic maintenance', 'Engine', 1.50, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (30, 11, 1), (30, 14, 6), (30, 12, 1);
CALL zz_seed_complete(30, '2026-10-02 16:00:00', '2026-10-02 16:30:00', 'Bank Transfer', '2026-10-02 17:00:00');
-- Order 29 is invoiced now, after order 30's earlier-dated invoice
CALL zz_seed_finish(29, '2026-10-03 12:00:00', '2026-10-09 10:00:00', 'Bank Transfer', '2026-10-09 10:30:00');

-- Order 31 - rental car, power windows (labor only)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (31, 21, 4, 'Repair', '2026-10-07 09:00:00', '2026-10-08', 19800, 'Power windows not working');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate)
VALUES (31, 4, 'Window regulator circuit repair', 'Electrical', 1.50, 10);
CALL zz_seed_complete(31, '2026-10-08 11:00:00', '2026-10-08 11:30:00', 'Bank Transfer', '2026-10-08 12:00:00');

-- Order 32 - second visit of distribution van 22
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (32, 22, 7, 'Repair', '2026-10-13 08:00:00', '2026-10-14', 124900, 'Brake vibration at high speed');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate)
VALUES (32, 7, 'Front brake disc and pad replacement', 'Suspension', 2.50, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (32, 3, 1), (32, 1, 1), (32, 15, 2);
CALL zz_seed_complete(32, '2026-10-14 14:00:00', '2026-10-14 14:30:00', 'Bank Transfer', '2026-10-14 15:00:00');

-- Order 33 - second visit of vehicle 5
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (33, 5, 2, 'Periodic Maintenance', '2026-10-20 10:00:00', '2026-10-20', 30100, '30,000 km service');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours)
VALUES (33, 2, 'Periodic maintenance', 'Engine', 1.00);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (33, 7, 1), (33, 13, 4), (33, 9, 1);
CALL zz_seed_complete(33, '2026-10-20 14:00:00', '2026-10-20 14:05:00', 'Credit Card', '2026-10-20 14:30:00');

-- Order 34 - appointment cancelled by the customer before any work
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (34, 6, 3, 'Repair', '2026-10-27 11:00:00', '2026-10-28', 93400, 'Intermittent electrical fault');
UPDATE ServiceOrder SET status = 'Cancelled' WHERE order_id = 34;

-- -----------------------------------------------------------------------------
-- Open work (today = 2026-11-19)
-- -----------------------------------------------------------------------------

-- Order 35 - Ready, invoice issued, fleet pays monthly (unpaid)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (35, 14, 1, 'Repair', '2026-11-04 08:30:00', '2026-11-05', 71200, 'Turbo whistle and power loss');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate) VALUES
    (35, 1, 'Turbo inspection',              'Engine', 1.00, 10),
    (35, 1, 'Intercooler hose replacement',  'Engine', 1.50, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (35, 12, 1);
CALL zz_seed_advance(35, 'Ready');
CALL zz_seed_invoice(35, '2026-11-05 17:00:00');

-- Order 36 - Ready, invoice issued, waiting for the customer (unpaid)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (36, 9, 4, 'Repair', '2026-11-10 09:00:00', '2026-11-11', 14900, 'Reversing camera not working');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours)
VALUES (36, 4, 'Camera wiring repair', 'Electrical', 1.50);
CALL zz_seed_advance(36, 'Ready');
CALL zz_seed_invoice(36, '2026-11-11 16:00:00');

-- Order 37 - Damage Repair in Testing, past its estimated date
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint, insurance_company, insurance_claim_no)
VALUES (37, 25, 5, 'Damage Repair', '2026-11-12 08:00:00', '2026-11-14', 88800, 'Side swipe, sliding door and mirror', 'Martı Sigorta', 'MRT-26-131902');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate)
VALUES (37, 5, 'Sliding door panel repair', 'Bodywork', 4.00, 10);
INSERT INTO OrderPartUsage (order_id, part_id, quantity_used) VALUES (37, 25, 1), (37, 30, 1);
CALL zz_seed_advance(37, 'Testing');

-- Order 38 - In Progress, past its estimated date
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (38, 18, 8, 'Repair', '2026-11-14 10:00:00', '2026-11-15', 35600, 'Rear suspension noise');
INSERT INTO OrderLabor (order_id, technician_id, operation_name, operation_category, duration_hours, discount_rate)
VALUES (38, 8, 'Rear shock absorber replacement', 'Suspension', 2.00, 10);
CALL zz_seed_advance(38, 'In Progress');

-- Order 39 - Pending (third visit of vehicle 1)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (39, 1, 7, 'Repair', '2026-11-17 09:00:00', '2026-11-20', 61800, 'Brake warning light on the dashboard');

-- Order 40 - Pending (third visit of courier van 12)
INSERT INTO ServiceOrder (order_id, vehicle_id, lead_technician_id, order_type, check_in_at, estimated_delivery_date, intake_mileage, customer_complaint)
VALUES (40, 12, 2, 'Periodic Maintenance', '2026-11-18 08:30:00', '2026-11-19', 54320, 'Scheduled 50,000 km service');

-- -----------------------------------------------------------------------------
-- 7. Technician 6 left the company in November (no open orders, D6 allows it)
-- -----------------------------------------------------------------------------
UPDATE Technician SET is_active = FALSE WHERE technician_id = 6;

-- -----------------------------------------------------------------------------
-- 8. Remove the helper procedures
-- -----------------------------------------------------------------------------
DROP PROCEDURE IF EXISTS zz_seed_complete;
DROP PROCEDURE IF EXISTS zz_seed_finish;
DROP PROCEDURE IF EXISTS zz_seed_deliver;
DROP PROCEDURE IF EXISTS zz_seed_pay;
DROP PROCEDURE IF EXISTS zz_seed_invoice;
DROP PROCEDURE IF EXISTS zz_seed_advance;
