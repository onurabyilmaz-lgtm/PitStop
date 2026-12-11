-- =============================================================================
-- PitStop: one-time cleanup of root-owned objects
-- sql/admin/root_cleanup.sql  (MySQL 8.0)
--
-- RUN AS root, once. NOT part of the normal build.
--
-- Why: objects created by root (DEFINER = root@localhost) cannot be dropped by
-- claude_dev without the SYSTEM_USER privilege, so 01_schema_ddl.sql and
-- 04_attack_tests.sql fail when run through claude_dev ("Access denied; you
-- need (at least one of) the SYSTEM_USER privilege(s)"). See
-- docs/DEVIATIONS.md, section 6 ("Object owner").
--
-- What it does: drops the PitStop views, procedures and tables in the pitstop
-- database only. Dropping a table also drops its triggers. Every statement
-- uses IF EXISTS, so the script is re-runnable.
-- It does NOT drop the database, grant privileges or touch any user / role.
--
-- WARNING: all data in the PitStop tables is lost. Afterwards rebuild as
-- claude_dev: 01_schema_ddl.sql, then 02_data_seed.sql.
-- =============================================================================

USE pitstop;

-- Views (root-defined)
DROP VIEW IF EXISTS pitstop.v_invoice_summary,
                    pitstop.v_technician_workload,
                    pitstop.v_vehicle_mileage,
                    pitstop.v_critical_stock,
                    pitstop.v_invoice_numbering_audit,
                    pitstop.v_customer_masked;

-- Procedures: schema helper and test harnesses (root-defined copies)
DROP PROCEDURE IF EXISTS pitstop.sp_assert_order_editable;
DROP PROCEDURE IF EXISTS pitstop.zz_attack;
DROP PROCEDURE IF EXISTS pitstop.zz_run;
DROP PROCEDURE IF EXISTS pitstop.zz_expect_ok;
DROP PROCEDURE IF EXISTS pitstop.zz_expect_error;
DROP PROCEDURE IF EXISTS pitstop.zz_check;
DROP PROCEDURE IF EXISTS pitstop.zz_ready_order;

-- Tables (their 21 triggers are dropped with them) and test result tables
SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS pitstop.InvoiceSequence,
                     pitstop.Invoice,
                     pitstop.OrderPartUsage,
                     pitstop.OrderLabor,
                     pitstop.ServiceOrder,
                     pitstop.Vehicle,
                     pitstop.SparePart,
                     pitstop.Technician,
                     pitstop.Customer,
                     pitstop.zz_attack_result,
                     pitstop.zz_test_result;
SET FOREIGN_KEY_CHECKS = 1;

-- Check: all three queries must return 0.
SELECT COUNT(*) AS tables_and_views_left FROM information_schema.TABLES   WHERE TABLE_SCHEMA   = 'pitstop';
SELECT COUNT(*) AS routines_left         FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = 'pitstop';
SELECT COUNT(*) AS triggers_left         FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA = 'pitstop';
