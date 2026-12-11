# 5. Schema Evolution Log

**Summary.** The PitStop schema grew in three steps: the Lab 1 design report (8 tables, BR-01…BR-14), the Lab 2 build with the planned decisions D1–D11 and the data-quality rules D12–D22, and the Lab 3 legal requirements D23–D25. Every step only added or tightened rules; no table, column or rule of the report was removed. The attack test went from 8 rejected / 33 accepted bad inputs to 33 / 8, and the automated rule tests from 131 to 242, all passing on 2026-12-11.

Sources: `git log`, `docs/DEVIATIONS.md`, `docs/TEST_RESULTS.md` (history of the file in git), and the test runs of 2026-12-11.

---

## 5.1 Changes in date order

| Version | Date | Change | Reason | Effect |
|---|---|---|---|---|
| **Lab 1** (v1.0) | 2026-10-25 (report submission) | Design report: 8 tables, CHECK / FK / UNIQUE, BR-01…BR-14, views of section 2.6 | Inception: rules collected from the "Monday" story (report 1.3–1.4) | Baseline design `docs/Squad_12_Assigment1.pdf` |
| **Lab 2** (v2.0) | 2026-11-19 (commits `355dbaf`…`9ec44d6`, Phases 1–7) | Tables, 19 triggers, helper procedure, 4 views, seed, 11 business queries | Implement the report in MySQL 8.0 following `docs/PLAN.md` | 131 tests, 131 PASS |
| Lab 2 (v2.0) | 2026-11-19 | D1–D11: no order delete (D1), stock follows changed / deleted lines (D2), line-level rounding and no fan-out (D3), invoiced order cannot be cancelled (D4), cancelled orders ignored for mileage (D5), inactive technicians (D6), automatic price / rate snapshot (D7), line lock after delivery / cancel (D8), plate normalization (D9), immutable invoices (D10), model-year bound kept (D11) | Gaps found while implementing the report: cascades skip triggers, rounding did not add up, rules without enforcement | Report rules became complete and testable |
| Lab 2 (v2.0) | 2026-11-19 | Stock lock in the trigger (`FOR UPDATE`), `sp_assert_order_editable`, extra status indexes, named constraints, CHECK split, TRUNCATE in seed / tests | Concurrency safety without trusting the client; readable error names | Concurrency demo scenarios 1–2 |
| Lab 2 (v2.0) | 2026-11-30 (`893bfb0`) | ERD model, attack test (41 attacks), volume test (3000 cycles) | Stress the schema with malicious / careless input | Attack baseline **8 rejected / 33 accepted** |
| Lab 2 (v2.1) | 2026-12-03 (`b088681`) | D12–D22: no blank insurance fields, required text not blank, plate format, phone normalization (`phone_number` widened to `VARCHAR(20)`), national ID / VIN / e-mail format, time order, no future check-in / invoice, mileage upper bound, valid VAT rates only | Close the data-quality gaps found by the attack test | 199 tests PASS; attack **31 / 10** |
| Lab 2 (v2.1) | 2026-12-03 – 12-07 (`c77273f`…`407f21f`) | FastAPI + Streamlit application tier; errors.py maps every rule code to HTTP 409 / 422 | Three-tier architecture (report 2.1) | API returns rule-coded errors |
| **Lab 3** (v3.0) | 2026-12-07 (DEVIATIONS section 3; **not yet committed**, working tree) | D23: table `InvoiceSequence`, numbers assigned by `trg_invoice_bi`; D24: invoices in date order; audit view `v_invoice_numbering_audit`; D25: `v_customer_masked` + `sql/admin/kvkk_roles.sql` | Legal requirements of Lab 3: gap-free invoices (VUK) and KVKK | 242 tests PASS; attack **33 / 8** |

> [TODO: confirm with the lab instructions whether D12–D22 count as Lab 2 or Lab 3. This log puts them in Lab 2 because they were approved on 2026-12-03, before the Lab 3 legal requirements (DEVIATIONS section 3 is titled "Lab 3"). The Lab 2 and Lab 3 submission dates are not in the repository.]

## 5.2 Object count per version

| Version | Tables | CHECK constraints | Triggers | Views | Source |
|---|---|---|---|---|---|
| Lab 2 v2.0 | 8 | 18 | 19 | 4 | `git show 893bfb0:sql/01_schema_ddl.sql` |
| Lab 2 v2.1 | 8 | 33 | 21 (+ `trg_customer_bi` / `_bu`, D15) | 4 | `git show b088681:sql/01_schema_ddl.sql` |
| Lab 3 v3.0 | 9 (+ `InvoiceSequence`) | 34 (+ `chk_invoicesequence_last_no`) | 21 | 6 (+ audit, masked) | current file; `information_schema` on 2026-12-11: 34 CHECKs, 21 triggers |

## 5.3 Attack test before / after (`sql/tests/04_attack_tests.sql`, 41 attacks)

| Version | Rejected (SAVUNDU) | Accepted (ACIK) | Closed in this step |
|---|---|---|---|
| Lab 2 v2.0 (schema at `893bfb0`) | 8 | 33 | — |
| Lab 2 v2.1 (D12–D22) | 31 | 10 | 1–7, 9–15, 17–22, 25–27, 34 |
| Lab 3 v3.0 (D23–D25) | **33** | **8** | 23 (D24), 35 (D23) |

**Re-run on 2026-12-11** (seed data, account `claude_dev`): **33 SAVUNDU, 8 ACIK**. Still open: 28 (model year 2027, by design D11), 29–32 (price and rate bounds, out of scope), 33 (VAT 0% is legal, D22), 37 (72 h of labor for one technician, business decision), 39 (stock set by hand, a permission matter).

## 5.4 Rule tests (`sql/tests/test_business_rules.sql`)

| Version | Tests | Added |
|---|---|---|
| Lab 2 v2.0 | 131 | BR-01…BR-14, D1–D10 |
| Lab 2 v2.1 | 199 | +68 data-quality tests (D12–D22) |
| Lab 3 v3.0 | 242 | +43 legal-requirement tests (D23 27, D24 6, D25 10) |

**Re-run on 2026-12-11**: 242 tests, **242 PASS, 0 FAIL**.

## 5.5 Test runs on this computer (2026-12-11)

MySQL 8.0.46, database `pitstop`, account `claude_dev`, `mysql` command-line client, whole files in file order.

| Step | Script | Result |
|---|---|---|
| a | `sql/02_data_seed.sql` | OK: 12 customers, 25 vehicles, 40 orders, 33 invoices, audit view 0 rows, `InvoiceSequence` = (2026, 33) |
| b | `sql/tests/test_business_rules.sql` | **242 PASS, 0 FAIL** |
| c | `02_data_seed.sql`, then `sql/tests/04_attack_tests.sql` | **33 SAVUNDU, 8 ACIK** (see note) |
| — | `concurrency_demo.sql` scenario 3 (two connections, after a fresh seed) | 034 / 035 / 036, B waited 1505 ms and 1503 ms, audit 0 rows (section 4.8) |
| d | `02_data_seed.sql` (cleanup) | OK: 12 / 25 / 40 / 33, audit 0 rows |

Note on step c: the attack harness procedure `zz_attack` is still the copy created by root on 2026-12-07 (known leftover, DEVIATIONS section 6). `claude_dev` cannot drop or re-create it (`ERROR 1227 … SYSTEM_USER`, `ERROR 1304 … already exists`), so the run used the existing root-owned procedure. The 41 attacks themselves came from the current file. All other PitStop objects (tables' triggers, views, `sp_assert_order_editable`) currently also show `DEFINER = root@localhost`. [TODO: root should run `DROP PROCEDURE pitstop.zz_attack;` and the DDL should be re-run through `claude_dev`, as described in DEVIATIONS section 6.]

---

## How to improve
- Commit the Lab 3 changes and tag each version in git (`lab1`, `lab2`, `lab2.1`, `lab3`) so the log can link to exact commits.
- Add the submission date of each lab and the grade feedback that caused a change.
- Add a column "migration needed?" (e.g. D15 widened a column; existing data would need normalization before the new CHECK).
- Show the attack-test numbers as a small bar chart (rejected / accepted per version).
- Record the API test count per version too (README_APP: 167 passed on 2026-12-03).

## Extending it with AI
1. "Here is our `git log --stat` and `docs/DEVIATIONS.md`. Write a changelog in 'Keep a Changelog' format (Added / Changed / Fixed / Security) for versions Lab 1, Lab 2, Lab 2.1 and Lab 3, one line per rule, each with the rule code."
2. "From the attack-test results of three versions [paste 5.3], write a 200-word paragraph for the report that explains what changed and why the 8 remaining open attacks are acceptable. Do not invent numbers."
3. "Compare `sql/01_schema_ddl.sql` at commit 893bfb0 with the current file and list every schema change (table, column, constraint, trigger, view) with the rule code that justifies it. Flag any change that has no entry in DEVIATIONS.md."
