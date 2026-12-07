# PitStop — Application Tier (API + Client)

The FastAPI backend (`api/`) and the Streamlit client (`client/`) on top of the PitStop database (`sql/`). Design: [`docs/superpowers/specs/2026-12-03-client-endpoint-design.md`](docs/superpowers/specs/2026-12-03-client-endpoint-design.md).

```
Streamlit client  ──HTTP/JSON──▶  FastAPI  ──PyMySQL──▶  MySQL 8.0 (pitstop)
   client/                          api/                    sql/ (read-only here)
```

## 1. One-time setup

Requirements: Python 3.13, Docker Desktop.

```powershell
Copy-Item .env.example .env        # then fill in every value
python -m venv .venv
.venv\Scripts\python -m pip install -r api\requirements.txt -r client\requirements.txt
```

## 2. Database

```powershell
docker compose up -d
```

On the first start `docker/mysql/00_load_pitstop.sh` loads `sql/01_schema_ddl.sql` and `sql/02_data_seed.sql` (mounted read-only) as UTF-8. Always pass `--default-character-set=utf8mb4` when you feed these files to the container's `mysql` client; without it Turkish letters are stored double-encoded. Reset the sample data at any time:

```powershell
Get-Content sql\02_data_seed.sql -Raw | docker compose exec -T db sh -c 'mysql --default-character-set=utf8mb4 -uroot -p"$MYSQL_ROOT_PASSWORD" pitstop'
```

Start from an empty database: `docker compose down -v; docker compose up -d`.

## 3. Demo accounts

```powershell
.venv\Scripts\python api\scripts\make_accounts.py
```

Writes `api/accounts.json` (git-ignored): `advisor`, `manager`, `warehouse`, `accountant`, and one account per technician (lower-case ASCII first name, e.g. `kemal`). All use `DEMO_PASSWORD` from `.env`.

## 4. Run

```powershell
.venv\Scripts\python -m uvicorn app.main:app --app-dir api --port 8000
.venv\Scripts\python client\run_client.py
```

`client/run_client.py` starts Streamlit from the `client` folder so that `client/.streamlit/config.toml` (the theme) is used.

API docs: http://127.0.0.1:8000/docs · Client: http://localhost:8501

## 5. Tests

The API tests run against the Docker database and reload the seed data, so do not run them against data you want to keep.

```powershell
.venv\Scripts\python -m pytest api\tests client\tests -q
```

Test results (fresh database, 2026-12-03): **167 passed** — 125 API tests (including acceptance tests TC-01…TC-14) and 42 client tests, 21 of which drive the screens against a real API and database. Reload the seed (section 2) and rerun make_accounts.py afterwards: the tests leave their own records behind.

## 6. Roles and screens

| Role | Account | Screens |
|---|---|---|
| Service advisor | `advisor` | Vehicle check-in, Customers & vehicles, Order board, Invoices (issue) |
| Workshop manager | `manager` | Everything, plus Dashboard and Technicians |
| Technician | first name, e.g. `kemal` | My work: own orders, labor and part lines, status up to Ready |
| Parts & stock | `warehouse` | Spare parts: receive, edit, create, delete unused |
| Accounting | `accountant` | Invoices & payments, Order board (read) |

The API checks the same roles on every request, so hiding a screen is not the only guard.

## Known limits

- Refreshing the browser page signs the user out: Streamlit keeps the login in the browser session only.
- Times are Türkiye time (`+03:00`) in the database session; the seed data assumes today = 2026-11-19, so seed orders show as overdue on later dates.
