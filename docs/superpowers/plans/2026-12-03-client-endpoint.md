# PitStop Client & Endpoint Layer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A FastAPI backend and a role-based, custom-styled Streamlit client on top of the existing PitStop MySQL database.

**Architecture:** Streamlit → HTTP/JSON → FastAPI → MySQL 8.0. The API uses PyMySQL with explicit SQL and one transaction per write, taking `FOR UPDATE` locks in the documented order; the database triggers stay the final judge of every business rule and the API translates their errors to 409/422. The client is Streamlit with its own theme, CSS and HTML components.

**Tech Stack:** Python 3.13, FastAPI 0.165, uvicorn 0.55, PyMySQL 1.2, Pydantic 2.14, PyJWT 2.15, python-dotenv 1.2, pytest 9.2, httpx 0.29, Streamlit 1.68, pandas 3.1, Altair 6.3, requests 2.34, Docker `mysql:8.0`.

**Spec:** `docs/superpowers/specs/2026-12-03-client-endpoint-design.md`

## Global Constraints

- **Never modify anything under `sql/` or the existing files in `docs/`** (`PLAN.md`, `DEVIATIONS.md`, `TEST_RESULTS.md`, the PDF, the `.mwb`). They may be read and executed only.
- Work on branch `feature/client-endpoint`, never on `main`. Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Secrets only in `.env` (git-ignored). Committed files carry variable names, never values.
- Table names in SQL exactly as in the DDL (`Customer`, `Vehicle`, `Technician`, `SparePart`, `ServiceOrder`, `OrderLabor`, `OrderPartUsage`, `Invoice`, views `v_invoice_summary`, `v_technician_workload`, `v_vehicle_mileage`, `v_critical_stock`). MySQL in Docker runs on Linux, where table names are case-sensitive.
- Every DB session runs `SET time_zone = '+03:00'`.
- Lock order inside a transaction: `ServiceOrder`, then `SparePart`. Opening an order: `Vehicle`, then `Technician`.
- Line amount formula everywhere (D3): labor `ROUND(duration_hours × applied_hourly_rate × (1 − discount_rate/100), 2)`, part `ROUND(quantity_used × unit_sold_price, 2)`; `tax_amount = ROUND(subtotal × tax_rate/100, 2)`; `grand_total = subtotal + tax_amount`. Totals are never stored.
- Roles (exact strings): `advisor`, `manager`, `technician`, `warehouse`, `accountant`.
- Error body: `{"code": str, "message": str, "detail": str}`.
- UI language English. Icons: Material Symbols (`:material/name:`), never emoji. Colors only through CSS variables.
- Run everything from the repo root with the venv at `.venv` (`python -m venv .venv`).

## Review Focus

1. **Plate typed as `34 abc 123`** in a lookup must find `34ABC123` (D9 normalization) → test in Task 4.
2. **Double click on "Issue invoice"**: the second request must answer 409, never 500 → test in Task 8.
3. **Expired or forged token**: 401, and the client goes back to the login page instead of crashing → API test in Task 3, client handling in Task 10.
4. **Turkish characters** (İ, ş, ğ, ı) must round-trip through the API and the CSV export opens correctly in Excel (UTF-8 with BOM) → test in Task 4.
5. **Estimate vs. invoice**: the running estimate on the order detail must equal `grand_total` of the invoice issued from it, to the cent → test in Task 8.

---

## File map

```
docker-compose.yml                 local MySQL; mounts sql/01, sql/02 read-only
.env.example                       variable names
.gitignore                         + .venv/, api/accounts.json, __pycache__/
api/requirements.txt
api/app/config.py                  Settings from .env
api/app/db.py                      connection, transaction(), fetch helpers
api/app/errors.py                  ApiError, translate(), FRIENDLY table, handlers
api/app/auth.py                    hashing, tokens, current_user, require_roles
api/app/schemas.py                 Pydantic request models
api/app/main.py                    app factory, routers, /health
api/app/routers/{auth,customers,vehicles,technicians,parts,orders,lines,invoices,reports}.py
api/app/queries.py                 report SQL (copied from sql/03, parameterized)
api/accounts.example.json
api/scripts/make_accounts.py
api/tests/conftest.py, api/tests/test_*.py
client/requirements.txt
client/.streamlit/config.toml      theme
client/app.py                      login gate + role navigation
client/ui/api.py                   ApiClient, ApiFailure
client/ui/style.css, client/ui/theme.py
client/ui/components.py            HTML builders + formatters
client/ui/order_detail.py          shared order detail panel
client/pages/{registration,checkin,board,work,stock,invoices,dashboard,technicians}.py
client/tests/test_components.py, client/tests/test_api_client.py
README_APP.md                      how to run the API, client and tests
```

---

### Task 1: Local database and project skeleton

**Files:**
- Create: `docker-compose.yml`, `.env.example`, `api/requirements.txt`, `client/requirements.txt`, `README_APP.md`
- Modify: `.gitignore` (append only)

**Interfaces:**
- Produces: a MySQL 8.0 service named `db` on `localhost:3307`, database `pitstop`, app user from `.env`; `.env` keys `MYSQL_ROOT_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `JWT_SECRET`, `DEMO_PASSWORD`, `API_URL`.

- [ ] **Step 1:** `git checkout -b feature/client-endpoint`.
- [ ] **Step 2:** Write `docker-compose.yml`: service `db`, image `mysql:8.0`, `command: --default-time-zone=+03:00 --character-set-server=utf8mb4 --collation-server=utf8mb4_0900_ai_ci`, env `MYSQL_ROOT_PASSWORD`, `MYSQL_DATABASE=pitstop`, `MYSQL_USER=${DB_USER}`, `MYSQL_PASSWORD=${DB_PASSWORD}` (from `.env`), port `3307:3306`, volumes `./sql/01_schema_ddl.sql:/docker-entrypoint-initdb.d/01_schema_ddl.sql:ro` and `./sql/02_data_seed.sql:/docker-entrypoint-initdb.d/02_data_seed.sql:ro`, a named data volume, healthcheck `mysqladmin ping`.
- [ ] **Step 3:** Write `.env.example` with the keys above and empty values; create a real `.env` with generated values (`python -c "import secrets;print(secrets.token_urlsafe(24))"`); `DB_HOST=127.0.0.1`, `DB_PORT=3307`, `DB_NAME=pitstop`, `API_URL=http://127.0.0.1:8000`. Append `.venv/`, `api/accounts.json`, `__pycache__/`, `.pytest_cache/` to `.gitignore`.
- [ ] **Step 4:** Requirements: `api/requirements.txt` = fastapi==0.165.0, uvicorn==0.55.0, pymysql==1.2.4, pydantic==2.14.4, pyjwt==2.15.1, python-dotenv==1.2.4, pytest==9.2.0, httpx==0.29.0. `client/requirements.txt` = streamlit==1.68.0, pandas==3.1.2, altair==6.3.0, requests==2.34.2, python-dotenv==1.2.4, pytest==9.2.0. Create `.venv`, install both.
- [ ] **Step 5: Verify.** `docker compose up -d`, wait for healthy, then
  `docker compose exec -T db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" pitstop -e "SELECT (SELECT COUNT(*) FROM Customer),(SELECT COUNT(*) FROM ServiceOrder),(SELECT COUNT(*) FROM Invoice)"'`
  Expected: `12 40 33`. Also `git status --porcelain sql docs` → empty except the new `docs/superpowers/`.
- [ ] **Step 6:** `README_APP.md`: start DB, start API (`uvicorn app.main:app --reload` from `api/`), make accounts, start client (`streamlit run app.py` from `client/`), run tests. Commit.

---

### Task 2: API foundation — config, DB access, error translation

**Files:**
- Create: `api/app/__init__.py`, `config.py`, `db.py`, `errors.py`, `main.py`, `api/tests/conftest.py`, `api/tests/test_errors.py`, `api/tests/test_health.py`

**Interfaces:**
- Produces:
  - `config.get_settings() -> Settings` (cached; fields `db_host, db_port:int, db_user, db_password, db_name, jwt_secret, accounts_path:Path, demo_password`), loaded from repo-root `.env`.
  - `db.connect() -> pymysql.connections.Connection` — `DictCursor`, `autocommit=False`, `charset="utf8mb4"`, `init_command="SET time_zone = '+03:00'"`.
  - `db.transaction() -> ContextManager[Cursor]` — commits on success, rolls back and re-raises on any exception, always closes.
  - `db.fetch_all(sql:str, params=()) -> list[dict]`, `db.fetch_one(sql, params=()) -> dict | None` (read-only, autocommit).
  - `errors.ApiError(status:int, code:str, message:str, detail:str="")` (Exception).
  - `errors.translate(exc: pymysql.MySQLError) -> ApiError`.
  - `errors.install_handlers(app)` — `ApiError` → JSON body; `pymysql.MySQLError` → `translate` → JSON body.
  - `main.app` (FastAPI), `GET /health` → `{"status": "ok", "db": "ok"}`.
  - Test fixtures in `conftest.py`: `client` (TestClient), `reset_db` (module-scoped; pipes `sql/02_data_seed.sql` into `docker compose exec -T db mysql -uroot -p$MYSQL_ROOT_PASSWORD pitstop`), `sql(stmt, params=())` helper that runs a statement on the test DB and commits (for arranging state).

- [ ] **Step 1: Write the failing tests** in `test_errors.py`, building `pymysql.err.OperationalError/IntegrityError` instances with the real errno/message pairs:

```python
@pytest.mark.parametrize("errno,msg,status,code", [
    (1644, "BR-01: insufficient stock", 409, "BR-01"),
    (1644, "BR-09: technician specialty does not match the operation category", 422, "BR-09"),
    (1644, "D4: invoiced order cannot be cancelled", 409, "D4"),
    (3819, "Check constraint 'chk_orderlabor_discount' is violated.", 422, "BR-08"),
    (3819, "Check constraint 'chk_serviceorder_insurance' is violated.", 422, "BR-10"),
    (3819, "Check constraint 'chk_serviceorder_est_delivery' is violated.", 422, "BR-13"),
    (3819, "Check constraint 'chk_vehicle_vin_length' is violated.", 422, "CHECK"),
    (1062, "Duplicate entry '34ABC123' for key 'vehicle.uq_vehicle_plate'", 409, "DUPLICATE"),
    (1451, "Cannot delete or update a parent row: ...", 409, "IN_USE"),
    (1452, "Cannot add or update a child row: ...", 404, "NOT_FOUND"),
])
def test_translate(errno, msg, status, code): ...
def test_duplicate_names_the_field():  # uq_vehicle_plate → message mentions "plate"
def test_friendly_message_hides_raw_text():  # BR-02 message == "This technician already leads 2 active orders"
```
  `test_health.py`: `GET /health` → 200 `{"status": "ok", "db": "ok"}`.
- [ ] **Step 2:** `python -m pytest api/tests -q` → FAIL (import errors).
- [ ] **Step 3: Implement.** `FRIENDLY: dict[str, str]` keyed by the **full** DB message (every `MESSAGE_TEXT` in `sql/01_schema_ddl.sql`, lines 227–677), value = short user sentence, e.g. `"BR-03: invoice only for Ready orders" → "An invoice can only be issued when the order is Ready."`; fallback = the DB text after the code. Code = prefix before `:`; HTTP 422 for `BR-09`, 409 for every other SIGNAL. CHECK map: `chk_orderlabor_discount→BR-08`, `chk_serviceorder_insurance→BR-10`, `chk_serviceorder_est_delivery→BR-13`, `chk_sparepart_stock→BR-01`, others `CHECK`. Duplicate field map from `uq_customer_phone, uq_customer_email, uq_customer_national_id, uq_vehicle_plate, uq_vehicle_vin, uq_sparepart_code, uq_invoice_order, uq_invoice_number, uq_orderpartusage_order_part` to human names ("phone number", "e-mail", "tax / ID number", "plate", "VIN", "part code", "invoice for this order", "invoice number", "this part is already on the order"). `detail` always carries the original MySQL text.
- [ ] **Step 4:** Run tests → PASS. Commit.

---

### Task 3: Authentication and roles

**Files:**
- Create: `api/app/auth.py`, `api/app/routers/auth.py`, `api/accounts.example.json`, `api/scripts/make_accounts.py`, `api/tests/test_auth.py`
- Modify: `api/app/main.py` (include router), `api/tests/conftest.py` (add `headers(role, technician_id=None)` fixture that mints a token with `create_token` — tests do not need `accounts.json`)

**Interfaces:**
- Produces:
  - `auth.hash_password(pw:str) -> str` — `pbkdf2_sha256$<iterations>$<salt_b64>$<hash_b64>`, 600 000 iterations, `hashlib.pbkdf2_hmac`.
  - `auth.verify_password(pw:str, stored:str) -> bool` (constant-time compare).
  - `auth.User` (Pydantic: `username, display_name, role, technician_id: int | None`).
  - `auth.create_token(user:User) -> str` — HS256, `JWT_SECRET`, `exp` = now + 8 h.
  - `auth.current_user` — FastAPI dependency reading `Authorization: Bearer`, 401 `{"code":"AUTH"}` on missing/invalid/expired.
  - `auth.require_roles(*roles:str)` — dependency factory returning the `User`, 403 `{"code":"FORBIDDEN"}` otherwise; `manager` passes every check.
  - `POST /auth/login {username, password}` → `{"token", "user": User}`; 401 on bad credentials (same message for unknown user and wrong password). `GET /auth/me` → `User`.
  - `make_accounts.py` writes `api/accounts.json` with `advisor, manager, warehouse, accountant` and one `technician` account per row of `Technician` (username = lowercase ASCII first name, e.g. `kemal`, `alirıza` → `aliriza`; `technician_id` set), all with `DEMO_PASSWORD`.

- [ ] **Step 1: Failing tests:** `test_hash_roundtrip`, `test_wrong_password_rejected`, `test_login_ok_returns_token_and_role` (uses a temp accounts file via settings override), `test_login_bad_password_401`, `test_missing_token_401`, `test_expired_token_401` (token with `exp` in the past), `test_forged_token_401` (signed with another secret), `test_role_forbidden_403` (warehouse token on a manager-only route — use `GET /technicians` once it exists; until Task 5 a tiny test-only route registered in the test), `test_manager_passes_any_role`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS. Run `python api/scripts/make_accounts.py` against the Docker DB; check `api/accounts.json` is git-ignored (`git check-ignore api/accounts.json`). Commit.

---

### Task 4: Customers and vehicles

**Files:**
- Create: `api/app/schemas.py` (start), `api/app/routers/customers.py`, `api/app/routers/vehicles.py`, `api/app/history.py`, `api/tests/test_customers_vehicles.py`

**Interfaces:**
- Consumes: `transaction`, `fetch_*`, `ApiError`, `require_roles`.
- Produces:
  - Schemas `CustomerIn` (all Customer columns except id/created_at; `customer_type` Literal; validator: Fleet requires `company_name`), `CustomerPatch` (all optional), `VehicleIn`, `VehiclePatch` (`vin_number` exactly 17 chars, `model_year` 1980–2027, `fuel_type` Literal).
  - Roles: read = advisor, technician, accountant; write = advisor (manager implicit).
  - `GET /customers?q=` (LIKE on first/last/company/phone/national id, max 50), `GET /customers/{id}` (+ `vehicles` list with `current_mileage`), `POST /customers` → 201, `PATCH /customers/{id}`.
  - `GET /vehicles?plate=&customer_id=` (plate normalized `UPPER(REPLACE(?, ' ', ''))`, joined with owner name and `v_vehicle_mileage.current_mileage`), `GET /vehicles/{id}`, `POST /vehicles` → 201 (404 `NOT_FOUND` if customer missing), `PATCH /vehicles/{id}`.
  - `history.vehicle_history(where_sql:str, params) -> dict(visits=[...], lines=[...])` built from Q8a/Q8b with the plate literal replaced by a parameterized filter; `GET /vehicles/{id}/history` and `GET /customers/{id}/history` (all vehicles of the customer, visits include `plate_number`). `?format=csv` → `text/csv; charset=utf-8`, body starts with BOM `﻿`, one row per line item joined with its visit, filename `history-<plate or customer id>.csv`.

- [ ] **Step 1: Failing tests** (module uses `reset_db`):
  - `test_create_customer_201_and_search_finds_it` (q by phone).
  - `test_fleet_without_company_422`.
  - `test_duplicate_phone_409_names_phone_number` (`code == "DUPLICATE"`, "phone" in message).
  - `test_patch_customer_email`.
  - `test_add_vehicle_unknown_customer_404`.
  - `test_plate_lookup_normalized`: create vehicle `"34 tst 901"` → stored `34TST901`; `GET /vehicles?plate=34 tst 901` returns it. **(Review Focus 1)**
  - `test_vehicle_lookup_returns_current_mileage` (seed vehicle with orders → not null).
  - `test_turkish_characters_roundtrip`: customer `"Şükrü"`, `"Iğdırlı"` read back identical. **(Review Focus 4)**
  - `test_customer_history_csv_has_bom_and_rows`: seed fleet customer → body starts with `﻿`, header row present, ≥ 1 data row; decoded text contains a Turkish name intact. **(Review Focus 4)**
  - `test_warehouse_cannot_create_customer_403`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS. Commit.

---

### Task 5: Technicians and spare parts

**Files:**
- Create: `api/app/routers/technicians.py`, `api/app/routers/parts.py`, `api/tests/test_technicians_parts.py`
- Modify: `api/app/schemas.py`

**Interfaces:**
- Produces:
  - `GET /technicians?active=&specialty=` (all roles) → rows joined with `v_technician_workload` (`active_lead_orders`, `is_available`). `POST /technicians`, `PATCH /technicians/{id}` (manager; `is_active=false` may hit D6 → 409).
  - `GET /parts?q=&category=&critical=` (all roles; `critical=true` → `v_critical_stock`; every row has `is_critical: bool`). `POST /parts` → 201, `PATCH /parts/{id}` (price, name, threshold, category — not `stock_quantity`), `POST /parts/{id}/stock-in {quantity:int>0}` (transaction, `SELECT ... FOR UPDATE` on the part, then `UPDATE stock_quantity = stock_quantity + ?`; returns the part), `DELETE /parts/{id}` → 204, FK 1451 → 409 `IN_USE`. Writes: warehouse.

- [ ] **Step 1: Failing tests:** `test_list_technicians_has_workload_fields`, `test_create_and_deactivate_technician`, `test_deactivate_lead_of_active_order_409_D6` (open an order for a fresh technician via direct `sql` fixture INSERT, then PATCH `is_active=false`), `test_stock_in_adds_quantity`, `test_critical_filter_only_low_parts`, `test_patch_part_cannot_set_stock` (field ignored or 422 — choose 422 via `extra="forbid"`), `test_delete_unused_part_204`, `test_delete_used_part_409`, `test_technician_role_cannot_stock_in_403`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS. Commit.

---

### Task 6: Service orders — open, read, edit, status, lead

**Files:**
- Create: `api/app/routers/orders.py`, `api/app/order_read.py`, `api/tests/test_orders.py`, `api/tests/factories.py`
- Modify: `api/app/schemas.py`

**Interfaces:**
- Produces:
  - `factories.py` (tests): `new_customer(client, h, fleet=False) -> dict`, `new_vehicle(client, h, customer_id) -> dict`, `new_technician(client, h, specialty="Engine") -> dict`, `open_order(client, h, vehicle_id, technician_id, mileage=1000, **kw) -> Response`. Every test builds its own vehicles/technicians, so no test depends on seed ids.
  - `OrderIn {vehicle_id, lead_technician_id, order_type, estimated_delivery_date:date, intake_mileage:int>=0, customer_complaint?, insurance_company?, insurance_claim_no?}`; `OrderPatch` (the last five fields, optional); `StatusIn {status}`; `LeadIn {technician_id}`.
  - `POST /orders` (advisor): transaction → `SELECT ... FROM Vehicle WHERE vehicle_id=? FOR UPDATE` (404 if none) → `SELECT ... FROM Technician ... FOR UPDATE` (404) → read last non-cancelled mileage; if `intake_mileage` lower raise `ApiError(409, "BR-04", f"Mileage cannot be lower than {last:,} km")` → `INSERT` (status default Pending, `check_in_at` default NOW) → 201 with `order_read.order_detail(id)`. BR-02, BR-14, BR-10, BR-13 left to the DB (translated).
  - `GET /orders?status=&technician_id=&vehicle_id=&mine=&q=` (advisor, accountant, technician): rows with `plate_number, brand, model, customer_name, lead_name, days_open, is_overdue` (`estimated_delivery_date < CURDATE()` and status not Delivered/Cancelled). `mine=true` uses the token's `technician_id`: lead **or** has a labor line. A technician token always gets `mine=true` behaviour.
  - `order_read.order_detail(order_id:int) -> dict` keys: `order` (row + vehicle + customer incl. `customer_type` + lead), `labor` (rows + `technician_name`, `line_amount`), `parts` (rows + `part_code`, `part_name`, `line_amount`), `estimate {parts_total, labor_total, subtotal, tax_rate: 20, tax_amount, grand_total}` (Decimal, D3 formula, `ROUND_HALF_UP`), `invoice` (row of `v_invoice_summary` or null), `editable: bool` (status in Pending/In Progress/Testing/Ready and no invoice), `allowed_transitions: list[str]` (BR-03 table from `trg_serviceorder_bu` minus Delivered unless invoice Paid, minus Cancelled if invoiced). 404 `NOT_FOUND` when missing.
  - `GET /orders/{id}` → `order_detail`; a technician may read only orders in their "mine" set (403 otherwise).
  - `PATCH /orders/{id}` (advisor): lock order row, UPDATE given fields; for `intake_mileage` the same BR-04 pre-check as POST.
  - `PATCH /orders/{id}/status` (advisor; technician only on orders they lead and only to `In Progress`/`Testing`/`Ready`, else 403): lock order, `UPDATE status=?` plus `delivered_at = NOW()` when `Delivered`. Returns `order_detail`.
  - `PATCH /orders/{id}/lead` (advisor): lock order, then technician, UPDATE.

- [ ] **Step 1: Failing tests:**
  - `test_open_order_201_pending`.
  - `test_TC02_third_active_order_409_BR02` (fresh technician, three fresh vehicles).
  - `test_TC04_lower_mileage_409_names_last_km`: pick a seed vehicle with a recorded mileage and no active order (`SELECT m.vehicle_id, m.current_mileage FROM v_vehicle_mileage m WHERE m.current_mileage IS NOT NULL AND NOT EXISTS (SELECT 1 FROM ServiceOrder o WHERE o.vehicle_id = m.vehicle_id AND o.status NOT IN ('Delivered','Cancelled')) LIMIT 1`), open an order with `current_mileage - 500` → 409 `BR-04`, message contains `f"{current_mileage:,}"`.
  - `test_cancelled_order_mileage_ignored_D5`: fresh vehicle, open at 85 000, cancel, open again at 84 500 → 201.
  - `test_TC10_damage_repair_without_claim_422_BR10`.
  - `test_TC12_delivery_before_checkin_422_BR13` (yesterday).
  - `test_TC13_second_active_order_409_BR14`.
  - `test_TC07_cancel_returns_parts` lives in Task 7 (needs part lines).
  - `test_TC03b_deliver_ready_unpaid_409_BR03` lives in Task 8 (needs invoice).
  - `test_status_walk_pending_to_ready` and `test_invalid_transition_409` (Pending → Ready).
  - `test_order_detail_shape` (keys above, `editable` true, `allowed_transitions == ["In Progress", "Cancelled"]`).
  - `test_unknown_order_404`.
  - `test_technician_mine_only` (technician token sees own order, 403 on a foreign one, list filtered).
  - `test_technician_cannot_cancel_403`.
  - `test_change_lead_to_busy_technician_409_BR02`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS. Commit.

---

### Task 7: Order lines — labor and parts

**Files:**
- Create: `api/app/routers/lines.py`, `api/tests/test_lines.py`
- Modify: `api/app/schemas.py`, `api/tests/factories.py` (`new_part(client, h, stock=10, threshold=5) -> dict`)

**Interfaces:**
- Consumes: `order_read.order_detail`, factories from Task 6.
- Produces:
  - `LaborIn {technician_id, operation_name, operation_category, duration_hours: Decimal (0,24], discount_rate: Decimal | None}`; `LaborPatch` (operation_name, duration_hours, discount_rate, technician_id). `PartLineIn {part_id, quantity_used:int>0}`; `PartLinePatch {quantity_used}`.
  - Roles: advisor; technician only on orders they lead (403 otherwise).
  - Every write: transaction → `SELECT ... FROM ServiceOrder WHERE order_id=? FOR UPDATE` (404) → [parts: `SELECT stock_quantity, critical_stock_threshold FROM SparePart WHERE part_id=? FOR UPDATE` (404); for add / increase, if stock < needed raise `ApiError(409, "BR-01", f"Not enough stock ({stock} left)")`] → statement → commit → return `order_detail` (status 201 on POST). `applied_hourly_rate` / `unit_sold_price` are **not** sent (D7 triggers fill them).
  - BR-08 default: when `discount_rate` is None, `10` if the order's customer is `Fleet`, else `0`.
  - Part add/increase response adds `warning: str | None` = `f"{part_name} is at {stock} (threshold {threshold})"` when the stock after commit ≤ threshold.
  - Endpoints: `POST /orders/{id}/labor`, `PATCH|DELETE /orders/{id}/labor/{lid}`, `POST /orders/{id}/parts`, `PATCH|DELETE /orders/{id}/parts/{uid}`; a line id that does not belong to the order → 404.

- [ ] **Step 1: Failing tests:**
  - `test_TC01_insufficient_stock_409`: part stock 2, add 3 → 409 `BR-01`, message `"Not enough stock (2 left)"`, part stock still 2.
  - `test_TC05_stock_deducted_and_warning`: stock 6, threshold 5, add 2 → 201, stock 4, `warning` not null, part in `GET /parts?critical=true`.
  - `test_TC07_cancel_returns_parts`: stock 6, add 2 (→4), cancel order → stock 6.
  - `test_TC08_fleet_default_discount_10_and_25_rejected`: fleet order, labor without discount → line `discount_rate == 10`; PATCH discount 25 → 422 `BR-08`.
  - `test_TC09_wrong_specialty_422_BR09`.
  - `test_snapshot_rate_and_price_copied` (line rate == technician rate, sold price == unit price).
  - `test_increase_quantity_beyond_stock_409_BR01` and `test_delete_part_line_returns_stock`.
  - `test_duplicate_part_on_order_409`.
  - `test_technician_not_lead_403`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS. Commit.

---

### Task 8: Invoices and payment

**Files:**
- Create: `api/app/routers/invoices.py`, `api/tests/test_invoices.py`
- Modify: `api/tests/factories.py` (`ready_order_with_lines(client, h) -> dict` = open, 1 labor + 1 part, walk to Ready)

**Interfaces:**
- Produces:
  - `POST /orders/{id}/invoice` (advisor, accountant): lock order → `INSERT INTO Invoice (order_id, invoice_number) VALUES (?, CONCAT('PS', YEAR(NOW()), LPAD(?, 6, '0')))` → 201 with the `v_invoice_summary` row. BR-03/BR-06 from the trigger; second insert → 1062 → 409.
  - `GET /invoices?status=&q=` (advisor, accountant): `v_invoice_summary` joined with plate and customer name, newest first. `GET /invoices/{id}` → summary + the order's lines (reuse `order_detail`).
  - `PATCH /invoices/{id}/payment {payment_method: Literal["Cash","Credit Card","Bank Transfer"]}` (accountant): lock invoice row, `UPDATE payment_status='Paid', payment_method=?, paid_at=NOW()`; already Paid → 409 `ALREADY_PAID` (pre-check).

- [ ] **Step 1: Failing tests:**
  - `test_TC03a_invoice_in_progress_409_BR03`.
  - `test_TC03b_deliver_ready_unpaid_409_BR03` (status unchanged after).
  - `test_TC06_invoice_empty_order_409_BR06`.
  - `test_TC11_line_after_invoice_409_BR11` and detail `editable == False`.
  - `test_TC14_BR12_total_matches_hand_calculation`: labor 1.50 h at the technician's rate with 10 % fleet discount + 3 parts at a known price → `grand_total == round_half_up(subtotal * 1.20)` computed in the test with `Decimal`.
  - `test_estimate_equals_invoice_total` — `order_detail.estimate.grand_total` before issuing == invoice `grand_total`. **(Review Focus 5)**
  - `test_double_issue_409_not_500`. **(Review Focus 2)**
  - `test_pay_then_deliver_ok` (delivered_at set) and `test_pay_twice_409`.
  - `test_invoice_number_format` (`PS` + 4-digit year + 6 digits).
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS. Commit.

---

### Task 9: Reports

**Files:**
- Create: `api/app/queries.py`, `api/app/routers/reports.py`, `api/tests/test_reports.py`

**Interfaces:**
- Produces (manager only; `GET /reports/unpaid` also accountant):
  - `GET /reports/revenue` → Q4 rows `{month, invoices, revenue}`.
  - `GET /reports/technicians?period=all|30d` → Q1 rows.
  - `GET /reports/parts` → Q2 rows.
  - `GET /reports/open-orders` → Q6 rows.
  - `GET /reports/unpaid` → `{"invoices": Q9a rows, "total": Q9b}`.
  - `GET /reports/insurance` → Q10 rows.
  - `GET /reports/fleet` → Q3 rows.
  - `GET /reports/summary` → KPI numbers for the dashboard: `open_orders, overdue_orders, ready_for_pickup, unpaid_total, revenue_this_month, critical_parts`.
  - `queries.py` holds each SQL string copied from `sql/03_business_queries.sql` (Q1–Q4, Q6, Q9, Q10), with literals turned into `%s` parameters; the source file is not edited.

- [ ] **Step 1: Failing tests:** one per endpoint asserting 200, list type, and the column names of the first row (no date-dependent values); `test_revenue_counts_paid_only` (sum of `revenue` == sum of `grand_total` over Paid invoices in `v_invoice_summary`); `test_reports_forbidden_for_advisor_403`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** PASS. Run the full suite `python -m pytest api/tests -q` → all PASS. Commit.

---

### Task 10: Client foundation — theme, components, API client, login, navigation

**Files:**
- Create: `client/.streamlit/config.toml`, `client/ui/style.css`, `client/ui/theme.py`, `client/ui/components.py`, `client/ui/api.py`, `client/app.py`, `client/tests/test_components.py`, `client/tests/test_api_client.py`

**Interfaces:**
- Produces:
  - `api.ApiFailure(Exception)` with `status:int, code:str, message:str`.
  - `api.ApiClient(base_url:str, token:str | None)` with `get(path, **params) -> Any`, `post(path, json) -> Any`, `patch(path, json) -> Any`, `delete(path) -> None`, `get_bytes(path, **params) -> bytes`; non-2xx → `ApiFailure` from the error body; connection error → `ApiFailure(0, "OFFLINE", "The PitStop service is not reachable.")`.
  - `api.get_api() -> ApiClient` (from `st.session_state["token"]`); on `ApiFailure.status == 401` pages call `api.logout()` which clears the session and reruns to login. **(Review Focus 3)**
  - `theme.apply()` — injects `style.css` once per page via `st.html("<style>…</style>")`.
  - `components` (pure functions returning HTML strings, all text escaped with `html.escape`): `status_chip(status) -> str` (ValueError on unknown status), `plate_badge(plate) -> str`, `order_card(order:dict) -> str`, `kpi_tile(label, value, hint=None, tone="neutral") -> str`, `lifecycle(status) -> str` (5 steps Pending → Delivered; Cancelled shown as its own state), `money(x) -> str` (`"₺1,234.50"`), `km(x) -> str` (`"85,000 km"`), `role_label(role) -> str`.
  - `app.py`: if no token → login view (centered card, product mark, username/password, error under the form); else `st.navigation` with sections and `:material/…:` icons per role (table in spec §6), sidebar footer with display name, role and "Sign out".
  - Page module names used by `app.py`: `pages/registration.py`, `checkin.py`, `board.py`, `work.py`, `stock.py`, `invoices.py`, `dashboard.py`, `technicians.py`.

- [ ] **Step 1: Load the dataviz skill and re-run UI/UX Pro Max** for `"form validation inline error" --domain ux` and `"data table dense dashboard" --domain ux`; note the rules applied in a comment at the top of `style.css`.
- [ ] **Step 2: Failing tests:** `test_status_chip_known_statuses` (6 statuses, class `chip--in-progress` etc., label text present), `test_status_chip_unknown_raises`, `test_html_is_escaped` (`order_card` with `<script>` in complaint), `test_money_and_km_format` (`money(1234.5) == "₺1,234.50"`, `km(85000) == "85,000 km"`), `test_api_client_raises_api_failure_with_code` (use `requests` mock via `monkeypatch` on `requests.Session.request`), `test_api_client_offline`.
- [ ] **Step 3:** FAIL. **Step 4: Implement.** Theme values (spec §8):

```toml
[theme]
base = "light"
primaryColor = "#C2410C"
backgroundColor = "#F6F6F3"
secondaryBackgroundColor = "#FFFFFF"
textColor = "#15171C"
borderColor = "#E3E2DD"
baseRadius = "0.5rem"
font = "Fira Sans:https://fonts.googleapis.com/css2?family=Fira+Sans:wght@400;500;600;700&display=swap"
codeFont = "Fira Code:https://fonts.googleapis.com/css2?family=Fira+Code:wght@400;500;600&display=swap"

[theme.sidebar]
backgroundColor = "#16181D"
textColor = "#E8E8E4"
```
  CSS variables in `style.css`: `--ink, --canvas, --card, --line, --muted, --accent, --accent-ink, --graphite`, and one pair per status `--st-pending(-bg)`, `--st-progress`, `--st-testing`, `--st-ready`, `--st-delivered`, `--st-cancelled`; all text/background pairs ≥ 4.5:1. Numbers, plates, money use `font-family: "Fira Code"; font-variant-numeric: tabular-nums`. Focus ring visible; `prefers-reduced-motion` disables transitions. Hide Streamlit's default header decoration and "Deploy" button only (keep the menu).
- [ ] **Step 5:** Tests PASS. Start API and client; log in as each role in the browser; every role sees exactly its sections; bad password shows the error under the form. Commit.

---

### Task 11: Client — registration, check-in, order board and order detail

**Files:**
- Create: `client/pages/registration.py`, `client/pages/checkin.py`, `client/pages/board.py`, `client/ui/order_detail.py`

**Interfaces:**
- Consumes: `get_api`, `ApiFailure`, `components.*`, `theme.apply`.
- Produces: `order_detail.render(api: ApiClient, order_id: int, user: dict) -> None` — reused by Board and Work screen. Shows header (plate badge, vehicle, customer, status chip, lifecycle), info grid (check-in, est. delivery with overdue flag, mileage, insurance), labor and part tables with line amounts, estimate/invoice totals card, and only the action buttons allowed by `allowed_transitions`, `editable` and the user's role. Line add/edit forms live here too (used by Work screen). Errors: `st.error(message)` placed directly under the form that caused them; success: `st.toast`.

Screens:
- **Registration:** search box (customers `q`) → result list; customer form (type toggle; company field appears and is required for Fleet); selected customer panel with vehicles (plate badge, current km) and "Add vehicle" form (VIN counter `n/17`, year 1980–2027).
- **Check-in:** plate search → vehicle card with owner and last mileage (or "No visits yet") → order form: type (Damage Repair reveals required insurer + claim no.), lead technician select showing `Name · Specialty · 1/2 active` with busy ones labelled "busy" and disabled, mileage with `min = last mileage`, estimated delivery date with `min_value = today`, complaint. Submit → toast + link to the order on the board.
- **Board:** filter bar (search, technician, overdue only); columns Pending / In Progress / Testing / Ready (Delivered and Cancelled under a collapsed "Closed" tab as a table); each card = `order_card` + "Open" button → `st.session_state["open_order"]`; the selected order renders below with `order_detail.render`.

- [ ] **Step 1:** Implement the three pages and `order_detail.render`.
- [ ] **Step 2: Verify in the browser** (advisor): register an individual and a fleet customer; add a vehicle with a spaced lowercase plate; check it in; the busy-technician label appears for a technician leading 2 active orders; try TC-04 (lower km) and TC-12 (yesterday is not selectable) and TC-10 (claim required) — the error shows under the form in plain English; walk an order Pending → Ready from the board; cancel one. No raw MySQL text anywhere. Commit.

---

### Task 12: Client — technician work screen, stock, invoices and payment

**Files:**
- Create: `client/pages/work.py`, `client/pages/stock.py`, `client/pages/invoices.py`

Screens:
- **Work (technician; manager picks a technician):** "My orders" list as compact cards (lead / helper badge), selected order via `order_detail.render`; add labor form (operation category first, then technician select filtered to active technicians of that specialty; discount pre-filled 10 for Fleet, max 20), add part form (part search shows stock; quantity max = stock), edit/remove buttons per line while `editable`; low-stock `warning` shown as `st.warning` after a part add; status buttons In Progress / Testing / Ready.
- **Stock (warehouse):** KPI row (parts, critical count, stock value); critical parts banner at top; table with category filter and search, critical rows highlighted; forms: new part, edit price/threshold, stock-in, delete (confirm dialog, disabled message when the API returns `IN_USE`).
- **Invoices (advisor issues, accountant collects):** tabs "Ready to invoice" (Ready orders without invoice → "Issue invoice" button, disabled while the request runs), "Unpaid" (amount due, days open; "Record payment" with method select), "All invoices" (search). Invoice view laid out like a printed invoice: header with number and dates, labor and part lines, subtotal, VAT 20 %, grand total in Fira Code.

- [ ] **Step 1:** Implement.
- [ ] **Step 2: Verify in the browser:** as technician `kemal`, add labor with a wrong-specialty technician (picker prevents it; direct attempt shows BR-09 text), add a part beyond stock (TC-01 text "Not enough stock (n left)"), add a part to below threshold (warning shown), move to Ready. As advisor, issue the invoice (double click does not create two). As accountant, record payment; as advisor deliver. As warehouse, stock-in and see the critical banner change; delete a used part → friendly refusal. Commit.

---

### Task 13: Client — manager dashboard and technician management

**Files:**
- Create: `client/pages/dashboard.py`, `client/pages/technicians.py`

Screens:
- **Dashboard:** KPI tiles from `/reports/summary`; monthly revenue column chart (Altair, accent color only, labelled axes); technician revenue bar list; open & overdue orders table; unpaid invoices with total; parts consumption top 10; insurance totals; fleet vehicles in the workshop; "Export fleet history" (customer select → `st.download_button` with the CSV from `/customers/{id}/history?format=csv`). Follow the dataviz skill.
- **Technician management:** table with specialty, rate, hire date, active lead orders (x/2), status; add form; edit rate/specialty; deactivate (D6 refusal message when they lead active orders).

- [ ] **Step 1:** Implement.
- [ ] **Step 2: Verify in the browser** as manager: every tile and chart renders with seed data; CSV downloads and opens with Turkish characters intact; deactivating a technician with active orders shows the D6 message. Commit.

---

### Task 14: Final verification

- [ ] **Step 1:** Fresh DB (`docker compose down -v && docker compose up -d`), `python -m pytest api/tests client/tests -q` → all PASS; paste the summary line into `README_APP.md` "Test results".
- [ ] **Step 2:** Walk every screen per role at 1440 px and 1024 px widths; run the UI/UX Pro Max pre-delivery checklist (no emoji, visible focus, contrast 4.5:1, hover states, reduced motion, no horizontal scroll); fix findings.
- [ ] **Step 3:** `git diff main --stat -- sql docs` shows only `docs/superpowers/`. Commit.
