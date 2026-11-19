# PitStop — Deviations from the Design Report

Source report: `docs/Squad_12_Assigment1.pdf` (Part 2).
Decisions D1–D11 from `docs/PLAN.md` section 3 will be written up here in Phase 7.
This file already records the changes approved after Phase 0.

## Approved changes (after Phase 0, 2026-11-19)

| Code | Change | Reason |
|---|---|---|
| D6 (extension) | `Technician` gets a BEFORE UPDATE trigger: a technician who leads active orders (BR-02 sense: `Pending`, `In Progress`, `Testing`) cannot be set to `is_active = FALSE`. Error: `D6: reassign the technician's active orders first`. | Without it, an inactive technician could still lead open orders, which defeats the purpose of D6. |
| D10 (extension) | `Invoice` BEFORE INSERT and BEFORE UPDATE triggers reject `payment_status = 'Paid'` with an empty `payment_method`. Error: `D10: a paid invoice must record the payment method`. The report's CHECK (`payment_status <> 'Paid' OR (paid_at IS NOT NULL AND payment_method IS NOT NULL)`) stays as a second line of defense. | The trigger fills `paid_at` automatically but cannot guess the method. Without this check the CHECK would fail with a generic MySQL error (3819) instead of a rule-coded message. |

## Environment notes

| Topic | Note |
|---|---|
| Table name case | The server runs with `lower_case_table_names = 1` (Windows). MySQL stores table names in lower case (`serviceorder`, `orderpartusage`, …), so `SHOW CREATE TABLE` shows them that way. Names are case-insensitive in queries, so the report's CamelCase names (`ServiceOrder`) still work everywhere. |
| CHECK split | Where the report lists several conditions in one CHECK row (SparePart, OrderPartUsage), they are created as separate named CHECK constraints. The combined condition is identical; the split only makes error messages more specific. |
