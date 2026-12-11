-- =============================================================================
-- PitStop: KVKK reader role  (D25)
-- sql/admin/kvkk_roles.sql  (MySQL 8.0)
--
-- RUN AS root (or another account with CREATE ROLE and GRANT OPTION).
-- It is NOT part of the normal build and is not run by the claude_dev account:
-- creating roles and granting privileges is an administrator task.
--
-- Purpose: staff who only need to look things up (reporting, front desk on a
-- shared screen, an external auditor) get the customer list through the
-- masked view v_customer_masked and no access to the Customer table, so they
-- never see full phone numbers, e-mail addresses or ID / tax numbers.
--
-- Prerequisite: 01_schema_ddl.sql has been run. v_customer_masked is created
-- with SQL SECURITY DEFINER, so it reads Customer with its definer's rights;
-- the reader needs SELECT on the view only.
--
-- Re-runnable: CREATE ROLE IF NOT EXISTS, and GRANT of an existing privilege
-- is a no-op.
-- =============================================================================

CREATE ROLE IF NOT EXISTS 'pitstop_kvkk_reader';

-- Customer data: masked view only. No privilege on pitstop.Customer.
GRANT SELECT ON pitstop.v_customer_masked TO 'pitstop_kvkk_reader';

-- Operational data without customer contact or identity data.
-- Vehicle (plate, VIN) is included on purpose, see D25 in docs/DEVIATIONS.md.
GRANT SELECT ON pitstop.Vehicle                   TO 'pitstop_kvkk_reader';
GRANT SELECT ON pitstop.ServiceOrder              TO 'pitstop_kvkk_reader';
GRANT SELECT ON pitstop.OrderLabor                TO 'pitstop_kvkk_reader';
GRANT SELECT ON pitstop.OrderPartUsage            TO 'pitstop_kvkk_reader';
GRANT SELECT ON pitstop.SparePart                 TO 'pitstop_kvkk_reader';
GRANT SELECT ON pitstop.Invoice                   TO 'pitstop_kvkk_reader';
GRANT SELECT ON pitstop.v_invoice_summary         TO 'pitstop_kvkk_reader';
GRANT SELECT ON pitstop.v_invoice_numbering_audit TO 'pitstop_kvkk_reader';
GRANT SELECT ON pitstop.v_vehicle_mileage         TO 'pitstop_kvkk_reader';
GRANT SELECT ON pitstop.v_critical_stock          TO 'pitstop_kvkk_reader';

-- -----------------------------------------------------------------------------
-- Giving the role to a user (example, edit before use).
-- Do not write a real password into this file; type it at run time.
-- -----------------------------------------------------------------------------
-- CREATE USER IF NOT EXISTS 'pitstop_report'@'localhost' IDENTIFIED BY '<password>';
-- GRANT 'pitstop_kvkk_reader' TO 'pitstop_report'@'localhost';
-- SET DEFAULT ROLE 'pitstop_kvkk_reader' TO 'pitstop_report'@'localhost';

-- -----------------------------------------------------------------------------
-- Check
-- Expected: the grants above and no line for pitstop.Customer.
-- As the reader: SELECT * FROM pitstop.v_customer_masked works,
--                SELECT * FROM pitstop.Customer fails with ERROR 1142.
-- -----------------------------------------------------------------------------
SHOW GRANTS FOR 'pitstop_kvkk_reader';
