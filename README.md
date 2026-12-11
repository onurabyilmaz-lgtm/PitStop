# PitStop — Smart Workshop and Fleet Maintenance System

Haliç University, Database Systems I (Fall 2026) term project — Squad 12.

PitStop stores the daily operations of an independent car workshop in a single MySQL database: service orders from vehicle check-in to delivery, technician labor, spare-part usage, insurance claims and invoices. The workshop rules (stock cannot go negative, a technician leads at most 2 active orders, invoiced lines are locked, mileage cannot decrease, …) are enforced **inside the database** with CHECK constraints and triggers, so no client can bypass them.

- Design report: [`docs/Squad_12_Assigment1.pdf`](docs/Squad_12_Assigment1.pdf)
- Implementation plan: [`docs/PLAN.md`](docs/PLAN.md)
- Deviations from the report: [`docs/DEVIATIONS.md`](docs/DEVIATIONS.md)
- Test results (242/242 PASS): [`docs/TEST_RESULTS.md`](docs/TEST_RESULTS.md)

Next phase: FastAPI backend and Streamlit UI (three-tier architecture, report 2.1).

## Repository structure

```
PitStop/
├─ README.md
├─ CLAUDE.md                       AI assistant instructions
├─ .gitignore
├─ docs/
│  ├─ Squad_12_Assigment1.pdf      design report (Assignment 1)
│  ├─ PLAN.md                      phases, rules, trigger algorithms
│  ├─ DEVIATIONS.md                deviations from the report (D1–D25 and approved additions)
│  └─ TEST_RESULTS.md              business-rule test results
└─ sql/
   ├─ 01_schema_ddl.sql            9 tables, CHECK/FK/index, 21 triggers, 1 procedure, 6 views
   ├─ 02_data_seed.sql             sample data (12 customers, 25 vehicles, 40 orders, 33 invoices)
   ├─ 03_business_queries.sql      11 business queries
   ├─ admin/
   │  └─ kvkk_roles.sql            KVKK reader role (D25), run by root only
   └─ tests/
      ├─ test_business_rules.sql   242 automated tests for BR-01…BR-14, D1…D10 and D12…D25
      ├─ 04_attack_tests.sql       41 attacks with bad data (33 rejected, 8 open by design)
      ├─ 05_volume_test.sql        3000 full service cycles through all triggers
      └─ concurrency_demo.sql      last brake pad and simultaneous invoices in two Workbench sessions
```

## Setup

### 1. Requirements

- **MySQL Server 8.0** (tested with 8.0.46), InnoDB.
- **MySQL Workbench** or the `mysql` command-line client.

### 2. Database, user and server setting (once, as **root**)

Run the following as root. Choose your own user name and password; do not store the password in any repository file.

```sql
CREATE DATABASE IF NOT EXISTS pitstop
    CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE USER '<your_user>'@'localhost' IDENTIFIED BY '<your_password>';
GRANT ALL PRIVILEGES ON pitstop.* TO '<your_user>'@'localhost';

-- Required so that a non-SUPER user can create triggers while
-- binary logging is enabled (otherwise error 1419).
SET PERSIST log_bin_trust_function_creators = 1;
```

Check:

```sql
SELECT @@GLOBAL.log_bin_trust_function_creators;   -- must be 1
```

Then create a Workbench connection to the `pitstop` database with this user.

### 3. Schema and sample data (in this order)

1. Open `sql/01_schema_ddl.sql` and run the whole file (*Execute all*).
   It drops and recreates all tables, triggers and views, so it can be run repeatedly. `DROP … IF EXISTS` "Unknown table" warnings are expected.
2. Open `sql/02_data_seed.sql` and run the whole file.
   It empties the tables and reloads the sample data; it can be run repeatedly.

Check (expected 12 / 40 / 33):

```sql
SELECT (SELECT COUNT(*) FROM Customer)     AS customers,
       (SELECT COUNT(*) FROM ServiceOrder) AS orders,
       (SELECT COUNT(*) FROM Invoice)      AS invoices;
```

Command line (prompts for the password):

```
mysql -u <your_user> -p pitstop < sql/01_schema_ddl.sql
mysql -u <your_user> -p pitstop < sql/02_data_seed.sql
```

### 4. Business queries

Run `sql/03_business_queries.sql`; each query opens in its own result tab. Q1, Q6 and Q9 use `CURDATE()`. The sample data assumes today = 2026-11-19, so these columns differ on other days.

### 5. Business-rule tests

> **Note:** the test script empties all tables (TRUNCATE) at the start and at the end. Run `02_data_seed.sql` again afterwards.

1. Run the whole `sql/tests/test_business_rules.sql`.
2. The first result tab is the summary: `tests = 242, passed = 242, failed = 0`. The second lists every test.
3. Run `sql/02_data_seed.sql` to restore the data.

Expected errors (e.g. `BR-01: insufficient stock`) are caught by the test harness, so the script runs to the end.

### 6. Concurrency demo

`sql/tests/concurrency_demo.sql` is **not** run as a whole. Open two Workbench query tabs on the same server (TAB A and TAB B) and run each step with `Ctrl+Enter` in the tab named in its header. A waiting query is a lock wait; run the next step in the other tab within ~50 seconds. Afterwards, restore the data with `02_data_seed.sql`.

## Notes

- **Error messages start with the rule code**, e.g. `BR-03: invalid status transition`, `D10: invoices cannot be deleted`. BR-xx codes are defined in report section 1.4, Dx codes in `docs/DEVIATIONS.md`.
- **Invoice numbers come from the database** (D23): `PS` + year + 6 digits, gap-free, restarting at `000001` each year. Do not send `invoice_number` in an INSERT. `SELECT * FROM v_invoice_numbering_audit` must return 0 rows (D23/D24).
- **Personal data (KVKK, D25):** `v_customer_masked` shows customers with masked name, phone, e-mail and ID number. The role that gives read access to this view but not to `Customer` is in `sql/admin/kvkk_roles.sql` and must be run by root.
- **Orders and invoices are never deleted.** An abandoned order is set to `Cancelled` (its parts return to stock); an invoice is a legal record. Use `02_data_seed.sql` to reset the data.
- **Table name case:** on Windows, MySQL stores table names in lower case (`serviceorder`); on Linux names are case-sensitive. The scripts use the same spelling everywhere (`ServiceOrder`), so they run on both. Test #72 is meaningful only on Windows or other case-insensitive setups.
- **Time zone:** BR-13 (`estimated_delivery_date ≥ DATE(check_in_at)`) is evaluated in the session time zone. The server and the application must use Türkiye time.
- **Secrets:** connection details and passwords go into a `.env` file in the repository root; `.env` is git-ignored.
