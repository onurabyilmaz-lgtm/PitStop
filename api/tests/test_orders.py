from datetime import date, timedelta

import pytest

from factories import (fresh_order, new_customer, new_technician, new_vehicle, open_order,
                       set_status)


@pytest.fixture(autouse=True)
def _db(reset_db):
    yield


@pytest.fixture
def adv(headers):
    return headers("advisor")


@pytest.fixture
def mgr(headers):
    return headers("manager")


def _vehicle(client, h):
    c = new_customer(client, h)
    return new_vehicle(client, h, c["customer_id"])


def test_open_order_201_pending(client, mgr):
    d = fresh_order(client, mgr)
    assert d["order"]["status"] == "Pending"
    assert d["order"]["plate_number"] and d["order"]["lead_name"]
    assert d["labor"] == [] and d["parts"] == [] and d["invoice"] is None


def test_TC02_third_active_order_409_BR02(client, mgr):
    t = new_technician(client, mgr)
    for _ in range(2):
        assert open_order(client, mgr, _vehicle(client, mgr)["vehicle_id"], t["technician_id"]).status_code == 201
    r = open_order(client, mgr, _vehicle(client, mgr)["vehicle_id"], t["technician_id"])
    assert r.status_code == 409 and r.json()["code"] == "BR-02"


def test_TC04_lower_mileage_409_names_last_km(client, mgr, sql):
    row = sql("""SELECT m.vehicle_id, m.current_mileage FROM v_vehicle_mileage m
                 WHERE m.current_mileage IS NOT NULL AND NOT EXISTS (
                   SELECT 1 FROM ServiceOrder o WHERE o.vehicle_id = m.vehicle_id
                     AND o.status NOT IN ('Delivered','Cancelled')) LIMIT 1""")[0]
    t = new_technician(client, mgr)
    r = open_order(client, mgr, row["vehicle_id"], t["technician_id"], mileage=row["current_mileage"] - 500)
    assert r.status_code == 409 and r.json()["code"] == "BR-04"
    assert f"{row['current_mileage']:,}" in r.json()["message"]


def test_cancelled_order_mileage_ignored_D5(client, mgr):
    t = new_technician(client, mgr)
    v = _vehicle(client, mgr)
    first = open_order(client, mgr, v["vehicle_id"], t["technician_id"], mileage=85_000).json()
    set_status(client, mgr, first["order"]["order_id"], "Cancelled")
    assert open_order(client, mgr, v["vehicle_id"], t["technician_id"], mileage=84_500).status_code == 201


def test_TC10_damage_repair_without_claim_422_BR10(client, mgr):
    t = new_technician(client, mgr, specialty="Bodywork")
    r = open_order(client, mgr, _vehicle(client, mgr)["vehicle_id"], t["technician_id"],
                   order_type="Damage Repair", insurance_company="Anadolu Sigorta", insurance_claim_no=None)
    assert r.status_code == 422 and r.json()["code"] == "BR-10"


def test_TC12_delivery_before_checkin_422_BR13(client, mgr):
    t = new_technician(client, mgr)
    r = open_order(client, mgr, _vehicle(client, mgr)["vehicle_id"], t["technician_id"],
                   estimated_delivery_date=(date.today() - timedelta(days=1)).isoformat())
    assert r.status_code == 422 and r.json()["code"] == "BR-13"


def test_TC13_second_active_order_409_BR14(client, mgr):
    v = _vehicle(client, mgr)
    assert open_order(client, mgr, v["vehicle_id"], new_technician(client, mgr)["technician_id"]).status_code == 201
    r = open_order(client, mgr, v["vehicle_id"], new_technician(client, mgr)["technician_id"], mileage=1200)
    assert r.status_code == 409 and r.json()["code"] == "BR-14"


def test_open_order_unknown_vehicle_404(client, mgr):
    t = new_technician(client, mgr)
    r = open_order(client, mgr, 999999, t["technician_id"])
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def test_status_walk_pending_to_ready(client, mgr):
    d = fresh_order(client, mgr)
    out = set_status(client, mgr, d["order"]["order_id"], "In Progress", "Testing", "Ready")
    assert out["order"]["status"] == "Ready"
    assert out["allowed_transitions"] == ["Cancelled"]


def test_invalid_transition_409(client, mgr):
    d = fresh_order(client, mgr)
    r = client.patch(f"/orders/{d['order']['order_id']}/status", json={"status": "Ready"}, headers=mgr)
    assert r.status_code == 409 and r.json()["code"] == "BR-03"


def test_order_detail_shape(client, mgr):
    d = fresh_order(client, mgr)
    got = client.get(f"/orders/{d['order']['order_id']}", headers=mgr).json()
    assert set(got) >= {"order", "labor", "parts", "estimate", "invoice", "editable", "allowed_transitions"}
    assert got["editable"] is True
    assert got["allowed_transitions"] == ["In Progress", "Cancelled"]
    assert float(got["estimate"]["grand_total"]) == 0


def test_unknown_order_404(client, mgr):
    r = client.get("/orders/999999", headers=mgr)
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def test_patch_order_fields(client, mgr):
    d = fresh_order(client, mgr)
    new_date = (date.today() + timedelta(days=5)).isoformat()
    r = client.patch(f"/orders/{d['order']['order_id']}", headers=mgr,
                     json={"estimated_delivery_date": new_date, "customer_complaint": "Brake squeal"})
    assert r.status_code == 200
    assert str(r.json()["order"]["estimated_delivery_date"]) == new_date


def test_list_orders_filters_by_status(client, mgr):
    rows = client.get("/orders", params={"status": "Delivered"}, headers=mgr).json()
    assert rows and all(r["status"] == "Delivered" for r in rows)
    assert {"plate_number", "customer_name", "lead_name", "days_open", "is_overdue"} <= set(rows[0])


def test_technician_mine_only(client, mgr, headers):
    mine = fresh_order(client, mgr)
    other = fresh_order(client, mgr)
    th = headers("technician", mine["order"]["lead_technician_id"])
    ids = [r["order_id"] for r in client.get("/orders", headers=th).json()]
    assert mine["order"]["order_id"] in ids and other["order"]["order_id"] not in ids
    assert client.get(f"/orders/{other['order']['order_id']}", headers=th).status_code == 403
    assert client.get(f"/orders/{mine['order']['order_id']}", headers=th).status_code == 200


def test_technician_advances_own_order(client, mgr, headers):
    d = fresh_order(client, mgr)
    th = headers("technician", d["order"]["lead_technician_id"])
    r = client.patch(f"/orders/{d['order']['order_id']}/status", json={"status": "In Progress"}, headers=th)
    assert r.status_code == 200


def test_technician_cannot_cancel_403(client, mgr, headers):
    d = fresh_order(client, mgr)
    th = headers("technician", d["order"]["lead_technician_id"])
    r = client.patch(f"/orders/{d['order']['order_id']}/status", json={"status": "Cancelled"}, headers=th)
    assert r.status_code == 403


def test_change_lead_to_busy_technician_409_BR02(client, mgr):
    busy = new_technician(client, mgr)
    for _ in range(2):
        open_order(client, mgr, _vehicle(client, mgr)["vehicle_id"], busy["technician_id"])
    d = fresh_order(client, mgr)
    r = client.patch(f"/orders/{d['order']['order_id']}/lead", json={"technician_id": busy["technician_id"]}, headers=mgr)
    assert r.status_code == 409 and r.json()["code"] == "BR-02"


def test_change_lead_ok(client, mgr):
    d = fresh_order(client, mgr)
    t = new_technician(client, mgr)
    r = client.patch(f"/orders/{d['order']['order_id']}/lead", json={"technician_id": t["technician_id"]}, headers=mgr)
    assert r.status_code == 200 and r.json()["order"]["lead_technician_id"] == t["technician_id"]
