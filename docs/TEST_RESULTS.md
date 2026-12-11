# PitStop — Business-Rule Test Results (Phase 4, updated for D23–D25)

| | |
|---|---|
| Script | `sql/tests/test_business_rules.sql` |
| Run | 2026-12-07, MySQL 8.0.46, database `pitstop`, account `claude_dev` (same account as the DBHub MCP, whole file in file order) |
| Schema | `sql/01_schema_ddl.sql` with the data-quality rules D12–D22 and the legal requirements D23–D25 (on top of commit `407f21f`) |
| Result | **242 tests · 242 PASS · 0 FAIL** (131 rule tests + 68 data-quality tests + 43 legal-requirement tests) |

## How the tests work

- The script empties every table with `TRUNCATE` at the start and at the end. Orders and invoices cannot be deleted (D1, D10), and `TRUNCATE` does not fire DELETE triggers. **Any existing data is lost**; run `02_data_seed.sql` again afterwards.
- Each statement runs through a small harness (`zz_expect_ok`, `zz_expect_error`, `zz_check`). The harness catches the error and records PASS/FAIL in `zz_test_result`. It removes itself at the end.
- **Rule-coded errors** must start with the rule code (`BR-xx:` / `Dx:`).
- **CHECK-backed rules** (BR-08 cap, BR-10, BR-13, D12–D19, D21, D22) expect the named CHECK constraint, for example `Check constraint 'chk_orderlabor_discount' is violated.`, because MySQL raises its own message for CHECK constraints.
- **Stock rules** compare `SparePart.stock_quantity` before and after each step, including after a rejected statement (InnoDB rolls back the failed statement together with its trigger effects).
- All test rows use explicit ids, so the run is deterministic.

## Summary per rule

Each rule has at least one valid and one invalid case. For rules that are pure side effects (BR-05, BR-07, D2), the "invalid" side is a value check showing that a rejected statement did not change stock.

| Rule | Tests | PASS | FAIL | Notes |
|---|---|---|---|---|
| BR-01 | 5 | 5 | 0 | insert and update above stock, last unit, stock unchanged after rejection |
| BR-02 | 8 | 8 | 0 | 3rd active order, lead change, Ready orders not counted, `v_technician_workload` |
| BR-03 | 18 | 18 | 0 | full path, skip, backwards, delivery without invoice / unpaid, invoice only when Ready, closed orders frozen, check-in immutable |
| BR-04 | 4 | 4 | 0 | insert and update, equal mileage allowed |
| BR-05 | 7 | 7 | 0 | deduction on insert, `v_critical_stock` boundary (stock = threshold) |
| BR-06 | 2 | 2 | 0 | no lines rejected, parts-only order accepted |
| BR-07 | 4 | 4 | 0 | stock returned on cancel, usage lines kept |
| BR-08 | 2 | 2 | 0 | 20.00 accepted, 20.01 rejected by CHECK. The fleet 10% default is application tier. |
| BR-09 | 3 | 3 | 0 | insert and technician change on update |
| BR-10 | 2 | 2 | 0 | CHECK |
| BR-11 | 10 | 10 | 0 | insert/update/delete on both line tables after invoice, no moving lines |
| BR-12 | 1 | 1 | 0 | no stored totals; the calculated totals are covered by D3 |
| BR-13 | 2 | 2 | 0 | CHECK, same-day delivery accepted |
| BR-14 | 2 | 2 | 0 | second open order rejected, new order after Delivered accepted |
| D1 | 1 | 1 | 0 | delete rejected (the valid path, cancel instead, is covered by BR-07 / D4) |
| D2 | 6 | 6 | 0 | quantity up, quantity down, delete, each with a stock check |
| D3 | 16 | 16 | 0 | 3 labor + 2 part lines vs. hand calculation; fleet rounding; 90.045 case; tie-out checks |
| D4 | 2 | 2 | 0 | invoiced order rejected, Ready order without invoice cancelled |
| D5 | 3 | 3 | 0 | cancelled mileage ignored by BR-04 and `v_vehicle_mileage` |
| D6 | 8 | 8 | 0 | new lead, labor line, lead change on active **and Ready** orders, Technician BU deactivation |
| D7 | 4 | 4 | 0 | rate and price copied when missing, explicit values kept |
| D8 | 6 | 6 | 0 | editable in Ready, locked when Delivered or Cancelled (no second stock return) |
| D9 | 5 | 5 | 0 | insert, update, duplicate in another format (update test uses `' 06 xyz 99 '` since D14) |
| D10 | 10 | 10 | 0 | header immutable, no revert, no delete, payment method required on insert and update, paid_at default |
| D12 | 6 | 6 | 0 | Damage Repair with `''`, `' '`, a TAB insurer and a newline claim number; blank insurer on a Repair order; valid insurer |
| D13 | 17 | 17 | 0 | blank names (customer, technician), company name, part name, brand, model, each also with TAB / newline only; valid technician and part |
| D14 | 11 | 11 | 0 | TAB / dash / dot normalized, duplicate, `X`, spaces, province 00 and 82, 4 letters, boundary 81A1234, update to spaces |
| D15 | 8 | 8 | 0 | `+90` normalized, duplicates with and without spaces, letters, 10 digits, normalization on update |
| D16 | 3 | 3 | 0 | letters, 3 digits, 10-digit tax number accepted |
| D17 | 3 | 3 | 0 | no `@`, no dot in domain, sub-domains accepted |
| D18 | 3 | 3 | 0 | lower case, symbols, VIN with I/O/Q accepted |
| D19 | 8 | 8 | 0 | delivery before check-in (open order and on delivery), payment before invoice, estimated delivery 366 days and 2099 rejected, 365 days accepted; valid payment and delivery |
| D20 | 3 | 3 | 0 | check-in +2 h rejected, +30 min accepted, invoice tomorrow rejected |
| D21 | 3 | 3 | 0 | 2,000,001 rejected, 2,000,000 accepted, update to 9,000,000 rejected |
| D22 | 3 | 3 | 0 | 18 and 37.5 rejected, 10 accepted |
| D23 | 27 | 27 | 0 | automatic number `PS2026000001`, +1 in issue order, manual / `''` / `X` rejected, column left out and explicit NULL accepted, no number used by rejected or rolled-back invoices (ROLLBACK, CHECK failure, duplicate order), year change to `PS2027000001`, audit view 0 rows and a forced gap reported |
| D24 | 6 | 6 | 0 | 1 s earlier and 1990 rejected (no sequence row left), same time accepted, 2026 invoice after a 2027 invoice rejected |
| D25 | 10 | 10 | 0 | `Ahmet Y.`, `0555 *** ** 01`, `a***@alanadi.com`, `*********60`, 10-digit tax number, fleet company name in full, NULL e-mail, no raw phone / e-mail / ID number / last name in the view, column list |

## D3 hand calculations

| Invoice | Lines | Expected | View |
|---|---|---|---|
| 1 (3 labor + 2 parts) | labor 2.00 h × 500 = 1000.00 · 1.00 h × 999 = 999.00 · 1.00 h × 500 × 0.80 = 400.00 · parts 1 × 850.00 · 3 × 45.50 | parts 986.50 · labor 2399.00 · subtotal 3385.50 · tax 677.10 · grand 4062.60 | identical |
| 2 (fleet, 10% discount) | 1.00 × 100.05 × 0.90 = 90.045 → 90.05 · 1.25 × 333.33 × 0.90 = 374.99625 → 375.00 · 0.75 × 350 × 0.90 = 236.25 · part 120.00 | labor 701.30 · subtotal 821.30 · tax 164.26 · grand 985.56 | identical; lines = subtotal, subtotal + tax = grand |
| 3 (single 90.045 line) | 1.00 × 100.05 × 0.90 = 90.045 → 90.05 | subtotal 90.05 · tax 18.01 · grand **108.06** | identical; subtotal + tax = grand |

Under the earlier formula (rounding only at the end), invoice 2 would have shown labor 701.29 although its printed lines add up to 701.30, and invoice 3 would have shown a grand total of 108.05.

## Not covered by these tests

- **Concurrency.** Two sessions adding the last part at the same moment (report 3.4) or issuing invoices at the same moment (D23) cannot be tested in a single session; see `sql/tests/concurrency_demo.sql` and the section below. The part trigger reads the part row with `FOR UPDATE`, and `CHECK stock_quantity >= 0` is the second line of defense.
- **Year change (D23).** Test #226–231 move the session clock to 2027-01-04 with `SET TIMESTAMP` so that D20 accepts a 2027 invoice, and reset it with `SET TIMESTAMP = DEFAULT`.
- **BR-05 warning and the BR-08 fleet default.** Both are application-tier by design; the database side is covered (`v_critical_stock`, discount cap).
- **D20 uses the server clock.** Tests #183, #184 and #192 compute their times with `NOW()`, so they stay valid on any run date. The seed and all other tests use fixed past dates.

## Attack, volume and concurrency tests (2026-12-07)

| Script | Result |
|---|---|
| `sql/tests/04_attack_tests.sql` | 41 attacks: **33 rejected, 8 accepted** (before D23–D25: 31 / 10; before D12–D22: 8 / 33). Closed by D23–D25: 23 (D24) and 35 (D23). The open cases and their reasons are listed in `docs/DEVIATIONS.md`, sections 2 and 3. |
| `sql/tests/05_volume_test.sql` | 3000 full service cycles through all triggers in 24.0 s (19.8 s before D23; the extra time is the sequence lock and the D24 lookups); stock consistent (6000 deducted = 6000 used); 3000 unique valid plates `34A0001`…`34C1000`; invoices `PS2026000034`…`PS2026003033`, `InvoiceSequence.last_no = 3033` = 3033 invoices, `v_invoice_numbering_audit` **0 rows** (41 ms over 3033 invoices); `v_invoice_summary` over 3033 invoices in 29 ms, single invoice by number via `uq_invoice_number` (`const`). |
| `sql/tests/concurrency_demo.sql`, scenario 3 | Run with two real connections (TAB A, TAB B). 3a: A inserts an invoice (`PS2026000034`) and keeps the transaction open; B's INSERT waits (still waiting after 2 s); A commits, B returns after 2007 ms with `PS2026000035`. 3b: A inserts `PS2026000036` and waits; B waits; A rolls back; B gets `PS2026000036`. Result: 3 invoices with consecutive numbers, `last_no = 36`, audit view 0 rows, no gap and no duplicate. |

All scripts leave test rows behind; `02_data_seed.sql` was run afterwards to restore the sample data (12 customers, 25 vehicles, 40 orders, 33 invoices `PS2026000001`…`PS2026000033`, audit view 0 rows).

## All tests

| # | Rule | Scenario | Expected | Actual | Result |
|---|---|---|---|---|---|
| 1 | D9 | plate normalized on insert | no error | no error | PASS |
| 2 | D9 | stored plate has no spaces and is upper case | value = 34ABC123 | 34ABC123 | PASS |
| 3 | D9 | same plate in another format is a duplicate | error LIKE Duplicate entry '34ABC123'% | Duplicate entry '34ABC123' for key 'vehicle.uq_vehicle_plate' | PASS |
| 4 | D9 | plate normalized on update | no error | no error | PASS |
| 5 | D9 | updated plate normalized | value = 06XYZ99 | 06XYZ99 | PASS |
| 6 | BR-13 | estimated delivery on the check-in day | no error | no error | PASS |
| 7 | BR-13 | estimated delivery before check-in | error LIKE Check constraint 'chk_serviceorder_est_delivery'% | Check constraint 'chk_serviceorder_est_delivery' is violated. | PASS |
| 8 | BR-10 | Damage Repair without insurance data | error LIKE Check constraint 'chk_serviceorder_insurance'% | Check constraint 'chk_serviceorder_insurance' is violated. | PASS |
| 9 | BR-10 | Damage Repair with insurer and claim number | no error | no error | PASS |
| 10 | BR-03 | new order must start as Pending | error LIKE BR-03:% | BR-03: new orders must start as Pending | PASS |
| 11 | BR-03 | new order cannot have a delivery time | error LIKE BR-03:% | BR-03: a new order cannot have a delivery time | PASS |
| 12 | BR-14 | second open order for the same vehicle | error LIKE BR-14:% | BR-14: vehicle already has an active order | PASS |
| 13 | D6 | inactive technician cannot lead a new order | error LIKE D6:% | D6: an inactive technician cannot lead an order | PASS |
| 14 | BR-02 | second active order for one lead is allowed | no error | no error | PASS |
| 15 | BR-02 | third active order for one lead | error LIKE BR-02:% | BR-02: technician already leads 2 active orders | PASS |
| 16 | BR-09 | specialty matches the operation category | no error | no error | PASS |
| 17 | D7 | missing rate copied from technician | value = 500.00 | 500.00 | PASS |
| 18 | D7 | explicit rate is accepted | no error | no error | PASS |
| 19 | D7 | explicit rate is not overwritten | value = 999.00 | 999.00 | PASS |
| 20 | BR-08 | discount at the 20 percent cap | no error | no error | PASS |
| 21 | BR-08 | discount above 20 percent | error LIKE Check constraint 'chk_orderlabor_discount'% | Check constraint 'chk_orderlabor_discount' is violated. | PASS |
| 22 | BR-09 | specialty does not match the category | error LIKE BR-09:% | BR-09: technician specialty does not match the operation category | PASS |
| 23 | D6 | inactive technician gets no labor line | error LIKE D6:% | D6: an inactive technician cannot be assigned labor | PASS |
| 24 | BR-11 | labor line editable while the order is open | no error | no error | PASS |
| 25 | BR-11 | labor line cannot move to another order | error LIKE BR-11:% | BR-11: line cannot be moved to another order | PASS |
| 26 | BR-09 | technician change re-checks the specialty | error LIKE BR-09:% | BR-09: technician specialty does not match the operation category | PASS |
| 27 | BR-05 | part line added without a price | no error | no error | PASS |
| 28 | D7 | missing price copied from the catalog | value = 850.00 | 850.00 | PASS |
| 29 | BR-05 | stock reduced by the quantity (5 - 2) | value = 3 | 3 | PASS |
| 30 | BR-01 | quantity above stock | error LIKE BR-01:% | BR-01: insufficient stock | PASS |
| 31 | BR-01 | rejected line leaves stock unchanged | value = 1 | 1 | PASS |
| 32 | BR-01 | last unit in stock can be used | no error | no error | PASS |
| 33 | BR-05 | stock reaches zero | value = 0 | 0 | PASS |
| 34 | D2 | quantity increased (2 -> 3) | no error | no error | PASS |
| 35 | D2 | stock follows the increase (3 - 1) | value = 2 | 2 | PASS |
| 36 | D2 | quantity decreased (3 -> 1) | no error | no error | PASS |
| 37 | D2 | stock follows the decrease (2 + 2) | value = 4 | 4 | PASS |
| 38 | BR-01 | quantity increase above stock | error LIKE BR-01:% | BR-01: insufficient stock | PASS |
| 39 | BR-01 | rejected update leaves stock unchanged | value = 4 | 4 | PASS |
| 40 | BR-11 | part of a line cannot be changed | error LIKE BR-11:% | BR-11: change the part by deleting and re-adding the line | PASS |
| 41 | D2 | part line deleted | no error | no error | PASS |
| 42 | D2 | deleted quantity returned to stock | value = 1 | 1 | PASS |
| 43 | BR-05 | second part line | no error | no error | PASS |
| 44 | BR-05 | stock reduced (20 - 3) | value = 17 | 17 | PASS |
| 45 | BR-03 | a state cannot be skipped (Pending -> Testing) | error LIKE BR-03:% | BR-03: invalid status transition | PASS |
| 46 | BR-03 | Pending -> In Progress | no error | no error | PASS |
| 47 | BR-03 | In Progress -> Testing | no error | no error | PASS |
| 48 | BR-03 | Testing -> Ready | no error | no error | PASS |
| 49 | BR-03 | status cannot move backwards (Ready -> Testing) | error LIKE BR-03:% | BR-03: invalid status transition | PASS |
| 50 | BR-03 | delivery without an invoice | error LIKE BR-03:% | BR-03: order must be invoiced and paid before delivery | PASS |
| 51 | BR-03 | check-in time is immutable | error LIKE BR-03:% | BR-03: vehicle and check-in time are immutable | PASS |
| 52 | D8 | lines editable in Ready before the invoice | no error | no error | PASS |
| 53 | BR-02 | a Ready order no longer counts as active | no error | no error | PASS |
| 54 | BR-06 | invoice for an order without lines | error LIKE BR-06:% | BR-06: order has no lines | PASS |
| 55 | BR-03 | invoice for an order that is not Ready | error LIKE BR-03:% | BR-03: invoice only for Ready orders | PASS |
| 56 | D10 | paid invoice without payment method (insert) | error LIKE D10:% | D10: a paid invoice must record the payment method | PASS |
| 57 | BR-03 | invoice for a Ready order | no error | no error | PASS |
| 58 | BR-11 | no new labor line after the invoice | error LIKE BR-11:% | BR-11: lines of an invoiced, delivered or cancelled order are locked | PASS |
| 59 | BR-11 | no labor change after the invoice | error LIKE BR-11:% | BR-11: lines of an invoiced, delivered or cancelled order are locked | PASS |
| 60 | BR-11 | no labor delete after the invoice | error LIKE BR-11:% | BR-11: lines of an invoiced, delivered or cancelled order are locked | PASS |
| 61 | BR-11 | no new part line after the invoice | error LIKE BR-11:% | BR-11: lines of an invoiced, delivered or cancelled order are locked | PASS |
| 62 | BR-11 | no part change after the invoice | error LIKE BR-11:% | BR-11: lines of an invoiced, delivered or cancelled order are locked | PASS |
| 63 | BR-11 | no part delete after the invoice | error LIKE BR-11:% | BR-11: lines of an invoiced, delivered or cancelled order are locked | PASS |
| 64 | BR-11 | locked lines leave stock unchanged | value = 4 | 4 | PASS |
| 65 | D4 | invoiced order cannot be cancelled | error LIKE D4:% | D4: invoiced order cannot be cancelled | PASS |
| 66 | D4 | Ready order without invoice can be cancelled | no error | no error | PASS |
| 67 | D3 | invoice 1 parts_total | value = 986.50 | 986.50 | PASS |
| 68 | D3 | invoice 1 labor_total | value = 2399.00 | 2399.00 | PASS |
| 69 | D3 | invoice 1 subtotal | value = 3385.50 | 3385.50 | PASS |
| 70 | D3 | invoice 1 tax_amount (20 percent) | value = 677.10 | 677.10 | PASS |
| 71 | D3 | invoice 1 grand_total | value = 4062.60 | 4062.60 | PASS |
| 72 | BR-12 | Invoice stores no total columns | value = 0 | 0 | PASS |
| 73 | D10 | tax rate is immutable | error LIKE D10:% | D10: invoice header is immutable | PASS |
| 74 | D10 | invoice number is immutable | error LIKE D10:% | D10: invoice header is immutable | PASS |
| 75 | D10 | paid invoice without payment method (update) | error LIKE D10:% | D10: a paid invoice must record the payment method | PASS |
| 76 | D10 | payment recorded with a method | no error | no error | PASS |
| 77 | D10 | paid_at filled automatically | value = 1 | 1 | PASS |
| 78 | D10 | paid invoice cannot revert to Pending | error LIKE D10:% | D10: paid invoice cannot revert | PASS |
| 79 | D10 | invoice cannot be deleted | error LIKE D10:% | D10: invoices cannot be deleted | PASS |
| 80 | BR-03 | Ready -> Delivered after payment | no error | no error | PASS |
| 81 | BR-03 | delivered_at filled automatically | value = 1 | 1 | PASS |
| 82 | BR-03 | a delivered order is frozen | error LIKE BR-03:% | BR-03: closed orders cannot be changed | PASS |
| 83 | BR-03 | a delivered order cannot be cancelled | error LIKE BR-03:% | BR-03: closed orders cannot be changed | PASS |
| 84 | D8 | lines of a delivered order are locked | error LIKE BR-11:% | BR-11: lines of an invoiced, delivered or cancelled order are locked | PASS |
| 85 | D1 | orders cannot be deleted | error LIKE D1:% | D1: orders cannot be deleted, set status to Cancelled | PASS |
| 86 | BR-04 | new order with lower mileage | error LIKE BR-04:% | BR-04: intake mileage is lower than the last recorded mileage | PASS |
| 87 | BR-04 | new order with equal mileage | no error | no error | PASS |
| 88 | BR-14 | new order allowed once the previous one is Delivered | value = 2 | 2 | PASS |
| 89 | BR-04 | mileage lowered on update | error LIKE BR-04:% | BR-04: intake mileage is lower than the last recorded mileage | PASS |
| 90 | BR-04 | mileage raised on update | no error | no error | PASS |
| 91 | BR-07 | stock before cancel (10 - 2) | value = 8 | 8 | PASS |
| 92 | BR-07 | order cancelled | no error | no error | PASS |
| 93 | BR-07 | parts returned to stock on cancel | value = 10 | 10 | PASS |
| 94 | BR-07 | usage lines kept for history | value = 1 | 1 | PASS |
| 95 | D8 | line of a cancelled order cannot be deleted | error LIKE BR-11:% | BR-11: lines of an invoiced, delivered or cancelled order are locked | PASS |
| 96 | D8 | no second stock return | value = 10 | 10 | PASS |
| 97 | D8 | line of a cancelled order cannot be changed | error LIKE BR-11:% | BR-11: lines of an invoiced, delivered or cancelled order are locked | PASS |
| 98 | D8 | no new line on a cancelled order | error LIKE BR-11:% | BR-11: lines of an invoiced, delivered or cancelled order are locked | PASS |
| 99 | BR-03 | a cancelled order is frozen | error LIKE BR-03:% | BR-03: closed orders cannot be changed | PASS |
| 100 | D5 | cancelled mileage does not block a lower reading | no error | no error | PASS |
| 101 | D5 | v_vehicle_mileage ignores the cancelled order | value = 50000 | 50000 | PASS |
| 102 | D5 | v_vehicle_mileage keeps delivered and open orders | value = 12000 | 12000 | PASS |
| 103 | BR-02 | lead change to a technician with 2 active orders | error LIKE BR-02:% | BR-02: technician already leads 2 active orders | PASS |
| 104 | D6 | lead change to an inactive technician (active order) | error LIKE D6:% | D6: an inactive technician cannot lead an order | PASS |
| 105 | BR-02 | Ready order may get a lead with 2 active orders | no error | no error | PASS |
| 106 | D6 | Ready order rejects an inactive lead | error LIKE D6:% | D6: an inactive technician cannot lead an order | PASS |
| 107 | D6 | technician with active orders cannot be deactivated | error LIKE D6: reassign the technician% | D6: reassign the technician's active orders first | PASS |
| 108 | D6 | technician without active orders can be deactivated | no error | no error | PASS |
| 109 | D6 | deactivated technician is inactive | value = 0 | 0 | PASS |
| 110 | BR-02 | v_technician_workload counts 2 active orders | value = 2 | 2 | PASS |
| 111 | BR-02 | technician with 2 active orders is not available | value = 0 | 0 | PASS |
| 112 | D6 | inactive technician is not available | value = 0 | 0 | PASS |
| 113 | BR-02 | technician with 0 active orders is available | value = 1 | 1 | PASS |
| 114 | BR-03 | invoice for the fleet order | no error | no error | PASS |
| 115 | D3 | fleet invoice labor_total (sum of rounded lines) | value = 701.30 | 701.30 | PASS |
| 116 | D3 | fleet invoice parts_total | value = 120.00 | 120.00 | PASS |
| 117 | D3 | fleet invoice subtotal | value = 821.30 | 821.30 | PASS |
| 118 | D3 | fleet invoice tax_amount | value = 164.26 | 164.26 | PASS |
| 119 | D3 | fleet invoice grand_total | value = 985.56 | 985.56 | PASS |
| 120 | D3 | fleet invoice: rounded lines add up to the subtotal | value = 1 | 1 | PASS |
| 121 | D3 | fleet invoice: subtotal + tax = grand_total | value = 1 | 1 | PASS |
| 122 | BR-03 | delivery while the invoice is unpaid | error LIKE BR-03:% | BR-03: order must be invoiced and paid before delivery | PASS |
| 123 | D10 | invoice paid on insert with a method | no error | no error | PASS |
| 124 | D10 | paid_at filled on insert | value = 1 | 1 | PASS |
| 125 | D3 | 90.045 line rounds to 90.05 | value = 90.05 | 90.05 | PASS |
| 126 | D3 | 90.045 case tax_amount | value = 18.01 | 18.01 | PASS |
| 127 | D3 | 90.045 case grand_total (90.05 + 18.01) | value = 108.06 | 108.06 | PASS |
| 128 | D3 | 90.045 case: subtotal + tax = grand_total | value = 1 | 1 | PASS |
| 129 | BR-06 | invoice for an order with only part lines | no error | no error | PASS |
| 130 | BR-05 | v_critical_stock lists stock = threshold | value = 1 | 1 | PASS |
| 131 | BR-05 | v_critical_stock skips stock above threshold | value = 0 | 0 | PASS |
| 132 | D15 | customer with a +90 phone number | no error | no error | PASS |
| 133 | D15 | phone stored as 0 + 10 digits | value = 05551234567 | 05551234567 | PASS |
| 134 | D15 | same phone with spaces is a duplicate | error LIKE Duplicate entry '05551234567'% | Duplicate entry '05551234567' for key 'customer.uq_customer_phone' | PASS |
| 135 | D15 | same phone without spaces is a duplicate | error LIKE Duplicate entry '05551234567'% | Duplicate entry '05551234567' for key 'customer.uq_customer_phone' | PASS |
| 136 | D15 | letters instead of a phone number | error LIKE Check constraint 'chk_customer_phone'% | Check constraint 'chk_customer_phone' is violated. | PASS |
| 137 | D15 | phone with 10 digits and no leading 0 | error LIKE Check constraint 'chk_customer_phone'% | Check constraint 'chk_customer_phone' is violated. | PASS |
| 138 | D15 | phone normalized on update | no error | no error | PASS |
| 139 | D15 | updated phone normalized | value = 05557654321 | 05557654321 | PASS |
| 140 | D16 | letters instead of a national ID | error LIKE Check constraint 'chk_customer_national_id'% | Check constraint 'chk_customer_national_id' is violated. | PASS |
| 141 | D16 | national ID with 3 digits | error LIKE Check constraint 'chk_customer_national_id'% | Check constraint 'chk_customer_national_id' is violated. | PASS |
| 142 | D16 | fleet customer with a 10-digit tax number | no error | no error | PASS |
| 143 | D17 | e-mail without @ | error LIKE Check constraint 'chk_customer_email'% | Check constraint 'chk_customer_email' is violated. | PASS |
| 144 | D17 | e-mail without a dot in the domain | error LIKE Check constraint 'chk_customer_email'% | Check constraint 'chk_customer_email' is violated. | PASS |
| 145 | D17 | e-mail with sub-domains | no error | no error | PASS |
| 146 | D13 | customer first name of spaces | error LIKE Check constraint 'chk_customer_first_name'% | Check constraint 'chk_customer_first_name' is violated. | PASS |
| 147 | D13 | customer last name empty | error LIKE Check constraint 'chk_customer_last_name'% | Check constraint 'chk_customer_last_name' is violated. | PASS |
| 148 | D13 | fleet company name of spaces | error LIKE Check constraint 'chk_customer_company_name'% | Check constraint 'chk_customer_company_name' is violated. | PASS |
| 149 | D13 | individual with an empty company name | error LIKE Check constraint 'chk_customer_company_name'% | Check constraint 'chk_customer_company_name' is violated. | PASS |
| 150 | D13 | technician first name of spaces | error LIKE Check constraint 'chk_technician_first_name'% | Check constraint 'chk_technician_first_name' is violated. | PASS |
| 151 | D13 | technician last name empty | error LIKE Check constraint 'chk_technician_last_name'% | Check constraint 'chk_technician_last_name' is violated. | PASS |
| 152 | D13 | technician with real names | no error | no error | PASS |
| 153 | D13 | part name of spaces | error LIKE Check constraint 'chk_sparepart_part_name'% | Check constraint 'chk_sparepart_part_name' is violated. | PASS |
| 154 | D13 | part with a real name | no error | no error | PASS |
| 155 | D13 | customer first name of a TAB only | error LIKE Check constraint 'chk_customer_first_name'% | Check constraint 'chk_customer_first_name' is violated. | PASS |
| 156 | D13 | customer last name of a newline only | error LIKE Check constraint 'chk_customer_last_name'% | Check constraint 'chk_customer_last_name' is violated. | PASS |
| 157 | D13 | fleet company name of TAB and newline | error LIKE Check constraint 'chk_customer_company_name'% | Check constraint 'chk_customer_company_name' is violated. | PASS |
| 158 | D13 | technician first name of TAB, space and newline | error LIKE Check constraint 'chk_technician_first_name'% | Check constraint 'chk_technician_first_name' is violated. | PASS |
| 159 | D13 | part name of TABs only | error LIKE Check constraint 'chk_sparepart_part_name'% | Check constraint 'chk_sparepart_part_name' is violated. | PASS |
| 160 | D14 | plate with TAB, dash and dot is normalized | no error | no error | PASS |
| 161 | D14 | stored plate has only upper-case letters and digits | value = 34DQ123 | 34DQ123 | PASS |
| 162 | D14 | same plate with dashes is a duplicate | error LIKE Duplicate entry '34DQ123'% | Duplicate entry '34DQ123' for key 'vehicle.uq_vehicle_plate' | PASS |
| 163 | D14 | plate of one letter | error LIKE Check constraint 'chk_vehicle_plate'% | Check constraint 'chk_vehicle_plate' is violated. | PASS |
| 164 | D14 | plate of spaces only | error LIKE Check constraint 'chk_vehicle_plate'% | Check constraint 'chk_vehicle_plate' is violated. | PASS |
| 165 | D14 | province code 00 | error LIKE Check constraint 'chk_vehicle_plate'% | Check constraint 'chk_vehicle_plate' is violated. | PASS |
| 166 | D14 | province code 82 | error LIKE Check constraint 'chk_vehicle_plate'% | Check constraint 'chk_vehicle_plate' is violated. | PASS |
| 167 | D14 | four letters in the plate | error LIKE Check constraint 'chk_vehicle_plate'% | Check constraint 'chk_vehicle_plate' is violated. | PASS |
| 168 | D14 | boundary plate: province 81, 1 letter, 4 digits | no error | no error | PASS |
| 169 | D14 | boundary plate stored | value = 81A1234 | 81A1234 | PASS |
| 170 | D14 | plate updated to spaces only | error LIKE Check constraint 'chk_vehicle_plate'% | Check constraint 'chk_vehicle_plate' is violated. | PASS |
| 171 | D18 | lower-case VIN | error LIKE Check constraint 'chk_vehicle_vin_format'% | Check constraint 'chk_vehicle_vin_format' is violated. | PASS |
| 172 | D18 | VIN of spaces and symbols (17 characters) | error LIKE Check constraint 'chk_vehicle_vin_format'% | Check constraint 'chk_vehicle_vin_format' is violated. | PASS |
| 173 | D18 | VIN containing I, O and Q is accepted | no error | no error | PASS |
| 174 | D13 | empty vehicle brand | error LIKE Check constraint 'chk_vehicle_brand'% | Check constraint 'chk_vehicle_brand' is violated. | PASS |
| 175 | D13 | vehicle model of spaces | error LIKE Check constraint 'chk_vehicle_model'% | Check constraint 'chk_vehicle_model' is violated. | PASS |
| 176 | D13 | vehicle brand of a TAB only | error LIKE Check constraint 'chk_vehicle_brand'% | Check constraint 'chk_vehicle_brand' is violated. | PASS |
| 177 | D12 | Damage Repair with empty insurer and claim number | error LIKE Check constraint 'chk_serviceorder_insurance'% | Check constraint 'chk_serviceorder_insurance' is violated. | PASS |
| 178 | D12 | Damage Repair with insurer and claim number of spaces | error LIKE Check constraint 'chk_serviceorder_insurance'% | Check constraint 'chk_serviceorder_insurance' is violated. | PASS |
| 179 | D12 | Repair order with a blank insurer | error LIKE Check constraint 'chk_serviceorder_insurance'% | Check constraint 'chk_serviceorder_insurance' is violated. | PASS |
| 180 | D12 | Damage Repair with a TAB as insurer | error LIKE Check constraint 'chk_serviceorder_insurance'% | Check constraint 'chk_serviceorder_insurance' is violated. | PASS |
| 181 | D12 | Damage Repair with a newline as claim number | error LIKE Check constraint 'chk_serviceorder_insurance'% | Check constraint 'chk_serviceorder_insurance' is violated. | PASS |
| 182 | D12 | Damage Repair with real insurer and claim number | no error | no error | PASS |
| 183 | D20 | check-in 2 hours in the future | error LIKE D20:% | D20: check-in time cannot be in the future | PASS |
| 184 | D20 | check-in 30 minutes ahead is within the tolerance | no error | no error | PASS |
| 185 | D21 | intake mileage above 2,000,000 km | error LIKE Check constraint 'chk_serviceorder_mileage'% | Check constraint 'chk_serviceorder_mileage' is violated. | PASS |
| 186 | D21 | intake mileage of exactly 2,000,000 km | no error | no error | PASS |
| 187 | D21 | mileage raised above 2,000,000 km on update | error LIKE Check constraint 'chk_serviceorder_mileage'% | Check constraint 'chk_serviceorder_mileage' is violated. | PASS |
| 188 | D19 | delivery time before check-in on an open order | error LIKE Check constraint 'chk_serviceorder_delivered_after_checkin'% | Check constraint 'chk_serviceorder_delivered_after_checkin' is violated. | PASS |
| 189 | D19 | estimated delivery 366 days after check-in | error LIKE Check constraint 'chk_serviceorder_est_delivery'% | Check constraint 'chk_serviceorder_est_delivery' is violated. | PASS |
| 190 | D19 | estimated delivery exactly 365 days after check-in | no error | no error | PASS |
| 191 | D19 | estimated delivery moved to 2099 on update | error LIKE Check constraint 'chk_serviceorder_est_delivery'% | Check constraint 'chk_serviceorder_est_delivery' is violated. | PASS |
| 192 | D20 | invoice dated tomorrow | error LIKE D20:% | D20: invoice date cannot be in the future | PASS |
| 193 | D22 | VAT rate 18 is not a valid rate | error LIKE Check constraint 'chk_invoice_tax_rate'% | Check constraint 'chk_invoice_tax_rate' is violated. | PASS |
| 194 | D22 | VAT rate 37.5 is not a valid rate | error LIKE Check constraint 'chk_invoice_tax_rate'% | Check constraint 'chk_invoice_tax_rate' is violated. | PASS |
| 195 | D22 | invoice with the reduced VAT rate 10 (past date, D20) | no error | no error | PASS |
| 196 | D19 | payment time before the invoice date | error LIKE Check constraint 'chk_invoice_paid_after_issued'% | Check constraint 'chk_invoice_paid_after_issued' is violated. | PASS |
| 197 | D19 | payment after the invoice date | no error | no error | PASS |
| 198 | D19 | delivery time before check-in | error LIKE Check constraint 'chk_serviceorder_delivered_after_checkin'% | Check constraint 'chk_serviceorder_delivered_after_checkin' is violated. | PASS |
| 199 | D19 | delivery after check-in | no error | no error | PASS |
| 200 | D23 | first invoice of the year gets 000001 | value = PS2026000001 | PS2026000001 | PASS |
| 201 | D23 | numbers follow the issue order, +1 each | value = PS2026000001,PS2026000002,PS2026000003,PS2026000004,PS2026000005 | PS2026000001,PS2026000002,PS2026000003,PS2026000004,PS2026000005 | PASS |
| 202 | D23 | invoices rejected above (BR-03, BR-06, D10, D20, D22) used no number | value = 5 | 5 | PASS |
| 203 | D23 | manual invoice number is rejected | error LIKE D23:% | D23: invoice number is assigned by the database | PASS |
| 204 | D23 | empty string as invoice number is rejected | error LIKE D23:% | D23: invoice number is assigned by the database | PASS |
| 205 | D23 | meaningless manual number X is rejected | error LIKE D23:% | D23: invoice number is assigned by the database | PASS |
| 206 | D23 | invoice_number left out of the INSERT | no error | no error | PASS |
| 207 | D23 | next number after the rejected manual numbers (no gap) | value = PS2026000006 | PS2026000006 | PASS |
| 208 | D23 | explicit NULL number counts as not given | no error | no error | PASS |
| 209 | D23 | consecutive invoice gets +1 | value = PS2026000007 | PS2026000007 | PASS |
| 210 | D23 | number seen inside the rolled-back transaction | value = PS2026000008 | PS2026000008 | PASS |
| 211 | D23 | rolled-back invoice is gone | value = 0 | 0 | PASS |
| 212 | D23 | sequence unchanged after the ROLLBACK | value = 7 | 7 | PASS |
| 213 | D23 | invoice issued again after the ROLLBACK | no error | no error | PASS |
| 214 | D23 | rolled-back number is reused, no gap | value = PS2026000008 | PS2026000008 | PASS |
| 215 | D23 | invoice rejected by a CHECK after numbering (VAT 18) | error LIKE Check constraint 'chk_invoice_tax_rate'% | Check constraint 'chk_invoice_tax_rate' is violated. | PASS |
| 216 | D23 | second invoice for the same order | error LIKE Duplicate entry '62' for key%uq_invoice_order% | Duplicate entry '62' for key 'invoice.uq_invoice_order' | PASS |
| 217 | D23 | failed statements used no number | value = 8 | 8 | PASS |
| 218 | D24 | invoice dated 1 second before the last invoice | error LIKE D24:% | D24: invoice date is earlier than the last issued invoice | PASS |
| 219 | D24 | back-dated invoice from 1990 | error LIKE D24:% | D24: invoice date is earlier than the last issued invoice | PASS |
| 220 | D24 | rejected 1990 invoice left no sequence row | value = 0 | 0 | PASS |
| 221 | D24 | invoice with the same time as the last invoice | no error | no error | PASS |
| 222 | D24 | same-time invoice gets the next number | value = PS2026000009 | PS2026000009 | PASS |
| 223 | D23 | v_invoice_numbering_audit returns 0 rows | value = 0 | 0 | PASS |
| 224 | D23 | audit view reports a forced gap | value = PS2026000011: gap: previous number is not this number - 1 | PS2026000011: gap: previous number is not this number - 1 | PASS |
| 225 | D23 | audit view back to 0 rows after the ROLLBACK | value = 0 | 0 | PASS |
| 226 | D23 | first invoice of 2027 | no error | no error | PASS |
| 227 | D23 | new year restarts at 000001 | value = PS2027000001 | PS2027000001 | PASS |
| 228 | D23 | second invoice of 2027 | no error | no error | PASS |
| 229 | D23 | second 2027 invoice gets 000002 | value = PS2027000002 | PS2027000002 | PASS |
| 230 | D23 | 2026 counter is kept | value = 9 | 9 | PASS |
| 231 | D24 | 2026 invoice after the first 2027 invoice | error LIKE D24:% | D24: invoice date is earlier than the last issued invoice | PASS |
| 232 | D23 | audit view returns 0 rows over two years | value = 0 | 0 | PASS |
| 233 | D25 | name shows first name and last-name initial | value = Ahmet Y. | Ahmet Y. | PASS |
| 234 | D25 | phone shows area code and last 2 digits | value = 0555 *** ** 01 | 0555 *** ** 01 | PASS |
| 235 | D25 | e-mail shows first character and domain | value = a***@alanadi.com | a***@alanadi.com | PASS |
| 236 | D25 | national ID shows the last 2 digits only | value = *********60 | *********60 | PASS |
| 237 | D25 | fleet: 10-digit tax number shows the last 2 digits | value = ********02 | ********02 | PASS |
| 238 | D25 | fleet: company name is not masked | value = Test Kurye Ltd | Test Kurye Ltd | PASS |
| 239 | D25 | missing e-mail stays NULL | value = 1 | 1 | PASS |
| 240 | D25 | every customer is listed | value = 1 | 1 | PASS |
| 241 | D25 | no raw phone, e-mail, ID number or last name in the view | value = 0 | 0 | PASS |
| 242 | D25 | view exposes only the masked columns | value = customer_id,customer_type,company_name,customer_name,phone_number,email,national_id_or_tax_no,created_at | customer_id,customer_type,company_name,customer_name,phone_number,email,national_id_or_tax_no,created_at | PASS |
