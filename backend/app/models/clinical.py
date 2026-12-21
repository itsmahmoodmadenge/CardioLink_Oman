import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Timestamps, UUIDPk
from app.models.enums import AppointmentStatus, ConsentStatus, ConsentType, Sex, check_in


class Patient(UUIDPk, Timestamps, Base):
    """Patient registry entry.

    Names and date of birth are encrypted (D-06). Search uses keyed blind indexes:
    `dob_bidx` for exact DOB and `PatientSearchToken` rows for whole-word name matches.
    """

    __tablename__ = "patients"
    __table_args__ = (
        UniqueConstraint("hospital_id", "mrn", name="uq_patients_hospital_mrn"),
        UniqueConstraint("hospital_id", "national_id_bidx", name="uq_patients_hospital_nid"),
        CheckConstraint(check_in("sex", Sex), name="sex_valid"),
        Index("ix_patients_hospital_dob_bidx", "hospital_id", "dob_bidx"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False,
        index=True)
    mrn: Mapped[str] = mapped_column(String(64), nullable=False)
    first_name_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    last_name_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    first_name_ar_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    last_name_ar_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    date_of_birth_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    dob_bidx: Mapped[str] = mapped_column(String(64), nullable=False)
    sex: Mapped[str] = mapped_column(String(16), nullable=False)
    # Encrypted (AES-GCM) + keyed blind index for exact-match search/uniqueness.
    national_id_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    national_id_bidx: Mapped[str | None] = mapped_column(String(64), index=True)
    phone_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    preferred_language: Mapped[str] = mapped_column(String(5), nullable=False,
                                                    server_default="ar")
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))

    doctors: Mapped[list["PatientDoctor"]] = relationship(back_populates="patient")


class PatientSearchToken(Base):
    """Keyed blind index of each normalised name word (EN and AR) for whole-word search."""

    __tablename__ = "patient_search_tokens"
    __table_args__ = (
        Index("ix_patient_search_tokens_lookup", "hospital_id", "token_bidx"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), primary_key=True)
    token_bidx: Mapped[str] = mapped_column(String(64), primary_key=True)
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False)


class PatientDoctor(UUIDPk, Base):
    """Care-team assignment (D-08). Physicians and nurses only see patients assigned here.

    Table name kept from the original brief; it now holds nurses as well as physicians.
    """

    __tablename__ = "patient_doctors"
    __table_args__ = (
        UniqueConstraint("patient_id", "staff_user_id", name="uq_patient_doctors_pair"),
        CheckConstraint("care_role IN ('physician', 'nurse')", name="care_role_valid"),
        CheckConstraint("NOT is_primary OR care_role = 'physician'", name="primary_is_physician"),
        # At most one primary physician per patient.
        Index("uq_patient_doctors_primary", "patient_id", unique=True,
              postgresql_where=text("is_primary")),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False,
        index=True)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    staff_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False,
        index=True)
    care_role: Mapped[str] = mapped_column(String(16), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False,
                                             server_default=text("false"))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                  server_default=text("now()"))
    assigned_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))

    patient: Mapped[Patient] = relationship(back_populates="doctors")


class Consent(UUIDPk, Timestamps, Base):
    __tablename__ = "consents"
    __table_args__ = (
        CheckConstraint(check_in("consent_type", ConsentType), name="type_valid"),
        CheckConstraint(check_in("status", ConsentStatus), name="status_valid"),
        Index("ix_consents_patient_type", "patient_id", "consent_type"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    consent_type: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    language: Mapped[str] = mapped_column(String(5), nullable=False)
    granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recorded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    evidence_ref: Mapped[str | None] = mapped_column(String(500))


class Appointment(UUIDPk, Timestamps, Base):
    __tablename__ = "appointments"
    __table_args__ = (
        CheckConstraint(check_in("status", AppointmentStatus), name="status_valid"),
        Index("ix_appointments_hospital_time", "hospital_id", "scheduled_at"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False,
        index=True)
    physician_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(nullable=False, server_default="30")
    appointment_type: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="scheduled")
    notes_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    location: Mapped[str | None] = mapped_column(Text)


class BreakGlassGrant(UUIDPk, Base):
    """Time-limited emergency access to a patient outside the clinician's care team (D-15).

    Every grant is audited and stays in the hospital admin's review queue until reviewed.
    The free-text reason may contain clinical detail, so it is encrypted.
    """

    __tablename__ = "break_glass_grants"
    __table_args__ = (
        CheckConstraint("reason_category IN ('emergency', 'urgent_care', 'covering_colleague', "
                        "'other')", name="reason_category_valid"),
        CheckConstraint("review_outcome IS NULL OR review_outcome IN "
                        "('appropriate', 'inappropriate')", name="review_outcome_valid"),
        CheckConstraint("expires_at > granted_at", name="expires_after_granted"),
        Index("ix_break_glass_grants_user_patient", "user_id", "patient_id", "expires_at"),
        Index("ix_break_glass_grants_review_queue", "hospital_id",
              postgresql_where=text("reviewed_at IS NULL")),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    reason_category: Mapped[str] = mapped_column(String(32), nullable=False)
    reason_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    review_outcome: Mapped[str | None] = mapped_column(String(16))
    review_note_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
