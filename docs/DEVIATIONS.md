# PitStop — Deviations from the Design Report

Source report: `docs/Squad_12_Assigment1.pdf` (Part 2).
Decisions D1–D11 from `docs/PLAN.md` section 3 will be written up here in Phase 7.
This file already records the changes approved after Phase 0.

## Approved changes (after Phase 0, 2026-11-19)

| Code | Change | Reason |
|---|---|---|
| D6 (extension) | `Technician` gets a BEFORE UPDATE trigger: a technician who leads active orders (BR-02 sense: `Pending`, `In Progress`, `Testing`) cannot be set to `is_active = FALSE`. Error: `D6: reassign the technician's active orders first`. | Without it, an inactive technician could still lead open orders, which defeats the purpose of D6. |
| D3 rounding (approved after Phase 3) | `v_invoice_summary` rounds every labor and part line to 2 decimals first. `subtotal` is the sum of the rounded lines, `tax_amount = ROUND(subtotal × tax_rate / 100, 2)` and `grand_total = subtotal + tax_amount`. The report (2.6) only gives `(parts + labor) × (1 + tax_rate/100)` without a rounding rule. | Rounding only at the end made the printed invoice not add up. Example: one fleet labor line 1.00 h × 100.05 × 0.90 = 90.045 gave subtotal 90.05 + tax 18.01 = 108.06 while grand_total showed 108.05. With line rounding, lines, subtotal, tax and grand total always agree to the cent. |
| D6 on Ready orders (approved after Phase 3) | When the lead technician of an order changes, the D6 check (new lead must be active) runs on every open order, Ready included. The BR-02 count (max. 2) still applies only to active statuses (`Pending`, `In Progress`, `Testing`). | Found by an automated security review: PLAN.md 5.3 originally checked D6 only for active statuses, so a Ready order could be handed to an inactive technician, which contradicts D6 itself. |
| Stock lock (approved after Phase 2) | `trg_orderpartusage_bi` and `trg_orderpartusage_bu` read the `SparePart` row with `SELECT ... FOR UPDATE` before the BR-01 check. No rule changes: the check always sees the latest committed stock, and two transactions adding the same part wait for each other instead of both passing the check. | Report 3.4 puts this lock in the API. Keeping it in the trigger as well means a client that skips the lock still cannot double-allocate the last part, and the error is the rule-coded `BR-01` instead of the generic CHECK failure. BR-02 and BR-14 locking stays in the API as the report describes. |
| D10 (extension) | `Invoice` BEFORE INSERT and BEFORE UPDATE triggers reject `payment_status = 'Paid'` with an empty `payment_method`. Error: `D10: a paid invoice must record the payment method`. The report's CHECK (`payment_status <> 'Paid' OR (paid_at IS NOT NULL AND payment_method IS NOT NULL)`) stays as a second line of defense. | The trigger fills `paid_at` automatically but cannot guess the method. Without this check the CHECK would fail with a generic MySQL error (3819) instead of a rule-coded message. |

## Environment notes

| Topic | Note |
|---|---|
| Table name case | The server runs with `lower_case_table_names = 1` (Windows). MySQL stores table names in lower case (`serviceorder`, `orderpartusage`, …), so `SHOW CREATE TABLE` shows them that way. Names are case-insensitive in queries, so the report's CamelCase names (`ServiceOrder`) still work everywhere. |
| CHECK split | Where the report lists several conditions in one CHECK row (SparePart, OrderPartUsage), they are created as separate named CHECK constraints. The combined condition is identical; the split only makes error messages more specific. |
