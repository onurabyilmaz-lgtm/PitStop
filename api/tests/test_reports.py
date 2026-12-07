from decimal import Decimal

import pytest


@pytest.fixture(autouse=True)
def _db(reset_db):
    yield


@pytest.fixture
def mgr(headers):
    return headers("manager")


@pytest.mark.parametrize("path,columns", [
    ("/reports/technicians", {"technician_id", "technician", "specialty", "labor_revenue_last_30_days",
                              "labor_revenue_all_time", "invoiced_hours_all_time"}),
    ("/reports/parts", {"part_code", "part_name", "category", "units_used", "orders", "stock_now"}),
    ("/reports/fleet", {"customer_id", "company_name", "fleet_size", "vehicles_in_workshop", "vehicles"}),
    ("/reports/revenue", {"month", "paid_invoices", "net_revenue", "vat", "gross_revenue"}),
    ("/reports/open-orders", {"order_id", "plate_number", "customer", "status", "is_overdue", "days_overdue",
                              "lead_technician"}),
    ("/reports/insurance", {"insurance_company", "damage_orders", "invoiced_total", "paid_total", "open_claims"}),
])
def test_report_columns(client, mgr, path, columns):
    r = client.get(path, headers=mgr)
    assert r.status_code == 200
    rows = r.json()
    assert isinstance(rows, list) and rows
    assert columns <= set(rows[0])


def test_unpaid_report_has_total(client, headers):
    body = client.get("/reports/unpaid", headers=headers("accountant")).json()
    assert body["invoices"]
    assert Decimal(str(body["total"]["total_outstanding"])) == sum(
        Decimal(str(i["grand_total"])) for i in body["invoices"])


def test_revenue_counts_paid_only(client, mgr, sql):
    rows = client.get("/reports/revenue", headers=mgr).json()
    paid = sql("SELECT COALESCE(SUM(grand_total), 0) AS t FROM v_invoice_summary WHERE payment_status = 'Paid'")[0]["t"]
    assert sum(Decimal(str(r["gross_revenue"])) for r in rows) == Decimal(paid)


def test_summary_keys(client, mgr):
    s = client.get("/reports/summary", headers=mgr).json()
    assert set(s) == {"open_orders", "overdue_orders", "ready_for_pickup", "unpaid_total",
                      "revenue_this_month", "critical_parts"}
    assert s["open_orders"] >= 1 and s["critical_parts"] >= 1


def test_reports_forbidden_for_advisor_403(client, headers):
    assert client.get("/reports/revenue", headers=headers("advisor")).status_code == 403
