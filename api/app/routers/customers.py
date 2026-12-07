from fastapi import APIRouter, Depends, Response

from ..auth import User, require_roles
from ..crud import insert_row, lock_row, require, update_row
from ..db import fetch_all, fetch_one, transaction
from ..history import history, history_csv
from ..schemas import CustomerIn, CustomerPatch

router = APIRouter(prefix="/customers", tags=["customers"])
READ = require_roles("advisor", "technician", "accountant")
WRITE = require_roles("advisor")


def get_customer(customer_id: int) -> dict:
    c = require(fetch_one("SELECT * FROM Customer WHERE customer_id = %s", (customer_id,)), "Customer")
    c["vehicles"] = fetch_all(
        """SELECT v.*, m.current_mileage FROM Vehicle v
           JOIN v_vehicle_mileage m ON m.vehicle_id = v.vehicle_id
           WHERE v.customer_id = %s ORDER BY v.plate_number""", (customer_id,))
    return c


@router.get("")
def search_customers(q: str = "", _: User = Depends(READ)) -> list[dict]:
    like = f"%{q.strip()}%"
    compact = f"%{q.replace(' ', '')}%"
    return fetch_all(
        """SELECT c.*, (SELECT COUNT(*) FROM Vehicle v WHERE v.customer_id = c.customer_id) AS vehicle_count
           FROM Customer c
           WHERE CONCAT(c.first_name, ' ', c.last_name) LIKE %s OR c.company_name LIKE %s
              OR REPLACE(c.phone_number, ' ', '') LIKE %s OR c.national_id_or_tax_no LIKE %s
              OR c.email LIKE %s
           ORDER BY c.customer_type DESC, c.last_name, c.first_name LIMIT 50""",
        (like, like, compact, compact, like))


@router.get("/{customer_id}")
def read_customer(customer_id: int, _: User = Depends(READ)) -> dict:
    return get_customer(customer_id)


@router.get("/{customer_id}/history")
def customer_history(customer_id: int, format: str = "json", _: User = Depends(READ)):
    require(fetch_one("SELECT customer_id FROM Customer WHERE customer_id = %s", (customer_id,)), "Customer")
    h = history("v.customer_id = %s", customer_id)
    if format == "csv":
        return Response(history_csv(h), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="history-customer-{customer_id}.csv"'})
    return h


@router.post("", status_code=201)
def create_customer(body: CustomerIn, _: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        new_id = insert_row(cur, "Customer", body.model_dump())
    return get_customer(new_id)


@router.patch("/{customer_id}")
def patch_customer(customer_id: int, body: CustomerPatch, _: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        lock_row(cur, "Customer", "customer_id", customer_id, "Customer")
        update_row(cur, "Customer", "customer_id", customer_id, body.model_dump(exclude_unset=True))
    return get_customer(customer_id)
