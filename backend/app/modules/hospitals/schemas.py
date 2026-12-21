import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class HospitalCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Z0-9_-]+$")
    name_en: str = Field(min_length=2, max_length=200)
    name_ar: str | None = Field(default=None, max_length=200)
    governorate: str | None = Field(default=None, max_length=100)
    timezone: str = "Asia/Muscat"
    is_demo: bool = False


class HospitalUpdate(BaseModel):
    name_en: str | None = Field(default=None, min_length=2, max_length=200)
    name_ar: str | None = Field(default=None, max_length=200)
    governorate: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None


class HospitalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name_en: str
    name_ar: str | None
    governorate: str | None
    country_code: str
    timezone: str
    is_active: bool
    is_demo: bool
    created_at: datetime
