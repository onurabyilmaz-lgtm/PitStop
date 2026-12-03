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
cd api;    ..\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
cd client; ..\.venv\Scripts\python -m streamlit run app.py
```

API docs: http://127.0.0.1:8000/docs · Client: http://localhost:8501

## 5. Tests

The API tests run against the Docker database and reload the seed data, so do not run them against data you want to keep.

```powershell
.venv\Scripts\python -m pytest api\tests client\tests -q
```
