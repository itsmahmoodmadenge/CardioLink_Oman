import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import Sex

ID_PATTERN = r"^[A-Za-z0-9 \-]{4,20}$"


def _validate_dob(v: date | None) -> date | None:
    if v is None:
        return v
    today = date.today()
    if v > today:
        raise ValueError("date_of_birth cannot be in the future")
    if v.year < today.year - 130:
        raise ValueError("date_of_birth is implausible")
    return v


class PatientCreate(BaseModel):
    mrn: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9\-/]+$")
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    first_name_ar: str | None = Field(default=None, max_length=100)
    last_name_ar: str | None = Field(default=None, max_length=100)
    date_of_birth: date
    sex: Sex
    national_id: str | None = Field(default=None, pattern=ID_PATTERN)
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9 ]{6,20}$")
    preferred_language: Literal["en", "ar"] = "ar"

    _dob = field_validator("date_of_birth")(_validate_dob)


class PatientUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    first_name_ar: str | None = Field(default=None, max_length=100)
    last_name_ar: str | None = Field(default=None, max_length=100)
    date_of_birth: date | None = None
    sex: Sex | None = None
    national_id: str | None = Field(default=None, pattern=ID_PATTERN)
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9 ]{6,20}$")
    preferred_language: Literal["en", "ar"] | None = None
    is_active: bool | None = None

    _dob = field_validator("date_of_birth")(_validate_dob)


class AssignedDoctorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    physician_id: uuid.UUID
    is_primary: bool
    assigned_at: datetime


class PatientOut(BaseModel):
    id: uuid.UUID
    hospital_id: uuid.UUID
    mrn: str
    first_name: str
    last_name: str
    first_name_ar: str | None
    last_name_ar: str | None
    date_of_birth: date
    sex: str
    national_id_masked: str | None
    has_phone: bool
    preferred_language: str
    is_active: bool
    is_demo: bool
    doctors: list[AssignedDoctorOut]
    created_at: datetime
    updated_at: datetime


class PatientPage(BaseModel):
    items: list[PatientOut]
    total: int
    limit: int
    offset: int


class AssignDoctorRequest(BaseModel):
    physician_id: uuid.UUID
    is_primary: bool = False
