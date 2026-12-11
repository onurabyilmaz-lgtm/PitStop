"""Translate MySQL errors into HTTP answers with a readable message.

The database is the final judge of every business rule. Its triggers raise
SIGNAL SQLSTATE '45000' with a message that starts with the rule code
(BR-xx / Dx). The API answers 409 when a request conflicts with existing data
and 422 when the input itself is invalid (Lab 2, section 4.4).
"""
import re

import pymysql
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, detail: str = ""):
        super().__init__(message)
        self.status, self.code, self.message, self.detail = status, code, message, detail


# Every MESSAGE_TEXT in sql/01_schema_ddl.sql -> sentence shown to staff.
FRIENDLY: dict[str, str] = {
    "BR-01: insufficient stock": "Not enough stock for this part.",
    "BR-02: technician already leads 2 active orders": "This technician already leads 2 active orders.",
    "BR-03: new orders must start as Pending": "A new order must start as Pending.",
    "BR-03: a new order cannot have a delivery time": "A new order cannot have a delivery time.",
    "BR-03: vehicle and check-in time are immutable": "The vehicle and check-in time of an order cannot be changed.",
    "BR-03: closed orders cannot be changed": "Delivered or cancelled orders cannot be changed.",
    "BR-03: invalid status transition": "This status change is not allowed.",
    "BR-03: order must be invoiced and paid before delivery": "The order must be invoiced and paid before delivery.",
    "BR-03: invoice only for Ready orders": "An invoice can only be issued when the order is Ready.",
    "BR-04: intake mileage is lower than the last recorded mileage": "Mileage cannot be lower than the last recorded mileage.",
    "BR-06: order has no lines": "The order has no labor or part lines to invoice.",
    "BR-09: technician specialty does not match the operation category": "The technician's specialty does not match this operation.",
    "BR-11: lines of an invoiced, delivered or cancelled order are locked": "Lines are locked once an order is invoiced, delivered or cancelled.",
    "BR-11: line cannot be moved to another order": "A line cannot be moved to another order.",
    "BR-11: change the part by deleting and re-adding the line": "To change the part, remove the line and add it again.",
    "BR-14: vehicle already has an active order": "Vehicle already has an active order.",
    "D1: orders cannot be deleted, set status to Cancelled": "Orders cannot be deleted; cancel them instead.",
    "D4: invoiced order cannot be cancelled": "An invoiced order cannot be cancelled.",
    "D6: reassign the technician's active orders first": "Reassign this technician's active orders first.",
    "D6: an inactive technician cannot lead an order": "An inactive technician cannot lead an order.",
    "D6: an inactive technician cannot be assigned labor": "An inactive technician cannot be assigned labor.",
    "D10: a paid invoice must record the payment method": "A paid invoice must record the payment method.",
    "D10: invoice header is immutable": "An issued invoice cannot be changed.",
    "D10: paid invoice cannot revert": "A paid invoice cannot be set back to pending.",
    "D10: invoices cannot be deleted": "Invoices cannot be deleted.",
    "D20: check-in time cannot be in the future": "The check-in time cannot be in the future.",
    "D20: invoice date cannot be in the future": "The invoice date cannot be in the future.",
    "D23: invoice number is assigned by the database": "The invoice number is assigned automatically; do not send one.",
    "D23: invoice numbers of this year are used up": "No invoice numbers are left for this year.",
    "D24: invoice date is earlier than the last issued invoice":
        "The invoice date cannot be earlier than the last issued invoice.",
}

# Rules that describe invalid input rather than a conflict with stored data.
UNPROCESSABLE_CODES = {"BR-09", "D23"}

# Every CHECK constraint in sql/01_schema_ddl.sql -> (rule code, sentence shown to staff).
# The code is the decision in docs/DEVIATIONS.md; "CHECK" where the report itself defines the rule.
CHECK_CODES = {
    # Customer
    "chk_customer_fleet_company": ("CHECK", "A fleet customer needs a company name."),
    "chk_customer_first_name": ("D13", "The first name cannot be blank."),
    "chk_customer_last_name": ("D13", "The last name cannot be blank."),
    "chk_customer_company_name": ("D13", "The company name cannot be blank; leave it empty instead."),
    "chk_customer_phone": ("D15", "The phone number must have 10 digits after the leading 0, e.g. 0555 123 45 67."),
    "chk_customer_national_id": ("D16", "The ID number must have 11 digits (TCKN) or the tax number 10 digits (VKN)."),
    "chk_customer_email": ("D17", "The e-mail must look like name@example.com."),
    # Technician
    "chk_technician_hourly_rate": ("CHECK", "The hourly rate must be more than 0."),
    "chk_technician_first_name": ("D13", "The first name cannot be blank."),
    "chk_technician_last_name": ("D13", "The last name cannot be blank."),
    # Spare part
    "chk_sparepart_unit_price": ("CHECK", "The unit price cannot be negative."),
    "chk_sparepart_stock": ("BR-01", "Not enough stock for this part."),
    "chk_sparepart_threshold": ("CHECK", "The critical stock level cannot be negative."),
    "chk_sparepart_part_name": ("D13", "The part name cannot be blank."),
    # Vehicle
    "chk_vehicle_vin_length": ("CHECK", "The VIN must have exactly 17 characters."),
    "chk_vehicle_vin_format": ("D18", "The VIN must have 17 capital letters A-Z or digits."),
    "chk_vehicle_plate": ("D14", "The plate must look like 34ABC123: province 01-81, 1-3 letters, 2-4 digits."),
    "chk_vehicle_brand": ("D13", "The brand cannot be blank."),
    "chk_vehicle_model": ("D13", "The model cannot be blank."),
    "chk_vehicle_model_year": ("D11", "The model year must be between 1980 and 2027."),
    # Service order
    "chk_serviceorder_est_delivery": (
        "BR-13", "The estimated delivery date must be between the check-in date and 365 days after it."),
    "chk_serviceorder_mileage": ("D21", "The mileage must be between 0 and 2,000,000 km."),
    "chk_serviceorder_insurance": (
        "BR-10", "Damage Repair needs the insurance company and claim number, and neither can be blank."),
    "chk_serviceorder_delivered_at": ("CHECK", "A delivered order must record the delivery time."),
    "chk_serviceorder_delivered_after_checkin": ("D19", "The delivery time cannot be before the check-in time."),
    # Order lines
    "chk_orderlabor_duration": ("CHECK", "The labor time must be more than 0 and at most 24 hours."),
    "chk_orderlabor_hourly_rate": ("CHECK", "The applied hourly rate must be more than 0."),
    "chk_orderlabor_discount": ("BR-08", "The discount cannot be more than 20%."),
    "chk_orderpartusage_quantity": ("CHECK", "The quantity must be more than 0."),
    "chk_orderpartusage_price": ("CHECK", "The sold price cannot be negative."),
    # Invoice
    "chk_invoice_tax_rate": ("D22", "The VAT rate must be 0, 1, 10 or 20%."),
    "chk_invoice_paid_details": ("D10", "A paid invoice must record the payment time and method."),
    "chk_invoice_paid_after_issued": ("D19", "The payment time cannot be before the invoice date."),
    # Invoice sequence
    "chk_invoicesequence_last_no": ("D23", "The invoice number counter cannot be negative."),
}

DUPLICATE_FIELDS = {
    "uq_customer_phone": "phone number",
    "uq_customer_email": "e-mail",
    "uq_customer_national_id": "tax / ID number",
    "uq_vehicle_plate": "plate",
    "uq_vehicle_vin": "VIN",
    "uq_sparepart_code": "part code",
    "uq_invoice_order": "invoice for this order",
    "uq_invoice_number": "invoice number",
    "uq_orderpartusage_order_part": "part on this order",
}


def translate(exc: pymysql.MySQLError) -> ApiError:
    errno = exc.args[0] if exc.args else 0
    msg = str(exc.args[1]) if len(exc.args) > 1 else str(exc)

    if errno == 1644:  # SIGNAL from a trigger
        code = msg.split(":", 1)[0].strip()
        text = FRIENDLY.get(msg, msg.split(":", 1)[-1].strip().capitalize())
        return ApiError(422 if code in UNPROCESSABLE_CODES else 409, code, text, msg)
    if errno == 3819:
        m = re.search(r"'([^']+)'", msg)
        code, text = CHECK_CODES.get(m.group(1) if m else "", ("CHECK", "A value is outside its allowed range."))
        return ApiError(422, code, text, msg)
    if errno == 1062:
        m = re.search(r"for key '(?:[^.']+\.)?([^']+)'", msg)
        field = DUPLICATE_FIELDS.get(m.group(1) if m else "", "value")
        return ApiError(409, "DUPLICATE", f"This {field} is already registered.", msg)
    if errno in (1048, 1264, 1406):  # NULL into NOT NULL, number out of range, text too long
        m = re.search(r"column '([^']+)'", msg)
        field = m.group(1).replace("_", " ") if m else "a field"
        return ApiError(422, "VALIDATION", f"The value for {field} is missing or out of range.", msg)
    if errno in (1205, 1213):  # lock wait timeout, deadlock: the transaction was rolled back
        return ApiError(409, "BUSY", "Someone else was changing the same record. Please try again.", msg)
    if errno == 1451:
        return ApiError(409, "IN_USE", "This record is still in use and cannot be removed.", msg)
    if errno == 1452:
        return ApiError(404, "NOT_FOUND", "A referenced record does not exist.", msg)
    return ApiError(500, "DB_ERROR", "The database could not complete the request.", msg)


def _body(e: ApiError) -> dict:
    return {"code": e.code, "message": e.message, "detail": e.detail}


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, e: ApiError):
        return JSONResponse(_body(e), status_code=e.status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(p) for p in first.get("loc", ()) if p not in ("body", "query", "path"))
        text = f"{field}: {first.get('msg', 'invalid value')}" if field else first.get("msg", "Invalid input.")
        return JSONResponse({"code": "VALIDATION", "message": text, "detail": str(exc.errors())}, status_code=422)

    @app.exception_handler(pymysql.MySQLError)
    async def _mysql_error(_: Request, exc: pymysql.MySQLError):
        e = translate(exc)
        return JSONResponse(_body(e), status_code=e.status)
