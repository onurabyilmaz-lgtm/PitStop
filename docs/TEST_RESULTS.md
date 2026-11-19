# PitStop — Business-Rule Test Results (Phase 4)

| | |
|---|---|
| Script | `sql/tests/test_business_rules.sql` |
| Run | 2026-11-19, MySQL 8.0.46, database `pitstop` (via DBHub MCP, section by section in file order) |
| Schema | `sql/01_schema_ddl.sql` at commit `0fb6f00` (Phase 3) |
| Result | **131 tests · 131 PASS · 0 FAIL** |

## How the tests work

- The script empties every table with `TRUNCATE` at the start and at the end. Orders and invoices cannot be deleted (D1, D10), and `TRUNCATE` does not fire DELETE triggers. **Any existing data is lost**; run `02_data_seed.sql` again afterwards.
- Each statement runs through a small harness (`zz_expect_ok`, `zz_expect_error`, `zz_check`). The harness catches the error and records PASS/FAIL in `zz_test_result`. It removes itself at the end.
- **Rule-coded errors** must start with the rule code (`BR-xx:` / `Dx:`).
- **CHECK-backed rules** (BR-08 cap, BR-10, BR-13) expect the named CHECK constraint, for example `Check constraint 'chk_orderlabor_discount' is violated.`, because MySQL raises its own message for CHECK constraints.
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
| D9 | 5 | 5 | 0 | insert, update, duplicate in another format |
| D10 | 10 | 10 | 0 | header immutable, no revert, no delete, payment method required on insert and update, paid_at default |

## D3 hand calculations

| Invoice | Lines | Expected | View |
|---|---|---|---|
| 1 (3 labor + 2 parts) | labor 2.00 h × 500 = 1000.00 · 1.00 h × 999 = 999.00 · 1.00 h × 500 × 0.80 = 400.00 · parts 1 × 850.00 · 3 × 45.50 | parts 986.50 · labor 2399.00 · subtotal 3385.50 · tax 677.10 · grand 4062.60 | identical |
| 2 (fleet, 10% discount) | 1.00 × 100.05 × 0.90 = 90.045 → 90.05 · 1.25 × 333.33 × 0.90 = 374.99625 → 375.00 · 0.75 × 350 × 0.90 = 236.25 · part 120.00 | labor 701.30 · subtotal 821.30 · tax 164.26 · grand 985.56 | identical; lines = subtotal, subtotal + tax = grand |
| 3 (single 90.045 line) | 1.00 × 100.05 × 0.90 = 90.045 → 90.05 | subtotal 90.05 · tax 18.01 · grand **108.06** | identical; subtotal + tax = grand |

Under the earlier formula (rounding only at the end), invoice 2 would have shown labor 701.29 although its printed lines add up to 701.30, and invoice 3 would have shown a grand total of 108.05.

## Not covered by these tests

- **Concurrency.** Two sessions adding the last part at the same moment (report 3.4) cannot be tested in a single session. The trigger reads the part row with `FOR UPDATE`, and `CHECK stock_quantity >= 0` is the second line of defense.
- **BR-05 warning and the BR-08 fleet default.** Both are application-tier by design; the database side is covered (`v_critical_stock`, discount cap).

## All tests

| # | Rule | Scenario | Expected | Actual | Result |
|---|---|---|---|---|---|
| 1 | D9 | plate normalized on insert | no error | no error | PASS |
| 2 | D9 | stored plate has no spaces and is upper case | value = 34ABC123 | 34ABC123 | PASS |
| 3 | D9 | same plate in another format is a duplicate | error LIKE Duplicate entry '34ABC123'% | Duplicate entry '34ABC123' for key 'vehicle.uq_vehicle_plate' | PASS |
| 4 | D9 | plate normalized on update | no error | no error | PASS |
| 5 | D9 | updated plate normalized | value = 06XYZ9 | 06XYZ9 | PASS |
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
