"""Request bodies. Field limits mirror the column definitions in sql/01_schema_ddl.sql."""
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CustomerType = Literal["Individual", "Fleet"]
FuelType = Literal["Gasoline", "Diesel", "LPG", "Hybrid", "Electric"]
Specialty = Literal["Engine", "Electrical", "Bodywork", "Suspension"]
PartCategory = Literal["Brake", "Filter", "Fluid", "Electrical", "Body"]
OrderType = Literal["Periodic Maintenance", "Repair", "Damage Repair"]
OrderStatus = Literal["Pending", "In Progress", "Testing", "Ready", "Delivered", "Cancelled"]
PaymentMethod = Literal["Cash", "Credit Card", "Bank Transfer"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def normalize_plate(plate: str) -> str:
    """Same normalization as D9 (trg_vehicle_bi): no spaces, upper case."""
    return plate.replace(" ", "").upper()


# --- Customer ---------------------------------------------------------------
class CustomerIn(Strict):
    customer_type: CustomerType = "Individual"
    first_name: str = Field(min_length=1, max_length=50)
    last_name: str = Field(min_length=1, max_length=50)
    company_name: str | None = Field(default=None, max_length=120)
    phone_number: str = Field(min_length=7, max_length=15)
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


class CustomerPatch(Strict):
    customer_type: CustomerType | None = None
    first_name: str | None = Field(default=None, min_length=1, max_length=50)
    last_name: str | None = Field(default=None, min_length=1, max_length=50)
    company_name: str | None = Field(default=None, max_length=120)
    phone_number: str | None = Field(default=None, min_length=7, max_length=15)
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
        if not 1 <= len(v) <= 10:
            raise ValueError("plate must have 1 to 10 characters without spaces")
        return v

    @field_validator("vin_number")
    @classmethod
    def _vin(cls, v: str) -> str:
        return v.upper()


class VehiclePatch(Strict):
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
