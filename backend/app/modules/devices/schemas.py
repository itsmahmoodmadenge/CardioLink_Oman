import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import DeviceType


class ManufacturerCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Z0-9_]+$")
    name: str = Field(min_length=2, max_length=200)
    integration_note: str | None = None


class ManufacturerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    integration_note: str | None


class DeviceModelCreate(BaseModel):
    manufacturer_id: uuid.UUID
    model_number: str = Field(min_length=1, max_length=64)
    model_name: str = Field(min_length=1, max_length=200)
    device_type: DeviceType
    mri_conditional: bool | None = None
    is_demo: bool = False


class DeviceModelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    manufacturer: ManufacturerOut
    model_number: str
    model_name: str
    device_type: str
    mri_conditional: bool | None
    is_demo: bool


class DeviceCreate(BaseModel):
    device_model_id: uuid.UUID
    serial_number: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9\-]+$")
    patient_id: uuid.UUID | None = None
    implant_date: date | None = None
    lead_position: Literal["RA", "RV", "LV", "OTHER"] | None = None
    implanting_physician_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _dates(self) -> "DeviceCreate":
        if self.implant_date and self.implant_date > date.today():
            raise ValueError("implant_date cannot be in the future")
        if self.patient_id is None and self.implant_date is not None:
            raise ValueError("implant_date requires patient_id")
        return self


class DeviceAssign(BaseModel):
    patient_id: uuid.UUID
    implant_date: date


class DeviceExplant(BaseModel):
    explant_date: date
    status: Literal["explanted", "abandoned", "inactive"] = "explanted"


class DeviceOut(BaseModel):
    id: uuid.UUID
    hospital_id: uuid.UUID
    patient_id: uuid.UUID | None
    device_model: DeviceModelOut
    device_type: str
    is_generator: bool
    serial_number_masked: str
    implant_date: date | None
    explant_date: date | None
    status: str
    lead_position: str | None
    is_demo: bool
    # Phase 2: monitoring connection status is a separate concept from clinical status.
    monitoring_connection_status: Literal["not_configured"] = "not_configured"
    created_at: datetime
