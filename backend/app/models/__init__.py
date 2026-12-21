"""Import every model so Alembic autogenerate and the mapper registry see them."""

from app.models.audit import AuditLog
from app.models.clinical import (
                                 Appointment,
                                 BreakGlassGrant,
                                 Consent,
                                 Patient,
                                 PatientDoctor,
                                 PatientSearchToken,
)
from app.models.devices import Device, DeviceModel, Manufacturer
from app.models.identity import Hospital, User, UserSession
from app.models.reports import (
                                 DeviceEvent,
                                 DeviceMeasurement,
                                 DeviceReport,
                                 IntegrationConnection,
                                 ReportReview,
                                 Transmission,
)

__all__ = [
    "Appointment", "AuditLog", "BreakGlassGrant", "Consent", "Device", "DeviceEvent",
    "DeviceMeasurement",
    "DeviceModel", "DeviceReport", "Hospital", "IntegrationConnection", "Manufacturer",
    "Patient", "PatientDoctor", "PatientSearchToken", "ReportReview", "Transmission", "User",
    "UserSession",
]
