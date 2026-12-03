import pytest

from factories import new_customer, new_part, new_technician, new_vehicle


@pytest.fixture(autouse=True)
def _db(reset_db):
    yield


@pytest.fixture
def mgr(headers):
    return headers("manager")


@pytest.fixture
def wh(headers):
    return headers("warehouse")


def test_list_technicians_has_workload_fields(client, headers):
    rows = client.get("/technicians", headers=headers("advisor")).json()
    assert len(rows) >= 8
    assert {"technician_id", "specialty", "hourly_rate", "is_active",
            "active_lead_orders", "is_available"} <= set(rows[0])


def test_filter_technicians_by_specialty(client, headers):
    rows = client.get("/technicians", params={"specialty": "Electrical", "active": True},
                      headers=headers("advisor")).json()
    assert rows and all(r["specialty"] == "Electrical" and r["is_active"] for r in rows)


def test_create_and_deactivate_technician(client, mgr):
    t = new_technician(client, mgr)
    assert t["is_active"] is True and t["active_lead_orders"] == 0
    r = client.patch(f"/technicians/{t['technician_id']}", json={"is_active": False}, headers=mgr)
    assert r.status_code == 200 and r.json()["is_active"] is False


def test_deactivate_lead_of_active_order_409_D6(client, mgr, sql):
    t = new_technician(client, mgr)
    c = new_customer(client, mgr)
    v = new_vehicle(client, mgr, c["customer_id"])
    sql("""INSERT INTO ServiceOrder (vehicle_id, lead_technician_id, order_type, estimated_delivery_date, intake_mileage)
           VALUES (%s, %s, 'Repair', CURDATE() + INTERVAL 1 DAY, 100)""", (v["vehicle_id"], t["technician_id"]))
    r = client.patch(f"/technicians/{t['technician_id']}", json={"is_active": False}, headers=mgr)
    assert r.status_code == 409 and r.json()["code"] == "D6"


def test_advisor_cannot_create_technician_403(client, headers):
    r = client.post("/technicians", headers=headers("advisor"), json={
        "first_name": "A", "last_name": "B", "specialty": "Engine", "hourly_rate": 400, "hire_date": "2024-01-01"})
    assert r.status_code == 403


def test_stock_in_adds_quantity(client, wh):
    p = new_part(client, wh, stock=3)
    r = client.post(f"/parts/{p['part_id']}/stock-in", json={"quantity": 7}, headers=wh)
    assert r.status_code == 200 and r.json()["stock_quantity"] == 10


def test_stock_in_zero_422(client, wh):
    p = new_part(client, wh)
    assert client.post(f"/parts/{p['part_id']}/stock-in", json={"quantity": 0}, headers=wh).status_code == 422


def test_critical_filter_only_low_parts(client, wh):
    low = new_part(client, wh, stock=2, threshold=5)
    rows = client.get("/parts", params={"critical": True}, headers=wh).json()
    assert low["part_id"] in [r["part_id"] for r in rows]
    assert all(r["stock_quantity"] <= r["critical_stock_threshold"] and r["is_critical"] for r in rows)


def test_search_parts_by_code(client, wh):
    p = new_part(client, wh)
    rows = client.get("/parts", params={"q": p["part_code"]}, headers=wh).json()
    assert [r["part_id"] for r in rows] == [p["part_id"]]


def test_patch_part_price_and_threshold(client, wh):
    p = new_part(client, wh)
    r = client.patch(f"/parts/{p['part_id']}", json={"unit_price": 199.9, "critical_stock_threshold": 8}, headers=wh)
    assert r.status_code == 200
    assert float(r.json()["unit_price"]) == 199.9 and r.json()["critical_stock_threshold"] == 8


def test_patch_part_cannot_set_stock(client, wh):
    p = new_part(client, wh)
    r = client.patch(f"/parts/{p['part_id']}", json={"stock_quantity": 999}, headers=wh)
    assert r.status_code == 422


def test_delete_unused_part_204(client, wh):
    p = new_part(client, wh)
    assert client.delete(f"/parts/{p['part_id']}", headers=wh).status_code == 204
    assert client.get("/parts", params={"q": p["part_code"]}, headers=wh).json() == []


def test_delete_used_part_409(client, wh, sql):
    used = sql("SELECT part_id FROM OrderPartUsage LIMIT 1")[0]["part_id"]
    r = client.delete(f"/parts/{used}", headers=wh)
    assert r.status_code == 409 and r.json()["code"] == "IN_USE"


def test_technician_role_cannot_stock_in_403(client, headers, wh):
    p = new_part(client, wh)
    r = client.post(f"/parts/{p['part_id']}/stock-in", json={"quantity": 1}, headers=headers("technician", 1))
    assert r.status_code == 403
