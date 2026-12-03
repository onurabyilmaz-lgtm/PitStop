# PitStop — Client & Endpoint Layer Design

| | |
|---|---|
| Date | 2026-12-03 |
| Owner | Eyüp (Client & Endpoint Developer, CED) |
| Builds on | `sql/01_schema_ddl.sql`, `sql/02_data_seed.sql`, `sql/03_business_queries.sql` (Onur, Database Designer) |
| Source of the screen and endpoint lists | Lab 2 report, Part 4 (sections 4.1–4.5) |

## 1. Intent

The database tier is finished: 8 tables, 19 triggers, 1 procedure, 4 views, 131 passing tests. Every business rule (BR-01…BR-14, D1…D11) is enforced inside MySQL. What is missing is the part workshop staff actually use: a FastAPI backend and a Streamlit client, as promised in the design report (three-tier architecture, report 2.1) and in the Lab 2 CED part.

The client is what gets shown at the live demo. It has to look like a real, deliberate product, not the default Streamlit look ("slop").

## 2. Goals, non-goals, anti-goals

**Goals**
- Every screen of Lab 2 §4.1 exists and is reachable by the roles listed there.
- Every endpoint of Lab 2 §4.4 exists, plus the gaps found in review: `PATCH /customers/{id}`, `PATCH /vehicles/{id}`, `DELETE /parts/{id}`, customer search.
- Every write runs in one transaction with the row locks of Lab 2 §4.4/§4.5, and returns 409 / 422 as stated there.
- The 13 acceptance tests TC-01…TC-13 (Lab 2 §4.3) pass as automated API tests against a real MySQL, plus one for BR-12 (invoice total).
- Role-based login: each role sees only its screens; the API enforces the same roles.
- A distinctive, consistent visual design (section 8).

**Non-goals**
- No change to the schema, triggers, views, seed or tests. Business rules are not re-implemented in Python as the source of truth; the API pre-checks only to give friendlier messages and to take locks, and the database stays the final judge.
- No customer self-service, online booking, card processing, multi-branch (out of scope per Assignment 1).
- No production deployment, HTTPS, or user administration screen.

**Anti-goals (failure even if it "works")**
- Any edit to `sql/` or to the existing files in `docs/` (Onur's part).
- A client that talks to MySQL directly.
- Showing raw MySQL errors (`(1644, 'BR-01: ...')`) to the user.
- A UI that looks like stock Streamlit: default theme, emoji icons, unstyled dataframes everywhere.
- Storing derived values (totals, current mileage) anywhere; they come from views or SQL at read time (course rule, Conger).

## 3. Constraints

- **Hands off the database part.** The repository files under `sql/` and the existing files under `docs/` are read-only for this work. Running them to build a local database is allowed; editing them is not.
- Stack fixed by the report: Streamlit client → HTTP/JSON → FastAPI → MySQL 8.0 (InnoDB).
- Secrets only in `.env` (git-ignored), per `CLAUDE.md`. No passwords or connection strings in committed files.
- DB sessions use Türkiye time (`SET time_zone = '+03:00'`), required by BR-13 (DEVIATIONS.md §4).
- Lock order inside a transaction: ServiceOrder, then SparePart (Lab 2 §4.5); Vehicle and Technician when opening an order.
- Development machine: Windows 11, Python 3.13, Docker available, no local MySQL.

## 4. Approaches considered

| | Option | Trade-off | Decision |
|---|---|---|---|
| Client technology | A) Streamlit with own theme + CSS + HTML components · B) React SPA | B looks best but contradicts the report; A matches the report with a lower design ceiling | **A — chosen by Eyüp** ("Streamlit kalsın") |
| Tiers | Streamlit → FastAPI → MySQL · Streamlit → MySQL directly | Direct access breaks Lab 2 §4.4/§4.5 (locks and transactions live in the API) | **Through FastAPI** (CED call) |
| Data access | PyMySQL with explicit SQL and transactions · SQLAlchemy ORM | Explicit SQL shows the §4.5 steps line by line, which is what a database course grades; the ORM hides SQL and gets in the way of `FOR UPDATE` order and trigger errors | **PyMySQL, explicit SQL** (CED call) |
| Styling | Theme config only · Theme + CSS + custom HTML components for read-only visuals, native widgets for input | Theme alone still looks like stock Streamlit | **Theme + CSS + HTML components** (CED call) |
| Roles | Role-based screens and API checks · one shared login | Shared login is faster but weaker at the demo and leaves "my orders" undefined | **Role-based — chosen by Eyüp** |

## 5. Architecture and repository layout

New folders only; nothing under `sql/` changes.

```
PitStop/
├─ api/                       FastAPI app
│  ├─ app/
│  │  ├─ main.py              app, routers, error handlers
│  │  ├─ db.py                PyMySQL connection, transaction context manager, time zone
│  │  ├─ errors.py            MySQL error → HTTP mapping (section 7)
│  │  ├─ auth.py              login, token, role dependency
│  │  ├─ schemas.py           Pydantic request/response models
│  │  └─ routers/             customers, vehicles, technicians, parts, orders, invoices, reports
│  ├─ tests/                  pytest API tests (TC-01…TC-13, BR-12, auth, CRUD)
│  └─ requirements.txt
├─ client/                    Streamlit app
│  ├─ app.py                  login gate + st.navigation by role
│  ├─ pages/                  one file per screen
│  ├─ ui/                     api client, theme CSS, HTML components (status chip, order card, KPI tile, plate badge)
│  ├─ .streamlit/config.toml  theme
│  └─ requirements.txt
├─ docker-compose.yml         local MySQL 8.0; mounts sql/01 and sql/02 read-only as init scripts
├─ .env.example               variable names only, no values
└─ docs/superpowers/          this design and the plan (new files only)
```

Local database: `docker-compose.yml` starts `mysql:8.0` with `MYSQL_DATABASE=pitstop` and mounts `sql/01_schema_ddl.sql` and `sql/02_data_seed.sql` read-only into `/docker-entrypoint-initdb.d/`. The API connects with its own user from `.env`. Tests reset data by re-running `02_data_seed.sql` (which truncates and reloads) through the container's `mysql` client — the file is executed, never modified.

## 6. Roles, accounts, screens

There is no Users table (Assignment 1 §1.5). Accounts live in the application:

- `api/accounts.json` (git-ignored) holds `username`, `display_name`, `role`, `password_hash` (PBKDF2-SHA256, stdlib), and for technicians a `technician_id`.
- `api/scripts/make_accounts.py` creates the demo accounts, reading the demo password from `.env`. A committed `accounts.example.json` shows the shape without hashes.
- Login: `POST /auth/login` returns a signed token (HS256, secret from `.env`, 8 h expiry). Every other endpoint requires it and checks the role.

Demo accounts: one per role (advisor, manager, warehouse, accountant) and one per seeded technician (8, linked by `technician_id`).

| Screen (Lab 2 §4.1) | Advisor | Manager | Technician | Warehouse | Accountant |
|---|:-:|:-:|:-:|:-:|:-:|
| Customer & Vehicle Registration | ✓ | ✓ | | | |
| Vehicle Check-in / New Order | ✓ | ✓ | | | |
| Order Board & Order Detail | ✓ | ✓ | | | read |
| Technician Work Screen ("my orders") | | ✓ (any technician) | ✓ (own) | | |
| Spare Part Stock | | ✓ | | ✓ | |
| Invoice & Payment | issue | ✓ | | | ✓ (payment) |
| Manager Dashboard (reports, fleet history export) | | ✓ | | | |
| Technician Management | | ✓ | | | |

Technician scope (CED call): "my orders" = orders where the technician is lead **or** has a labor line. A technician may add/edit/remove labor and part lines on orders they lead, and advance their own order Pending → In Progress → Testing → Ready. On a labor line the lead may pick **any active technician whose specialty matches the operation category** (the picker is filtered by category; BR-09 and D6 in the database stay the final check), because the work often needs another specialist. Delivering, cancelling and changing the lead stay with Advisor/Manager.

## 7. API

All endpoints are JSON, all except `/auth/login` and `/health` need a token. Writes open one transaction, lock rows in the documented order, run the statement, commit; any error rolls back.

| Area | Endpoints | Notes |
|---|---|---|
| Auth | `POST /auth/login`, `GET /auth/me` | |
| Customers | `GET /customers?q=`, `GET /customers/{id}`, `GET /customers/{id}/history?format=csv`, `POST /customers`, `PATCH /customers/{id}` | `q` searches name, company, phone, tax no. Detail includes vehicles. History = Q8a/Q8b over all vehicles of the customer; this is the **fleet history export** of Lab 2 §4.1 (CED call). No DELETE (FK RESTRICT). |
| Vehicles | `GET /vehicles?plate=&customer_id=`, `GET /vehicles/{id}`, `GET /vehicles/{id}/history`, `POST /vehicles`, `PATCH /vehicles/{id}` | Plate lookup normalizes like D9 and returns `current_mileage` from `v_vehicle_mileage`. History = Q8a/Q8b; also as CSV (`?format=csv`) for the fleet export. |
| Technicians | `GET /technicians` (with `v_technician_workload`), `POST /technicians`, `PATCH /technicians/{id}` | Deactivate via `is_active=false`; no DELETE. |
| Parts | `GET /parts?q=&category=&critical=`, `POST /parts`, `PATCH /parts/{id}`, `POST /parts/{id}/stock-in`, `DELETE /parts/{id}` | Stock-in locks the part row. DELETE only if never used (FK 1451 → 409). `critical=true` reads `v_critical_stock`. |
| Orders | `GET /orders?status=&technician_id=&vehicle_id=&mine=`, `GET /orders/{id}`, `POST /orders`, `PATCH /orders/{id}` (estimated delivery date, intake mileage, complaint, insurance fields; open orders only, triggers guard BR-04/BR-10/BR-13 — CED call, so a typo does not force a cancel), `PATCH /orders/{id}/status`, `PATCH /orders/{id}/lead` | Open order locks Vehicle and Technician (`FOR UPDATE`). Detail includes lines with line amounts (same rounding as D3), a running estimate (not stored), invoice summary if any. Status `Delivered` sets `delivered_at = NOW()`. |
| Order lines | `POST /orders/{id}/labor`, `PATCH`/`DELETE /orders/{id}/labor/{lid}`, `POST /orders/{id}/parts`, `PATCH`/`DELETE /orders/{id}/parts/{uid}` | Lock order, then part. Rate and price snapshot left to the D7 triggers. Fleet customer: discount defaults to 10 % when not sent (BR-08). Part add returns a `warning` when the part is now at/below threshold (BR-05). |
| Invoices | `POST /orders/{id}/invoice`, `GET /invoices?status=`, `GET /invoices/{id}`, `PATCH /invoices/{id}/payment` | Invoice number = `PS` + year + 6-digit order id (same as seed). Amounts only from `v_invoice_summary`. Payment sets method, `Paid`, `paid_at`. |
| Reports | `GET /reports/revenue`, `/reports/technicians`, `/reports/parts`, `/reports/open-orders`, `/reports/unpaid`, `/reports/insurance`, `/reports/fleet` | SQL taken from `03_business_queries.sql` Q1–Q10 (copied into the API, the file itself is untouched). Revenue = Paid only. |
| Health | `GET /health` | DB ping. |

**Error mapping (`errors.py`)** — the response body is `{"code": "BR-01", "message": "<friendly text>", "detail": "<original>"}`.

| MySQL error | HTTP |
|---|---|
| 1644 SIGNAL with `BR-09:` | 422 |
| 1644 SIGNAL with any other `BR-xx:` / `Dx:` | 409 |
| 3819 CHECK violation (BR-08, BR-10, BR-13, ranges) | 422 |
| 1062 duplicate key | 409 (names the field: phone, e-mail, tax no., plate, VIN, part code) |
| 1451 FK parent in use | 409 |
| 1452 FK parent missing | 404 |
| Pydantic validation | 422 |
| Missing token / wrong role | 401 / 403 |

Friendly texts are written per rule code in English, e.g. BR-01 → "Not enough stock (2 left)", BR-04 → "Mileage cannot be lower than 85,000 km" (the API fills numbers it read while holding the lock).

## 8. Visual design

Direction from UI/UX Pro Max ("Minimalism & Swiss Style" for dashboards, Fira Sans + Fira Code), adapted to a workshop:

- **Palette:** graphite sidebar (`#16181D`), warm off-white canvas (`#F6F6F3`), white cards, ink text (`#15171C`), one accent: signal orange `#C2410C` (white text ≥ 4.5:1). Every color is a CSS variable; no raw hex inside components.
- **Status colors** (one per lifecycle step, always with a text label, never color alone): Pending slate, In Progress blue, Testing amber, Ready green, Delivered muted grey-green, Cancelled red.
- **Type:** Fira Sans for UI; Fira Code (tabular) for plates, VINs, kilometres, money and invoice numbers. Plates render as a small licence-plate badge.
- **Icons:** Material Symbols through Streamlit's `:material/...:` syntax. No emoji.
- **Signature elements:** order board as status columns with compact order cards (plate, vehicle, lead, days open, overdue flag); KPI tiles on the dashboard; a step indicator showing where an order is in its life cycle.
- **Behaviour:** visible labels on every field, required fields marked, errors next to the action that caused them, toasts for success, buttons hidden or disabled when a rule makes the action impossible (e.g. no "Add line" after invoice, busy technicians marked in the lead drop-down, date picker min = today).
- Light theme only; desktop-first (workshop counter PCs), usable down to tablet width.
- Charts follow the dataviz skill (one palette, labelled axes, no decoration).

UI language: **English**, matching the reports, the acceptance-test texts and the database messages (CED call).

## 9. Testing

- `pytest` API tests against the Docker MySQL, written before each endpoint (TDD).
- One test per acceptance case, asserting status code, `code` field and the resulting DB state, plus BR-12, role checks and CRUD happy paths. The cases (Lab 2 §4.3, restated so this document stands alone; where Lab 2 and this document differ, this document wins):

| Test | Scenario | Expected |
|---|---|---|
| TC-01 | Add a part with stock 2, quantity 3, to an In Progress order | 409 `BR-01`, message "Not enough stock (2 left)", stock still 2 |
| TC-02 | Open a 3rd active order for a technician who leads 2 | 409 `BR-02`; drop-down marks the technician busy |
| TC-03 | Invoice an In Progress order; deliver a Ready order whose invoice is Pending | both 409 `BR-03`, status unchanged |
| TC-04 | Check in with 84,500 km after a last order of 85,000 km | 409 `BR-04`, message names 85,000 km |
| TC-05 | Add 2 units of a part with stock 6, threshold 5 | 201, stock 4, response carries the low-stock warning, part in `?critical=true` |
| TC-06 | Invoice a Ready order with no lines | 409 `BR-06` |
| TC-07 | Cancel an order that used 2 units (stock 4) | 200, status Cancelled, stock 6 |
| TC-08 | Labor line on a Fleet order without discount; then discount 25 % | default 10 %; 25 % → 422 |
| TC-09 | Engine operation with an Electrical technician | 422 `BR-09` |
| TC-10 | Damage Repair order without claim no. | 422 |
| TC-11 | Add a labor line after the invoice exists | 409 `BR-11` |
| TC-12 | Estimated delivery date = yesterday | 422 |
| TC-13 | Second active order for a vehicle | 409 `BR-14` |
| TC-14 | BR-12: issue invoice for an order with known lines | `grand_total` equals hand calculation to the cent |

- Data reset: re-run the seed before each test module. Tests build their own starting state (e.g. set a part's stock) through the API or a fixture, so they do not depend on seed values that might change.
- **Dates (CED call):** the seed assumes today = 2026-11-19, but nothing is pinned: tests assert rule outcomes and structure, never values that depend on `CURDATE()` (report totals for "last 30 days", days open, overdue flags). The demo runs on the real date, so some seed orders will show as overdue, which is fine for the board.
- Client: manual run through every screen per role in the browser before delivery, plus the UI/UX Pro Max pre-delivery checklist.

## 10. Left to the builder

- Exact Pydantic field names and response shapes, as long as they follow the table columns.
- Wording of friendly messages beyond the examples.
- Chart types on the dashboard (follow the dataviz skill).
- Whether the Streamlit client caches reference lists (technicians, parts) and for how long.
