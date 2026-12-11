-- =============================================================================
-- PitStop: Smart Workshop and Fleet Maintenance System
-- 01_schema_ddl.sql  (MySQL 8.0, InnoDB)
--
-- Source: docs/Squad_12_Assigment1.pdf, Part 2 (sections 2.3 and 2.5)
-- Plan:   docs/PLAN.md
--
-- Part 1: tables, CHECK constraints, foreign keys, indexes   (Phase 1)
-- Part 2: triggers                                            (Phase 2)
-- Part 3: views                                               (Phase 3; D23-D25 audit and masking views)
--
-- The script is re-runnable: it drops every PitStop object first.
-- =============================================================================

USE pitstop;

-- -----------------------------------------------------------------------------
-- Reset (children before parents, views and routines first)
-- Dropping a table also drops its triggers.
-- -----------------------------------------------------------------------------
SET FOREIGN_KEY_CHECKS = 0;
DROP VIEW  IF EXISTS v_invoice_summary, v_technician_workload, v_vehicle_mileage, v_critical_stock,
                     v_invoice_numbering_audit, v_customer_masked;
DROP PROCEDURE IF EXISTS sp_assert_order_editable;
DROP TABLE IF EXISTS InvoiceSequence, Invoice, OrderPartUsage, OrderLabor, ServiceOrder, Vehicle, SparePart, Technician, Customer;
SET FOREIGN_KEY_CHECKS = 1;

-- =============================================================================
-- PART 1: TABLES
-- Creation order follows FK dependencies (PLAN.md section 2).
-- =============================================================================

-- 1. Customer: individual owners and corporate fleets (BR-08 via customer_type)
CREATE TABLE Customer (
    customer_id            INT                          NOT NULL AUTO_INCREMENT,
    customer_type          ENUM('Individual','Fleet')   NOT NULL DEFAULT 'Individual',
    first_name             VARCHAR(50)                  NOT NULL,
    last_name              VARCHAR(50)                  NOT NULL,
    company_name           VARCHAR(120)                 NULL,
    -- D15: 20 characters so formatted input ('+90 (555) 900 00 01') fits before
    -- trg_customer_bi normalizes it; chk_customer_phone checks the stored 11 digits
    phone_number           VARCHAR(20)                  NOT NULL,
    email                  VARCHAR(100)                 NULL,
    national_id_or_tax_no  VARCHAR(11)                  NOT NULL,
    created_at             TIMESTAMP                    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_customer PRIMARY KEY (customer_id),
    CONSTRAINT uq_customer_phone       UNIQUE (phone_number),
    CONSTRAINT uq_customer_email       UNIQUE (email),
    CONSTRAINT uq_customer_national_id UNIQUE (national_id_or_tax_no),
    -- Fleet customers must have a company name
    CONSTRAINT chk_customer_fleet_company CHECK (customer_type <> 'Fleet' OR company_name IS NOT NULL),
    -- D13: names contain a non-whitespace character (TAB/newline only counts as blank);
    --      company name is NULL or not blank in the same sense
    CONSTRAINT chk_customer_first_name   CHECK (REGEXP_LIKE(first_name, '[^[:space:]]')),
    CONSTRAINT chk_customer_last_name    CHECK (REGEXP_LIKE(last_name, '[^[:space:]]')),
    CONSTRAINT chk_customer_company_name CHECK (company_name IS NULL OR REGEXP_LIKE(company_name, '[^[:space:]]')),
    -- D15: phone stored as 0 + 10 digits (trg_customer_bi / _bu normalize it first)
    CONSTRAINT chk_customer_phone        CHECK (REGEXP_LIKE(phone_number, '^0[0-9]{10}$')),
    -- D16: 11-digit national ID (TCKN) or 10-digit tax number (VKN)
    CONSTRAINT chk_customer_national_id  CHECK (REGEXP_LIKE(national_id_or_tax_no, '^[0-9]{10,11}$')),
    -- D17: simple e-mail shape (local@domain.tld), or no e-mail
    CONSTRAINT chk_customer_email        CHECK (email IS NULL OR REGEXP_LIKE(email, '^[^@ ]+@[^@ ]+[.][^@ ]+$'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 2. Technician: workshop mechanics (BR-02 lead role, BR-09 specialty)
CREATE TABLE Technician (
    technician_id  INT                                                 NOT NULL AUTO_INCREMENT,
    first_name     VARCHAR(50)                                         NOT NULL,
    last_name      VARCHAR(50)                                         NOT NULL,
    specialty      ENUM('Engine','Electrical','Bodywork','Suspension') NOT NULL,
    hourly_rate    DECIMAL(8,2)                                        NOT NULL,
    hire_date      DATE                                                NOT NULL,
    is_active      BOOLEAN                                             NOT NULL DEFAULT TRUE,
    CONSTRAINT pk_technician PRIMARY KEY (technician_id),
    -- Positive labor rate
    CONSTRAINT chk_technician_hourly_rate CHECK (hourly_rate > 0),
    -- D13: names are not blank (must contain a non-whitespace character; TAB or newline only is blank)
    CONSTRAINT chk_technician_first_name  CHECK (REGEXP_LIKE(first_name, '[^[:space:]]')),
    CONSTRAINT chk_technician_last_name   CHECK (REGEXP_LIKE(last_name, '[^[:space:]]'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 3. SparePart: parts catalog with current stock (BR-01, BR-05, BR-07)
CREATE TABLE SparePart (
    part_id                   INT                                                   NOT NULL AUTO_INCREMENT,
    part_code                 VARCHAR(20)                                           NOT NULL,
    part_name                 VARCHAR(100)                                          NOT NULL,
    category                  ENUM('Brake','Filter','Fluid','Electrical','Body')    NOT NULL,
    unit_price                DECIMAL(10,2)                                         NOT NULL,
    stock_quantity            INT                                                   NOT NULL DEFAULT 0,
    critical_stock_threshold  INT                                                   NOT NULL DEFAULT 5,
    CONSTRAINT pk_sparepart PRIMARY KEY (part_id),
    CONSTRAINT uq_sparepart_code UNIQUE (part_code),
    -- No negative prices or stock (stock check backs BR-01)
    CONSTRAINT chk_sparepart_unit_price CHECK (unit_price >= 0),
    CONSTRAINT chk_sparepart_stock      CHECK (stock_quantity >= 0),
    CONSTRAINT chk_sparepart_threshold  CHECK (critical_stock_threshold >= 0),
    -- D13: part name is not blank
    CONSTRAINT chk_sparepart_part_name  CHECK (REGEXP_LIKE(part_name, '[^[:space:]]'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 4. Vehicle: one customer (especially a fleet) owns many vehicles
CREATE TABLE Vehicle (
    vehicle_id    INT                                                  NOT NULL AUTO_INCREMENT,
    customer_id   INT                                                  NOT NULL,
    plate_number  VARCHAR(10)                                          NOT NULL,
    vin_number    CHAR(17)                                             NOT NULL,
    brand         VARCHAR(40)                                          NOT NULL,
    model         VARCHAR(40)                                          NOT NULL,
    model_year    SMALLINT                                             NOT NULL,
    fuel_type     ENUM('Gasoline','Diesel','LPG','Hybrid','Electric')  NOT NULL,
    CONSTRAINT pk_vehicle PRIMARY KEY (vehicle_id),
    CONSTRAINT uq_vehicle_plate UNIQUE (plate_number),
    CONSTRAINT uq_vehicle_vin   UNIQUE (vin_number),
    -- Valid VIN length
    CONSTRAINT chk_vehicle_vin_length CHECK (CHAR_LENGTH(vin_number) = 17),
    -- D18: VIN is 17 upper-case letters or digits ('c' = case-sensitive match;
    -- I, O and Q are not excluded)
    CONSTRAINT chk_vehicle_vin_format CHECK (REGEXP_LIKE(vin_number, '^[A-Z0-9]{17}$', 'c')),
    -- D14: normalized Turkish plate: province 01-81, 1-3 letters, 2-4 digits
    -- (trg_vehicle_bi / _bu normalize the plate first, D9)
    CONSTRAINT chk_vehicle_plate CHECK (
        REGEXP_LIKE(plate_number, '^(0[1-9]|[1-7][0-9]|8[01])[A-Z]{1,3}[0-9]{2,4}$', 'c')),
    -- D13: brand and model are not blank
    CONSTRAINT chk_vehicle_brand CHECK (REGEXP_LIKE(brand, '[^[:space:]]')),
    CONSTRAINT chk_vehicle_model CHECK (REGEXP_LIKE(model, '[^[:space:]]')),
    -- Realistic model year (fixed upper bound, see D11)
    CONSTRAINT chk_vehicle_model_year CHECK (model_year BETWEEN 1980 AND 2027),
    CONSTRAINT fk_vehicle_customer FOREIGN KEY (customer_id)
        REFERENCES Customer (customer_id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 5. ServiceOrder: one workshop visit, the BR-03 state machine
CREATE TABLE ServiceOrder (
    order_id                 INT                                                          NOT NULL AUTO_INCREMENT,
    vehicle_id               INT                                                          NOT NULL,
    lead_technician_id       INT                                                          NOT NULL,
    order_type               ENUM('Periodic Maintenance','Repair','Damage Repair')        NOT NULL,
    check_in_at              TIMESTAMP                                                    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    estimated_delivery_date  DATE                                                         NOT NULL,
    delivered_at             TIMESTAMP                                                    NULL DEFAULT NULL,
    intake_mileage           INT                                                          NOT NULL,
    customer_complaint       TEXT                                                         NULL,
    insurance_company        VARCHAR(80)                                                  NULL,
    insurance_claim_no       VARCHAR(30)                                                  NULL,
    status                   ENUM('Pending','In Progress','Testing','Ready','Delivered','Cancelled')
                                                                                          NOT NULL DEFAULT 'Pending',
    CONSTRAINT pk_serviceorder PRIMARY KEY (order_id),
    -- BR-13: estimated delivery not before the check-in date; D19: and at most 365 days after it
    CONSTRAINT chk_serviceorder_est_delivery CHECK (
        estimated_delivery_date BETWEEN DATE(check_in_at) AND DATE(check_in_at) + INTERVAL 365 DAY),
    -- Valid odometer; D21: upper bound 2,000,000 km
    CONSTRAINT chk_serviceorder_mileage CHECK (intake_mileage BETWEEN 0 AND 2000000),
    -- BR-10: Damage Repair records insurer and claim number.
    -- D12: both fields are NULL or contain a non-whitespace character, so '', '  ' or a TAB cannot satisfy BR-10.
    CONSTRAINT chk_serviceorder_insurance CHECK (
            (insurance_company  IS NULL OR REGEXP_LIKE(insurance_company, '[^[:space:]]'))
        AND (insurance_claim_no IS NULL OR REGEXP_LIKE(insurance_claim_no, '[^[:space:]]'))
        AND (order_type <> 'Damage Repair'
             OR (insurance_company IS NOT NULL AND insurance_claim_no IS NOT NULL))),
    -- Delivery time is recorded
    CONSTRAINT chk_serviceorder_delivered_at CHECK (status <> 'Delivered' OR delivered_at IS NOT NULL),
    -- D19: a vehicle cannot leave before it arrived
    CONSTRAINT chk_serviceorder_delivered_after_checkin CHECK (
        delivered_at IS NULL OR delivered_at >= check_in_at),
    CONSTRAINT fk_serviceorder_vehicle FOREIGN KEY (vehicle_id)
        REFERENCES Vehicle (vehicle_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_serviceorder_technician FOREIGN KEY (lead_technician_id)
        REFERENCES Technician (technician_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    -- Extra indexes for the status-based trigger lookups (BR-02, BR-14, BR-04)
    INDEX ix_serviceorder_status (status),
    INDEX ix_serviceorder_vehicle_status (vehicle_id, status),
    INDEX ix_serviceorder_lead_status (lead_technician_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 6. OrderLabor: labor lines of an order (BR-08 cap, BR-09 skill match)
CREATE TABLE OrderLabor (
    labor_id             INT                                                 NOT NULL AUTO_INCREMENT,
    order_id             INT                                                 NOT NULL,
    technician_id        INT                                                 NOT NULL,
    operation_name       VARCHAR(100)                                        NOT NULL,
    operation_category   ENUM('Engine','Electrical','Bodywork','Suspension') NOT NULL,
    duration_hours       DECIMAL(4,2)                                        NOT NULL,
    applied_hourly_rate  DECIMAL(8,2)                                        NOT NULL,
    discount_rate        DECIMAL(4,2)                                        NOT NULL DEFAULT 0,
    CONSTRAINT pk_orderlabor PRIMARY KEY (labor_id),
    -- Realistic labor time
    CONSTRAINT chk_orderlabor_duration CHECK (duration_hours > 0 AND duration_hours <= 24),
    -- Positive historical rate
    CONSTRAINT chk_orderlabor_hourly_rate CHECK (applied_hourly_rate > 0),
    -- BR-08: discount cap
    CONSTRAINT chk_orderlabor_discount CHECK (discount_rate BETWEEN 0 AND 20),
    CONSTRAINT fk_orderlabor_serviceorder FOREIGN KEY (order_id)
        REFERENCES ServiceOrder (order_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_orderlabor_technician FOREIGN KEY (technician_id)
        REFERENCES Technician (technician_id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 7. OrderPartUsage: junction between ServiceOrder and SparePart (BR-05)
CREATE TABLE OrderPartUsage (
    usage_id         INT            NOT NULL AUTO_INCREMENT,
    order_id         INT            NOT NULL,
    part_id          INT            NOT NULL,
    quantity_used    INT            NOT NULL,
    unit_sold_price  DECIMAL(10,2)  NOT NULL,
    CONSTRAINT pk_orderpartusage PRIMARY KEY (usage_id),
    -- Same part is listed once per order
    CONSTRAINT uq_orderpartusage_order_part UNIQUE (order_id, part_id),
    -- Valid usage line
    CONSTRAINT chk_orderpartusage_quantity CHECK (quantity_used > 0),
    CONSTRAINT chk_orderpartusage_price    CHECK (unit_sold_price >= 0),
    CONSTRAINT fk_orderpartusage_serviceorder FOREIGN KEY (order_id)
        REFERENCES ServiceOrder (order_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_orderpartusage_sparepart FOREIGN KEY (part_id)
        REFERENCES SparePart (part_id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 8. Invoice: legal billing document, totals come from v_invoice_summary (BR-12)
CREATE TABLE Invoice (
    invoice_id      INT                                      NOT NULL AUTO_INCREMENT,
    order_id        INT                                      NOT NULL,
    -- D23: filled by trg_invoice_bi from InvoiceSequence (PS + year + 6 digits)
    invoice_number  VARCHAR(20)                              NOT NULL,
    issued_at       TIMESTAMP                                NOT NULL DEFAULT CURRENT_TIMESTAMP,
    tax_rate        DECIMAL(5,2)                             NOT NULL DEFAULT 20.00,
    payment_method  ENUM('Cash','Credit Card','Bank Transfer') NULL DEFAULT NULL,
    payment_status  ENUM('Pending','Paid')                   NOT NULL DEFAULT 'Pending',
    paid_at         TIMESTAMP                                NULL DEFAULT NULL,
    CONSTRAINT pk_invoice PRIMARY KEY (invoice_id),
    -- One invoice per order (1 : 0..1)
    CONSTRAINT uq_invoice_order  UNIQUE (order_id),
    CONSTRAINT uq_invoice_number UNIQUE (invoice_number),
    -- Valid VAT rate; D22: only the Turkish VAT rates 0, 1, 10 and 20
    CONSTRAINT chk_invoice_tax_rate CHECK (tax_rate IN (0, 1, 10, 20)),
    -- A paid invoice records when and how (second line of defense behind D10 trigger)
    CONSTRAINT chk_invoice_paid_details CHECK (
        payment_status <> 'Paid' OR (paid_at IS NOT NULL AND payment_method IS NOT NULL)),
    -- D19: an invoice cannot be paid before it was issued
    CONSTRAINT chk_invoice_paid_after_issued CHECK (paid_at IS NULL OR paid_at >= issued_at),
    CONSTRAINT fk_invoice_serviceorder FOREIGN KEY (order_id)
        REFERENCES ServiceOrder (order_id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 9. InvoiceSequence: D23 gap-free invoice numbers, one counter per calendar year.
-- last_no is the last number issued in seq_year. Only trg_invoice_bi writes it,
-- in the same transaction as the invoice, so a failed or rolled-back invoice
-- does not use up a number.
CREATE TABLE InvoiceSequence (
    seq_year  SMALLINT  NOT NULL,
    last_no   INT       NOT NULL,
    CONSTRAINT pk_invoicesequence PRIMARY KEY (seq_year),
    CONSTRAINT chk_invoicesequence_last_no CHECK (last_no >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =============================================================================
-- PART 2: TRIGGERS  (Phase 2, PLAN.md section 5)
-- Every business-rule error uses SQLSTATE 45000 and a message that starts
-- with the rule code (BR-xx or Dx).
-- Naming: trg_<table>_<bi|ai|bu|au|bd|ad>, one trigger per table and event.
-- =============================================================================

DELIMITER $$

-- -----------------------------------------------------------------------------
-- Helper: editable(order_id)  (BR-11 + D8)
-- Lines may change only while the order is Pending, In Progress, Testing or
-- Ready and has no invoice. A missing order is left to the foreign key check.
-- -----------------------------------------------------------------------------
CREATE PROCEDURE sp_assert_order_editable(IN p_order_id INT)
    READS SQL DATA
BEGIN
    DECLARE v_status VARCHAR(20);
    SET v_status = (SELECT status FROM ServiceOrder WHERE order_id = p_order_id);
    IF v_status IS NOT NULL AND (
           v_status NOT IN ('Pending','In Progress','Testing','Ready')
           OR EXISTS (SELECT 1 FROM Invoice WHERE order_id = p_order_id)) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-11: lines of an invoiced, delivered or cancelled order are locked';
    END IF;
END$$

-- -----------------------------------------------------------------------------
-- Customer
-- -----------------------------------------------------------------------------

-- D15: store phone numbers as 0 + 10 digits so that '0555 900 00 01',
-- '05559000001' and '+90 555 900 0001' are one number for uq_customer_phone.
-- Every non-digit is removed; a 12-digit number starting with the country
-- code 90 becomes 0 + the last 10 digits. chk_customer_phone checks the result.
CREATE TRIGGER trg_customer_bi BEFORE INSERT ON Customer
FOR EACH ROW
BEGIN
    DECLARE v_phone VARCHAR(20);
    SET v_phone = REGEXP_REPLACE(NEW.phone_number, '[^0-9]', '');
    IF CHAR_LENGTH(v_phone) = 12 AND LEFT(v_phone, 2) = '90' THEN
        SET v_phone = CONCAT('0', SUBSTRING(v_phone, 3));
    END IF;
    SET NEW.phone_number = v_phone;
END$$

CREATE TRIGGER trg_customer_bu BEFORE UPDATE ON Customer
FOR EACH ROW
BEGIN
    DECLARE v_phone VARCHAR(20);
    SET v_phone = REGEXP_REPLACE(NEW.phone_number, '[^0-9]', '');
    IF CHAR_LENGTH(v_phone) = 12 AND LEFT(v_phone, 2) = '90' THEN
        SET v_phone = CONCAT('0', SUBSTRING(v_phone, 3));
    END IF;
    SET NEW.phone_number = v_phone;
END$$

-- -----------------------------------------------------------------------------
-- Technician
-- -----------------------------------------------------------------------------

-- D6: a technician who leads active orders (BR-02 sense) cannot be deactivated
CREATE TRIGGER trg_technician_bu BEFORE UPDATE ON Technician
FOR EACH ROW
BEGIN
    IF OLD.is_active = TRUE AND NEW.is_active = FALSE AND EXISTS (
           SELECT 1 FROM ServiceOrder
           WHERE lead_technician_id = OLD.technician_id
             AND status IN ('Pending','In Progress','Testing')) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'D6: reassign the technician''s active orders first';
    END IF;
END$$

-- -----------------------------------------------------------------------------
-- Vehicle
-- -----------------------------------------------------------------------------

-- D9 (extended by D14): store plates in upper case with every character that
-- is not a letter or a digit removed (spaces, TAB, '-', '.', ...).
-- chk_vehicle_plate then checks the format of the normalized plate.
CREATE TRIGGER trg_vehicle_bi BEFORE INSERT ON Vehicle
FOR EACH ROW
BEGIN
    SET NEW.plate_number = UPPER(REGEXP_REPLACE(NEW.plate_number, '[^[:alnum:]]', ''));
END$$

CREATE TRIGGER trg_vehicle_bu BEFORE UPDATE ON Vehicle
FOR EACH ROW
BEGIN
    SET NEW.plate_number = UPPER(REGEXP_REPLACE(NEW.plate_number, '[^[:alnum:]]', ''));
END$$

-- -----------------------------------------------------------------------------
-- ServiceOrder
-- -----------------------------------------------------------------------------

-- Order of checks: BR-03 (initial state), D20, D6, BR-02, BR-14, BR-04
CREATE TRIGGER trg_serviceorder_bi BEFORE INSERT ON ServiceOrder
FOR EACH ROW
BEGIN
    DECLARE v_lead_active  BOOLEAN;
    DECLARE v_lead_count   INT;
    DECLARE v_max_mileage  INT;

    -- BR-03: every order starts as Pending and undelivered
    IF NEW.status <> 'Pending' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-03: new orders must start as Pending';
    END IF;
    IF NEW.delivered_at IS NOT NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-03: a new order cannot have a delivery time';
    END IF;

    -- D20: no check-in in the future (1 hour tolerance for clock skew).
    -- A CHECK cannot use NOW(). Past times stay allowed (late data entry).
    -- check_in_at is immutable afterwards (BR-03), so no update check is needed.
    IF NEW.check_in_at > NOW() + INTERVAL 1 HOUR THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'D20: check-in time cannot be in the future';
    END IF;

    -- D6: the lead technician must be active
    SET v_lead_active = (SELECT is_active FROM Technician
                         WHERE technician_id = NEW.lead_technician_id);
    IF v_lead_active = FALSE THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'D6: an inactive technician cannot lead an order';
    END IF;

    -- BR-02: at most 2 active (Pending, In Progress, Testing) orders per lead
    SET v_lead_count = (SELECT COUNT(*) FROM ServiceOrder
                        WHERE lead_technician_id = NEW.lead_technician_id
                          AND status IN ('Pending','In Progress','Testing'));
    IF v_lead_count >= 2 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-02: technician already leads 2 active orders';
    END IF;

    -- BR-14: one active (not Delivered, not Cancelled) order per vehicle
    IF EXISTS (SELECT 1 FROM ServiceOrder
               WHERE vehicle_id = NEW.vehicle_id
                 AND status NOT IN ('Delivered','Cancelled')) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-14: vehicle already has an active order';
    END IF;

    -- BR-04: mileage not lower than the highest non-cancelled reading (D5)
    SET v_max_mileage = (SELECT MAX(intake_mileage) FROM ServiceOrder
                         WHERE vehicle_id = NEW.vehicle_id
                           AND status <> 'Cancelled');
    IF v_max_mileage IS NOT NULL AND NEW.intake_mileage < v_max_mileage THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-04: intake mileage is lower than the last recorded mileage';
    END IF;
END$$

-- Order of checks: BR-03 (immutable, closed, transitions), D4, D6, BR-02, BR-04
CREATE TRIGGER trg_serviceorder_bu BEFORE UPDATE ON ServiceOrder
FOR EACH ROW
BEGIN
    DECLARE v_lead_active     BOOLEAN;
    DECLARE v_lead_count      INT;
    DECLARE v_max_mileage     INT;
    DECLARE v_payment_status  VARCHAR(10);

    -- BR-03: vehicle and check-in time never change
    IF NOT (NEW.vehicle_id <=> OLD.vehicle_id)
       OR NOT (NEW.check_in_at <=> OLD.check_in_at) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-03: vehicle and check-in time are immutable';
    END IF;

    -- BR-03: Delivered and Cancelled orders are frozen (any column change)
    IF OLD.status IN ('Delivered','Cancelled') AND NOT (
           NEW.order_id                          <=> OLD.order_id
       AND NEW.lead_technician_id                <=> OLD.lead_technician_id
       AND NEW.order_type                        <=> OLD.order_type
       AND NEW.estimated_delivery_date           <=> OLD.estimated_delivery_date
       AND NEW.delivered_at                      <=> OLD.delivered_at
       AND NEW.intake_mileage                    <=> OLD.intake_mileage
       AND BINARY NEW.customer_complaint         <=> BINARY OLD.customer_complaint
       AND BINARY NEW.insurance_company          <=> BINARY OLD.insurance_company
       AND BINARY NEW.insurance_claim_no         <=> BINARY OLD.insurance_claim_no
       AND NEW.status                            <=> OLD.status) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-03: closed orders cannot be changed';
    END IF;

    -- BR-03: status transitions (PLAN.md section 4)
    IF NOT (NEW.status <=> OLD.status) THEN
        IF NOT (   (OLD.status = 'Pending'     AND NEW.status = 'In Progress')
                OR (OLD.status = 'In Progress' AND NEW.status = 'Testing')
                OR (OLD.status = 'Testing'     AND NEW.status = 'Ready')
                OR (OLD.status = 'Ready'       AND NEW.status = 'Delivered')
                OR (OLD.status IN ('Pending','In Progress','Testing','Ready')
                    AND NEW.status = 'Cancelled')) THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'BR-03: invalid status transition';
        END IF;

        IF NEW.status = 'Delivered' THEN
            SET v_payment_status = (SELECT payment_status FROM Invoice
                                    WHERE order_id = OLD.order_id);
            IF v_payment_status IS NULL OR v_payment_status <> 'Paid' THEN
                SIGNAL SQLSTATE '45000'
                    SET MESSAGE_TEXT = 'BR-03: order must be invoiced and paid before delivery';
            END IF;
            IF NEW.delivered_at IS NULL THEN
                SET NEW.delivered_at = NOW();
            END IF;
        ELSEIF NEW.status = 'Cancelled' THEN
            -- D4: an invoiced order cannot be cancelled
            IF EXISTS (SELECT 1 FROM Invoice WHERE order_id = OLD.order_id) THEN
                SIGNAL SQLSTATE '45000'
                    SET MESSAGE_TEXT = 'D4: invoiced order cannot be cancelled';
            END IF;
        END IF;
    END IF;

    -- When the lead changes: D6 on every open order (Ready included),
    -- BR-02 only while the order is active. Closed orders were rejected above.
    IF NOT (NEW.lead_technician_id <=> OLD.lead_technician_id) THEN
        SET v_lead_active = (SELECT is_active FROM Technician
                             WHERE technician_id = NEW.lead_technician_id);
        IF v_lead_active = FALSE THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'D6: an inactive technician cannot lead an order';
        END IF;
        IF NEW.status IN ('Pending','In Progress','Testing') THEN
            SET v_lead_count = (SELECT COUNT(*) FROM ServiceOrder
                                WHERE lead_technician_id = NEW.lead_technician_id
                                  AND status IN ('Pending','In Progress','Testing')
                                  AND order_id <> OLD.order_id);
            IF v_lead_count >= 2 THEN
                SIGNAL SQLSTATE '45000'
                    SET MESSAGE_TEXT = 'BR-02: technician already leads 2 active orders';
            END IF;
        END IF;
    END IF;

    -- BR-04 (with D5) when the mileage changes
    IF NOT (NEW.intake_mileage <=> OLD.intake_mileage) THEN
        SET v_max_mileage = (SELECT MAX(intake_mileage) FROM ServiceOrder
                             WHERE vehicle_id = NEW.vehicle_id
                               AND status <> 'Cancelled'
                               AND order_id <> OLD.order_id);
        IF v_max_mileage IS NOT NULL AND NEW.intake_mileage < v_max_mileage THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'BR-04: intake mileage is lower than the last recorded mileage';
        END IF;
    END IF;
END$$

-- BR-07: cancelling an order returns all its parts to stock.
-- Usage lines are kept for history and are locked by D8 from now on.
CREATE TRIGGER trg_serviceorder_au AFTER UPDATE ON ServiceOrder
FOR EACH ROW
BEGIN
    IF OLD.status <> 'Cancelled' AND NEW.status = 'Cancelled' THEN
        UPDATE SparePart sp
        JOIN (SELECT part_id, SUM(quantity_used) AS qty
              FROM OrderPartUsage
              WHERE order_id = NEW.order_id
              GROUP BY part_id) u ON u.part_id = sp.part_id
        SET sp.stock_quantity = sp.stock_quantity + u.qty;
    END IF;
END$$

-- D1: orders are never deleted (cascade deletes would skip the stock triggers)
CREATE TRIGGER trg_serviceorder_bd BEFORE DELETE ON ServiceOrder
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'D1: orders cannot be deleted, set status to Cancelled';
END$$

-- -----------------------------------------------------------------------------
-- OrderLabor
-- -----------------------------------------------------------------------------

-- Order of checks: BR-11/D8, D6, BR-09, then D7 default rate
CREATE TRIGGER trg_orderlabor_bi BEFORE INSERT ON OrderLabor
FOR EACH ROW
BEGIN
    DECLARE v_active     BOOLEAN;
    DECLARE v_specialty  VARCHAR(20);
    DECLARE v_rate       DECIMAL(8,2);

    CALL sp_assert_order_editable(NEW.order_id);

    SELECT is_active, specialty, hourly_rate
      INTO v_active, v_specialty, v_rate
      FROM Technician
     WHERE technician_id = NEW.technician_id;

    -- D6: inactive technicians get no labor lines
    IF v_active = FALSE THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'D6: an inactive technician cannot be assigned labor';
    END IF;

    -- BR-09: specialty must match the operation category
    IF v_specialty IS NOT NULL AND v_specialty <> NEW.operation_category THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-09: technician specialty does not match the operation category';
    END IF;

    -- D7: snapshot the current rate when none is given
    IF NEW.applied_hourly_rate IS NULL THEN
        SET NEW.applied_hourly_rate = v_rate;
    END IF;
END$$

CREATE TRIGGER trg_orderlabor_bu BEFORE UPDATE ON OrderLabor
FOR EACH ROW
BEGIN
    DECLARE v_active     BOOLEAN;
    DECLARE v_specialty  VARCHAR(20);

    IF NOT (NEW.order_id <=> OLD.order_id) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-11: line cannot be moved to another order';
    END IF;

    CALL sp_assert_order_editable(OLD.order_id);

    IF NOT (NEW.technician_id <=> OLD.technician_id)
       OR NOT (NEW.operation_category <=> OLD.operation_category) THEN
        SELECT is_active, specialty
          INTO v_active, v_specialty
          FROM Technician
         WHERE technician_id = NEW.technician_id;

        IF v_active = FALSE THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'D6: an inactive technician cannot be assigned labor';
        END IF;
        IF v_specialty IS NOT NULL AND v_specialty <> NEW.operation_category THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'BR-09: technician specialty does not match the operation category';
        END IF;
    END IF;
END$$

CREATE TRIGGER trg_orderlabor_bd BEFORE DELETE ON OrderLabor
FOR EACH ROW
BEGIN
    CALL sp_assert_order_editable(OLD.order_id);
END$$

-- -----------------------------------------------------------------------------
-- OrderPartUsage
-- The part row is read with FOR UPDATE so the stock check sees the latest
-- committed value and concurrent additions of the same part wait (report 3.4).
-- -----------------------------------------------------------------------------

-- Order of checks: BR-11/D8, D7 default price, BR-01
CREATE TRIGGER trg_orderpartusage_bi BEFORE INSERT ON OrderPartUsage
FOR EACH ROW
BEGIN
    DECLARE v_stock  INT;
    DECLARE v_price  DECIMAL(10,2);

    CALL sp_assert_order_editable(NEW.order_id);

    SELECT stock_quantity, unit_price
      FROM SparePart
     WHERE part_id = NEW.part_id
       FOR UPDATE
      INTO v_stock, v_price;

    -- D7: snapshot the current catalog price when none is given
    IF NEW.unit_sold_price IS NULL THEN
        SET NEW.unit_sold_price = v_price;
    END IF;

    -- BR-01: enough stock for the requested quantity
    IF v_stock IS NOT NULL AND v_stock < NEW.quantity_used THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-01: insufficient stock';
    END IF;
END$$

-- BR-05: deduct stock (CHECK stock_quantity >= 0 is the second line of defense)
CREATE TRIGGER trg_orderpartusage_ai AFTER INSERT ON OrderPartUsage
FOR EACH ROW
BEGIN
    UPDATE SparePart
       SET stock_quantity = stock_quantity - NEW.quantity_used
     WHERE part_id = NEW.part_id;
END$$

-- Order of checks: BR-11 (no moving), BR-11/D8, BR-01 on the extra quantity
CREATE TRIGGER trg_orderpartusage_bu BEFORE UPDATE ON OrderPartUsage
FOR EACH ROW
BEGIN
    DECLARE v_stock INT;

    IF NOT (NEW.order_id <=> OLD.order_id) OR NOT (NEW.part_id <=> OLD.part_id) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-11: change the part by deleting and re-adding the line';
    END IF;

    CALL sp_assert_order_editable(OLD.order_id);

    IF NEW.quantity_used > OLD.quantity_used THEN
        SELECT stock_quantity
          FROM SparePart
         WHERE part_id = OLD.part_id
           FOR UPDATE
          INTO v_stock;
        IF v_stock < NEW.quantity_used - OLD.quantity_used THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'BR-01: insufficient stock';
        END IF;
    END IF;
END$$

-- BR-05 (difference): adjust stock by the change in quantity
CREATE TRIGGER trg_orderpartusage_au AFTER UPDATE ON OrderPartUsage
FOR EACH ROW
BEGIN
    IF NEW.quantity_used <> OLD.quantity_used THEN
        UPDATE SparePart
           SET stock_quantity = stock_quantity - (NEW.quantity_used - OLD.quantity_used)
         WHERE part_id = NEW.part_id;
    END IF;
END$$

CREATE TRIGGER trg_orderpartusage_bd BEFORE DELETE ON OrderPartUsage
FOR EACH ROW
BEGIN
    CALL sp_assert_order_editable(OLD.order_id);
END$$

-- D2: a deleted line returns its quantity to stock
CREATE TRIGGER trg_orderpartusage_ad AFTER DELETE ON OrderPartUsage
FOR EACH ROW
BEGIN
    UPDATE SparePart
       SET stock_quantity = stock_quantity + OLD.quantity_used
     WHERE part_id = OLD.part_id;
END$$

-- -----------------------------------------------------------------------------
-- Invoice
-- -----------------------------------------------------------------------------

-- Order of checks: D23 (no manual number), D20, BR-03, BR-06, D10 payment
-- method, paid_at default, then D23 numbering with the D24 date check.
-- The numbering runs last, so the sequence row is locked only for an invoice
-- that passed every other trigger check.
CREATE TRIGGER trg_invoice_bi BEFORE INSERT ON Invoice
FOR EACH ROW
BEGIN
    DECLARE v_status   VARCHAR(20);
    DECLARE v_year     SMALLINT;
    DECLARE v_last_no  INT;
    DECLARE v_last_at  TIMESTAMP;
    DECLARE v_later    INT;

    -- D23: the number always comes from InvoiceSequence. A column left out of
    -- the INSERT (or given as NULL) arrives here as NULL; MySQL checks NOT NULL
    -- only after the BEFORE trigger, so the trigger can fill it.
    IF NEW.invoice_number IS NOT NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'D23: invoice number is assigned by the database';
    END IF;

    -- D20: no invoice dated in the future (1 hour tolerance, as for check-in).
    -- issued_at is immutable afterwards (D10), so no update check is needed.
    IF NEW.issued_at > NOW() + INTERVAL 1 HOUR THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'D20: invoice date cannot be in the future';
    END IF;

    SET v_status = (SELECT status FROM ServiceOrder WHERE order_id = NEW.order_id);

    -- BR-03: invoices only for Ready orders
    IF v_status IS NOT NULL AND v_status <> 'Ready' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-03: invoice only for Ready orders';
    END IF;

    -- BR-06: the order needs at least one labor or part line
    IF v_status IS NOT NULL
       AND NOT EXISTS (SELECT 1 FROM OrderLabor     WHERE order_id = NEW.order_id)
       AND NOT EXISTS (SELECT 1 FROM OrderPartUsage WHERE order_id = NEW.order_id) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'BR-06: order has no lines';
    END IF;

    -- D10: a paid invoice records how it was paid
    IF NEW.payment_status = 'Paid' AND NEW.payment_method IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'D10: a paid invoice must record the payment method';
    END IF;
    IF NEW.payment_status = 'Paid' AND NEW.paid_at IS NULL THEN
        SET NEW.paid_at = NOW();
    END IF;

    -- D23: gap-free number 'PS' + year + 6 digits, restarting at 000001 each
    -- calendar year (year of issued_at in the session time zone).
    -- A NULL issued_at is left to the NOT NULL check of the column.
    IF NEW.issued_at IS NOT NULL THEN
        SET v_year = YEAR(NEW.issued_at);

        -- Create the year's row if it is missing, then lock it. The INSERT ...
        -- ON DUPLICATE KEY UPDATE comes first because it takes the row lock
        -- whether or not the row exists. A SELECT ... FOR UPDATE on a missing
        -- row takes only a gap lock, and two sessions holding that gap lock
        -- and then inserting the row would deadlock.
        INSERT INTO InvoiceSequence (seq_year, last_no) VALUES (v_year, 0)
            ON DUPLICATE KEY UPDATE last_no = last_no;
        SELECT last_no INTO v_last_no
          FROM InvoiceSequence
         WHERE seq_year = v_year
           FOR UPDATE;

        IF v_last_no >= 999999 THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'D23: invoice numbers of this year are used up';
        END IF;

        -- D24: not dated before the last issued invoice, so the number order
        -- is the date order. Both reads are locking reads: they see the
        -- latest committed rows, not this transaction's older snapshot.
        -- (a) an invoice of a later year exists: this one would be back-dated
        SELECT COUNT(*) INTO v_later
          FROM InvoiceSequence
         WHERE seq_year > v_year AND last_no > 0
           FOR SHARE;
        -- (b) the last invoice of this year, found by its number
        IF v_last_no > 0 THEN
            SELECT issued_at INTO v_last_at
              FROM Invoice
             WHERE invoice_number = CONCAT('PS', v_year, LPAD(v_last_no, 6, '0'))
               FOR SHARE;
        END IF;
        IF v_later > 0 OR NEW.issued_at < v_last_at THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'D24: invoice date is earlier than the last issued invoice';
        END IF;

        SET NEW.invoice_number = CONCAT('PS', v_year, LPAD(v_last_no + 1, 6, '0'));
        UPDATE InvoiceSequence SET last_no = v_last_no + 1 WHERE seq_year = v_year;
    END IF;
END$$

-- D10: the invoice header is immutable and Paid never reverts
CREATE TRIGGER trg_invoice_bu BEFORE UPDATE ON Invoice
FOR EACH ROW
BEGIN
    IF NOT (NEW.order_id <=> OLD.order_id)
       OR NOT (BINARY NEW.invoice_number <=> BINARY OLD.invoice_number)
       OR NOT (NEW.issued_at <=> OLD.issued_at)
       OR NOT (NEW.tax_rate <=> OLD.tax_rate) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'D10: invoice header is immutable';
    END IF;

    IF OLD.payment_status = 'Paid' AND NEW.payment_status = 'Pending' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'D10: paid invoice cannot revert';
    END IF;

    IF NEW.payment_status = 'Paid' AND NEW.payment_method IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'D10: a paid invoice must record the payment method';
    END IF;
    IF NEW.payment_status = 'Paid' AND NEW.paid_at IS NULL THEN
        SET NEW.paid_at = NOW();
    END IF;
END$$

-- D10: invoices are legal records and are never deleted
CREATE TRIGGER trg_invoice_bd BEFORE DELETE ON Invoice
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'D10: invoices cannot be deleted';
END$$

DELIMITER ;

-- =============================================================================
-- PART 3: VIEWS  (Phase 3, PLAN.md section 6)
-- Derived values are calculated, never stored (report 2.6, Conger p. 55).
-- =============================================================================

-- BR-12 / D3: invoice totals.
-- No fan-out: parts and labor are aggregated in separate subqueries and
-- joined afterwards, so the two 1:N line tables never multiply each other.
-- Rounding (D3): every line amount is rounded to 2 decimals first, the
-- subtotal is the sum of the rounded lines, tax is ROUND(subtotal x rate, 2)
-- and grand_total = subtotal + tax_amount. Lines, subtotal, tax and grand
-- total therefore always add up to the cent.
CREATE VIEW v_invoice_summary AS
SELECT s.invoice_id,
       s.invoice_number,
       s.order_id,
       s.issued_at,
       s.tax_rate,
       s.payment_status,
       s.payment_method,
       s.paid_at,
       s.parts_total,
       s.labor_total,
       s.subtotal,
       ROUND(s.subtotal * s.tax_rate / 100, 2)              AS tax_amount,
       s.subtotal + ROUND(s.subtotal * s.tax_rate / 100, 2) AS grand_total
FROM (SELECT i.invoice_id,
             i.invoice_number,
             i.order_id,
             i.issued_at,
             i.tax_rate,
             i.payment_status,
             i.payment_method,
             i.paid_at,
             COALESCE(p.parts_total, 0)                              AS parts_total,
             COALESCE(l.labor_total, 0)                              AS labor_total,
             COALESCE(p.parts_total, 0) + COALESCE(l.labor_total, 0) AS subtotal
      FROM Invoice i
      LEFT JOIN (SELECT order_id,
                        SUM(ROUND(quantity_used * unit_sold_price, 2)) AS parts_total
                 FROM OrderPartUsage
                 GROUP BY order_id) p ON p.order_id = i.order_id
      LEFT JOIN (SELECT order_id,
                        SUM(ROUND(duration_hours * applied_hourly_rate
                                  * (1 - discount_rate / 100), 2)) AS labor_total
                 FROM OrderLabor
                 GROUP BY order_id) l ON l.order_id = i.order_id) s;

-- BR-02: active (Pending, In Progress, Testing) lead orders per technician.
-- Every technician is listed, including those with 0 active orders.
CREATE VIEW v_technician_workload AS
SELECT t.technician_id,
       t.first_name,
       t.last_name,
       t.specialty,
       t.is_active,
       COUNT(so.order_id)                              AS active_lead_orders,
       (COUNT(so.order_id) < 2 AND t.is_active = TRUE) AS is_available
FROM Technician t
LEFT JOIN ServiceOrder so
       ON so.lead_technician_id = t.technician_id
      AND so.status IN ('Pending','In Progress','Testing')
GROUP BY t.technician_id;

-- D5: current mileage of each vehicle, cancelled orders excluded.
-- Vehicles without a non-cancelled order show NULL.
CREATE VIEW v_vehicle_mileage AS
SELECT v.vehicle_id,
       v.plate_number,
       MAX(so.intake_mileage) AS current_mileage
FROM Vehicle v
LEFT JOIN ServiceOrder so
       ON so.vehicle_id = v.vehicle_id
      AND so.status <> 'Cancelled'
GROUP BY v.vehicle_id;

-- BR-05 warning: parts at or below their critical threshold
CREATE VIEW v_critical_stock AS
SELECT part_id,
       part_code,
       part_name,
       category,
       stock_quantity,
       critical_stock_threshold
FROM SparePart
WHERE stock_quantity <= critical_stock_threshold;

-- D23 / D24: invoice numbering audit. Numbers are compared with the previous
-- number of the same year (LAG over the number order). Returns only invoices
-- with a problem, so a healthy database returns 0 rows:
--   bad format   number is not 'PS' + 4-digit year + 6 digits
--   gap          the first number of a year is not 000001, or a number is not
--                the previous number + 1 (a number was skipped)
--   date order   the invoice is dated before the invoice with the previous number
CREATE VIEW v_invoice_numbering_audit AS
SELECT a.invoice_id,
       a.invoice_number,
       a.issued_at,
       a.prev_invoice_number,
       a.prev_issued_at,
       a.problem
FROM (SELECT n.invoice_id,
             n.invoice_number,
             n.issued_at,
             n.prev_invoice_number,
             n.prev_issued_at,
             CASE
                 WHEN NOT REGEXP_LIKE(n.invoice_number, '^PS[0-9]{10}$', 'c')
                     THEN 'bad format'
                 WHEN n.prev_no IS NULL AND n.seq_no <> 1
                     THEN 'gap: first number of the year is not 000001'
                 WHEN n.prev_no IS NOT NULL AND n.seq_no <> n.prev_no + 1
                     THEN 'gap: previous number is not this number - 1'
                 WHEN n.issued_at < n.prev_issued_at
                     THEN 'date order: dated before the previous number'
             END AS problem
      FROM (SELECT i.invoice_id,
                   i.invoice_number,
                   i.issued_at,
                   i.seq_no,
                   LAG(i.seq_no)         OVER w AS prev_no,
                   LAG(i.invoice_number) OVER w AS prev_invoice_number,
                   LAG(i.issued_at)      OVER w AS prev_issued_at
            FROM (SELECT invoice_id,
                         invoice_number,
                         issued_at,
                         CAST(SUBSTRING(invoice_number, 3, 4) AS UNSIGNED) AS seq_year,
                         CAST(SUBSTRING(invoice_number, 7)    AS UNSIGNED) AS seq_no
                  FROM Invoice) i
            WINDOW w AS (PARTITION BY i.seq_year ORDER BY i.seq_no)) n) a
WHERE a.problem IS NOT NULL;

-- D25 (KVKK): customer list with masked personal data, for readers who do not
-- need the full contact and identity data. A fleet's company name is not
-- personal data and is shown in full; the contact person's name is masked.
--   customer_name          'Ahmet Y.'          first name + initial of the last name
--   phone_number           '0555 *** ** 01'    area code and last 2 digits
--   email                  'a***@alanadi.com'  first character and the domain
--   national_id_or_tax_no  '*********01'       last 2 digits
-- SQL SECURITY DEFINER: a reader needs SELECT on this view only, not on
-- Customer (see sql/admin/kvkk_roles.sql).
CREATE SQL SECURITY DEFINER VIEW v_customer_masked AS
SELECT customer_id,
       customer_type,
       company_name,
       CONCAT(TRIM(first_name), ' ', LEFT(TRIM(last_name), 1), '.')        AS customer_name,
       CONCAT(LEFT(phone_number, 4), ' *** ** ', RIGHT(phone_number, 2))    AS phone_number,
       CASE WHEN email IS NOT NULL
            THEN CONCAT(LEFT(email, 1), '***', SUBSTRING(email, LOCATE('@', email)))
       END                                                                   AS email,
       CONCAT(REPEAT('*', CHAR_LENGTH(national_id_or_tax_no) - 2),
              RIGHT(national_id_or_tax_no, 2))                               AS national_id_or_tax_no,
       created_at
FROM Customer;
