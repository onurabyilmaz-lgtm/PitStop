"""Builders that create fresh records through the API, so tests never depend on seed ids."""
import random
import string


def _digits(n: int) -> str:
    return "".join(random.choices(string.digits, k=n))


def new_customer(client, h, fleet: bool = False, **over) -> dict:
    body = {"customer_type": "Fleet" if fleet else "Individual", "first_name": "Test",
            "last_name": "Müşteri", "company_name": "Test Lojistik A.Ş." if fleet else None,
            "phone_number": "0555" + _digits(7), "email": None,
            "national_id_or_tax_no": _digits(11)}
    body.update(over)
    r = client.post("/customers", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def new_plate() -> str:
    return "34" + "".join(random.choices("ABCDEFGHJKLMNPRSTUVYZ", k=3)) + _digits(3)


def new_vehicle(client, h, customer_id: int, **over) -> dict:
    body = {"customer_id": customer_id, "plate_number": new_plate(),
            "vin_number": "".join(random.choices("ABCDEFGHJKLMNPRSTUVWXYZ0123456789", k=17)),
            "brand": "Renault", "model": "Clio", "model_year": 2020, "fuel_type": "Gasoline"}
    body.update(over)
    r = client.post("/vehicles", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def new_technician(client, h, specialty: str = "Engine", rate: float = 500.0) -> dict:
    r = client.post("/technicians", headers=h, json={
        "first_name": "Test", "last_name": "Usta" + _digits(4), "specialty": specialty,
        "hourly_rate": rate, "hire_date": "2024-01-15"})
    assert r.status_code == 201, r.text
    return r.json()


def new_part(client, h, stock: int = 10, threshold: int = 5, price: float = 250.0,
             category: str = "Brake") -> dict:
    r = client.post("/parts", headers=h, json={
        "part_code": "TP-" + _digits(8), "part_name": "Test part " + _digits(3),
        "category": category, "unit_price": price, "stock_quantity": stock,
        "critical_stock_threshold": threshold})
    assert r.status_code == 201, r.text
    return r.json()


def open_order(client, h, vehicle_id: int, technician_id: int, mileage: int = 1000, **over):
    from datetime import date, timedelta
    body = {"vehicle_id": vehicle_id, "lead_technician_id": technician_id, "order_type": "Repair",
            "estimated_delivery_date": (date.today() + timedelta(days=2)).isoformat(),
            "intake_mileage": mileage, "customer_complaint": "Noise from the front axle"}
    body.update(over)
    return client.post("/orders", json=body, headers=h)


def fresh_order(client, h, specialty: str = "Engine", fleet: bool = False) -> dict:
    """A new Pending order on a new vehicle with a new lead technician; returns order_detail."""
    t = new_technician(client, h, specialty=specialty)
    c = new_customer(client, h, fleet=fleet)
    v = new_vehicle(client, h, c["customer_id"])
    r = open_order(client, h, v["vehicle_id"], t["technician_id"])
    assert r.status_code == 201, r.text
    return r.json()


def set_status(client, h, order_id: int, *statuses: str):
    r = None
    for s in statuses:
        r = client.patch(f"/orders/{order_id}/status", json={"status": s}, headers=h)
        assert r.status_code == 200, r.text
    return r.json() if r is not None else None


def ready_order_with_lines(client, h, fleet: bool = False, hours: float = 1.5,
                           part_price: float = 250.0, part_qty: int = 3) -> dict:
    """Open order + 1 labor line (lead) + 1 part line, walked to Ready. Returns order_detail."""
    o = fresh_order(client, h, fleet=fleet)
    oid = o["order"]["order_id"]
    r = client.post(f"/orders/{oid}/labor", headers=h, json={
        "technician_id": o["order"]["lead_technician_id"], "operation_name": "Engine diagnostics",
        "operation_category": "Engine", "duration_hours": hours})
    assert r.status_code == 201, r.text
    p = new_part(client, h, stock=50, price=part_price)
    r = client.post(f"/orders/{oid}/parts", headers=h, json={"part_id": p["part_id"], "quantity_used": part_qty})
    assert r.status_code == 201, r.text
    return set_status(client, h, oid, "In Progress", "Testing", "Ready")
