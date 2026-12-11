# 1. Differentiation Report

**Summary.** Small independent workshops run on paper job cards, a stock spreadsheet and a cash notebook. Generic workshop software and ERP systems digitize these records, but most of them still let a wrong or conflicting value be saved and leave the checking to people. PitStop's difference is that the workshop's own rules (BR-01…BR-14) and the data-quality and legal rules added during the build (D1…D25) are enforced **inside the database**, so no screen, script or careless user can bypass them.

---

## 1.1 Existing solutions

| Solution | Typical user | Strength | Weakness for an independent workshop |
|---|---|---|---|
| Paper job card + notebook + Excel | Small garages | Free, no training | One fact is written in several places; nothing checks a value; no shared history (report 1.3) |
| Generic workshop software | Small and mid-sized workshops | Job cards, invoices and stock on one screen | Rules are usually screen checks only; a second screen, an import or a direct database edit can skip them [TODO: confirm with a market review, see "Extending it with AI"] |
| ERP (accounting / inventory modules) | Large dealers, chains | Accounting, e-invoice, full inventory | Expensive and heavy; workshop-specific rules (one active order per vehicle, technician specialty, insurance claim number) need custom development [TODO: confirm with a market review] |
| **PitStop** | One independent workshop with private and fleet customers (report 1.3) | Workshop rules as CHECK constraints and triggers, gap-free invoice numbers, masked customer view | Single workshop; no e-invoice integration, no online booking (report 1.5 "out of scope") |

## 1.2 Problems, tools and the PitStop answer

| Problem | Existing tools | PitStop solution | Rule |
|---|---|---|---|
| The last part is given to two customers | Stock sheet updated by hand, later | Stock is checked and deducted in the same transaction; the part row is locked (`FOR UPDATE`) inside the trigger | BR-01, BR-05, D2 (concurrency demo scenarios 1–2) |
| A technician is overloaded | Whiteboard, memory | A technician can lead at most 2 active orders; `v_technician_workload` shows who is free | BR-02, D6 |
| Lines change after the invoice | Nothing stops an edit | Lines are locked once the order is invoiced, delivered or cancelled; the invoice header is immutable and cannot be deleted | BR-11, D8, D10 |
| Parts billed at today's price | Catalog price looked up at the cash desk | Rate and price are copied into the line when it is added | D7 |
| Invoice total does not match its lines | Calculator / spreadsheet | Totals are always calculated, rounded per line | BR-12, D3 |
| Insurance claim number missing | Free-text field | Damage Repair cannot be saved without insurer and claim number; blanks do not count | BR-10, D12 |
| Odometer goes backwards | Nobody sees the previous card | New mileage cannot be lower than the last non-cancelled reading; upper bound 2,000,000 km | BR-04, D5, D21 |
| Car leaves before it is paid | Cashier memory | Delivered only after the invoice is Paid | BR-03 |
| Fleet discount forgotten | Memory | Discount capped at 20% in the database; the 10% fleet default is pre-filled by the application | BR-08 (cap in DB, default in app) |
| Same vehicle / customer entered twice in another format | Free text | Plates and phone numbers are normalized before the UNIQUE check | D9, D14, D15 |
| Invoice numbers with gaps or typed by hand | Manual numbering | Numbers assigned by the database, gap-free, in date order | D23, D24 |
| Personal data on a shared screen | Whole customer table visible | Masked customer view and a reader role without access to `Customer` | D25 |

## 1.3 Bottlenecks solved (the "Monday" story, report 1.3)

| What happened on Monday (report 1.3) | Rule that now prevents it | Evidence |
|---|---|---|
| 11:00: the stock sheet showed two brake-pad sets, but another technician had already taken the last one | BR-01 (stock check), BR-05 (automatic deduction), part row lock in the trigger | Tests #30–33; `concurrency_demo.sql` scenarios 1–2 |
| The van went to an engine technician "already responsible for two other cars" and waited in the yard | BR-02 (max. 2 active lead orders), D6 (no inactive leads) | Tests #14–15, #103–113 |
| 18:00: labor hours from a notebook with missing lines, parts priced at today's catalog price; nothing stops later edits | D7 (price/rate snapshot), BR-11 + D8 (lines locked after invoice), D10 (invoice immutable), BR-12/D3 (calculated totals) | Tests #17–19, #28, #58–64, #73–79, #67–71 |
| The accident car's insurer claim number was never written down; the insurer refused to pay | BR-10, D12 (no blank insurer / claim number) | Tests #8–9, #177–182 |
| Today's odometer value was lower than last month's; months later a warranty argument | BR-04, D5, D21 | Tests #86–90, #100–102, #185–187 |
| One car left before it was paid for | BR-03 (Delivered only after Paid) | Tests #50, #122 |

> Note: the task description speaks of "4 jobs for one technician"; the report's story says the technician already had **two** other cars (the van would be the third). The table follows the report. [TODO: BO to confirm the wording.]

## 1.4 Compliance risks

| Risk | Legal basis | What PitStop does | Remaining gap |
|---|---|---|---|
| Personal data of customers exposed to staff who do not need it | KVKK, data minimization (art. 4) and processing for the contract (art. 5/2-c), as cited in D25 | `v_customer_masked` + role `pitstop_kvkk_reader` (no access to `Customer`), see section 3 | No erasure / anonymization procedure yet; role must be created by root |
| Invoices changed, deleted or numbered with gaps | Tax procedure law (VUK), as cited in D23 | D10 (no change, no delete), D23 (gap-free numbers from the database), D24 (date order), audit view | No e-invoice (e-Fatura / e-Arşiv) integration [TODO: is this required for the project?] |
| Commercial records not kept long enough | TTK, 10-year retention of commercial books and documents [TODO: exact article number and start of the period, verify with a legal source] | Orders and invoices can never be deleted (D1, D10) | No archiving or retention-end process; conflict with KVKK erasure, see section 3.5 |

## 1.5 Operational gain (simple ROI)

**All numbers below are assumptions for illustration, not measurements.** Replace them with the workshop's own figures. [TODO: BO to supply or confirm the figures.]

| Assumption | Value |
|---|---|
| Invoices per month | 300 (A) |
| Share of invoices that need a correction today (missing line, wrong price, forgotten discount) | 5% (B) |
| Time to find and correct one wrong invoice | 30 min (C) |
| Stock-out incidents per month caused by an outdated stock sheet | 4 (D) |
| Bay time lost per stock-out incident | 3 h (E) |
| Damage-repair claims per month delayed by a missing claim number | 2 (F) |
| Admin time to chase one delayed claim | 2 h (G) |
| Loaded cost of one staff hour | 400 TL (H) |

| Item | Formula | Hours / month | TL / month |
|---|---|---|---|
| Invoice corrections avoided | A × B × C = 300 × 0.05 × 0.5 h | 7.5 | 3,000 |
| Stock-out bay time avoided | D × E = 4 × 3 h | 12 | 4,800 |
| Claim chasing avoided | F × G = 2 × 2 h | 4 | 1,600 |
| **Total** | | **23.5** | **9,400** |

Not counted: lost revenue from cars that left unpaid, insurer payments delayed by weeks, warranty disputes over mileage, and the risk of a tax or KVKK penalty. The cost side (licence, hosting, training) is also not included. [TODO: add the cost side for a payback period.]

---

## How to improve
- Replace the assumed ROI figures with one month of real data from the partner workshop (count of corrected invoices, stock-outs, claim delays).
- Add a named comparison of 3–5 real products with prices and feature lists, with sources.
- Add a short user quote or interview from a service advisor and a cashier.
- Show the two attack-test numbers (8/33 → 33/8) as a "before / after" chart for the data-quality argument.
- Add a cost and payback-period line to the ROI.

## Extending it with AI
1. "Compare 5 workshop-management products sold in Türkiye (generic workshop software and ERP modules) in a table: price, deployment, stock control, technician workload, insurance claim fields, e-invoice support, KVKK features. Give a source link for every cell and mark anything you could not verify."
2. "Here is our ROI table with assumptions [paste section 1.5]. Challenge each assumption, suggest a realistic range for an independent workshop in Istanbul with 8 technicians, and recompute the total as low / expected / high scenarios."
3. "Rewrite section 1.3 as a one-page 'Before / After' story for a non-technical workshop owner. Keep every rule code in a footnote so the claims stay traceable."
