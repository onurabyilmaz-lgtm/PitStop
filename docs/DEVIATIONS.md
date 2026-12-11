# PitStop — Deviations from the Design Report

| | |
|---|---|
| Report | `docs/Squad_12_Assigment1.pdf` (Assignment 1, Part 2: Developer & Database Designer Report) |
| Implementation | `sql/01_schema_ddl.sql`, `sql/02_data_seed.sql`, `sql/03_business_queries.sql` |
| Evidence | `sql/tests/test_business_rules.sql`, results in `docs/TEST_RESULTS.md` (242 tests, 242 PASS); `sql/tests/04_attack_tests.sql` (sections 2 and 3); `sql/tests/concurrency_demo.sql` |
| Rule | Where the report and `docs/PLAN.md` disagree, PLAN.md wins. Every such point is listed here with its reason. |

The schema itself (8 tables, columns, types, NOT NULL / UNIQUE / DEFAULT, CHECK conditions, FK actions) follows report sections 2.3 and 2.5 exactly, with one approved exception: `Customer.phone_number` is `VARCHAR(20)` instead of `VARCHAR(15)` (D15). The legal requirements D23–D25 add one table (`InvoiceSequence`) and two views (`v_invoice_numbering_audit`, `v_customer_masked`). The deviations below **add** rules or **tighten** existing ones. None of them removes a rule from the report.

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

## 2. Data-quality decisions (D12–D22)

Approved on 2026-12-03 after the attack test `sql/tests/04_attack_tests.sql` reported 33 of 41 attacks as open (bad data accepted). These decisions close the gaps that are about **data quality**. They only add or tighten rules; no table, column or rule from the report is removed. CHECK names follow `chk_<table>_<field>`. The one trigger rule (D20) raises `SQLSTATE '45000'` with a `D20:` message.

### D12 — Insurance fields cannot be blank (BR-10 gap)
- **Report:** BR-10 requires `insurance_company` and `insurance_claim_no` for Damage Repair. `''` or `'  '` satisfied the `IS NOT NULL` test.
- **Change:** `chk_serviceorder_insurance` now also requires each field to be NULL or to contain a non-whitespace character (`REGEXP_LIKE(x, '[^[:space:]]')`), so `''`, `'  '`, a TAB or a line break do not count. Damage Repair still needs both.
- **Evidence:** tests #177–182; attacks 17, 18.

### D13 — Required text fields cannot be blank
- **Change:** `REGEXP_LIKE(x, '[^[:space:]]')` (at least one non-whitespace character) on `Customer.first_name/last_name`, `Technician.first_name/last_name`, `Vehicle.brand/model`, `SparePart.part_name` (`chk_<table>_<field>`). `Customer.company_name` is NULL or non-blank in the same sense (`chk_customer_company_name`), so a fleet cannot pass `chk_customer_fleet_company` with `''`. `[:space:]` covers spaces, TAB, CR and LF, so values made only of those are rejected too (`TRIM` would remove spaces only).
- **Evidence:** tests #146–159, #174–176; attacks 13, 14, 15.

### D14 — Plate format (extends D9)
- **Change:** `trg_vehicle_bi` / `_bu` now remove **every** character that is not a letter or digit (`REGEXP_REPLACE(plate, '[^[:alnum:]]', '')`, so spaces, TAB, `-`, `.` …) and then apply `UPPER`. `chk_vehicle_plate` checks the stored plate against `^(0[1-9]|[1-7][0-9]|8[01])[A-Z]{1,3}[0-9]{2,4}$` (province 01–81, 1–3 letters, 2–4 digits).
- **Note:** the CHECK uses `REGEXP_LIKE(..., 'c')` (case-sensitive), because the column collation `utf8mb4_0900_ai_ci` would otherwise let `[A-Z]` match lower case. Turkish letters (Ç, Ş, …) are kept by the trigger and rejected by the CHECK.
- **Test change:** test #4/#5 used the plate `' 06 xyz 9 '` (one digit), which is not a valid Turkish plate; it is now `' 06 xyz 99 '` → `06XYZ99`. The rule under test (normalization on update) is unchanged.
- **Evidence:** tests #1–5, #160–170; attacks 1–4.

### D15 — Phone numbers are normalized
- **Change:** new triggers `trg_customer_bi` / `_bu` remove every non-digit and turn a 12-digit number starting with country code `90` into `0` + 10 digits. `chk_customer_phone` checks `^0[0-9]{10}$`. `'0555 900 00 01'`, `'05559000001'` and `'+90 555 900 0001'` are now one value for `uq_customer_phone`.
- **Column change (approved):** `phone_number` widened from `VARCHAR(15)` to `VARCHAR(20)`, so formatted input such as `'+90 555 123 45 67'` (17 characters) fits before the trigger normalizes it. The stored value is always 11 digits.
- **Evidence:** tests #132–139; attacks 7, 8, 9.

### D16 — National ID / tax number format
- **Change:** `chk_customer_national_id`: `^[0-9]{10,11}$` (11-digit TCKN or 10-digit VKN). The checksum of the TCKN is not verified.
- **Evidence:** tests #140–142; attacks 10, 11.

### D17 — E-mail format
- **Change:** `chk_customer_email`: NULL or `^[^@ ]+@[^@ ]+[.][^@ ]+$`. `[.]` is used instead of `\.` because a backslash inside a MySQL string literal is consumed as an escape, which would turn the dot into "any character".
- **Evidence:** tests #143–145; attack 12.

### D18 — VIN format
- **Change:** `chk_vehicle_vin_format`: `^[A-Z0-9]{17}$`, case-sensitive (`'c'`). I, O and Q are **not** excluded (ISO 3779 excludes them, but the test data `VINTEST…`, `ATKVIN…` contains them). `chk_vehicle_vin_length` stays.
- **Evidence:** tests #171–173; attacks 5, 6.

### D19 — Chronological order of times
- **Change:** `chk_serviceorder_delivered_after_checkin` (`delivered_at IS NULL OR delivered_at >= check_in_at`) and `chk_invoice_paid_after_issued` (`paid_at IS NULL OR paid_at >= issued_at`).
- **Change (estimated delivery):** `chk_serviceorder_est_delivery` (BR-13) widened to `estimated_delivery_date BETWEEN DATE(check_in_at) AND DATE(check_in_at) + INTERVAL 365 DAY`. `check_in_at` is in the same row, so a CHECK is enough; no trigger is needed. The lower bound is BR-13 unchanged.
- **Not covered:** `issued_at >= check_in_at` spans two tables and cannot be a CHECK. Attack 23 (invoice dated 1990) is closed by D24 instead, because such an invoice is older than the last issued invoice.
- **Evidence:** tests #188–191, #196–199; attacks 20, 21, 22, 25.

### D20 — No check-in or invoice in the future
- **Change:** MySQL does not allow `NOW()` in a CHECK, so `trg_serviceorder_bi` and `trg_invoice_bi` reject `check_in_at` / `issued_at` later than `NOW() + INTERVAL 1 HOUR` (`D20: check-in time cannot be in the future`, `D20: invoice date cannot be in the future`). The hour absorbs clock differences between client and server. Past times stay allowed (late data entry; the seed is back-dated); for invoices D24 adds a lower bound, the date of the last issued invoice. Both columns are immutable after insert (BR-03, D10), so no update check is needed.
- **Evidence:** tests #183–184, #192, #195; attack 19.

### D21 — Mileage upper bound
- **Change:** `chk_serviceorder_mileage` tightened from `intake_mileage >= 0` to `BETWEEN 0 AND 2000000`. A typo such as 99,999,999 km would otherwise block every later check-in of the vehicle through BR-04. Seed order 10 (1,345,000 km, D5) is still accepted.
- **Evidence:** tests #185–187; attacks 26, 27.

### D22 — Valid VAT rates only
- **Change:** `chk_invoice_tax_rate` tightened from `BETWEEN 0 AND 100` to `IN (0, 1, 10, 20)`, the rates used in Türkiye.
- **Evidence:** tests #193–195; attack 34. A 0% rate stays allowed by design (attack 33).

### Attack test before / after
`sql/tests/04_attack_tests.sql`, 41 attacks, run on the seed data.

| | SAVUNDU (rejected) | ACIK (accepted) |
|---|---|---|
| Before (schema at `893bfb0`) | 8 | 33 |
| After (D12–D22) | 31 | 10 |
| After (D23–D25, section 3) | 33 | 8 |

Closed (ACIK → SAVUNDU): 1–4 (plate, D14), 5\* and 6 (VIN, D18), 7 (phone, D15), 9 (phone, D15), 10–11 (D16), 12 (D17), 13–14 (D13), 15 (D13), 17–18 (D12), 19 (D20), 20, 21–22 and 25 (D19), 26–27 (D21), 34 (D22).
\* Attack 5 was already rejected by the case-insensitive UNIQUE key; it is now rejected by `chk_vehicle_vin_format`. Attack 8 (`+90 …`) was rejected only because the value was too long for `VARCHAR(15)`; it is now rejected for the right reason, as a duplicate phone number.

Still open after D12–D22 (10; attacks 23 and 35 were closed later by D24 and D23, see section 3):

| # | Attack | Why it stays open |
|---|---|---|
| 23 | Invoice dated 1990 | Past dates are allowed by design (D20). `issued_at >= check_in_at` crosses tables; could be added to `trg_invoice_bi` later. |
| 28 | Model year 2027 | By design: D11 keeps the report's bound 1980–2027. |
| 29–32 | Free part, 100× price, 0.01 TL rate, 999,999.99 TL rate | Out of scope (price and rate upper bounds). |
| 33 | VAT 0% | By design: 0% is a legal rate (D22). |
| 35 | Invoice number `X` | Out of scope (invoice number format / gap-free numbering). |
| 37 | 3 × 24 h labor for one technician | Not a data-quality rule; needs a per-technician daily cap (business decision). |
| 39 | Stock set to 1,000,000 by hand | Direct stock writes are a permission matter, not a value rule. |

---

## 3. Legal requirements (D23–D25, Lab 3)

Added on 2026-12-07 for the two legal requirements of Lab 3: gap-free sequential invoice numbers (Turkish tax procedure law, VUK) and protection of personal data (KVKK). They add one table and two views and tighten `trg_invoice_bi`; no existing table, column or rule is removed.

### D23 — Gap-free invoice numbers assigned by the database
- **Before:** the client chose the number. The seed and the API used `PS<year><order id, 6 digits>`, so cancelled orders left gaps (seed: 10, 19 and 34 were never used) and any text, e.g. `X`, was accepted (attack 35).
- **Change:**
  - New table `InvoiceSequence (seq_year SMALLINT PRIMARY KEY, last_no INT NOT NULL, CHECK chk_invoicesequence_last_no last_no >= 0)`: one counter per calendar year.
  - `trg_invoice_bi` assigns `'PS' + YEAR(issued_at) + LPAD(last_no + 1, 6, '0')`, e.g. `PS2026000001`, and updates the counter in the same transaction. Each year starts again at `000001`.
  - A number given by the client is rejected: `D23: invoice number is assigned by the database` (also `''`; `NULL` counts as "not given"). More than 999,999 invoices in one year: `D23: invoice numbers of this year are used up`.
  - D10 is unchanged: the number can never be updated.
- **Locking:** the trigger first runs `INSERT … ON DUPLICATE KEY UPDATE last_no = last_no` on the year's row and then reads it with `SELECT … FOR UPDATE`. The order matters: a `SELECT … FOR UPDATE` on a missing row takes only a gap lock, so two sessions issuing the first invoice of a new year would both pass the read and then deadlock on the insert. The upsert takes the row lock whether or not the row exists. A second session waits on this lock until the first commits or rolls back.
- **No lost numbers:** the counter row is changed inside the invoice's transaction. If the statement fails after numbering (a CHECK such as the VAT rate, the UNIQUE order key, D24) InnoDB undoes the statement together with the trigger's counter update; if the transaction is rolled back, the number is given to the next invoice. Invoices cannot be deleted (D10), so no number disappears later.
- **Column kept as `NOT NULL` without a default.** Verified on MySQL 8.0.46 in strict mode: when `invoice_number` is left out of the INSERT, `NEW.invoice_number` is `NULL` inside the BEFORE trigger and MySQL checks `NOT NULL` only after the trigger (as for D7). There is no "Field doesn't have a default value" error, so no default and no schema change are needed. An explicit `''` arrives as `''` and is rejected.
- **Year:** `YEAR(issued_at)` is evaluated in the session time zone, like BR-13. The server and the API use Türkiye time.
- **Audit:** `v_invoice_numbering_audit` compares each number with the previous number of the same year (`LAG()` over the number order) and returns only problem rows: bad format, gap (first number of a year is not `000001`, or a number is not previous + 1) or date order (dated before the previous number). A healthy database returns 0 rows.
- **Seed:** `02_data_seed.sql` no longer sets numbers and issues invoices in `issued_at` order (orders 13, 21 and 29 wait in Ready until the next order's earlier-dated invoice is issued). The issue dates are unchanged. 10 of 33 invoices keep their old number (orders 1–9 and 13); 23 get a lower number because the old gaps are gone, e.g. order 11 `PS2026000011` → `PS2026000010`, order 36 `PS2026000036` → `PS2026000033`. `03_business_queries.sql` does not depend on a specific number.
- **API:** `POST /orders/{id}/invoice` no longer sends a number and returns the number assigned by the database.
- **Evidence:** tests #200–217, #223–230, #232; attack 35; volume test: 3000 invoices numbered `PS2026000034`…`PS2026003033`, audit 0 rows; `concurrency_demo.sql` scenario 3 (two sessions: the second waits, numbers are consecutive; after a ROLLBACK the next invoice reuses the number).

### D24 — Invoices in date order
- **Change:** `trg_invoice_bi` rejects an invoice dated before the last issued invoice: `D24: invoice date is earlier than the last issued invoice`. Equal times are allowed. Number order and date order are therefore the same, and back-dated invoices (attack 23, an invoice dated 1990) are rejected.
- **Implementation:** checked after the sequence row is locked, with locking reads (`FOR SHARE`), because a plain read inside a REPEATABLE READ transaction could use an older snapshot and miss an invoice committed by another session meanwhile:
  - the last invoice of the same year is found by its number (`PS<year><last_no>`, unique index);
  - an invoice of a later year makes the new one back-dated (`InvoiceSequence` rows with `seq_year > year AND last_no > 0`).
- **Known limit:** `issued_at` defaults to the start time of the INSERT statement. If two sessions start an invoice in the same instant and the later-started one gets the lock first, the waiting one can be one second older and gets D24 (409). Retrying issues the invoice. Timestamps have one-second resolution, so this needs both starts to straddle a second boundary within the lock wait.
- **Evidence:** tests #218–222, #231; attack 23.

### D25 — KVKK: masked customer view
- **Change:** `v_customer_masked` (`SQL SECURITY DEFINER`) lists every customer with: `customer_id`, `customer_type`, `company_name` (a company name is not personal data, shown in full), `customer_name` = first name + initial of the last name (`Ahmet Y.`), `phone_number` = `0555 *** ** 01`, `email` = `a***@alanadi.com` (NULL stays NULL), `national_id_or_tax_no` with only the last 2 digits visible (`*********01`), `created_at`.
- **Access:** a role that can read the view but not `Customer` is an administrator task, so it is in a separate script, `sql/admin/kvkk_roles.sql`, to be run by root (`pitstop_kvkk_reader`: SELECT on the masked view and on the operational tables and views, nothing on `Customer`). It is not run by `claude_dev` and not part of the build.
- **Plate and VIN are not masked**, on purpose:
  - they identify the **vehicle**, and the workshop cannot do its job without them: check-in, BR-14, the service history (Q8), insurance claims and the invoice all use the plate; the VIN is needed to order the right parts;
  - the masked view covers the `Customer` table, which holds the direct identifiers (name, phone, e-mail, ID number). A plate becomes personal data only when it is joined to these, and that join is exactly what the masked view breaks;
  - KVKK allows processing that is necessary for the service contract (art. 5/2-c) and requires data to be limited to the purpose (art. 4); plate and VIN are the minimum needed for the service, the contact data is not.
- **Evidence:** tests #233–242 (exact masked values, fleet company name, NULL e-mail, no raw phone / e-mail / ID number / last name in any view column, column list).

### Attack test after D23–D25
| | SAVUNDU (rejected) | ACIK (accepted) |
|---|---|---|
| Before (D12–D22) | 31 | 10 |
| After (D23–D25) | 33 | 8 |

Closed: 23 (`D24: invoice date is earlier than the last issued invoice`), 35 (`D23: invoice number is assigned by the database`). Attack 36 (existing number in lower case) stays rejected, now by D23 instead of the UNIQUE key.
Test change: the invoice attacks 21, 22, 23, 24, 25, 33 and 34 no longer send an invoice number; otherwise D23 would reject them before the rule they test. Only the invoice-number attacks 35 and 36 still send one.

Still open (8): 28, 29–32, 33, 37, 39 (reasons in the table in section 2).

---

## 4. Other changes approved during the build

| Change | Where | Reason | Evidence |
|---|---|---|---|
| **Stock lock in the trigger** (approved after Phase 2) | `trg_orderpartusage_bi` and `_bu` read the `SparePart` row with `SELECT ... FOR UPDATE` before the BR-01 check. | Report 3.4 puts this lock in the API. Keeping it in the trigger as well means a client that skips the lock still cannot double-allocate the last part, and gets the rule-coded `BR-01` error instead of the generic CHECK failure. BR-02 and BR-14 locking stays in the API as the report describes. | `sql/tests/concurrency_demo.sql`, scenario 2 (two Workbench sessions) |
| **Helper procedure** `sp_assert_order_editable` | `01_schema_ddl.sql`, part 2 | One implementation of the BR-11/D8 check, shared by the five line triggers. | Tests #52, #58–63, #84, #95–98 |
| **Extra indexes** `ServiceOrder(status)`, `(vehicle_id, status)`, `(lead_technician_id, status)` | `01_schema_ddl.sql`, part 1 | Speed up the status lookups in the BR-02, BR-04 and BR-14 triggers. No effect on behavior. | `information_schema.STATISTICS` |
| **Named constraints** `chk_<table>_<purpose>`, `fk_<child>_<parent>`, `uq_<table>_<column>` | `01_schema_ddl.sql` | Readable error messages and stable names for tests. | Tests #7, #8, #21 match the CHECK names |
| **CHECK split** | SparePart, OrderPartUsage | Where the report lists several conditions in one CHECK row, they are separate named CHECKs. The combined condition is identical; the error names the exact condition. | `information_schema.CHECK_CONSTRAINTS` (18 CHECKs before D12–D22, 33 after) |
| **Tests and seed clear the tables with TRUNCATE** | `02_data_seed.sql`, `tests/test_business_rules.sql` | Orders and invoices cannot be deleted (D1, D10). TRUNCATE does not fire DELETE triggers, so both scripts are fully re-runnable. Running the tests deletes existing data; reload with `02_data_seed.sql`. | Seed run twice in Workbench without errors (12 / 40 / 33) |

---

## 5. Rules that stay in the application tier

These are **not** deviations. The report already assigns them to the application, and the database provides the supporting data.

| Rule | Database side | Application side |
|---|---|---|
| BR-05 warning | `v_critical_stock` (stock ≤ threshold) | Showing the warning to the warehouse manager |
| BR-08 fleet default | `CHECK discount_rate BETWEEN 0 AND 20` | Pre-filling 10% for fleet customers (the seed does this for every fleet labor line) |
| Concurrency for BR-02 / BR-14 | Triggers check the rules on every write | `SELECT ... FOR UPDATE` on the technician / vehicle row inside the API transaction (report 3.4) |

---

## 6. Environment notes and known limits

| Topic | Note |
|---|---|
| Table name case | The server runs with `lower_case_table_names = 1` (Windows). MySQL stores table names in lower case (`serviceorder`, `orderpartusage`, …), so `SHOW CREATE TABLE` shows them that way. Names are case-insensitive in queries, so the report's CamelCase names (`ServiceOrder`) still work everywhere. |
| Object owner | Objects created by running `01_schema_ddl.sql` in Workbench as root have `DEFINER = root@localhost`; objects created through the `claude_dev` account have that user as definer. Behavior is the same. A non-owner cannot read a procedure body in `information_schema`. **`claude_dev` cannot drop root-defined views, routines or triggers** (MySQL requires `SYSTEM_USER`), so a root-created schema blocks a re-run of the DDL through `claude_dev`. Since 2026-12-03 all objects are created through `claude_dev`; run the scripts with that account. Known leftover (2026-12-07): the test procedure `zz_attack` was created by root (attack test run in Workbench), so `claude_dev` cannot re-create it; root should run `DROP PROCEDURE pitstop.zz_attack;` once. |
| BR-13 and time zone | `CHECK (estimated_delivery_date >= DATE(check_in_at))` takes the date of a TIMESTAMP in the **session** time zone (currently SYSTEM = Türkiye). If the API connects with a different time zone (for example UTC), check-ins close to midnight can shift by one day. The API should use the Türkiye time zone for its sessions. |
| `log_bin_trust_function_creators` | Must be `1` on this server (binary logging is on) so that a non-SUPER account can create triggers. Set once with `SET PERSIST`. |
| Relative dates in queries | Q1 ("last 30 days") and Q6 / Q9 (overdue, days open) use `CURDATE()`. The seed data assumes today = 2026-11-19, so these figures change when the queries run on another day. |
