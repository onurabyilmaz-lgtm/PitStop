from fastapi import APIRouter, Depends, Response

from ..auth import User, require_roles
from ..crud import insert_row, lock_row, require, update_row
from ..db import fetch_all, fetch_one, transaction
from ..history import history, history_csv
from ..schemas import VehicleIn, VehiclePatch, normalize_plate

router = APIRouter(prefix="/vehicles", tags=["vehicles"])
READ = require_roles("advisor", "technician", "accountant")
WRITE = require_roles("advisor")

SELECT_VEHICLE = """
SELECT v.*, m.current_mileage, c.customer_type,
       IF(c.customer_type = 'Fleet', c.company_name, CONCAT(c.first_name, ' ', c.last_name)) AS owner_name,
       c.phone_number AS owner_phone,
       (SELECT o.order_id FROM ServiceOrder o WHERE o.vehicle_id = v.vehicle_id
          AND o.status NOT IN ('Delivered', 'Cancelled') LIMIT 1) AS active_order_id
FROM Vehicle v
JOIN Customer c          ON c.customer_id = v.customer_id
JOIN v_vehicle_mileage m ON m.vehicle_id  = v.vehicle_id"""


def get_vehicle(vehicle_id: int) -> dict:
    return require(fetch_one(SELECT_VEHICLE + " WHERE v.vehicle_id = %s", (vehicle_id,)), "Vehicle")


@router.get("")
def find_vehicles(plate: str = "", customer_id: int | None = None, _: User = Depends(READ)) -> list[dict]:
    where, params = ["v.plate_number LIKE %s"], [f"%{normalize_plate(plate)}%"]
    if customer_id is not None:
        where.append("v.customer_id = %s")
        params.append(customer_id)
    return fetch_all(SELECT_VEHICLE + " WHERE " + " AND ".join(where) + " ORDER BY v.plate_number LIMIT 50", params)


@router.get("/{vehicle_id}")
def read_vehicle(vehicle_id: int, _: User = Depends(READ)) -> dict:
    return get_vehicle(vehicle_id)


@router.get("/{vehicle_id}/history")
def vehicle_history(vehicle_id: int, format: str = "json", _: User = Depends(READ)):
    v = get_vehicle(vehicle_id)
    h = history("v.vehicle_id = %s", vehicle_id)
    if format == "csv":
        return Response(history_csv(h), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="history-{v["plate_number"]}.csv"'})
    return h


@router.post("", status_code=201)
def create_vehicle(body: VehicleIn, _: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        new_id = insert_row(cur, "Vehicle", body.model_dump())
    return get_vehicle(new_id)


@router.patch("/{vehicle_id}")
def patch_vehicle(vehicle_id: int, body: VehiclePatch, _: User = Depends(WRITE)) -> dict:
    with transaction() as cur:
        lock_row(cur, "Vehicle", "vehicle_id", vehicle_id, "Vehicle")
        update_row(cur, "Vehicle", "vehicle_id", vehicle_id, body.model_dump(exclude_unset=True))
    return get_vehicle(vehicle_id)
