import pytest

from factories import fresh_order, new_part, new_technician, set_status


@pytest.fixture(autouse=True)
def _db(reset_db):
    yield


@pytest.fixture
def mgr(headers):
    return headers("manager")


def _labor(client, h, order, **over):
    body = {"technician_id": order["order"]["lead_technician_id"], "operation_name": "Timing belt replacement",
            "operation_category": "Engine", "duration_hours": 1.5}
    body.update(over)
    return client.post(f"/orders/{order['order']['order_id']}/labor", json=body, headers=h)


def _part(client, h, order, part, qty):
    return client.post(f"/orders/{order['order']['order_id']}/parts",
                       json={"part_id": part["part_id"], "quantity_used": qty}, headers=h)


def _stock(client, h, part):
    return client.get(f"/parts/{part['part_id']}", headers=h).json()["stock_quantity"]


def test_TC01_insufficient_stock_409(client, mgr):
    o = fresh_order(client, mgr)
    set_status(client, mgr, o["order"]["order_id"], "In Progress")
    p = new_part(client, mgr, stock=2)
    r = _part(client, mgr, o, p, 3)
    assert r.status_code == 409 and r.json()["code"] == "BR-01"
    assert r.json()["message"] == "Not enough stock (2 left)"
    assert _stock(client, mgr, p) == 2


def test_TC05_stock_deducted_and_warning(client, mgr):
    o = fresh_order(client, mgr)
    p = new_part(client, mgr, stock=6, threshold=5)
    r = _part(client, mgr, o, p, 2)
    assert r.status_code == 201
    assert r.json()["warning"]
    assert _stock(client, mgr, p) == 4
    critical = client.get("/parts", params={"critical": True}, headers=mgr).json()
    assert p["part_id"] in [x["part_id"] for x in critical]


def test_part_add_without_low_stock_has_no_warning(client, mgr):
    o = fresh_order(client, mgr)
    p = new_part(client, mgr, stock=20, threshold=5)
    assert _part(client, mgr, o, p, 1).json()["warning"] is None


def test_TC07_cancel_returns_parts(client, mgr):
    o = fresh_order(client, mgr)
    p = new_part(client, mgr, stock=6)
    _part(client, mgr, o, p, 2)
    assert _stock(client, mgr, p) == 4
    set_status(client, mgr, o["order"]["order_id"], "Cancelled")
    assert _stock(client, mgr, p) == 6


def test_TC08_fleet_default_discount_10_and_25_rejected(client, mgr):
    o = fresh_order(client, mgr, fleet=True)
    r = _labor(client, mgr, o)
    assert r.status_code == 201
    line = r.json()["labor"][0]
    assert float(line["discount_rate"]) == 10
    bad = client.patch(f"/orders/{o['order']['order_id']}/labor/{line['labor_id']}",
                       json={"discount_rate": 25}, headers=mgr)
    assert bad.status_code == 422 and bad.json()["code"] in ("BR-08", "VALIDATION")


def test_individual_default_discount_0(client, mgr):
    o = fresh_order(client, mgr)
    assert float(_labor(client, mgr, o).json()["labor"][0]["discount_rate"]) == 0


def test_TC09_wrong_specialty_422_BR09(client, mgr):
    o = fresh_order(client, mgr)
    elec = new_technician(client, mgr, specialty="Electrical")
    r = _labor(client, mgr, o, technician_id=elec["technician_id"], operation_category="Engine")
    assert r.status_code == 422 and r.json()["code"] == "BR-09"


def test_snapshot_rate_and_price_copied(client, mgr):
    o = fresh_order(client, mgr)
    p = new_part(client, mgr, price=321.5)
    d = _labor(client, mgr, o).json()
    tech = client.get(f"/technicians/{o['order']['lead_technician_id']}", headers=mgr).json()
    assert float(d["labor"][0]["applied_hourly_rate"]) == float(tech["hourly_rate"])
    d = _part(client, mgr, o, p, 1).json()
    assert float(d["parts"][0]["unit_sold_price"]) == 321.5


def test_increase_quantity_beyond_stock_409_BR01(client, mgr):
    o = fresh_order(client, mgr)
    p = new_part(client, mgr, stock=3)
    uid = _part(client, mgr, o, p, 1).json()["parts"][0]["usage_id"]
    r = client.patch(f"/orders/{o['order']['order_id']}/parts/{uid}", json={"quantity_used": 5}, headers=mgr)
    assert r.status_code == 409 and r.json()["message"] == "Not enough stock (2 left)"
    assert _stock(client, mgr, p) == 2


def test_change_quantity_adjusts_stock(client, mgr):
    o = fresh_order(client, mgr)
    p = new_part(client, mgr, stock=10)
    uid = _part(client, mgr, o, p, 1).json()["parts"][0]["usage_id"]
    r = client.patch(f"/orders/{o['order']['order_id']}/parts/{uid}", json={"quantity_used": 4}, headers=mgr)
    assert r.status_code == 200 and _stock(client, mgr, p) == 6


def test_delete_part_line_returns_stock(client, mgr):
    o = fresh_order(client, mgr)
    p = new_part(client, mgr, stock=10)
    uid = _part(client, mgr, o, p, 3).json()["parts"][0]["usage_id"]
    r = client.delete(f"/orders/{o['order']['order_id']}/parts/{uid}", headers=mgr)
    assert r.status_code == 200 and r.json()["parts"] == []
    assert _stock(client, mgr, p) == 10


def test_edit_and_delete_labor_line(client, mgr):
    o = fresh_order(client, mgr)
    lid = _labor(client, mgr, o).json()["labor"][0]["labor_id"]
    r = client.patch(f"/orders/{o['order']['order_id']}/labor/{lid}", json={"duration_hours": 2.25}, headers=mgr)
    assert float(r.json()["labor"][0]["duration_hours"]) == 2.25
    r = client.delete(f"/orders/{o['order']['order_id']}/labor/{lid}", headers=mgr)
    assert r.status_code == 200 and r.json()["labor"] == []


def test_line_of_another_order_404(client, mgr):
    a, b = fresh_order(client, mgr), fresh_order(client, mgr)
    lid = _labor(client, mgr, a).json()["labor"][0]["labor_id"]
    r = client.delete(f"/orders/{b['order']['order_id']}/labor/{lid}", headers=mgr)
    assert r.status_code == 404


def test_duplicate_part_on_order_409(client, mgr):
    o = fresh_order(client, mgr)
    p = new_part(client, mgr, stock=10)
    _part(client, mgr, o, p, 1)
    r = _part(client, mgr, o, p, 1)
    assert r.status_code == 409 and r.json()["code"] == "DUPLICATE"


def test_technician_not_lead_403(client, mgr, headers):
    o = fresh_order(client, mgr)
    other = new_technician(client, mgr)
    r = _labor(client, headers("technician", other["technician_id"]), o)
    assert r.status_code == 403


def test_lead_technician_can_add_line(client, mgr, headers):
    o = fresh_order(client, mgr)
    r = _labor(client, headers("technician", o["order"]["lead_technician_id"]), o)
    assert r.status_code == 201
