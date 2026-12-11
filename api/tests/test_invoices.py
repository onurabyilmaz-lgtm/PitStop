import re
from decimal import ROUND_HALF_UP, Decimal

import pytest

from factories import fresh_order, ready_order_with_lines, set_status


@pytest.fixture(autouse=True)
def _db(reset_db):
    yield


@pytest.fixture
def mgr(headers):
    return headers("manager")


def _issue(client, h, order_id):
    return client.post(f"/orders/{order_id}/invoice", headers=h)


def test_TC03a_invoice_in_progress_409_BR03(client, mgr):
    o = fresh_order(client, mgr)
    set_status(client, mgr, o["order"]["order_id"], "In Progress")
    r = _issue(client, mgr, o["order"]["order_id"])
    assert r.status_code == 409 and r.json()["code"] == "BR-03"


def test_TC03b_deliver_ready_unpaid_409_BR03(client, mgr):
    o = ready_order_with_lines(client, mgr)
    oid = o["order"]["order_id"]
    assert _issue(client, mgr, oid).status_code == 201
    r = client.patch(f"/orders/{oid}/status", json={"status": "Delivered"}, headers=mgr)
    assert r.status_code == 409 and r.json()["code"] == "BR-03"
    assert client.get(f"/orders/{oid}", headers=mgr).json()["order"]["status"] == "Ready"


def test_TC06_invoice_empty_order_409_BR06(client, mgr):
    o = fresh_order(client, mgr)
    set_status(client, mgr, o["order"]["order_id"], "In Progress", "Testing", "Ready")
    r = _issue(client, mgr, o["order"]["order_id"])
    assert r.status_code == 409 and r.json()["code"] == "BR-06"


def test_TC11_line_after_invoice_409_BR11(client, mgr):
    o = ready_order_with_lines(client, mgr)
    oid = o["order"]["order_id"]
    _issue(client, mgr, oid)
    r = client.post(f"/orders/{oid}/labor", headers=mgr, json={
        "technician_id": o["order"]["lead_technician_id"], "operation_name": "Extra",
        "operation_category": "Engine", "duration_hours": 1})
    assert r.status_code == 409 and r.json()["code"] == "BR-11"
    assert client.get(f"/orders/{oid}", headers=mgr).json()["editable"] is False


def test_TC14_BR12_total_matches_hand_calculation(client, mgr):
    o = ready_order_with_lines(client, mgr, fleet=True, hours=1.5, part_price=250.0, part_qty=3)
    rate = Decimal(str(o["labor"][0]["applied_hourly_rate"]))
    labor = (Decimal("1.5") * rate * Decimal("0.90")).quantize(Decimal("0.01"), ROUND_HALF_UP)
    parts = Decimal("750.00")
    subtotal = labor + parts
    expected = subtotal + (subtotal * Decimal("0.20")).quantize(Decimal("0.01"), ROUND_HALF_UP)
    inv = _issue(client, mgr, o["order"]["order_id"]).json()
    assert Decimal(str(inv["grand_total"])) == expected


def test_estimate_equals_invoice_total(client, mgr):
    o = ready_order_with_lines(client, mgr, fleet=True, hours=1.33, part_price=99.99, part_qty=7)
    estimate = Decimal(str(o["estimate"]["grand_total"]))
    inv = _issue(client, mgr, o["order"]["order_id"]).json()
    assert Decimal(str(inv["grand_total"])) == estimate


def test_double_issue_409_not_500(client, mgr):
    o = ready_order_with_lines(client, mgr)
    assert _issue(client, mgr, o["order"]["order_id"]).status_code == 201
    r = _issue(client, mgr, o["order"]["order_id"])
    assert r.status_code == 409


def test_invoice_number_format(client, mgr):
    o = ready_order_with_lines(client, mgr)
    inv = _issue(client, mgr, o["order"]["order_id"]).json()
    assert re.fullmatch(r"PS\d{4}\d{6}", inv["invoice_number"])
    assert inv["invoice_number"][2:6] == str(inv["issued_at"])[:4]


def test_invoice_numbers_are_gap_free_D23(client, mgr, sql):
    """Two invoices in a row get consecutive numbers from the database, whatever the order ids."""
    first = _issue(client, mgr, ready_order_with_lines(client, mgr)["order"]["order_id"]).json()
    second = _issue(client, mgr, ready_order_with_lines(client, mgr)["order"]["order_id"]).json()
    assert int(second["invoice_number"][6:]) == int(first["invoice_number"][6:]) + 1
    assert sql("SELECT COUNT(*) AS n FROM v_invoice_numbering_audit")[0]["n"] == 0


def test_failed_invoice_uses_no_number_D23(client, mgr):
    o = fresh_order(client, mgr)
    set_status(client, mgr, o["order"]["order_id"], "In Progress", "Testing", "Ready")
    assert _issue(client, mgr, o["order"]["order_id"]).status_code == 409  # BR-06, no lines
    first = _issue(client, mgr, ready_order_with_lines(client, mgr)["order"]["order_id"]).json()
    second = _issue(client, mgr, ready_order_with_lines(client, mgr)["order"]["order_id"]).json()
    assert int(second["invoice_number"][6:]) == int(first["invoice_number"][6:]) + 1


def test_pay_then_deliver_ok(client, mgr, headers):
    o = ready_order_with_lines(client, mgr)
    oid = o["order"]["order_id"]
    inv = _issue(client, headers("advisor"), oid).json()
    r = client.patch(f"/invoices/{inv['invoice_id']}/payment", json={"payment_method": "Credit Card"},
                     headers=headers("accountant"))
    assert r.status_code == 200 and r.json()["payment_status"] == "Paid" and r.json()["paid_at"]
    d = set_status(client, mgr, oid, "Delivered")
    assert d["order"]["status"] == "Delivered" and d["order"]["delivered_at"]


def test_pay_twice_409(client, mgr):
    o = ready_order_with_lines(client, mgr)
    inv = _issue(client, mgr, o["order"]["order_id"]).json()
    client.patch(f"/invoices/{inv['invoice_id']}/payment", json={"payment_method": "Cash"}, headers=mgr)
    r = client.patch(f"/invoices/{inv['invoice_id']}/payment", json={"payment_method": "Cash"}, headers=mgr)
    assert r.status_code == 409 and r.json()["code"] == "ALREADY_PAID"


def test_list_unpaid_invoices(client, headers):
    rows = client.get("/invoices", params={"status": "Pending"}, headers=headers("accountant")).json()
    assert rows and all(r["payment_status"] == "Pending" for r in rows)
    assert {"invoice_number", "grand_total", "plate_number", "customer_name"} <= set(rows[0])


def test_read_invoice_has_lines(client, mgr):
    o = ready_order_with_lines(client, mgr)
    inv = _issue(client, mgr, o["order"]["order_id"]).json()
    got = client.get(f"/invoices/{inv['invoice_id']}", headers=mgr).json()
    assert got["invoice"]["invoice_id"] == inv["invoice_id"]
    assert len(got["labor"]) == 1 and len(got["parts"]) == 1


def test_technician_cannot_issue_invoice_403(client, mgr, headers):
    o = ready_order_with_lines(client, mgr)
    r = _issue(client, headers("technician", o["order"]["lead_technician_id"]), o["order"]["order_id"])
    assert r.status_code == 403
