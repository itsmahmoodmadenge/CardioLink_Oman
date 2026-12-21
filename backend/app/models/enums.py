"""Enumerations. Stored as VARCHAR + CHECK constraint (see ADR-0004)."""

from enum import StrEnum


class Role(StrEnum):
    PLATFORM_ADMIN = "platform_admin"
    HOSPITAL_ADMIN = "hospital_admin"
    PHYSICIAN = "physician"
    NURSE = "nurse"
    PATIENT = "patient"


CLINICAL_ROLES = {Role.HOSPITAL_ADMIN, Role.PHYSICIAN, Role.NURSE, Role.PLATFORM_ADMIN}


class Sex(StrEnum):
    FEMALE = "female"
    MALE = "male"
    UNKNOWN = "unknown"


class DeviceType(StrEnum):
    CRT_D = "CRT-D"
    CRT_P = "CRT-P"
    ICD = "ICD"
    PACEMAKER = "PACEMAKER"
    LEAD = "LEAD"


GENERATOR_TYPES = {DeviceType.CRT_D, DeviceType.CRT_P, DeviceType.ICD, DeviceType.PACEMAKER}


class DeviceStatus(StrEnum):
    ACTIVE = "active"
    EXPLANTED = "explanted"
    ABANDONED = "abandoned"  # leads left in situ
    INACTIVE = "inactive"


class IntegrationStatus(StrEnum):
    """An integration is never 'active' without an authorized, tested official interface."""

    PENDING = "pending"
    MOCK = "mock"
    AUTHORIZED_TESTING = "authorized_testing"
    ACTIVE = "active"
    SUSPENDED = "suspended"


class DataSource(StrEnum):
    MANUAL_PDF = "manual_pdf"
    CSV_IMPORT = "csv_import"
    JSON_IMPORT = "json_import"
    VENDOR_API = "vendor_api"
    HL7_IDCO = "hl7_idco"
    FHIR = "fhir"
    SYNTHETIC = "synthetic"


class ReportStatus(StrEnum):
    RECEIVED = "received"
    NEEDS_VALIDATION = "needs_validation"
    PENDING_REVIEW = "pending_review"
    IN_REVIEW = "in_review"
    REVIEWED = "reviewed"
    RELEASED_TO_PATIENT = "released_to_patient"
    REJECTED = "rejected"


class ConsentType(StrEnum):
    REMOTE_MONITORING = "remote_monitoring"
    DATA_PROCESSING = "data_processing"
    MOBILE_APP_ACCESS = "mobile_app_access"
    CROSS_HOSPITAL_SHARING = "cross_hospital_sharing"
    RESEARCH_DEIDENTIFIED = "research_deidentified"


class ConsentStatus(StrEnum):
    GRANTED = "granted"
    WITHDRAWN = "withdrawn"
    EXPIRED = "expired"


class AppointmentStatus(StrEnum):
    SCHEDULED = "scheduled"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


def check_in(column: str, enum: type[StrEnum]) -> str:
    values = ", ".join(f"'{e.value}'" for e in enum)
    return f"{column} IN ({values})"
