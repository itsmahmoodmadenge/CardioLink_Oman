import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.security import check_password_strength


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    role: Literal["hospital_admin", "physician", "nurse"]
    full_name: str = Field(min_length=1, max_length=200)
    full_name_ar: str | None = Field(default=None, max_length=200)
    license_number: str | None = Field(default=None, max_length=64)
    preferred_language: Literal["en", "ar"] = "en"
    hospital_id: uuid.UUID | None = Field(
        default=None, description="Required for platform admins; ignored for hospital admins "
                                  "(their own hospital is always used).")

    @field_validator("password")
    @classmethod
    def _strength(cls, v: str) -> str:
        return check_password_strength(v)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: str
    full_name: str
    full_name_ar: str | None
    hospital_id: uuid.UUID | None
    license_number: str | None
    preferred_language: str
    is_active: bool
    mfa_enabled: bool
    is_demo: bool
    created_at: datetime
