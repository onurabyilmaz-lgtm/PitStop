# Screenshots for the BO Sections

Every place in `docs/bo/01…05` that needs a screenshot. Take them in MySQL Workbench on the `pitstop` database.

**Before you start**
- Run `sql/02_data_seed.sql` first (as `claude_dev`) so the data matches the numbers in the documents (12 customers, 40 orders, 33 invoices).
- `claude_dev` = the normal project connection. `root` = only where an administrator task is shown (roles, grants). Do **not** run the DDL, the seed or the tests as root: objects created by root block later runs through `claude_dev` (DEVIATIONS section 6).
- Show the connection name in the Workbench tab and the query text together with the result grid.
- The tests empty the tables; run `02_data_seed.sql` again after shots 5–7.

| # | Section | Query / file | Connection | What must be visible |
|---|---|---|---|---|
| 1 | 01 §1.3, 05 §5.3 | `sql/tests/04_attack_tests.sql` (whole file, after a fresh seed) | claude_dev | Last result tab: `SAVUNDU 33`, `ACIK 8`; the list tab with attacks 23 (D24) and 35 (D23) as SAVUNDU. [TODO: until root drops the old `zz_attack`, Workbench shows ERROR 1227 / 1304 at the top; either have root run `DROP PROCEDURE pitstop.zz_attack;` first, or crop and mention it.] |
| 2 | 02 §2.2 | `python docs/bo/gen_traceability.py` in a terminal, or the rendered table | — | The matrix header and the cross-check line `242 scanned, 242 run, 0 differences` |
| 3 | 03 §3.3 | `SELECT * FROM v_customer_masked LIMIT 5;` | claude_dev | 5 rows: `Elif Y.`, `0555 *** ** 01`, `e***@example.com`, `*********94`; NULL e-mail for customers 2 and 4 |
| 4 | 03 §3.3 | `SELECT * FROM v_customer_masked WHERE customer_type = 'Fleet';` | claude_dev | 3 fleet rows, company name in full, contact person masked (`Serkan D.`), 10-digit tax number as `********65` |
| 5 | 03 §3.5 | `sql/admin/kvkk_roles.sql` (whole file) | **root** | Output of `SHOW GRANTS FOR 'pitstop_kvkk_reader'`: SELECT on `v_customer_masked` and the operational tables, **no** line for `pitstop.customer` |
| 6 | 03 §3.5 | As a user with the role (e.g. `pitstop_report`, created as in the commented example of `kvkk_roles.sql`): `SELECT * FROM pitstop.v_customer_masked;` and `SELECT * FROM pitstop.Customer;` | the reader user (created by root) | First query returns masked rows; second fails with `ERROR 1142: SELECT command denied … for table 'customer'` [TODO: the reader user does not exist yet; root must create it with a password typed at run time, never stored in a file] |
| 7 | 03 §3.2 | `SELECT TABLE_NAME, SECURITY_TYPE, DEFINER FROM information_schema.VIEWS WHERE TABLE_SCHEMA = 'pitstop';` | claude_dev | `v_customer_masked` with `SECURITY_TYPE = DEFINER` |
| 8 | 04 §4.7 | `SELECT COUNT(*) FROM v_invoice_numbering_audit;` | claude_dev | `0` |
| 9 | 04 §4.7 | `(SELECT invoice_number, issued_at, order_id FROM Invoice ORDER BY invoice_number LIMIT 5) UNION ALL (SELECT * FROM (SELECT invoice_number, issued_at, order_id FROM Invoice ORDER BY invoice_number DESC LIMIT 5) x) ORDER BY invoice_number;` and `SELECT * FROM InvoiceSequence;` | claude_dev | `PS2026000001`…`PS2026000005`, `PS2026000029`…`PS2026000033`, dates rising; sequence row (2026, 33) |
| 10 | 04 §4.8 | `sql/tests/concurrency_demo.sql`, step 3.3 (TAB B) while TAB A holds step 3.2 | claude_dev in **two tabs** (TAB A, TAB B) | TAB A: `PS2026000034` returned; TAB B: the INSERT with the spinning "running" icon (lock wait) |
| 11 | 04 §4.8 | Steps 3.4–3.5 | claude_dev, TAB B | `PS2026000035` and the duration column of the Action Output (≈ time until A committed) |
| 12 | 04 §4.8 | Steps 3.6–3.9 (A rolls back) | claude_dev, both tabs | TAB A shows `PS2026000036` before ROLLBACK; TAB B then gets `PS2026000036` |
| 13 | 04 §4.8 | Step 3.10 | claude_dev, TAB A | 3 invoices 034/035/036 for orders 9003/9004/9006, `last_no = 36`, `audit_rows = 0`. Afterwards run `02_data_seed.sql`. |
| 14 | 04 §4.6 | Optional: forced gap, inside a transaction that is rolled back: `START TRANSACTION; UPDATE InvoiceSequence SET last_no = last_no + 1 WHERE seq_year = 2026;` then an invoice INSERT for a Ready order, `SELECT * FROM v_invoice_numbering_audit;`, `ROLLBACK;` | claude_dev | One audit row `gap: previous number is not this number - 1`, and 0 rows after the ROLLBACK [TODO: needs a Ready order without invoice; seed has none, e.g. move order 37 (Testing) to Ready inside the same transaction] |
| 15 | 05 §5.4 | `sql/tests/test_business_rules.sql` (whole file) | claude_dev | First result tab: `tests 242`, `passed 242`, `failed 0`. Run `02_data_seed.sql` afterwards. |
| 16 | 05 §5.2 | `SELECT COUNT(*) FROM information_schema.CHECK_CONSTRAINTS WHERE CONSTRAINT_SCHEMA = 'pitstop';` and `SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA = 'pitstop';` | claude_dev | `34` and `21` |
| 17 | 01 §1.3 (optional) | `concurrency_demo.sql` scenario 2 (last brake pad, client without lock) | claude_dev, two tabs | TAB B: `ERROR 1644 (45000): BR-01: insufficient stock`; stock 0, one usage line |
