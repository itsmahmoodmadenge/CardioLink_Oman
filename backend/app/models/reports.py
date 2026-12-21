"""Report-related tables. Schema is created in Sprint 1; APIs arrive in Phase 2/3.

Provenance rules (see docs/INTEGRATION.md):
- `source_*` columns hold what the source said, verbatim (codes, units, timestamps).
- `canonical_*` columns are optional, filled only by a documented, reviewed mapping.
- `received_at` is when CardioLink received data; `source_timestamp` is the source's own time.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps, UUIDPk
from app.models.enums import DataSource, IntegrationStatus, ReportStatus, check_in


class IntegrationConnection(UUIDPk, Timestamps, Base):
    __tablename__ = "integration_connections"
    __table_args__ = (
        UniqueConstraint("hospital_id", "manufacturer_id", "source_type",
                         name="uq_integration_connections_scope"),
        CheckConstraint(check_in("status", IntegrationStatus), name="status_valid"),
        CheckConstraint(check_in("source_type", DataSource), name="source_type_valid"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False)
    manufacturer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("manufacturers.id", ondelete="RESTRICT"))
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="pending")
    # Reference to an agreement/document proving authorization; required before 'active'.
    authorization_ref: Mapped[str | None] = mapped_column(String(500))
    # Name of the secret in the secrets manager. Credentials are never stored in the DB.
    credentials_secret_ref: Mapped[str | None] = mapped_column(String(200))
    capabilities: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False,
                                                            server_default=text("'{}'::jsonb"))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class Transmission(UUIDPk, Base):
    __tablename__ = "transmissions"
    __table_args__ = (
        UniqueConstraint("source_type", "source_system", "external_transmission_id",
                         name="uq_transmissions_external"),
        CheckConstraint(check_in("source_type", DataSource), name="source_type_valid"),
        Index("ix_transmissions_device_time", "device_id", "source_timestamp"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False)
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="RESTRICT"))
    integration_connection_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("integration_connections.id", ondelete="SET NULL"))
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    source_system: Mapped[str] = mapped_column(String(100), nullable=False)
    external_transmission_id: Mapped[str | None] = mapped_column(String(200))
    source_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                  server_default=text("now()"))
    payload_sha256: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="received")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class DeviceReport(UUIDPk, Timestamps, Base):
    __tablename__ = "device_reports"
    __table_args__ = (
        # Duplicate protection: vendor report id per manufacturer, and identical content.
        UniqueConstraint("manufacturer_id", "external_report_id",
                         name="uq_device_reports_external"),
        UniqueConstraint("hospital_id", "content_sha256", name="uq_device_reports_content"),
        CheckConstraint(check_in("status", ReportStatus), name="status_valid"),
        CheckConstraint(check_in("source_type", DataSource), name="source_type_valid"),
        Index("ix_device_reports_device_session", "device_id", "session_datetime"),
        Index("ix_device_reports_hospital_status", "hospital_id", "status"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False,
        index=True)
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="RESTRICT"), nullable=False)
    manufacturer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("manufacturers.id", ondelete="RESTRICT"), nullable=False)
    transmission_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transmissions.id", ondelete="SET NULL"))
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    source_system: Mapped[str] = mapped_column(String(100), nullable=False)
    external_report_id: Mapped[str | None] = mapped_column(String(200))
    session_type: Mapped[str | None] = mapped_column(String(48))  # remote / in-clinic / alert
    session_datetime: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                  server_default=text("now()"))
    content_sha256: Mapped[str | None] = mapped_column(String(64))
    document_uri: Mapped[str | None] = mapped_column(String(500))  # object storage key
    document_mime: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="received")
    parser_name: Mapped[str | None] = mapped_column(String(100))
    parser_version: Mapped[str | None] = mapped_column(String(32))
    validated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class DeviceMeasurement(UUIDPk, Base):
    __tablename__ = "device_measurements"
    __table_args__ = (
        Index("ix_device_measurements_device_code_time", "device_id", "canonical_code",
              "measured_at"),
    )

    report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("device_reports.id", ondelete="CASCADE"), nullable=False,
        index=True)
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="RESTRICT"), nullable=False)
    lead_device_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="RESTRICT"))
    # Verbatim source data
    source_code_system: Mapped[str] = mapped_column(String(64), nullable=False)
    source_code: Mapped[str] = mapped_column(String(200), nullable=False)
    source_label: Mapped[str | None] = mapped_column(String(300))
    source_value: Mapped[str] = mapped_column(Text, nullable=False)
    source_unit: Mapped[str | None] = mapped_column(String(32))
    # Canonical mapping (nullable until a reviewed mapping exists)
    canonical_code: Mapped[str | None] = mapped_column(String(200))  # e.g. MDC_IDC_* term
    value_numeric: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    unit_ucum: Mapped[str | None] = mapped_column(String(32))
    mapping_version: Mapped[str | None] = mapped_column(String(32))
    measured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class DeviceEvent(UUIDPk, Base):
    __tablename__ = "device_events"
    __table_args__ = (
        UniqueConstraint("device_id", "source_system", "external_event_id",
                         name="uq_device_events_external"),
        Index("ix_device_events_device_start", "device_id", "started_at"),
    )

    report_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("device_reports.id", ondelete="CASCADE"), index=True)
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="RESTRICT"), nullable=False)
    source_system: Mapped[str] = mapped_column(String(100), nullable=False)
    external_event_id: Mapped[str | None] = mapped_column(String(200))
    source_code_system: Mapped[str] = mapped_column(String(64), nullable=False)
    source_event_type: Mapped[str] = mapped_column(String(200), nullable=False)
    canonical_event_type: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    therapy_delivered: Mapped[bool | None] = mapped_column(Boolean)
    details: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False,
                                                       server_default=text("'{}'::jsonb"))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class ReportReview(UUIDPk, Base):
    __tablename__ = "report_reviews"

    report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("device_reports.id", ondelete="RESTRICT"),
        nullable=False, index=True)
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False)
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    clinical_note_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    patient_summary_en: Mapped[str | None] = mapped_column(Text)
    patient_summary_ar: Mapped[str | None] = mapped_column(Text)
    released_to_patient: Mapped[bool] = mapped_column(Boolean, nullable=False,
                                                      server_default=text("false"))
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=text("now()"))
