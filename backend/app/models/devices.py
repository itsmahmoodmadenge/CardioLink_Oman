import uuid
from datetime import date

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Timestamps, UUIDPk
from app.models.enums import DeviceStatus, DeviceType, check_in


class Manufacturer(UUIDPk, Timestamps, Base):
    __tablename__ = "manufacturers"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    # Mirrors integration readiness for display only; truth lives in integration_connections.
    integration_note: Mapped[str | None] = mapped_column(Text)


class DeviceModel(UUIDPk, Timestamps, Base):
    __tablename__ = "device_models"
    __table_args__ = (
        UniqueConstraint("manufacturer_id", "model_number", name="uq_device_models_mfr_model"),
        CheckConstraint(check_in("device_type", DeviceType), name="device_type_valid"),
    )

    manufacturer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("manufacturers.id", ondelete="RESTRICT"), nullable=False,
        index=True)
    model_number: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(200), nullable=False)
    device_type: Mapped[str] = mapped_column(String(16), nullable=False)
    mri_conditional: Mapped[bool | None] = mapped_column(Boolean)
    attributes: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False,
                                                          server_default=text("'{}'::jsonb"))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))

    manufacturer: Mapped[Manufacturer] = relationship()


class Device(UUIDPk, Timestamps, Base):
    __tablename__ = "devices"
    __table_args__ = (
        UniqueConstraint("manufacturer_id", "serial_number_bidx",
                         name="uq_devices_mfr_serial"),
        CheckConstraint(check_in("status", DeviceStatus), name="status_valid"),
        CheckConstraint("explant_date IS NULL OR implant_date IS NULL OR "
                        "explant_date >= implant_date", name="explant_after_implant"),
        # At most one ACTIVE generator per patient (leads are excluded).
        Index("uq_devices_one_active_generator", "patient_id", unique=True,
              postgresql_where=text("status = 'active' AND is_generator")),
        Index("ix_devices_hospital_patient", "hospital_id", "patient_id"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False)
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="RESTRICT"))
    device_model_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("device_models.id", ondelete="RESTRICT"), nullable=False)
    # Denormalised from the model so the serial uniqueness constraint can be per manufacturer.
    manufacturer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("manufacturers.id", ondelete="RESTRICT"), nullable=False)
    is_generator: Mapped[bool] = mapped_column(Boolean, nullable=False)
    serial_number_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    serial_number_bidx: Mapped[str] = mapped_column(String(64), nullable=False)
    serial_number_last4: Mapped[str] = mapped_column(String(4), nullable=False)
    implant_date: Mapped[date | None] = mapped_column(Date)
    explant_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="active")
    lead_position: Mapped[str | None] = mapped_column(String(32))  # RA / RV / LV (leads only)
    implanting_physician_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))

    device_model: Mapped[DeviceModel] = relationship()
