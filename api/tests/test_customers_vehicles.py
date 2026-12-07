import pytest

from factories import new_customer, new_vehicle


@pytest.fixture(autouse=True)
def _db(reset_db):
    yield


@pytest.fixture
def adv(headers):
    return headers("advisor")


def test_create_customer_201_and_search_finds_it(client, adv):
    c = new_customer(client, adv)
    assert c["customer_id"] > 0 and c["customer_type"] == "Individual"
    found = client.get("/customers", params={"q": c["phone_number"]}, headers=adv).json()
    assert [x["customer_id"] for x in found] == [c["customer_id"]]


def test_fleet_without_company_422(client, adv):
    r = client.post("/customers", headers=adv, json={
        "customer_type": "Fleet", "first_name": "A", "last_name": "B", "company_name": None,
        "phone_number": "05550001111", "national_id_or_tax_no": "12345678901"})
    assert r.status_code == 422


def test_duplicate_phone_409_names_phone_number(client, adv):
    c = new_customer(client, adv)
    r = client.post("/customers", headers=adv, json={
        "customer_type": "Individual", "first_name": "A", "last_name": "B",
        "phone_number": c["phone_number"], "national_id_or_tax_no": "98765432109"})
    assert r.status_code == 409
    assert r.json()["code"] == "DUPLICATE"
    assert "phone" in r.json()["message"]


def test_patch_customer_email(client, adv):
    c = new_customer(client, adv)
    r = client.patch(f"/customers/{c['customer_id']}", json={"email": "yeni@ornek.com"}, headers=adv)
    assert r.status_code == 200
    assert client.get(f"/customers/{c['customer_id']}", headers=adv).json()["email"] == "yeni@ornek.com"


def test_unknown_customer_404(client, adv):
    r = client.get("/customers/999999", headers=adv)
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def test_add_vehicle_unknown_customer_404(client, adv):
    r = client.post("/vehicles", headers=adv, json={
        "customer_id": 999999, "plate_number": "34ZZZ999", "vin_number": "A" * 17,
        "brand": "Fiat", "model": "Egea", "model_year": 2021, "fuel_type": "Diesel"})
    assert r.status_code == 404


def test_plate_lookup_normalized(client, adv):
    c = new_customer(client, adv)
    v = new_vehicle(client, adv, c["customer_id"], plate_number="34 tst 901")
    assert v["plate_number"] == "34TST901"
    found = client.get("/vehicles", params={"plate": "34 tst 901"}, headers=adv).json()
    assert [x["vehicle_id"] for x in found] == [v["vehicle_id"]]


def test_vehicle_lookup_returns_current_mileage(client, adv, sql):
    vid = sql("SELECT vehicle_id FROM v_vehicle_mileage WHERE current_mileage IS NOT NULL LIMIT 1")[0]["vehicle_id"]
    v = client.get(f"/vehicles/{vid}", headers=adv).json()
    assert v["current_mileage"] is not None
    assert v["owner_name"]


def test_patch_vehicle_model(client, adv):
    c = new_customer(client, adv)
    v = new_vehicle(client, adv, c["customer_id"])
    r = client.patch(f"/vehicles/{v['vehicle_id']}", json={"model": "Megane"}, headers=adv)
    assert r.status_code == 200 and r.json()["model"] == "Megane"


def test_customer_detail_lists_vehicles(client, adv):
    c = new_customer(client, adv, fleet=True)
    new_vehicle(client, adv, c["customer_id"])
    new_vehicle(client, adv, c["customer_id"])
    d = client.get(f"/customers/{c['customer_id']}", headers=adv).json()
    assert len(d["vehicles"]) == 2


def test_turkish_characters_roundtrip(client, adv):
    c = new_customer(client, adv, first_name="Şükrü", last_name="Iğdırlı")
    got = client.get(f"/customers/{c['customer_id']}", headers=adv).json()
    assert (got["first_name"], got["last_name"]) == ("Şükrü", "Iğdırlı")


def test_customer_history_csv_has_bom_and_rows(client, adv, sql):
    cid = sql("SELECT customer_id FROM Customer WHERE customer_type = 'Fleet' ORDER BY customer_id LIMIT 1")[0]["customer_id"]
    r = client.get(f"/customers/{cid}/history", params={"format": "csv"}, headers=adv)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    text = r.content.decode("utf-8")
    assert text.startswith("﻿")
    lines = text.lstrip("﻿").splitlines()
    assert lines[0].startswith("plate_number;order_id")
    assert len(lines) > 1


def test_vehicle_history_json(client, adv, sql):
    vid = sql("SELECT vehicle_id FROM ServiceOrder GROUP BY vehicle_id HAVING COUNT(*) > 1 LIMIT 1")[0]["vehicle_id"]
    h = client.get(f"/vehicles/{vid}/history", headers=adv).json()
    assert len(h["visits"]) > 1 and h["lines"]


def test_warehouse_cannot_create_customer_403(client, headers):
    r = client.post("/customers", headers=headers("warehouse"), json={
        "customer_type": "Individual", "first_name": "A", "last_name": "B",
        "phone_number": "05550002222", "national_id_or_tax_no": "11122233344"})
    assert r.status_code == 403
