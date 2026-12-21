import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ReasonCategory = Literal["emergency", "urgent_care", "covering_colleague", "other"]


class BreakGlassRequest(BaseModel):
    """Identify the patient by id or by exact MRN (staff may not be able to search for them)."""

    patient_id: uuid.UUID | None = None
    mrn: str | None = Field(default=None, min_length=1, max_length=64)
    reason_category: ReasonCategory
    reason: str = Field(min_length=1, max_length=2000,
                        description="Why access is needed now. Reviewed by a hospital admin.")
    duration_minutes: int = Field(default=240, ge=15, le=240)

    @model_validator(mode="after")
    def _one_identifier(self) -> "BreakGlassRequest":
        if (self.patient_id is None) == (self.mrn is None):
            raise ValueError("Provide exactly one of patient_id or mrn")
        return self


class BreakGlassReview(BaseModel):
    outcome: Literal["appropriate", "inappropriate"]
    note: str | None = Field(default=None, max_length=2000)


class BreakGlassGrantOut(BaseModel):
    id: uuid.UUID
    hospital_id: uuid.UUID
    patient_id: uuid.UUID
    user_id: uuid.UUID
    reason_category: str
    reason: str
    granted_at: datetime
    expires_at: datetime
    ended_at: datetime | None
    is_active: bool
    reviewed_at: datetime | None
    reviewed_by_id: uuid.UUID | None
    review_outcome: str | None
    review_note: str | None
