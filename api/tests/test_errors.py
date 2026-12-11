import pymysql
import pytest

from app.errors import ApiError, translate


def err(errno, msg):
    cls = pymysql.err.IntegrityError if errno in (1062, 1451, 1452) else pymysql.err.OperationalError
    return cls(errno, msg)


@pytest.mark.parametrize("errno,msg,status,code", [
    (1644, "BR-01: insufficient stock", 409, "BR-01"),
    (1644, "BR-09: technician specialty does not match the operation category", 422, "BR-09"),
    (1644, "D4: invoiced order cannot be cancelled", 409, "D4"),
    (3819, "Check constraint 'chk_orderlabor_discount' is violated.", 422, "BR-08"),
    (3819, "Check constraint 'chk_serviceorder_insurance' is violated.", 422, "BR-10"),
    (3819, "Check constraint 'chk_serviceorder_est_delivery' is violated.", 422, "BR-13"),
    (3819, "Check constraint 'chk_vehicle_vin_length' is violated.", 422, "CHECK"),
    (1062, "Duplicate entry '34ABC123' for key 'vehicle.uq_vehicle_plate'", 409, "DUPLICATE"),
    (1451, "Cannot delete or update a parent row: a foreign key constraint fails", 409, "IN_USE"),
    (1452, "Cannot add or update a child row: a foreign key constraint fails", 404, "NOT_FOUND"),
])
def test_translate(errno, msg, status, code):
    e = translate(err(errno, msg))
    assert isinstance(e, ApiError)
    assert (e.status, e.code) == (status, code)
    assert e.detail == msg


def test_duplicate_names_the_field():
    e = translate(err(1062, "Duplicate entry '34ABC123' for key 'vehicle.uq_vehicle_plate'"))
    assert "plate" in e.message


def test_friendly_message_hides_raw_text():
    e = translate(err(1644, "BR-02: technician already leads 2 active orders"))
    assert e.message == "This technician already leads 2 active orders."
    assert "BR-02:" not in e.message


def test_every_trigger_message_has_a_friendly_text():
    import re
    from app.errors import FRIENDLY
    ddl = (__import__("pathlib").Path(__file__).resolve().parents[2] / "sql" / "01_schema_ddl.sql").read_text("utf-8")
    texts = {m.replace("''", "'") for m in re.findall(r"MESSAGE_TEXT = '((?:[^']|'')*)'", ddl)}
    assert texts, "no trigger messages found"
    assert texts <= set(FRIENDLY), texts - set(FRIENDLY)


def test_every_check_constraint_has_a_code():
    import re
    from app.errors import CHECK_CODES
    ddl = (__import__("pathlib").Path(__file__).resolve().parents[2] / "sql" / "01_schema_ddl.sql").read_text("utf-8")
    names = set(re.findall(r"CONSTRAINT\s+(chk_\w+)\s+CHECK", ddl))
    assert names, "no CHECK constraints found"
    assert names <= set(CHECK_CODES), names - set(CHECK_CODES)


@pytest.mark.parametrize("name,code", [
    ("chk_vehicle_plate", "D14"),
    ("chk_customer_phone", "D15"),
    ("chk_serviceorder_mileage", "D21"),
    ("chk_invoice_tax_rate", "D22"),
    ("chk_invoice_paid_after_issued", "D19"),
])
def test_data_quality_checks_use_decision_code(name, code):
    e = translate(err(3819, f"Check constraint '{name}' is violated."))
    assert (e.status, e.code) == (422, code)
    assert "chk_" not in e.message


def test_plate_normalized_like_trigger():
    from app.schemas import VehicleIn, normalize_plate
    assert normalize_plate(" 34-abc.12 ") == "34ABC12"
    body = {"customer_id": 1, "vin_number": "A" * 17, "brand": "Fiat", "model": "Egea",
            "model_year": 2021, "fuel_type": "Diesel"}
    assert VehicleIn(plate_number="34-ABC-12", **body).plate_number == "34ABC12"
    for bad in ("99ABC12", "00ABC12", "34ABCD12", "34ABC1", "34ŞĞİ12"):
        with pytest.raises(ValueError, match="34ABC123"):
            VehicleIn(plate_number=bad, **body)


def test_formatted_phone_fits_the_schema():
    from app.schemas import CustomerIn, CustomerPatch
    assert CustomerIn(first_name="A", last_name="B", phone_number="+90 (555) 765 43 21",
                      national_id_or_tax_no="12345678901").phone_number == "+90 (555) 765 43 21"
    assert CustomerPatch(phone_number="+90 (555) 765 43 21").phone_number


@pytest.mark.parametrize("errno,msg,status,code", [
    (1048, "Column 'first_name' cannot be null", 422, "VALIDATION"),
    (1264, "Out of range value for column 'intake_mileage' at row 1", 422, "VALIDATION"),
    (1406, "Data too long for column 'plate_number' at row 1", 422, "VALIDATION"),
    (1213, "Deadlock found when trying to get lock; try restarting transaction", 409, "BUSY"),
    (1205, "Lock wait timeout exceeded; try restarting transaction", 409, "BUSY"),
])
def test_translate_input_and_lock_errors(errno, msg, status, code):
    e = translate(err(errno, msg))
    assert (e.status, e.code) == (status, code)


def test_settings_reject_short_jwt_secret(monkeypatch):
    from app import config
    monkeypatch.setenv("JWT_SECRET", "")
    config.get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError):
            config.get_settings()
    finally:
        monkeypatch.undo()
        config.get_settings.cache_clear()


def test_mileage_limit_matches_D21():
    from datetime import date
    from app.schemas import MAX_MILEAGE, OrderIn, OrderPatch
    assert MAX_MILEAGE == 2_000_000
    body = {"vehicle_id": 1, "lead_technician_id": 1, "order_type": "Repair",
            "estimated_delivery_date": date(2026, 12, 8)}
    assert OrderIn(intake_mileage=2_000_000, **body).intake_mileage == 2_000_000
    with pytest.raises(ValueError):
        OrderIn(intake_mileage=2_000_001, **body)
    with pytest.raises(ValueError):
        OrderPatch(intake_mileage=2_000_001)


@pytest.mark.parametrize("msg,code", [
    ("D23: invoice number is assigned by the database", "D23"),
    ("D24: invoice date is earlier than the last issued invoice", "D24"),
])
def test_invoice_numbering_errors(msg, code):
    e = translate(err(1644, msg))
    assert e.code == code and "D2" not in e.message
