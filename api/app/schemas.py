"""Request bodies. Field limits mirror the column definitions in sql/01_schema_ddl.sql."""
import re
from datetime import date
from decimal import Decimal
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

CustomerType = Literal["Individual", "Fleet"]
FuelType = Literal["Gasoline", "Diesel", "LPG", "Hybrid", "Electric"]
Specialty = Literal["Engine", "Electrical", "Bodywork", "Suspension"]
PartCategory = Literal["Brake", "Filter", "Fluid", "Electrical", "Body"]
OrderType = Literal["Periodic Maintenance", "Repair", "Damage Repair"]
OrderStatus = Literal["Pending", "In Progress", "Testing", "Ready", "Delivered", "Cancelled"]
PaymentMethod = Literal["Cash", "Credit Card", "Bank Transfer"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Patch(Strict):
    """PATCH body: omitted fields stay unchanged; an explicit null is allowed only for NULL columns."""
    nullable: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="before")
    @classmethod
    def _no_null_for_required(cls, data):
        if isinstance(data, dict):
            bad = sorted(k for k, v in data.items() if v is None and k not in cls.nullable)
            if bad:
                raise ValueError(f"{', '.join(bad)} cannot be empty")
        return data


MAX_MILEAGE = 2_000_000  # D21: chk_serviceorder_mileage


# Same pattern as chk_vehicle_plate (D14): province 01-81, 1-3 letters, 2-4 digits.
PLATE_PATTERN = re.compile(r"(0[1-9]|[1-7][0-9]|8[01])[A-Z]{1,3}[0-9]{2,4}")


def normalize_plate(plate: str) -> str:
    """Same normalization as D9/D14 (trg_vehicle_bi): keep only letters and digits, upper case."""
    return "".join(ch for ch in plate if ch.isalnum()).upper()


# --- Customer ---------------------------------------------------------------
class CustomerIn(Strict):
    customer_type: CustomerType = "Individual"
    first_name: str = Field(min_length=1, max_length=50)
    last_name: str = Field(min_length=1, max_length=50)
    company_name: str | None = Field(default=None, max_length=120)
    phone_number: str = Field(min_length=7, max_length=20)
    email: str | None = Field(default=None, max_length=100, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    national_id_or_tax_no: str = Field(pattern=r"^\d{10,11}$")

    @field_validator("company_name", "email", mode="before")
    @classmethod
    def _blank_is_null(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @model_validator(mode="after")
    def _fleet_needs_company(self):
        if self.customer_type == "Fleet" and not self.company_name:
            raise ValueError("a fleet customer needs a company name")
        return self


class CustomerPatch(Patch):
    nullable = frozenset({"company_name", "email"})
    customer_type: CustomerType | None = None
    first_name: str | None = Field(default=None, min_length=1, max_length=50)
    last_name: str | None = Field(default=None, min_length=1, max_length=50)
    company_name: str | None = Field(default=None, max_length=120)
    phone_number: str | None = Field(default=None, min_length=7, max_length=20)
    email: str | None = Field(default=None, max_length=100, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    national_id_or_tax_no: str | None = Field(default=None, pattern=r"^\d{10,11}$")

    @field_validator("company_name", "email", mode="before")
    @classmethod
    def _blank_is_null(cls, v):
        return None if isinstance(v, str) and not v.strip() else v


# --- Vehicle ----------------------------------------------------------------
class VehicleIn(Strict):
    customer_id: int
    plate_number: str
    vin_number: str = Field(min_length=17, max_length=17)
    brand: str = Field(min_length=1, max_length=40)
    model: str = Field(min_length=1, max_length=40)
    model_year: int = Field(ge=1980, le=2027)
    fuel_type: FuelType

    @field_validator("plate_number")
    @classmethod
    def _plate(cls, v: str) -> str:
        v = normalize_plate(v)
        if not PLATE_PATTERN.fullmatch(v):
            raise PydanticCustomError(
                "plate_format", "The plate must look like 34ABC123: province 01-81, 1-3 letters, 2-4 digits.")
        return v

    @field_validator("vin_number")
    @classmethod
    def _vin(cls, v: str) -> str:
        return v.upper()


class VehiclePatch(Patch):
    customer_id: int | None = None
    plate_number: str | None = None
    vin_number: str | None = Field(default=None, min_length=17, max_length=17)
    brand: str | None = Field(default=None, min_length=1, max_length=40)
    model: str | None = Field(default=None, min_length=1, max_length=40)
    model_year: int | None = Field(default=None, ge=1980, le=2027)
    fuel_type: FuelType | None = None

    @field_validator("plate_number")
    @classmethod
    def _plate(cls, v: str | None) -> str | None:
        return None if v is None else VehicleIn._plate(v)


# --- Technician -------------------------------------------------------------
class TechnicianIn(Strict):
    first_name: str = Field(min_length=1, max_length=50)
    last_name: str = Field(min_length=1, max_length=50)
    specialty: Specialty
    hourly_rate: Decimal = Field(gt=0, max_digits=8, decimal_places=2)
    hire_date: date
    is_active: bool = True


class TechnicianPatch(Patch):
    first_name: str | None = Field(default=None, min_length=1, max_length=50)
    last_name: str | None = Field(default=None, min_length=1, max_length=50)
    specialty: Specialty | None = None
    hourly_rate: Decimal | None = Field(default=None, gt=0, max_digits=8, decimal_places=2)
    hire_date: date | None = None
    is_active: bool | None = None


# --- Spare part -------------------------------------------------------------
class PartIn(Strict):
    part_code: str = Field(min_length=1, max_length=20)
    part_name: str = Field(min_length=1, max_length=100)
    category: PartCategory
    unit_price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    stock_quantity: int = Field(default=0, ge=0)
    critical_stock_threshold: int = Field(default=5, ge=0)


class PartPatch(Patch):
    """Stock is not editable here: it changes only through stock-in and order lines (BR-05, BR-07)."""
    part_code: str | None = Field(default=None, min_length=1, max_length=20)
    part_name: str | None = Field(default=None, min_length=1, max_length=100)
    category: PartCategory | None = None
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    critical_stock_threshold: int | None = Field(default=None, ge=0)


class StockIn(Strict):
    quantity: int = Field(gt=0, le=100_000)


# --- Service order ----------------------------------------------------------
class OrderIn(Strict):
    vehicle_id: int
    lead_technician_id: int
    order_type: OrderType
    estimated_delivery_date: date
    intake_mileage: int = Field(ge=0, le=MAX_MILEAGE)
    customer_complaint: str | None = None
    insurance_company: str | None = Field(default=None, max_length=80)
    insurance_claim_no: str | None = Field(default=None, max_length=30)

    @field_validator("customer_complaint", "insurance_company", "insurance_claim_no", mode="before")
    @classmethod
    def _blank_is_null(cls, v):
        return None if isinstance(v, str) and not v.strip() else v


class OrderPatch(Patch):
    nullable = frozenset({"customer_complaint", "insurance_company", "insurance_claim_no"})
    estimated_delivery_date: date | None = None
    intake_mileage: int | None = Field(default=None, ge=0, le=MAX_MILEAGE)
    customer_complaint: str | None = None
    insurance_company: str | None = Field(default=None, max_length=80)
    insurance_claim_no: str | None = Field(default=None, max_length=30)

    @field_validator("customer_complaint", "insurance_company", "insurance_claim_no", mode="before")
    @classmethod
    def _blank_is_null(cls, v):
        return None if isinstance(v, str) and not v.strip() else v


class StatusIn(Strict):
    status: OrderStatus


class LeadIn(Strict):
    technician_id: int


# --- Order lines ------------------------------------------------------------
class LaborIn(Strict):
    technician_id: int
    operation_name: str = Field(min_length=1, max_length=100)
    operation_category: Specialty
    duration_hours: Decimal = Field(gt=0, le=24, max_digits=4, decimal_places=2)
    # None -> BR-08 default (10 for Fleet customers, else 0). The 20% cap is the DB CHECK.
    discount_rate: Decimal | None = Field(default=None, ge=0, max_digits=4, decimal_places=2)


class LaborPatch(Patch):
    technician_id: int | None = None
    operation_name: str | None = Field(default=None, min_length=1, max_length=100)
    duration_hours: Decimal | None = Field(default=None, gt=0, le=24, max_digits=4, decimal_places=2)
    discount_rate: Decimal | None = Field(default=None, ge=0, max_digits=4, decimal_places=2)


class PartLineIn(Strict):
    part_id: int
    quantity_used: int = Field(gt=0, le=10_000)


class PartLinePatch(Strict):
    quantity_used: int = Field(gt=0, le=10_000)


# --- Invoice ----------------------------------------------------------------
class PaymentIn(Strict):
    payment_method: PaymentMethod
