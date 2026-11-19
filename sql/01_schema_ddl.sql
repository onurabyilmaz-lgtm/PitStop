-- =============================================================================
-- PitStop: Smart Workshop and Fleet Maintenance System
-- 01_schema_ddl.sql  (MySQL 8.0, InnoDB)
--
-- Source: docs/Squad_12_Assigment1.pdf, Part 2 (sections 2.3 and 2.5)
-- Plan:   docs/PLAN.md
--
-- Part 1: tables, CHECK constraints, foreign keys, indexes   (Phase 1)
-- Part 2: triggers                                            (Phase 2)
-- Part 3: views                                               (Phase 3)
--
-- The script is re-runnable: it drops every PitStop object first.
-- =============================================================================

USE pitstop;

-- -----------------------------------------------------------------------------
-- Reset (children before parents, views and routines first)
-- Dropping a table also drops its triggers.
-- -----------------------------------------------------------------------------
SET FOREIGN_KEY_CHECKS = 0;
DROP VIEW  IF EXISTS v_invoice_summary, v_technician_workload, v_vehicle_mileage, v_critical_stock;
DROP PROCEDURE IF EXISTS sp_assert_order_editable;
DROP TABLE IF EXISTS Invoice, OrderPartUsage, OrderLabor, ServiceOrder, Vehicle, SparePart, Technician, Customer;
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
    phone_number           VARCHAR(15)                  NOT NULL,
    email                  VARCHAR(100)                 NULL,
    national_id_or_tax_no  VARCHAR(11)                  NOT NULL,
    created_at             TIMESTAMP                    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_customer PRIMARY KEY (customer_id),
    CONSTRAINT uq_customer_phone       UNIQUE (phone_number),
    CONSTRAINT uq_customer_email       UNIQUE (email),
    CONSTRAINT uq_customer_national_id UNIQUE (national_id_or_tax_no),
    -- Fleet customers must have a company name
    CONSTRAINT chk_customer_fleet_company CHECK (customer_type <> 'Fleet' OR company_name IS NOT NULL)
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
    CONSTRAINT chk_technician_hourly_rate CHECK (hourly_rate > 0)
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
    CONSTRAINT chk_sparepart_threshold  CHECK (critical_stock_threshold >= 0)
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
    -- BR-13: estimated delivery date not earlier than the check-in date
    CONSTRAINT chk_serviceorder_est_delivery CHECK (estimated_delivery_date >= DATE(check_in_at)),
    -- Valid odometer
    CONSTRAINT chk_serviceorder_mileage CHECK (intake_mileage >= 0),
    -- BR-10: Damage Repair records insurer and claim number
    CONSTRAINT chk_serviceorder_insurance CHECK (
        order_type <> 'Damage Repair'
        OR (insurance_company IS NOT NULL AND insurance_claim_no IS NOT NULL)),
    -- Delivery time is recorded
    CONSTRAINT chk_serviceorder_delivered_at CHECK (status <> 'Delivered' OR delivered_at IS NOT NULL),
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
    -- Valid VAT rate
    CONSTRAINT chk_invoice_tax_rate CHECK (tax_rate BETWEEN 0 AND 100),
    -- A paid invoice records when and how (second line of defense behind D10 trigger)
    CONSTRAINT chk_invoice_paid_details CHECK (
        payment_status <> 'Paid' OR (paid_at IS NOT NULL AND payment_method IS NOT NULL)),
    CONSTRAINT fk_invoice_serviceorder FOREIGN KEY (order_id)
        REFERENCES ServiceOrder (order_id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =============================================================================
-- PART 2: TRIGGERS  (Phase 2)
-- =============================================================================

-- =============================================================================
-- PART 3: VIEWS  (Phase 3)
-- =============================================================================
