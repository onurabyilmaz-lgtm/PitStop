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
