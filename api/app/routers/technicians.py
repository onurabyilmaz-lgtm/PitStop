from fastapi import APIRouter, Depends

from ..auth import User, current_user, require_roles
from ..crud import insert_row, lock_row, require, update_row
from ..db import fetch_all, fetch_one, transaction
from ..schemas import Specialty, TechnicianIn, TechnicianPatch

router = APIRouter(prefix="/technicians", tags=["technicians"])
WRITE = require_roles("manager")

SELECT_TECH = """
SELECT t.*, w.active_lead_orders, (w.is_available = 1) AS is_available
FROM Technician t
JOIN v_technician_workload w ON w.technician_id = t.technician_id"""


def _shape(row: dict) -> dict:
    row["is_active"] = bool(row["is_active"])
    row["is_available"] = bool(row["is_available"])
    return row


def get_technician(technician_id: int) -> dict:
    return _shape(require(fetch_one(SELECT_TECH + " WHERE t.technician_id = %s", (technician_id,)), "Technician"))


@router.get("")
def list_technicians(active: bool | None = None, specialty: Specialty | None = None,
                     _: User = Depends(current_user)) -> list[dict]:
    where, params = [], []
    if active is not None:
        where.append("t.is_active = %s")
        params.append(active)
    if specialty:
        where.append("t.specialty = %s")
        params.append(specialty)
    sql = SELECT_TECH + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY t.specialty, t.first_name"
    return [_shape(r) for r in fetch_all(sql, params)]


@router.get("/{technician_id}")
def read_technician(technician_id: int, _: User = Depends(current_user)) -> dict:
    return get_technician(technician_id)


@router.post("", status_code=201)
def create_technician(body: TechnicianIn, _: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        new_id = insert_row(cur, "Technician", body.model_dump())
    return get_technician(new_id)


@router.patch("/{technician_id}")
def patch_technician(technician_id: int, body: TechnicianPatch, _: User = Depends(WRITE)) -> dict:
    """No DELETE: technicians are deactivated (is_active = FALSE); D6 guards active leads."""
    with transaction() as cur:
        lock_row(cur, "Technician", "technician_id", technician_id, "Technician")
        update_row(cur, "Technician", "technician_id", technician_id, body.model_dump(exclude_unset=True))
    return get_technician(technician_id)
