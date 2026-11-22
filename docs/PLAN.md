# PitStop — Implementation Plan

This plan defines the build order, rules and algorithms of the PitStop database.
Source of truth: `docs/Squad_12_Assigment1.pdf` (Part 2).
Where this plan conflicts with the report, **this plan wins**; each conflict is justified in section 3.

---

## 0. AI Working Rules

1. **Implement the phases in order** (section 8). Do not skip or merge phases.
2. **Stop at the end of each phase**: summarize the work in 5–10 lines, show the test results and wait for approval.
3. **File first, then database.** Every SQL statement is written to its `.sql` file before it is run. The database must always match the files.
4. **Do not go beyond this plan.** Adding, removing or changing tables, columns or rules requires approval; approved changes are recorded in `docs/DEVIATIONS.md`.
5. **Work only in the `pitstop` database.** Never use `DROP DATABASE`. Do not touch any other database.
6. **Passwords, keys and connection strings** are never written to any file except `.env` (git-ignored).
7. SQL identifiers and SQL comments in **English**.
8. Do not guess MySQL behavior: check the MySQL 8.0 documentation through Context7 or verify with a small test query.

---

## 1. Environment

| Item | Value |
|---|---|
| DBMS | MySQL 8.0.46, InnoDB |
| Database | `pitstop` (lower case everywhere) |
| User | `claude_dev@localhost` (privileges on `pitstop.*` only) |
| AI access | DBHub MCP (`/mcp` → dbhub) |
| Application tier (later) | Python FastAPI + Streamlit |

### File layout
```
PitStop/
├─ CLAUDE.md
├─ .gitignore
├─ docs/
│  ├─ Squad_12_Assigment1.pdf
│  ├─ PLAN.md
│  ├─ DEVIATIONS.md        Phase 7
│  └─ TEST_RESULTS.md      Phase 4
└─ sql/
   ├─ 01_schema_ddl.sql    tables, triggers, views
   ├─ 02_data_seed.sql
   ├─ 03_business_queries.sql
   └─ tests/test_business_rules.sql
```

### Known environment pitfalls
- **Error 1419** (`You do not have the SUPER privilege and binary logging is enabled`): may occur when `claude_dev` creates a trigger. The AI cannot fix this; the user must run the following in Workbench as **root**, then continue:
  `SET PERSIST log_bin_trust_function_creators = 1;`
- **Trigger bodies** contain `;`. Through MCP, send each `CREATE TRIGGER` **on its own**, without `DELIMITER`. In the file, use `DELIMITER $$ ... $$ DELIMITER ;` so that it runs in Workbench.
- In MySQL, **rows deleted or updated by a cascade do not fire triggers.**
- In MySQL, a trigger **cannot modify the table that fired it** (it can read it).
- In MySQL, non-deterministic functions such as `NOW()` and `CURDATE()` are not allowed in a CHECK.

---

## 2. Table creation order

Topological order by FK dependency. Create top to bottom, drop bottom to top.

```mermaid
flowchart TD
    Customer --> Vehicle
    Vehicle --> ServiceOrder
    Technician --> ServiceOrder
    ServiceOrder --> OrderLabor
    Technician --> OrderLabor
    ServiceOrder --> OrderPartUsage
    SparePart --> OrderPartUsage
    ServiceOrder --> Invoice
```

| Order | Table | Depends on |
|---|---|---|
| 1 | Customer | – |
| 2 | Technician | – |
| 3 | SparePart | – |
| 4 | Vehicle | Customer |
| 5 | ServiceOrder | Vehicle, Technician |
| 6 | OrderLabor | ServiceOrder, Technician |
| 7 | OrderPartUsage | ServiceOrder, SparePart |
| 8 | Invoice | ServiceOrder |

`01_schema_ddl.sql` must be **re-runnable**:
```sql
SET FOREIGN_KEY_CHECKS = 0;
DROP VIEW  IF EXISTS v_invoice_summary, v_technician_workload, v_vehicle_mileage, v_critical_stock;
DROP PROCEDURE IF EXISTS sp_assert_order_editable;
DROP TABLE IF EXISTS Invoice, OrderPartUsage, OrderLabor, ServiceOrder, Vehicle, SparePart, Technician, Customer;
SET FOREIGN_KEY_CHECKS = 1;
-- then CREATE TABLE in the order above
```
All tables: `ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci`.
Columns, types, NOT NULL/UNIQUE/DEFAULT and CHECKs **as in report sections 2.3 and 2.5**; FK ON DELETE/ON UPDATE rules **as in the table in 2.5**. Every CHECK and FK is named: `chk_<table>_<purpose>`, `fk_<child>_<parent>`.

FK columns are indexed automatically by InnoDB. Additional indexes: `ServiceOrder(status)`, `ServiceOrder(vehicle_id, status)`, `ServiceOrder(lead_technician_id, status)`.

---

## 3. Corrections to the report (decisions)

| Code | Decision | Reason |
|---|---|---|
| D1 | A `ServiceOrder` row **can never be deleted** (BEFORE DELETE trigger → error). Abandoning an order = `Cancelled`. FKs stay as in the report. | In MySQL, cascade deletes do not fire triggers; parts of a deleted order would not return to stock. |
| D2 | **UPDATE and DELETE** stock triggers on `OrderPartUsage` in addition to INSERT. | Stock stays correct when a quantity changes or a line is deleted. |
| D3 | `v_invoice_summary` aggregates totals in **separate subqueries** and joins them. **Rounding:** each line amount is rounded to 2 decimals first, the subtotal is the sum of the rounded lines, `tax_amount = ROUND(subtotal × tax_rate / 100, 2)`, `grand_total = subtotal + tax_amount`. | Joining two 1:N tables at once multiplies rows (fan-out) and gives wrong totals. Tax and grand total computed from an unrounded subtotal could differ by a cent from the printed lines (e.g. 90.045 → 90.05 + 18.01 = 108.06 but grand total 108.05). |
| D4 | **An invoiced order cannot be cancelled.** | BR-03's "any order not yet delivered may be Cancelled" also covered invoiced orders. |
| D5 | BR-04 and `v_vehicle_mileage` **exclude cancelled orders.** | A mistyped high mileage on a cancelled order must not block all later check-ins of the vehicle. |
| D6 | An **inactive technician** (`is_active = FALSE`) cannot lead an order or receive a labor line. A technician who leads active orders in the BR-02 sense cannot be deactivated (the orders are reassigned first). On a lead change, the D6 check runs on **every** open order (Ready included); the BR-02 count is limited to active statuses. | Gives `is_active` a meaning; no active or Ready order has an inactive lead. |
| D7 | If `applied_hourly_rate` / `unit_sold_price` is **not given**, the trigger copies the technician's `hourly_rate` / the part's `unit_price`. | Historical prices are consistent and automatic. |
| D8 | Extended line lock: labor and part lines can be changed only while the order status is `Pending`, `In Progress`, `Testing` or `Ready` **and** there is no invoice. | Completes BR-11; lines of cancelled and delivered orders are frozen too (otherwise deleting a line after cancellation would return stock twice). |
| D9 | `Vehicle.plate_number` is stored **without spaces and in upper case**. | "34 ABC 123" and "34abc123" are the same vehicle; UNIQUE becomes reliable. |
| D10 | `Invoice` cannot be deleted; `order_id`, `invoice_number`, `issued_at`, `tax_rate` are immutable; `Paid` → `Pending` is forbidden; a `Paid` invoice must have a `payment_method` (trigger, with the CHECK as second line of defense). | An invoice is a legal record (makes the "legally stable" claim at the end of report 2.6 true). |
| D11 | The `model_year` CHECK stays at 1980–2027. | MySQL does not allow `YEAR(NOW())` in a CHECK; recorded as a known limit in DEVIATIONS.md. |

---

## 4. Order life cycle (BR-03 state machine)

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> InProgress
    InProgress --> Testing
    Testing --> Ready
    Ready --> Delivered : invoice exists and Paid
    Pending --> Cancelled
    InProgress --> Cancelled
    Testing --> Cancelled
    Ready --> Cancelled : only without invoice (D4)
    Delivered --> [*]
    Cancelled --> [*]
```
(`InProgress` = `'In Progress'`.)

Allowed transitions — any other `status` change is an error:

| Old | New | Condition |
|---|---|---|
| Pending | In Progress | – |
| In Progress | Testing | – |
| Testing | Ready | – |
| Ready | Delivered | Invoice exists and `payment_status = 'Paid'`; `delivered_at := NOW()` if empty |
| Pending / In Progress / Testing / Ready | Cancelled | No invoice (D4) |

Definitions of "active":
- **BR-02 active** (technician workload): `status IN ('Pending','In Progress','Testing')`
- **BR-14 active** (one open order per vehicle): `status NOT IN ('Delivered','Cancelled')`

---

## 5. Trigger map and algorithms

### 5.1 Common rules
- Error: `SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'BR-xx: <short English description>';` — the message **always starts with the rule code** (the tests check this; for D decisions e.g. `D4: ...`).
- Naming: `trg_<table>_<bi|ai|bu|au|bd|ad>` (before/after insert/update/delete). **One trigger** per table, timing and event; multiple rules go into the same trigger in the order below.
- Shared check **"order is editable"** (D8 + BR-11), used by several triggers:
  ```
  editable(order_id) :=
      status(order_id) IN ('Pending','In Progress','Testing','Ready')
      AND NOT EXISTS (Invoice WHERE Invoice.order_id = order_id)
  otherwise → 'BR-11: lines of an invoiced, delivered or cancelled order are locked'
  ```
  It may be implemented once as a stored procedure (`sp_assert_order_editable(order_id)`).

### 5.2 Matrix

| Table | BI | AI | BU | AU | BD | AD |
|---|---|---|---|---|---|---|
| Technician | | | D6 | | | |
| Vehicle | D9 | | D9 | | | |
| ServiceOrder | BR-03 (initial status), D6, BR-02, BR-14, BR-04 | | BR-03, D4, D6, BR-02, BR-04 | BR-07 | D1 | |
| OrderLabor | BR-11/D8, D6, BR-09, D7 | | BR-11/D8, D6, BR-09 | | BR-11/D8 | |
| OrderPartUsage | BR-11/D8, D7, BR-01 | BR-05 | BR-11/D8, BR-01 (difference) | BR-05 (difference) | BR-11/D8 | D2 (return) |
| Invoice | BR-03, BR-06 | | D10 | | D10 | |

### 5.3 Algorithms

**Technician — BU (D6)**
```
OLD.is_active = TRUE AND NEW.is_active = FALSE AND
EXISTS(ServiceOrder WHERE lead_technician_id = OLD.technician_id
       AND status IN ('Pending','In Progress','Testing'))
                                       → D6: reassign the technician's active orders first
```

**Vehicle — BI, BU (D9)**
```
NEW.plate_number := UPPER(REPLACE(NEW.plate_number, ' ', ''))
```

**ServiceOrder — BI**
```
1. NEW.status <> 'Pending'            → BR-03: new orders must start as Pending
   NEW.delivered_at IS NOT NULL        → BR-03
2. lead technician is_active = FALSE   → D6
3. COUNT(lead_technician_id = NEW.lead AND status IN BR-02 active) >= 2
                                       → BR-02: technician already leads 2 active orders
4. EXISTS(vehicle_id = NEW.vehicle_id AND status NOT IN ('Delivered','Cancelled'))
                                       → BR-14: vehicle already has an active order
5. m := MAX(intake_mileage) WHERE vehicle_id = NEW.vehicle_id AND status <> 'Cancelled'
   m IS NOT NULL AND NEW.intake_mileage < m
                                       → BR-04: mileage lower than last recorded
```

**ServiceOrder — BU**
```
1. NEW.vehicle_id <> OLD.vehicle_id OR NEW.check_in_at <> OLD.check_in_at
                                       → BR-03: vehicle and check-in time are immutable
2. OLD.status IN ('Delivered','Cancelled') AND (any column changed)
                                       → BR-03: closed orders cannot be changed
3. if NEW.status <> OLD.status:
     (OLD,NEW) not in the section 4 table → BR-03: invalid status transition
     NEW = 'Delivered': no invoice or not Paid → BR-03: order must be invoiced and paid
                         if NEW.delivered_at IS NULL: NEW.delivered_at := NOW()
     NEW = 'Cancelled': invoice exists   → D4: invoiced order cannot be cancelled
4. if NEW.lead_technician_id <> OLD.lead_technician_id (every open order, Ready included;
   closed orders are already rejected in step 2):
     new technician inactive           → D6
     if NEW.status is BR-02 active:
       COUNT(other active orders, EXCLUDING this one) >= 2 → BR-02
5. if NEW.intake_mileage <> OLD.intake_mileage:
     m := MAX(...) excluding this order and Cancelled; NEW < m → BR-04
```

**ServiceOrder — AU (BR-07)**
```
if OLD.status <> 'Cancelled' AND NEW.status = 'Cancelled':
  UPDATE SparePart sp
  JOIN (SELECT part_id, SUM(quantity_used) q FROM OrderPartUsage
        WHERE order_id = NEW.order_id GROUP BY part_id) u ON u.part_id = sp.part_id
  SET sp.stock_quantity = sp.stock_quantity + u.q;
(Usage lines are NOT deleted, for history; D8 makes them immutable.
 Reports do not count lines of cancelled orders.)
```

**ServiceOrder — BD (D1)**
```
always → D1: orders cannot be deleted, set status to Cancelled
```

**OrderLabor — BI**
```
1. editable(NEW.order_id)
2. technician inactive                              → D6
3. technician.specialty <> NEW.operation_category   → BR-09: technician specialty does not match
4. NEW.applied_hourly_rate IS NULL → NEW.applied_hourly_rate := technician.hourly_rate   (D7)
```
(The 10% default discount for fleet customers is **application tier** (BR-08); the database enforces only the 0–20 CHECK.)

**OrderLabor — BU**
```
1. NEW.order_id <> OLD.order_id → BR-11: line cannot be moved to another order
2. editable(OLD.order_id)
3. if technician or category changed: D6 and BR-09 again
```

**OrderLabor — BD**: `editable(OLD.order_id)`

**OrderPartUsage — BI**
```
1. editable(NEW.order_id)
2. NEW.unit_sold_price IS NULL → NEW.unit_sold_price := part.unit_price   (D7)
3. part.stock_quantity < NEW.quantity_used → BR-01: insufficient stock
```
**OrderPartUsage — AI (BR-05)**
```
UPDATE SparePart SET stock_quantity = stock_quantity - NEW.quantity_used WHERE part_id = NEW.part_id;
(CHECK stock_quantity >= 0 is the second line of defense.)
```
**OrderPartUsage — BU**
```
1. NEW.order_id <> OLD.order_id OR NEW.part_id <> OLD.part_id
     → BR-11: change the part by deleting and re-adding the line
2. editable(OLD.order_id)
3. d := NEW.quantity_used - OLD.quantity_used
   d > 0 AND part.stock_quantity < d → BR-01: insufficient stock
```
**OrderPartUsage — AU**: `d <> 0 → stock_quantity := stock_quantity - d`
**OrderPartUsage — BD**: `editable(OLD.order_id)`
**OrderPartUsage — AD (D2)**: `stock_quantity := stock_quantity + OLD.quantity_used`

**Invoice — BI**
```
1. order status <> 'Ready'                                          → BR-03: invoice only for Ready orders
2. NOT EXISTS OrderLabor AND NOT EXISTS OrderPartUsage (this order) → BR-06: order has no lines
3. NEW.payment_status = 'Paid' AND NEW.payment_method IS NULL
                                       → D10: a paid invoice must record the payment method
4. NEW.payment_status = 'Paid' AND NEW.paid_at IS NULL → NEW.paid_at := NOW()
```
**Invoice — BU (D10)**
```
1. order_id / invoice_number / issued_at / tax_rate changed → D10: invoice header is immutable
2. OLD.payment_status = 'Paid' AND NEW.payment_status = 'Pending' → D10: paid invoice cannot revert
3. NEW.payment_status = 'Paid' AND NEW.payment_method IS NULL
                                       → D10: a paid invoice must record the payment method
4. NEW.payment_status = 'Paid' AND NEW.paid_at IS NULL → NEW.paid_at := NOW()
```
**Invoice — BD**: always → `D10: invoices cannot be deleted`

BR-12, BR-13, the BR-08 cap and BR-10: CHECK constraints (report 2.5). The critical-stock warning of BR-05: `v_critical_stock` + application tier.

---

## 6. Views (derived data — report 2.6)

**v_invoice_summary (D3 — no fan-out, line-level rounding)**
```sql
SELECT s.*,  -- invoice columns, parts_total, labor_total, subtotal
       ROUND(s.subtotal * s.tax_rate / 100, 2)              AS tax_amount,
       s.subtotal + ROUND(s.subtotal * s.tax_rate / 100, 2) AS grand_total
FROM (SELECT i.invoice_id, i.invoice_number, i.order_id, i.issued_at, i.tax_rate,
             i.payment_status, i.payment_method, i.paid_at,
             COALESCE(p.parts_total,0)                          AS parts_total,
             COALESCE(l.labor_total,0)                          AS labor_total,
             COALESCE(p.parts_total,0)+COALESCE(l.labor_total,0) AS subtotal
      FROM Invoice i
      LEFT JOIN (SELECT order_id, SUM(ROUND(quantity_used*unit_sold_price, 2)) parts_total
                 FROM OrderPartUsage GROUP BY order_id) p ON p.order_id = i.order_id
      LEFT JOIN (SELECT order_id, SUM(ROUND(duration_hours*applied_hourly_rate*(1-discount_rate/100), 2)) labor_total
                 FROM OrderLabor GROUP BY order_id) l ON l.order_id = i.order_id) s;
```
The application tier shows invoice lines with the same formula: line amount = `ROUND(..., 2)`. Lines, subtotal, tax and grand total then agree to the cent.

**v_technician_workload**: for every technician (LEFT JOIN, including 0), the number of BR-02 active orders led and `is_available = (count < 2 AND is_active)`.

**v_vehicle_mileage (D5)**: `MAX(intake_mileage)` per vehicle with `status <> 'Cancelled'`.

**v_critical_stock**: parts with `stock_quantity <= critical_stock_threshold` (for the BR-05 warning).

---

## 7. Test algorithm

For each rule, **one valid and one invalid** case in `sql/tests/test_business_rules.sql`:

```
for each rule R:
  1. Prepare the minimum data needed (separate test rows; do not touch the seed data)
  2. Run the valid operation       → must NOT raise an error
  3. Run the invalid operation     → the error message must START with 'R:'
  4. For stock rules, compare SparePart.stock_quantity before and after
  5. Clean up: orders and invoices cannot be deleted with DELETE, so the test script
     empties the tables with TRUNCATE at the start and at the end (TRUNCATE does not
     fire DELETE triggers). Existing data is deleted; re-run 02_data_seed.sql if needed.
```
Write the results to `docs/TEST_RESULTS.md` as a table: `Rule | Scenario | Expected | Result (PASS/FAIL)`.
Mandatory coverage: BR-01…BR-14, D1, D2 (UPDATE and DELETE), D3 (invoice with 3 labor + 2 part lines, totals equal to the hand calculation; **rounding:** a single-line invoice with 90.045 and several fleet-discounted lines — lines + subtotal + tax + grand total agree to the cent), D4, D5, D6 (including Technician BU; **an inactive lead is rejected on a Ready order, a Ready order does not count for BR-02**), D7, D8, D9, D10 (including the payment_method check).
**Do not proceed to the next phase if any test FAILs.**

---

## 8. Phases

| Phase | Work | Output | Done when |
|---|---|---|---|
| 0 | Read the report and this plan; verify the `/mcp` connection; list the existing tables in `pitstop` | Short summary and open questions | Approved |
| 1 | Tables, CHECKs, FKs, indexes | `01_schema_ddl.sql` (part 1) | File runs without errors; `SHOW CREATE TABLE` matches the report |
| 2 | Triggers (section 5) | `01_schema_ddl.sql` (part 2) | All created; `SHOW TRIGGERS` matches the matrix |
| 3 | Views (section 6) | `01_schema_ddl.sql` (part 3) | All 4 views can be queried |
| 4 | Business-rule tests (section 7) | `tests/test_business_rules.sql`, `docs/TEST_RESULTS.md` | All PASS |
| 5 | Sample data | `02_data_seed.sql` | The conditions below are met; no trigger raised an error |
| 6 | Business queries | `03_business_queries.sql` | Every query runs and returns meaningful results |
| 7 | Deviations from the report | `docs/DEVIATIONS.md` | D1–D11 and every later approved deviation, with reasons |

### Phase 5 — seed data requirements
- **Entirely fictitious** people; no real national ID or phone numbers (ID: random 11 digits, phone: e.g. `0555 000 xx xx`).
- At least: 12 customers (3 Fleet, with `company_name`), 25 vehicles (several per fleet), 8 technicians (2 per specialty, 1 inactive), 30 parts (5 categories, some below the critical threshold), 40 orders.
- Orders **follow the real life cycle**: INSERT as `Pending` → add lines → advance the status step by step → `Ready` → invoice → `Paid` → `Delivered`. Bypassing triggers with `FOREIGN_KEY_CHECKS` or writing statuses directly is **forbidden**.
- Orders in every status (mostly Delivered, a few Cancelled, a few open). At least 4 `Damage Repair` orders (with insurance data); 10% labor discount on fleet orders.
- Some vehicles have several past orders with increasing mileage.
- `check_in_at` spread over the last 6 months (for a meaningful monthly report).
- `check_in_at`, `issued_at`, `paid_at`, `delivered_at` are given **explicitly as past dates**, with `check_in_at ≤ issued_at ≤ paid_at ≤ delivered_at` for every order. Orders of the same vehicle are inserted in chronological order (BR-04, BR-14).
- `02_data_seed.sql` is **fully re-runnable**: run on its own, it always produces the same result (it resets the schema or clears the data safely; since orders and invoices cannot be deleted, resetting the schema is preferred).

### Phase 6 — minimum queries (questions from report 1.3)
1. Labor revenue per technician (last month / all time), sorted
2. Fastest-consumed parts (excluding cancellations)
3. Number of vehicles currently in the workshop per fleet customer
4. Monthly revenue (from `v_invoice_summary`, Paid only)
5. Parts at critical stock
6. Open and overdue orders (`estimated_delivery_date < CURDATE()`)
7. Technician availability (`v_technician_workload`)
8. Full service history of a vehicle (by plate)
9. Unpaid invoices and the total outstanding amount
10. Insured (Damage Repair) jobs totaled by insurance company
Each query has an English comment stating which question it answers.
