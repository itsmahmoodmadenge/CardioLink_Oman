"""Role-based permission matrix. Single source of truth for authorization rules.

Tenant scoping (which hospital's rows) is enforced separately in each service via
`CurrentUser.hospital_scope()`; a permission here never implies cross-hospital access.
"""

from enum import StrEnum

from app.models.enums import Role


class Perm(StrEnum):
    HOSPITAL_CREATE = "hospital:create"
    HOSPITAL_READ_ALL = "hospital:read_all"
    HOSPITAL_READ_OWN = "hospital:read_own"
    HOSPITAL_UPDATE = "hospital:update"
    USER_CREATE_HOSPITAL_ADMIN = "user:create_hospital_admin"
    USER_CREATE_STAFF = "user:create_staff"
    USER_READ = "user:read"
    USER_DEACTIVATE = "user:deactivate"
    PATIENT_CREATE = "patient:create"
    PATIENT_READ = "patient:read"
    PATIENT_UPDATE = "patient:update"
    PATIENT_MANAGE_CARE_TEAM = "patient:manage_care_team"
    CATALOG_MANAGE = "catalog:manage"
    CATALOG_READ = "catalog:read"
    DEVICE_CREATE = "device:create"
    DEVICE_READ = "device:read"
    DEVICE_UPDATE = "device:update"
    AUDIT_READ_OWN_HOSPITAL = "audit:read_own_hospital"
    BREAK_GLASS_REQUEST = "break_glass:request"
    BREAK_GLASS_REVIEW = "break_glass:review"


ROLE_PERMISSIONS: dict[Role, frozenset[Perm]] = {
    Role.PLATFORM_ADMIN: frozenset({
        Perm.HOSPITAL_CREATE, Perm.HOSPITAL_READ_ALL, Perm.HOSPITAL_UPDATE,
        Perm.USER_CREATE_HOSPITAL_ADMIN, Perm.USER_READ, Perm.USER_DEACTIVATE,
        Perm.CATALOG_MANAGE, Perm.CATALOG_READ,
        # Deliberately NO patient or device permissions.
    }),
    Role.HOSPITAL_ADMIN: frozenset({
        Perm.HOSPITAL_READ_OWN, Perm.USER_CREATE_STAFF, Perm.USER_READ, Perm.USER_DEACTIVATE,
        Perm.PATIENT_CREATE, Perm.PATIENT_READ, Perm.PATIENT_UPDATE, Perm.PATIENT_MANAGE_CARE_TEAM,
        Perm.CATALOG_READ, Perm.DEVICE_CREATE, Perm.DEVICE_READ, Perm.DEVICE_UPDATE,
        Perm.AUDIT_READ_OWN_HOSPITAL, Perm.BREAK_GLASS_REVIEW,
    }),
    Role.PHYSICIAN: frozenset({
        Perm.HOSPITAL_READ_OWN, Perm.USER_READ, Perm.PATIENT_CREATE, Perm.PATIENT_READ,
        Perm.PATIENT_UPDATE, Perm.PATIENT_MANAGE_CARE_TEAM, Perm.CATALOG_READ,
        Perm.DEVICE_CREATE, Perm.DEVICE_READ, Perm.DEVICE_UPDATE, Perm.BREAK_GLASS_REQUEST,
    }),
    Role.NURSE: frozenset({
        Perm.HOSPITAL_READ_OWN, Perm.PATIENT_CREATE, Perm.PATIENT_READ, Perm.PATIENT_UPDATE,
        Perm.CATALOG_READ, Perm.DEVICE_CREATE, Perm.DEVICE_READ, Perm.DEVICE_UPDATE,
    }),
    Role.PATIENT: frozenset(),  # Patient self-service endpoints arrive in Phase 2.
}


def has_perm(role: str, perm: Perm) -> bool:
    try:
        return perm in ROLE_PERMISSIONS[Role(role)]
    except ValueError:
        return False
