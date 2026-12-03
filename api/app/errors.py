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
}

# Rules that describe invalid input rather than a conflict with stored data.
UNPROCESSABLE_CODES = {"BR-09"}

CHECK_CODES = {
    "chk_orderlabor_discount": ("BR-08", "The discount cannot be more than 20%."),
    "chk_serviceorder_insurance": ("BR-10", "Damage Repair needs the insurance company and claim number."),
    "chk_serviceorder_est_delivery": ("BR-13", "The estimated delivery date cannot be before the check-in date."),
    "chk_sparepart_stock": ("BR-01", "Not enough stock for this part."),
    "chk_customer_fleet_company": ("CHECK", "A fleet customer needs a company name."),
    "chk_vehicle_vin_length": ("CHECK", "The VIN must have exactly 17 characters."),
    "chk_vehicle_model_year": ("CHECK", "The model year must be between 1980 and 2027."),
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
