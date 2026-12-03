"""Screen flows: each view runs headlessly (Streamlit AppTest) against a real API and database.

A private API process is started on a free port with its own accounts file; the seed data
is reloaded first (sql/02_data_seed.sql is executed, never modified).
"""
import os
import random
import socket
import string
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pytest
import requests
from dotenv import dotenv_values
from streamlit.testing.v1 import AppTest

from ui import api as ui_api

REPO = Path(__file__).resolve().parents[2]
VIEWS = REPO / "client" / "views"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    seed = subprocess.run(
        ["docker", "compose", "exec", "-T", "db", "sh", "-c",
         'mysql --default-character-set=utf8mb4 -uroot -p"$MYSQL_ROOT_PASSWORD" pitstop'],
        input=(REPO / "sql" / "02_data_seed.sql").read_bytes(), cwd=REPO, capture_output=True)
    assert seed.returncode == 0, seed.stderr.decode("utf-8", "replace")

    env = {**os.environ, "ACCOUNTS_PATH": str(tmp_path_factory.mktemp("acc") / "accounts.json")}
    subprocess.run([sys.executable, str(REPO / "api" / "scripts" / "make_accounts.py")], env=env, check=True,
                   capture_output=True)
    port = _free_port()
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", str(REPO / "api"),
                             "--port", str(port)], env=env, cwd=REPO,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if requests.get(url + "/health", timeout=1).ok:
                break
        except requests.RequestException:
            time.sleep(0.2)
    previous = ui_api.DEFAULT_URL
    ui_api.DEFAULT_URL = url
    yield url
    ui_api.DEFAULT_URL = previous
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture(scope="module")
def sessions(server):
    password = dotenv_values(REPO / ".env")["DEMO_PASSWORD"]
    out = {}
    for name in ("advisor", "manager", "warehouse", "accountant", "emre"):
        r = requests.post(server + "/auth/login", json={"username": name, "password": password}, timeout=10)
        assert r.ok, r.text
        out[name] = r.json()
    return out


@pytest.fixture
def api(server, sessions):
    return ui_api.ApiClient(server, sessions["manager"]["token"])


@pytest.fixture
def page(sessions):
    def make(view: str, who: str = "manager", **query) -> AppTest:
        at = AppTest.from_file(str(VIEWS / view), default_timeout=30)
        at.session_state["token"] = sessions[who]["token"]
        at.session_state["user"] = sessions[who]["user"]
        for k, v in query.items():
            at.query_params[k] = str(v)
        return run(at)
    return make


# --- helpers -------------------------------------------------------------------------------------
def run(at: AppTest) -> AppTest:
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def widget(elements, label: str):
    found = [e for e in elements if e.label == label]
    assert found, f"no widget {label!r}; have {[e.label for e in elements]}"
    return found[0]


def click(at: AppTest, label: str) -> AppTest:
    widget(at.button, label).click()
    return run(at)


def texts(elements) -> str:
    return " | ".join(str(e.value) for e in elements)


def digits(n: int) -> str:
    return "".join(random.choices(string.digits, k=n))


def new_vehicle(api, fleet: bool = False) -> dict:
    c = api.post("/customers", {"customer_type": "Fleet" if fleet else "Individual", "first_name": "Ui",
                                "last_name": "Test", "company_name": "Ui Filo A.Ş." if fleet else None,
                                "phone_number": "0555" + digits(7), "national_id_or_tax_no": digits(11)})
    return api.post("/vehicles", {"customer_id": c["customer_id"], "plate_number": "34UIT" + digits(3),
                                  "vin_number": "UITEST" + digits(11), "brand": "Fiat", "model": "Egea",
                                  "model_year": 2021, "fuel_type": "Diesel"})


def new_technician(api, specialty: str = "Engine") -> dict:
    return api.post("/technicians", {"first_name": "Ui", "last_name": "Usta" + digits(4), "specialty": specialty,
                                     "hourly_rate": 500, "hire_date": "2024-01-01"})


def new_order(api, fleet: bool = False) -> dict:
    v, t = new_vehicle(api, fleet), new_technician(api)
    return api.post("/orders", {"vehicle_id": v["vehicle_id"], "lead_technician_id": t["technician_id"],
                                "order_type": "Repair", "intake_mileage": 1000,
                                "estimated_delivery_date": (date.today() + timedelta(days=2)).isoformat()})


def new_part(api, stock: int = 10) -> dict:
    return api.post("/parts", {"part_code": "UI-" + digits(8), "part_name": "Ui part " + digits(4),
                               "category": "Brake", "unit_price": 100, "stock_quantity": stock,
                               "critical_stock_threshold": 2})


# --- customers & vehicles -------------------------------------------------------------------------
def test_register_individual_customer_and_vehicle(page, api):
    at = page("registration.py", "advisor")
    click(at, "New customer")
    phone, tax = "0555" + digits(7), digits(11)
    widget(at.text_input, "First name *").set_value("Ayşe")
    widget(at.text_input, "Last name *").set_value("Işık")
    widget(at.text_input, "Phone *").set_value(phone)
    widget(at.text_input, "National ID / tax no. *").set_value(tax)
    click(at, "Save customer")
    found = api.get("/customers", q=phone)
    assert [c["last_name"] for c in found] == ["Işık"]

    plate = "34 uiv " + digits(3)
    widget(at.text_input, "Plate *").set_value(plate)
    widget(at.text_input, "VIN *").set_value("UIVIN" + digits(12))
    widget(at.text_input, "Brand *").set_value("Renault")
    widget(at.text_input, "Model *").set_value("Clio")
    click(at, "Add vehicle")
    cars = api.get(f"/customers/{found[0]['customer_id']}")["vehicles"]
    assert [v["plate_number"] for v in cars] == [plate.replace(" ", "").upper()]


def test_fleet_without_company_shows_error(page):
    at = page("registration.py", "advisor")
    click(at, "New customer")
    widget(at.segmented_control, "Customer type").set_value("Fleet")
    run(at)
    widget(at.text_input, "First name *").set_value("A")
    widget(at.text_input, "Last name *").set_value("B")
    widget(at.text_input, "Phone *").set_value("0555" + digits(7))
    widget(at.text_input, "National ID / tax no. *").set_value(digits(11))
    click(at, "Save customer")
    assert "company name" in texts(at.error)


def test_short_vin_shows_count_and_edit_contact_saves(page, api):
    car = new_vehicle(api)
    at = page("registration.py", "advisor")
    at.session_state["cust_id"] = car["customer_id"]
    run(at)
    widget(at.text_input, "Plate *").set_value("34ABC999")
    widget(at.text_input, "VIN *").set_value("SHORT")
    widget(at.text_input, "Brand *").set_value("X")
    widget(at.text_input, "Model *").set_value("Y")
    click(at, "Add vehicle")
    assert "17 characters (now 5)" in texts(at.error)

    widget(at.text_input, "E-mail").set_value("yeni@ornek.com")
    click(at, "Save customer")
    assert api.get(f"/customers/{car['customer_id']}")["email"] == "yeni@ornek.com"


# --- check-in ---------------------------------------------------------------------------------------
def test_checkin_unknown_plate(page):
    at = page("checkin.py", "advisor")
    at.text_input[0].set_value("99ZZZ999")
    run(at)
    assert "No vehicle with this plate" in texts(at.warning)


def test_checkin_opens_order_then_shows_active_banner(page, api):
    car, tech = new_vehicle(api), new_technician(api)
    at = page("checkin.py", "advisor")
    at.text_input[0].set_value(car["plate_number"].lower())
    run(at)
    click(at, "Open service order")
    assert "Choose the lead technician" in texts(at.error)
    box = widget(at.selectbox, "Lead technician *")
    box.select_index(next(i for i, o in enumerate(box.options) if tech["last_name"] in o))
    widget(at.number_input, "Intake mileage (km) *").set_value(5000)
    click(at, "Open service order")
    orders = api.get("/orders", vehicle_id=car["vehicle_id"])
    assert len(orders) == 1 and orders[0]["intake_mileage"] == 5000
    assert f"Order #{orders[0]['order_id']}" in texts(at.success)

    at.text_input[0].set_value(car["plate_number"])
    run(at)
    assert any(b.label == "Open the active order" for b in at.button)


# --- order detail ---------------------------------------------------------------------------------------
def test_order_detail_labor_add_edit_remove(page, api):
    oid = new_order(api, fleet=True)["order"]["order_id"]
    at = page("board.py", "advisor", order=oid)
    click(at, "Add labor line")
    assert "Enter the operation name" in texts(at.error)
    widget(at.text_input, "Operation").set_value("Brake check")
    click(at, "Add labor line")
    line = api.get(f"/orders/{oid}")["labor"][0]
    assert line["operation_name"] == "Brake check" and float(line["discount_rate"]) == 10

    hours = [n for n in at.number_input if n.label == "Hours"][-1]
    hours.set_value(2.5)
    click(at, "Save")
    assert float(api.get(f"/orders/{oid}")["labor"][0]["duration_hours"]) == 2.5
    click(at, "Remove line")
    assert api.get(f"/orders/{oid}")["labor"] == []


def test_order_detail_part_beyond_stock_shows_message(page, api):
    oid = new_order(api)["order"]["order_id"]
    part = new_part(api, stock=2)
    at = page("board.py", "advisor", order=oid)
    box = widget(at.selectbox, "Part")
    box.select_index(next(i for i, o in enumerate(box.options) if part["part_code"] in o))
    widget(at.number_input, "Quantity").set_value(3)
    click(at, "Add part")
    assert "Not enough stock (2 left)" in texts(at.error)
    assert api.get(f"/parts/{part['part_id']}")["stock_quantity"] == 2


def test_order_detail_change_lead_and_edit_details(page, api):
    oid = new_order(api)["order"]["order_id"]
    other = new_technician(api)
    at = page("board.py", "advisor", order=oid)
    box = widget(at.selectbox, "New lead")
    box.select_index(next(i for i, o in enumerate(box.options) if other["last_name"] in o))
    click(at, "Change lead")
    assert api.get(f"/orders/{oid}")["order"]["lead_technician_id"] == other["technician_id"]
    widget(at.text_area, "Customer complaint").set_value("Rattle at idle")
    click(at, "Save details")
    assert api.get(f"/orders/{oid}")["order"]["customer_complaint"] == "Rattle at idle"


def test_order_detail_cancel_through_dialog(page, api):
    oid = new_order(api)["order"]["order_id"]
    at = page("board.py", "advisor", order=oid)
    click(at, "Cancel order")  # opens the confirm dialog
    confirm = [b for b in at.button if b.label == "Cancel order"]
    assert len(confirm) >= 2, "confirm dialog did not open"
    confirm[-1].click()
    # The dialog is drawn only while its opener runs, as in the browser; trigger both.
    widget(at.button, "Cancel order").click()
    run(at)
    assert api.get(f"/orders/{oid}")["order"]["status"] == "Cancelled"


# --- stock ------------------------------------------------------------------------------------------------
def test_stock_create_receive_edit_delete(page, api):
    code = "UIS-" + digits(8)
    at = page("stock.py", "warehouse")
    widget(at.text_input, "Part code *").set_value(code)
    widget(at.text_input, "Name *").set_value("Ui created part")
    widget(at.number_input, "Unit price (₺) *").set_value(55.0)
    click(at, "Create part")
    part = api.get("/parts", q=code)[0]

    box = widget(at.selectbox, "Part")
    box.select_index(next(i for i, o in enumerate(box.options) if code in o))
    run(at)
    widget(at.number_input, "Units received").set_value(7)
    click(at, "Add to stock")
    assert api.get(f"/parts/{part['part_id']}")["stock_quantity"] == 7

    widget(at.number_input, "Critical level").set_value(3)
    click(at, "Save part")
    assert api.get(f"/parts/{part['part_id']}")["critical_stock_threshold"] == 3

    widget(at.checkbox, f"Yes, delete {code}").check()
    run(at)
    click(at, "Delete part")
    assert api.get("/parts", q=code) == []


def test_stock_used_part_cannot_be_deleted(page, api):
    used = next(p for p in api.get("/parts") if p["times_used"])
    at = page("stock.py", "warehouse")
    box = widget(at.selectbox, "Part")
    box.select_index(next(i for i, o in enumerate(box.options) if used["part_code"] in o))
    run(at)
    assert "stays in the catalog" in texts(at.info)
    assert not any(b.label == "Delete part" for b in at.button)


def test_work_screen_keeps_chosen_technician_after_workload_changes(page, api):
    tech = new_technician(api)
    at = page("work.py")
    box = widget(at.selectbox, "Technician")
    box.select_index(next(i for i, o in enumerate(box.options) if tech["last_name"] in o))
    run(at)
    car = new_vehicle(api)  # changes "0/2 active" to "1/2 active" in the label
    api.post("/orders", {"vehicle_id": car["vehicle_id"], "lead_technician_id": tech["technician_id"],
                         "order_type": "Repair", "intake_mileage": 10,
                         "estimated_delivery_date": date.today().isoformat()})
    run(at)
    assert widget(at.selectbox, "Technician").value == tech["technician_id"]


def test_line_editor_keeps_chosen_line_after_saving(page, api):
    d = new_order(api)
    oid = d["order"]["order_id"]
    for name in ("First job", "Second job"):
        api.post(f"/orders/{oid}/labor", {"technician_id": d["order"]["lead_technician_id"], "operation_name": name,
                                          "operation_category": "Engine", "duration_hours": 1})
    at = page("board.py", "advisor", order=oid)
    box = widget(at.selectbox, "Line")
    box.select_index(next(i for i, o in enumerate(box.options) if "Second job" in o))
    run(at)
    [n for n in at.number_input if n.label == "Hours"][-1].set_value(3.0)
    click(at, "Save")
    box = widget(at.selectbox, "Line")
    assert box.value.endswith(str(api.get(f"/orders/{oid}")["labor"][1]["labor_id"]))


# --- technicians ----------------------------------------------------------------------------------------
def test_technician_add_and_D6_message(page, api):
    last = "Yeni" + digits(5)
    at = page("technicians.py")
    widget(at.text_input, "First name *").set_value("Ui")
    widget(at.text_input, "Last name *").set_value(last)
    click(at, "Add technician")
    assert any(t["last_name"] == last for t in api.get("/technicians"))

    lead = new_order(api)["order"]
    at = page("technicians.py")
    box = widget(at.selectbox, "Technician")
    box.select_index(next(i for i, o in enumerate(box.options) if lead["lead_name"] in o))
    run(at)
    widget(at.toggle, "Active").set_value(False)
    click(at, "Save")
    assert "Reassign" in texts(at.error)


# --- invoices, roles, other screens ----------------------------------------------------------------------
def ready_order(api) -> int:
    d = new_order(api)
    oid = d["order"]["order_id"]
    api.post(f"/orders/{oid}/labor", {"technician_id": d["order"]["lead_technician_id"], "operation_name": "Check",
                                      "operation_category": "Engine", "duration_hours": 1})
    for status in ("In Progress", "Testing", "Ready"):
        api.patch(f"/orders/{oid}/status", {"status": status})
    return oid


def test_accounting_cannot_issue_but_advisor_can(page, api):
    oid = ready_order(api)
    acc = page("invoices.py", "accountant")
    assert not any(b.label == "Issue invoice" for b in acc.button)
    board = page("board.py", "accountant", order=oid)
    assert [b.label for b in board.button] == ["Back to board"]

    adv = page("invoices.py", "advisor")
    adv.button(key=f"issue-{oid}").click()
    run(adv)
    assert api.get(f"/orders/{oid}")["invoice"] is not None


@pytest.mark.parametrize("view,who", [("dashboard.py", "manager"), ("work.py", "manager"), ("work.py", "emre"),
                                      ("board.py", "advisor"), ("invoices.py", "advisor")])
def test_screen_renders_without_error(page, view, who):
    at = page(view, who)
    assert not at.error, texts(at.error)


def test_expired_session_goes_back_to_login(server, sessions):
    at = AppTest.from_file(str(REPO / "client" / "app.py"), default_timeout=30)  # through the login gate
    at.session_state["token"] = "not-a-valid-token"
    at.session_state["user"] = sessions["advisor"]["user"]
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert "token" not in at.session_state
    assert "expired" in texts(at.info)
    assert any(i.label == "Password" for i in at.text_input)
