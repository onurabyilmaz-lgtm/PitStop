# 3. KVKK: Masking Personal Data

**Summary.** The `Customer` table holds the direct identifiers of real people: name, phone number, e-mail and national ID / tax number. Since Lab 3 (decision D25) the database offers a masked view, `v_customer_masked`, and an administrator script creates a reader role that can see this view but not the `Customer` table. Plate and VIN stay unmasked on purpose, because the workshop cannot do its job without them and they are not linked to a person once the customer data is masked.

---

## 3.1 Which data is personal, and why

| Column (`Customer`) | Personal data? | Reason | In `v_customer_masked` |
|---|---|---|---|
| `first_name`, `last_name` | Yes | Identifies a person directly | `customer_name` = first name + initial of the last name, e.g. `Elif Y.` |
| `phone_number` | Yes | Direct contact, unique per person (`uq_customer_phone`) | `0555 *** ** 01` (area code and last 2 digits) |
| `email` | Yes | Direct contact, unique per person | `e***@example.com` (first character and domain); NULL stays NULL |
| `national_id_or_tax_no` | Yes (TCKN); a company's VKN is company data | Unique identity number; the report already flags it as personal data under KVKK (report Part 2, key design) | `*********94` (last 2 digits only) |
| `company_name` | No (company, not a person) | A fleet's legal name | Shown in full |
| `customer_id`, `customer_type`, `created_at` | No on their own | Technical keys and dates | Shown |

Source: D25 in `docs/DEVIATIONS.md`, view definition in `sql/01_schema_ddl.sql` (part 3).

## 3.2 How the masking works

```sql
CREATE SQL SECURITY DEFINER VIEW v_customer_masked AS
SELECT customer_id, customer_type, company_name,
       CONCAT(TRIM(first_name), ' ', LEFT(TRIM(last_name), 1), '.')      AS customer_name,
       CONCAT(LEFT(phone_number, 4), ' *** ** ', RIGHT(phone_number, 2))  AS phone_number,
       CASE WHEN email IS NOT NULL
            THEN CONCAT(LEFT(email, 1), '***', SUBSTRING(email, LOCATE('@', email))) END AS email,
       CONCAT(REPEAT('*', CHAR_LENGTH(national_id_or_tax_no) - 2),
              RIGHT(national_id_or_tax_no, 2))                             AS national_id_or_tax_no,
       created_at
FROM Customer;
```

- **`SQL SECURITY DEFINER`**: the view reads `Customer` with the rights of its definer, so a reader needs `SELECT` on the view only. Verified on this server: `information_schema.VIEWS.SECURITY_TYPE = 'DEFINER'`.
- The masking is done **in the database**, so every client (Workbench, API, a report tool) gets the same masked values.
- The stored data is not changed; staff who need the full data (service advisor, accountant) keep using `Customer` through the API.
- Tests #233–242 check the exact masked values, the fleet company name, a NULL e-mail, that no raw phone / e-mail / ID number / last name appears in any view column, and the column list (10 tests, all PASS on 2026-12-11).

## 3.3 Evidence

`SELECT * FROM v_customer_masked LIMIT 5;` on the seed data (run 2026-12-11, account `claude_dev`):

| customer_id | customer_type | company_name | customer_name | phone_number | email | national_id_or_tax_no | created_at |
|---|---|---|---|---|---|---|---|
| 1 | Individual | NULL | Elif Y. | 0555 *** ** 01 | e***@example.com | \*\*\*\*\*\*\*\*\*94 | 2026-05-02 10:15:00 |
| 2 | Individual | NULL | Murat K. | 0555 *** ** 02 | NULL | \*\*\*\*\*\*\*\*\*46 | 2026-05-03 11:40:00 |
| 3 | Individual | NULL | Zeynep A. | 0555 *** ** 03 | z***@example.com | \*\*\*\*\*\*\*\*\*18 | 2026-05-05 09:05:00 |
| 4 | Individual | NULL | Hakan T. | 0555 *** ** 04 | NULL | \*\*\*\*\*\*\*\*\*05 | 2026-05-06 14:20:00 |
| 5 | Individual | NULL | Selin Ö. | 0555 *** ** 05 | s***@example.com | \*\*\*\*\*\*\*\*\*71 | 2026-05-08 16:00:00 |

Fleet customers (same view, `WHERE customer_type = 'Fleet'`): the company name is shown in full, the contact person and the 10-digit tax number are masked.

| customer_id | customer_type | company_name | customer_name | phone_number | email | national_id_or_tax_no |
|---|---|---|---|---|---|---|
| 10 | Fleet | Kuzgun Kurye Lojistik A.Ş. | Serkan D. | 0555 *** ** 01 | f***@kuzgunkurye.example.com | \*\*\*\*\*\*\*\*65 |
| 11 | Fleet | Mavi Yol Araç Kiralama Ltd. Şti. | Nihan Ç. | 0555 *** ** 02 | s***@maviyol.example.com | \*\*\*\*\*\*\*\*29 |
| 12 | Fleet | Tepe Dağıtım Taşımacılık A.Ş. | Okan Y. | 0555 *** ** 03 | a***@tepedagitim.example.com | \*\*\*\*\*\*\*\*30 |

Note: two customers can show the same masked phone (customer 1 and 10 both `0555 *** ** 01`). That is expected: the masked value is for reading, not for identifying.

## 3.4 Why plate and VIN are not masked (D25)

- They identify the **vehicle**, and the workshop cannot work without them: check-in, BR-14 (one active order per vehicle), the service history (business query Q8), insurance claims and the invoice all use the plate; the VIN is needed to order the right parts.
- The direct identifiers (name, phone, e-mail, ID number) are in `Customer`. A plate becomes personal data only when it is joined to these, and that join is exactly what the masked view breaks.
- KVKK allows processing that is necessary for the service contract (art. 5/2-c) and requires data to be limited to the purpose (art. 4). Plate and VIN are the minimum needed for the service; the contact data is not.

## 3.5 The reader role (`sql/admin/kvkk_roles.sql`)

| Item | Value |
|---|---|
| Role | `pitstop_kvkk_reader` |
| Grants | `SELECT` on `v_customer_masked`; `SELECT` on `Vehicle`, `ServiceOrder`, `OrderLabor`, `OrderPartUsage`, `SparePart`, `Invoice`, `v_invoice_summary`, `v_invoice_numbering_audit`, `v_vehicle_mileage`, `v_critical_stock` |
| Not granted | anything on `Customer` |
| Intended users | reporting, front desk on a shared screen, an external auditor |
| Run by | **root** only (creating roles and granting privileges is an administrator task); not part of the build, not run by `claude_dev` |
| Expected check | as the reader, `SELECT * FROM pitstop.v_customer_masked` works and `SELECT * FROM pitstop.Customer` fails with ERROR 1142 |

Status on this computer: `claude_dev` cannot read role grants (`SHOW GRANTS FOR 'pitstop_kvkk_reader'` → ERROR 1142, no access to `mysql.user`). **[TODO: run `sql/admin/kvkk_roles.sql` as root and record the `SHOW GRANTS` output and the ERROR 1142 test as a screenshot, see `SCREENSHOTS.md`.]**

## 3.6 KVKK vs. TTK: the retention conflict

| | KVKK | TTK / VUK |
|---|---|---|
| Asks for | Delete or anonymize personal data when the purpose has ended [TODO: exact KVKK article, e.g. on deletion / anonymization, verify] | Keep commercial books and documents, including invoices, for 10 years [TODO: exact TTK / VUK article and start of the period, verify] |
| PitStop today | No erasure function; the masked view limits **who sees** the data, not **how long** it is kept | Orders and invoices can never be deleted (D1, D10); `Customer` rows are protected by foreign keys (`ON DELETE RESTRICT`) once a vehicle exists |

How the two fit together (proposal, not implemented):
1. During the retention period the legal obligation to keep invoices is itself a reason to keep the data that the invoice needs [TODO: cite the KVKK legal-obligation ground]. Access is limited with `v_customer_masked` and the reader role.
2. After the period, the customer row would be **anonymized** instead of deleted (name, phone, e-mail, ID replaced by placeholders), so the invoices and the service history stay consistent. This would be a new procedure and needs approval (CLAUDE.md: no new rules without asking). [TODO: decide whether this is in scope for Lab 3.]

---

## How to improve
- Run `kvkk_roles.sql` as root and add the real `SHOW GRANTS` output and the ERROR 1142 test as evidence.
- Add a data inventory (which table, which column, purpose, legal ground, retention period, who can read it) as a KVKK processing record.
- Add a tested anonymization procedure for customers whose retention period has ended.
- Let the API use the masked view for roles that do not need full contact data (e.g. technician, warehouse).
- Add an access log (who read the full `Customer` data and when).

## Extending it with AI
1. "Act as a KVKK compliance reviewer. Here is our customer table, the masked view and the reader role [paste 3.1–3.5]. List what a KVKK audit would still flag, with the article number for each point, and mark anything you are not sure of."
2. "Write a MySQL 8.0 stored procedure that anonymizes one customer after the retention period without breaking foreign keys, invoices or the triggers D1/D10. Include tests in the style of `test_business_rules.sql`."
3. "Explain the KVKK vs. TTK retention conflict for a workshop owner in 150 words, with one concrete example (a customer who asks to be deleted 2 years after the last invoice)."
