"""PitStop API: the application tier between the Streamlit client and MySQL."""
from fastapi import FastAPI

from .db import fetch_one
from .errors import install_handlers
from .routers import auth, customers, invoices, lines, orders, parts, reports, technicians, vehicles

app = FastAPI(title="PitStop API", version="1.0.0")
install_handlers(app)
for r in (auth, customers, vehicles, technicians, parts, orders, lines, invoices, reports):
    app.include_router(r.router)


@app.get("/health")
def health() -> dict:
    fetch_one("SELECT 1 AS ok")
    return {"status": "ok", "db": "ok"}
