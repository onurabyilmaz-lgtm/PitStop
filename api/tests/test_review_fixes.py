"""Tests added for the final review findings."""
import csv
import io

import pytest

from factories import fresh_order, new_customer, new_vehicle, ready_order_with_lines


@pytest.fixture(autouse=True)
def _db(reset_db):
    yield


@pytest.fixture
def mgr(headers):
    return headers("manager")


def test_csv_opens_in_turkish_excel(client, mgr, sql):
    """Turkish Excel uses ';' as list separator and ',' as decimal mark."""
    cid = sql("SELECT customer_id FROM Customer WHERE customer_type = 'Fleet' ORDER BY customer_id LIMIT 1")[0]["customer_id"]
    text = client.get(f"/customers/{cid}/history", params={"format": "csv"}, headers=mgr).content.decode("utf-8")
    assert text.startswith("﻿")
    rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿")), delimiter=";"))
    assert rows and "plate_number" in rows[0] and "line_amount" in rows[0]
    amounts = [r["line_amount"] for r in rows if r["line_amount"]]
    assert amounts and all("," in a and "." not in a for a in amounts)


def test_accountant_cannot_issue_invoice_403(client, mgr, headers):
    o = ready_order_with_lines(client, mgr)
    r = client.post(f"/orders/{o['order']['order_id']}/invoice", headers=headers("accountant"))
    assert r.status_code == 403


def test_patch_null_for_required_field_422(client, mgr):
    c = new_customer(client, mgr)
    r = client.patch(f"/customers/{c['customer_id']}", json={"first_name": None}, headers=mgr)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"


def test_patch_null_for_nullable_field_ok(client, mgr):
    c = new_customer(client, mgr, email="a@b.com")
    r = client.patch(f"/customers/{c['customer_id']}", json={"email": None}, headers=mgr)
    assert r.status_code == 200 and r.json()["email"] is None


def test_labor_discount_null_patch_422(client, mgr):
    o = fresh_order(client, mgr)
    lid = client.post(f"/orders/{o['order']['order_id']}/labor", headers=mgr, json={
        "technician_id": o["order"]["lead_technician_id"], "operation_name": "Check",
        "operation_category": "Engine", "duration_hours": 1}).json()["labor"][0]["labor_id"]
    r = client.patch(f"/orders/{o['order']['order_id']}/labor/{lid}", json={"discount_rate": None}, headers=mgr)
    assert r.status_code == 422


def test_labor_unknown_technician_404(client, mgr):
    o = fresh_order(client, mgr)
    r = client.post(f"/orders/{o['order']['order_id']}/labor", headers=mgr, json={
        "technician_id": 999999, "operation_name": "Check", "operation_category": "Engine", "duration_hours": 1})
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


def test_huge_mileage_422(client, mgr):
    o = fresh_order(client, mgr)
    r = client.patch(f"/orders/{o['order']['order_id']}", json={"intake_mileage": 10**12}, headers=mgr)
    assert r.status_code == 422


def test_plate_with_turkish_letters_422(client, mgr):
    c = new_customer(client, mgr)
    r = client.post("/vehicles", headers=mgr, json={
        "customer_id": c["customer_id"], "plate_number": "34 ŞĞİ 12", "vin_number": "B" * 17,
        "brand": "Fiat", "model": "Egea", "model_year": 2021, "fuel_type": "Diesel"})
    assert r.status_code == 422
