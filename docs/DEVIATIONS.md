# PitStop — Deviations from the Design Report

| | |
|---|---|
| Report | `docs/Squad_12_Assigment1.pdf` (Assignment 1, Part 2: Developer & Database Designer Report) |
| Implementation | `sql/01_schema_ddl.sql`, `sql/02_data_seed.sql`, `sql/03_business_queries.sql` |
| Evidence | `sql/tests/test_business_rules.sql`, results in `docs/TEST_RESULTS.md` (131 tests, 131 PASS) |
| Rule | Where the report and `docs/PLAN.md` disagree, PLAN.md wins. Every such point is listed here with its reason. |

The schema itself (8 tables, columns, types, NOT NULL / UNIQUE / DEFAULT, CHECK conditions, FK actions) follows report sections 2.3 and 2.5 exactly. The deviations below **add** rules or **tighten** existing ones. None of them removes a rule from the report.

"Test #" refers to the numbered rows in `docs/TEST_RESULTS.md`.

---

## 1. Planned decisions (D1–D11)

### D1 — Service orders are never deleted
- **Report:** 2.5 gives `OrderLabor.order_id` and `OrderPartUsage.order_id` `ON DELETE CASCADE`, and adds that "in practice orders are never deleted: they are moved to 'Cancelled'". That last point is a convention only; nothing enforces it.
- **Change:** `trg_serviceorder_bd` rejects every DELETE on `ServiceOrder` with `D1: orders cannot be deleted, set status to Cancelled`. The FK actions stay exactly as in the report.
- **Reason:** MySQL does not fire triggers for rows removed by a cascade. Deleting an order would silently drop its part lines without the stock-return trigger, so stock would drift from the shelf (the problem in report 1.3). Cancelling instead returns the parts through BR-07.
- **Consequence:** the `ON DELETE CASCADE` rules on the line tables can no longer fire. They remain in the schema as written in the report.
- **Evidence:** Test #85 (delete rejected). The valid path, cancel instead, is covered by #91–94 and #66.

### D2 — Stock also follows changed and deleted part lines
- **Report:** BR-05 only describes the deduction when a part is **added**.
- **Change:** `trg_orderpartusage_bu` / `_au` adjust stock by the difference when `quantity_used` changes, re-checking BR-01 for an increase. `trg_orderpartusage_ad` returns the quantity of a deleted line. Moving a line to another order or part is rejected (`BR-11: change the part by deleting and re-adding the line`).
- **Reason:** without these triggers, correcting a quantity or removing a wrong line would leave the stock wrong forever.
- **Evidence:** Tests #34–37 (quantity up/down), #38–39 (increase above stock rejected, stock unchanged), #40 (part change rejected), #41–42 (delete returns stock).

### D3 — Invoice totals: no fan-out, and line-level rounding
- **Report:** 2.6 defines `v_invoice_summary` as parts total + discounted labor total, times `(1 + tax_rate/100)`. It gives no join strategy and no rounding rule.
- **Change:**
  1. Parts and labor are aggregated in **separate subqueries** and then joined to `Invoice`.
  2. **Rounding (approved after Phase 3):** every labor and part line is rounded to 2 decimals first. `subtotal` is the sum of the rounded lines, `tax_amount = ROUND(subtotal × tax_rate / 100, 2)` and `grand_total = subtotal + tax_amount`.
- **Reason:**
  1. Joining both 1:N line tables in one query multiplies the rows (fan-out). With 2 labor and 2 part lines the naive join doubled both totals (parts 3673.00 instead of 1836.50 in the Phase 3 smoke test).
  2. Rounding only at the end made the printed invoice not add up. Example: one fleet labor line 1.00 h × 100.05 × 0.90 = 90.045 showed 90.05 + tax 18.01 = 108.06, but `grand_total` was 108.05. With line rounding, the lines, subtotal, tax and grand total always agree to the cent. The application shows line amounts with the same formula.
- **Evidence:** Tests #67–71 (3 labor + 2 part lines vs. hand calculation), #115–121 (fleet invoice with discounted lines, tie-out checks), #125–128 (the 90.045 case: 90.05 + 18.01 = 108.06). In the seed data all 33 invoices tie out (Phase 5 check).

### D4 — An invoiced order cannot be cancelled
- **Report:** BR-03 says "any order not yet delivered may be Cancelled". That also covers a Ready order that already has an invoice.
- **Change:** `trg_serviceorder_bu` rejects `→ Cancelled` when an invoice exists (`D4: invoiced order cannot be cancelled`). Pending, In Progress, Testing and uninvoiced Ready orders can still be cancelled.
- **Reason:** an invoice is a legal document (D10). Cancelling the order would leave a valid invoice for work that "never happened" and would return parts that were billed.
- **Evidence:** Test #65 (rejected), #66 (Ready order without invoice cancelled).

### D5 — Cancelled orders do not count for mileage
- **Report:** BR-04 compares with "the highest mileage recorded for the same vehicle in earlier orders". 2.6 defines `v_vehicle_mileage` as `MAX(intake_mileage)` over the vehicle's orders. Both include cancelled orders.
- **Change:** BR-04 (insert and update) and `v_vehicle_mileage` ignore orders with status `Cancelled`.
- **Reason:** an order opened with a mistyped mileage and then cancelled would otherwise block every later check-in of that vehicle. Seed order 10 shows the case: 1,345,000 km typed instead of 134,500, cancelled at once, then re-entered as order 11.
- **Evidence:** Tests #100–102. Seed orders 10/11.

### D6 — Inactive technicians
- **Report:** 2.3 defines `Technician.is_active` ("still employed, set by HR") but no rule uses it.
- **Change:**
  - An inactive technician cannot become the lead of a new order, and cannot receive a labor line (insert or technician change).
  - **Lead change (approved after Phase 3):** the check runs on every open order, Ready included. The BR-02 count still applies only to active statuses.
  - **Technician BU (approved after Phase 0):** a technician who leads active orders (`Pending`, `In Progress`, `Testing`) cannot be set to `is_active = FALSE`. Error: `D6: reassign the technician's active orders first`.
  - `v_technician_workload.is_available` is false for inactive technicians.
- **Reason:** gives `is_active` a meaning, so no active or Ready order is led by someone who no longer works there. The Ready-order gap was found by an automated security review. PLAN.md 5.3 first checked D6 only for active statuses, which contradicted D6 itself.
- **Evidence:** Tests #13, #23, #104, #106 (Ready order), #107–109 (Technician BU), #112.

### D7 — Rate and price snapshot are filled automatically
- **Report:** 2.6 and 3.4 say `applied_hourly_rate` and `unit_sold_price` are copied at insert time. The report leaves the copying to the API.
- **Change:** when the value is not given (NULL or omitted), `trg_orderlabor_bi` copies the technician's current `hourly_rate` and `trg_orderpartusage_bi` copies the part's current `unit_price`. An explicitly given value is kept.
- **Reason:** the historical price is then correct even if a client forgets to send it. Verified in Phase 1: MySQL evaluates NOT NULL and CHECK **after** the BEFORE INSERT trigger, so the trigger can fill a NOT NULL column.
- **Evidence:** Tests #17–19, #28. Seed: the 1 September 2026 rate change (600 → 650) and price change (290 → 320) leave earlier lines unchanged (business query Q11).

### D8 — Line lock extended to delivered and cancelled orders
- **Report:** BR-11 locks labor and part lines only after an invoice is issued.
- **Change:** lines can be added, changed or deleted only while the order is `Pending`, `In Progress`, `Testing` or `Ready` **and** has no invoice (`sp_assert_order_editable`). Error: `BR-11: lines of an invoiced, delivered or cancelled order are locked`.
- **Reason:** completes BR-11. Without it, deleting a line of a cancelled order would return its parts to stock a second time (BR-07 already returned them).
- **Evidence:** Test #52 (editable in Ready), #84 (Delivered), #95–98 (Cancelled, no second stock return), #58–64 (after invoice).

### D9 — Plates are normalized
- **Report:** 2.3 gives `plate_number VARCHAR(10) UNIQUE` with the example "34 ABC 123".
- **Change:** `trg_vehicle_bi` / `_bu` store the plate without spaces and in upper case (`UPPER(REPLACE(plate, ' ', ''))`). Queries normalize the search value the same way (Q8).
- **Reason:** "34 ABC 123" and "34abc123" are the same vehicle. Without normalization the UNIQUE constraint would accept both.
- **Evidence:** Tests #1–5 (normalized on insert and update, duplicate in another format rejected).

### D10 — Invoices are immutable legal records
- **Report:** 2.6 ends with "the invoice is therefore legally stable", but only BR-11 protects the lines. The invoice row itself could be changed or deleted.
- **Change:**
  - `trg_invoice_bd` rejects every DELETE.
  - `trg_invoice_bu` rejects changes to `order_id`, `invoice_number`, `issued_at` and `tax_rate`, and rejects `Paid → Pending`.
  - **Payment method (approved after Phase 0):** `trg_invoice_bi` and `_bu` reject `payment_status = 'Paid'` with an empty `payment_method` (`D10: a paid invoice must record the payment method`). The report's CHECK stays as a second line of defense.
  - `paid_at` is filled with `NOW()` when a payment is recorded without a time.
- **Reason:** makes the "legally stable" claim true. The payment-method check gives a rule-coded message instead of the generic CHECK error 3819, because the trigger can fill `paid_at` but cannot guess the method.
- **Evidence:** Tests #56, #73–79, #123–124.

### D11 — Model year upper bound stays fixed
- **Report:** 2.5 `CHECK (model_year BETWEEN 1980 AND 2027)`.
- **Change:** none. The CHECK is implemented exactly as written.
- **Reason / known limit:** MySQL does not allow non-deterministic functions such as `YEAR(NOW())` in a CHECK constraint, so the bound cannot follow the calendar. The upper bound has to be raised by hand (for example in 2027 for 2028 models), or the check moved to a trigger.
- **Evidence:** not tested separately; the constraint is visible in `information_schema.CHECK_CONSTRAINTS`.

---

## 2. Other changes approved during the build

| Change | Where | Reason | Evidence |
|---|---|---|---|
| **Stock lock in the trigger** (approved after Phase 2) | `trg_orderpartusage_bi` and `_bu` read the `SparePart` row with `SELECT ... FOR UPDATE` before the BR-01 check. | Report 3.4 puts this lock in the API. Keeping it in the trigger as well means a client that skips the lock still cannot double-allocate the last part, and gets the rule-coded `BR-01` error instead of the generic CHECK failure. BR-02 and BR-14 locking stays in the API as the report describes. | `sql/tests/concurrency_demo.sql`, scenario 2 (two Workbench sessions) |
| **Helper procedure** `sp_assert_order_editable` | `01_schema_ddl.sql`, part 2 | One implementation of the BR-11/D8 check, shared by the five line triggers. | Tests #52, #58–63, #84, #95–98 |
| **Extra indexes** `ServiceOrder(status)`, `(vehicle_id, status)`, `(lead_technician_id, status)` | `01_schema_ddl.sql`, part 1 | Speed up the status lookups in the BR-02, BR-04 and BR-14 triggers. No effect on behavior. | `information_schema.STATISTICS` |
| **Named constraints** `chk_<table>_<purpose>`, `fk_<child>_<parent>`, `uq_<table>_<column>` | `01_schema_ddl.sql` | Readable error messages and stable names for tests. | Tests #7, #8, #21 match the CHECK names |
| **CHECK split** | SparePart, OrderPartUsage | Where the report lists several conditions in one CHECK row, they are separate named CHECKs. The combined condition is identical; the error names the exact condition. | `information_schema.CHECK_CONSTRAINTS` (18 CHECKs) |
| **Tests and seed clear the tables with TRUNCATE** | `02_data_seed.sql`, `tests/test_business_rules.sql` | Orders and invoices cannot be deleted (D1, D10). TRUNCATE does not fire DELETE triggers, so both scripts are fully re-runnable. Running the tests deletes existing data; reload with `02_data_seed.sql`. | Seed run twice in Workbench without errors (12 / 40 / 33) |

---

## 3. Rules that stay in the application tier

These are **not** deviations. The report already assigns them to the application, and the database provides the supporting data.

| Rule | Database side | Application side |
|---|---|---|
| BR-05 warning | `v_critical_stock` (stock ≤ threshold) | Showing the warning to the warehouse manager |
| BR-08 fleet default | `CHECK discount_rate BETWEEN 0 AND 20` | Pre-filling 10% for fleet customers (the seed does this for every fleet labor line) |
| Concurrency for BR-02 / BR-14 | Triggers check the rules on every write | `SELECT ... FOR UPDATE` on the technician / vehicle row inside the API transaction (report 3.4) |

---

## 4. Environment notes and known limits

| Topic | Note |
|---|---|
| Table name case | The server runs with `lower_case_table_names = 1` (Windows). MySQL stores table names in lower case (`serviceorder`, `orderpartusage`, …), so `SHOW CREATE TABLE` shows them that way. Names are case-insensitive in queries, so the report's CamelCase names (`ServiceOrder`) still work everywhere. |
| Object owner | Objects created by running `01_schema_ddl.sql` in Workbench as root have `DEFINER = root@localhost`; objects created through the `claude_dev` account have that user as definer. Behavior is the same. A non-owner cannot read a procedure body in `information_schema`. |
| BR-13 and time zone | `CHECK (estimated_delivery_date >= DATE(check_in_at))` takes the date of a TIMESTAMP in the **session** time zone (currently SYSTEM = Türkiye). If the API connects with a different time zone (for example UTC), check-ins close to midnight can shift by one day. The API should use the Türkiye time zone for its sessions. |
| `log_bin_trust_function_creators` | Must be `1` on this server (binary logging is on) so that a non-SUPER account can create triggers. Set once with `SET PERSIST`. |
| Relative dates in queries | Q1 ("last 30 days") and Q6 / Q9 (overdue, days open) use `CURDATE()`. The seed data assumes today = 2026-11-19, so these figures change when the queries run on another day. |
