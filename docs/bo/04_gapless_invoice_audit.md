# 4. Gap-Free Invoice Numbers: Audit

**Summary.** Turkish tax procedure law (VUK) expects invoices to be numbered in sequence without gaps. Since Lab 3 the database, not the client, assigns every invoice number (D23) and rejects back-dated invoices (D24), and the view `v_invoice_numbering_audit` lists every number that breaks the sequence. On 2026-12-11 the audit returned **0 rows** on the seed data, and a two-connection test showed that simultaneous invoices wait for each other and that a rolled-back invoice does not use up a number.

---

## 4.1 Before and after

| | Before D23 | After D23 / D24 |
|---|---|---|
| Who chooses the number | The client (seed and API used `PS<year><order id>`) | The database (`trg_invoice_bi`) |
| Gaps | Yes: cancelled orders 10, 19 and 34 left gaps | No: one counter per year, +1 per invoice |
| Free text such as `X` | Accepted (attack 35 open) | Rejected: `D23: invoice number is assigned by the database` |
| Back-dated invoice (1990) | Accepted (attack 23 open) | Rejected: `D24: invoice date is earlier than the last issued invoice` |

## 4.2 How it works (D23)

- **Table `InvoiceSequence (seq_year SMALLINT PK, last_no INT, CHECK last_no >= 0)`**: one counter per calendar year.
- **Format**: `'PS' + YEAR(issued_at) + LPAD(last_no + 1, 6, '0')`, e.g. `PS2026000001`; each year starts again at `000001`; more than 999,999 invoices in one year → `D23: invoice numbers of this year are used up`.
- **Client may not send a number**: `''` or any value is rejected; a missing column or `NULL` counts as "not given". `NOT NULL` is checked by MySQL only after the BEFORE trigger, so the trigger can fill the column (verified on MySQL 8.0.46).
- **Immutable**: D10 already forbids changing the number or deleting the invoice.
- **Numbering runs last** in `trg_invoice_bi` (after D23, D20, BR-03, BR-06, D10), so the sequence row is locked only for an invoice that passed every other trigger check.

## 4.3 Lock order, and why it was reversed

The trigger does two things on the year's counter row, **in this order**:

```sql
INSERT INTO InvoiceSequence (seq_year, last_no) VALUES (v_year, 0)
    ON DUPLICATE KEY UPDATE last_no = last_no;      -- 1. create the row if missing, take the row lock
SELECT last_no INTO v_last_no FROM InvoiceSequence
 WHERE seq_year = v_year FOR UPDATE;                -- 2. read the locked value
```

Why not the natural order "read with `SELECT … FOR UPDATE`, insert if missing"? For the **first invoice of a new year** the row does not exist yet. A `SELECT … FOR UPDATE` on a missing row takes only a **gap lock**, and gap locks do not block each other. Two sessions could both pass the read, both try to insert the row, and deadlock. The upsert takes the **row lock whether or not the row exists**, so the second session simply waits. (D23, "Locking", in `docs/DEVIATIONS.md`.)

## 4.4 Why a ROLLBACK does not use up a number

- The counter is updated **inside the same transaction** as the invoice.
- If the statement fails after numbering (a CHECK such as the VAT rate, the UNIQUE order key, D24), InnoDB undoes the statement together with the trigger's counter update.
- If the whole transaction is rolled back, the counter goes back too, and the next invoice gets the same number.
- Invoices cannot be deleted (D10), so no number can disappear later.
- Tests #210–217 cover this (number seen inside the rolled-back transaction, sequence unchanged afterwards, the number reused, CHECK failure and duplicate order use no number).

## 4.5 D24: invoices in date order

`trg_invoice_bi` rejects an invoice dated before the last issued invoice of the same year, or any invoice of a year for which a later year already has invoices. Equal times are allowed. Both reads are locking reads (`FOR SHARE`), so they see invoices committed by other sessions meanwhile. Number order is therefore the same as date order.

Known limit (D24): `issued_at` defaults to the start time of the INSERT. If two sessions start in the same instant and the later-started one gets the lock first, the waiting one can be one second older and gets D24 (HTTP 409); retrying issues the invoice.

## 4.6 The audit view

`v_invoice_numbering_audit` compares each number with the previous number of the same year (`LAG()` over the number order) and returns only problem rows:

| Problem | Condition |
|---|---|
| `bad format` | number is not `PS` + 10 digits |
| `gap: first number of the year is not 000001` | first number of a year ≠ 1 |
| `gap: previous number is not this number - 1` | a number was skipped |
| `date order: dated before the previous number` | invoice dated before the previous number |

A healthy database returns 0 rows. Test #224 forces a gap inside a rolled-back transaction and checks that the view reports it.

## 4.7 Evidence (2026-12-11, seed data, account `claude_dev`)

```sql
SELECT COUNT(*) FROM v_invoice_numbering_audit;
```
Result: **0**.

First and last 5 invoices (`ORDER BY invoice_number`):

| invoice_number | issued_at | order_id |
|---|---|---|
| PS2026000001 | 2026-05-20 16:00:00 | 1 |
| PS2026000002 | 2026-05-23 11:00:00 | 2 |
| PS2026000003 | 2026-05-28 10:00:00 | 3 |
| PS2026000004 | 2026-06-03 15:00:00 | 4 |
| PS2026000005 | 2026-06-12 14:00:00 | 5 |
| … | … | … |
| PS2026000029 | 2026-10-08 11:00:00 | 31 |
| PS2026000030 | 2026-10-14 14:00:00 | 32 |
| PS2026000031 | 2026-10-20 14:00:00 | 33 |
| PS2026000032 | 2026-11-05 17:00:00 | 35 |
| PS2026000033 | 2026-11-11 16:00:00 | 36 |

33 invoices, `InvoiceSequence` = (2026, 33). Numbers and dates rise together; order 34 (cancelled) has no invoice and leaves no gap.

## 4.8 Concurrency re-run: `concurrency_demo.sql`, scenario 3

**Setup.** Fresh seed (`last_no = 33`), then step 0.2 (demo customer 9001) and step 3.0 (four Ready orders 9003–9006) from `sql/tests/concurrency_demo.sql`. Two separate `mysql` client connections as `claude_dev` (connection ids 24/25 for 3a and 26/27 for 3b), started at the same time; B starts 0.5 s after A. A holds its transaction open for 2 s (`DO SLEEP`). B's waiting time is measured inside B with `NOW(6)` before and after its INSERT. (`INFORMATION_SCHEMA.INNODB_TRX` could not be used to show the lock wait directly: `claude_dev` has no PROCESS privilege.)

| Step | Connection A | Connection B | Time |
|---|---|---|---|
| 3a | `START TRANSACTION; INSERT INTO Invoice (order_id) VALUES (9003);` → **PS2026000034** | | 13:21:17.320 |
| 3a | (holds the lock) | `START TRANSACTION; INSERT … (9004);` → **waits** | 13:21:17.837 |
| 3a | `COMMIT` | | 13:21:19.337 |
| 3a | | INSERT returns **PS2026000035** after **1505 ms**; `COMMIT` | 13:21:19.342 |
| 3b | `START TRANSACTION; INSERT … (9005);` → **PS2026000036** | | 13:21:19.686 |
| 3b | (holds the lock) | `START TRANSACTION; INSERT … (9006);` → **waits** | 13:21:20.203 |
| 3b | `ROLLBACK` | | 13:21:21.704 |
| 3b | | INSERT returns **PS2026000036** (A's number, given back) after **1503 ms**; `COMMIT` | 13:21:21.706 |

Result (step 3.10):

| order_id | invoice_number | issued_at |
|---|---|---|
| 9003 | PS2026000034 | 2026-12-11 13:21:17 |
| 9004 | PS2026000035 | 2026-12-11 13:21:17 |
| 9006 | PS2026000036 | 2026-12-11 13:21:20 |

`InvoiceSequence` = (2026, 36), `v_invoice_numbering_audit` = **0 rows**. Order 9005 has no invoice. No gap, no duplicate. B waited exactly as long as A held the lock (≈ 2 s − 0.5 s). Invoice 9004 carries the start time of its INSERT (13:21:17), equal to 9003's, which D24 allows.

The demo rows were removed afterwards by running `02_data_seed.sql` again.

Earlier run (2026-12-07, `docs/TEST_RESULTS.md`): same numbers 034/035/036, B waited 2007 ms in 3a (the wait depends on how long A keeps its transaction open).

---

## How to improve
- Add a screenshot of the two Workbench tabs (spinner in TAB B) for scenario 3, see `SCREENSHOTS.md`.
- Show the lock wait from the server side (`performance_schema.data_lock_waits`) with an account that has the PROCESS privilege.
- Add the 3000-invoice volume test (`05_volume_test.sql`, audit 0 rows) as a second evidence row, re-run on this computer.
- Discuss e-invoice (e-Fatura / e-Arşiv) numbering and whether `PS` + year + 6 digits matches its format [TODO: verify the official format].
- Add a scheduled job that runs the audit view daily and alerts when it is not empty.

## Extending it with AI
1. "Here is our invoice trigger [paste `trg_invoice_bi`]. Look for race conditions between two or three sessions, including the first invoice of a new year and a failing CHECK after numbering. For each one, give the interleaving step by step and say whether our lock order prevents it."
2. "Write a Python script with two PyMySQL connections that repeats `concurrency_demo.sql` scenario 3 100 times with random delays and reports the distribution of wait times, gaps and duplicates."
3. "Compare our gap-free numbering with the Turkish e-Fatura / e-Arşiv numbering rules. Cite the official GİB documents and list what we would have to change."
