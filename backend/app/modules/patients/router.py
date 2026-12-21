import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request, status

from app.core.db import DbSession
from app.core.deps import CurrentUser, require
from app.core.permissions import Perm
from app.modules.devices.schemas import DeviceOut
from app.modules.devices.service import list_devices
from app.modules.devices.service import to_out as device_out
from app.modules.patients import service
from app.modules.patients.schemas import (
    CareTeamAssignRequest,
    PatientCreate,
    PatientOut,
    PatientPage,
    PatientUpdate,
)

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.post("", response_model=PatientOut, status_code=status.HTTP_201_CREATED)
def register_patient(body: PatientCreate, request: Request, db: DbSession,
                     user: CurrentUser = Depends(require(Perm.PATIENT_CREATE))) -> PatientOut:
    """Register a patient in the caller's hospital. National ID is encrypted at rest."""
    return service.to_out(service.create_patient(db, body, user, request))


@router.get("", response_model=PatientPage)
def search_patients(request: Request, db: DbSession,
                    user: CurrentUser = Depends(require(Perm.PATIENT_READ)),
                    q: str | None = Query(None, min_length=1, max_length=100,
                                          description="Partial MRN, or whole name words (EN/AR); "
                                                      "every word must match"),
                    national_id: str | None = Query(None, max_length=20,
                                                    description="Exact match"),
                    date_of_birth: date | None = Query(None, description="Exact match"),
                    limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
                    ) -> PatientPage:
    rows, total = service.search_patients(db, user, request, q, national_id,
                                          date_of_birth, limit, offset)
    return PatientPage(items=[service.to_out(p) for p in rows], total=total, limit=limit,
                       offset=offset)


@router.get("/{patient_id}", response_model=PatientOut)
def get_patient(patient_id: uuid.UUID, request: Request, db: DbSession,
                user: CurrentUser = Depends(require(Perm.PATIENT_READ))) -> PatientOut:
    return service.to_out(service.read_patient(db, user, patient_id, request))


@router.patch("/{patient_id}", response_model=PatientOut)
def update_patient(patient_id: uuid.UUID, body: PatientUpdate, request: Request,
                   db: DbSession,
                   user: CurrentUser = Depends(require(Perm.PATIENT_UPDATE))) -> PatientOut:
    return service.to_out(service.update_patient(db, user, patient_id, body, request))


@router.post("/{patient_id}/care-team", response_model=PatientOut)
def assign_care_team(patient_id: uuid.UUID, body: CareTeamAssignRequest, request: Request,
                     db: DbSession,
                     user: CurrentUser = Depends(require(Perm.PATIENT_MANAGE_CARE_TEAM)),
                     ) -> PatientOut:
    """Add a physician or nurse to the care team. Only care-team members (and hospital
    admins) can see the patient."""
    return service.to_out(service.assign_care_team(db, user, patient_id, body, request))


@router.delete("/{patient_id}/care-team/{staff_user_id}", response_model=PatientOut)
def remove_care_team_member(patient_id: uuid.UUID, staff_user_id: uuid.UUID, request: Request,
                            db: DbSession,
                            user: CurrentUser = Depends(require(Perm.PATIENT_MANAGE_CARE_TEAM)),
                            ) -> PatientOut:
    return service.to_out(
        service.remove_care_team_member(db, user, patient_id, staff_user_id, request))


@router.get("/{patient_id}/devices", response_model=list[DeviceOut])
def patient_devices(patient_id: uuid.UUID, request: Request, db: DbSession,
                    user: CurrentUser = Depends(require(Perm.DEVICE_READ))) -> list[DeviceOut]:
    service.get_scoped(db, user, patient_id)
    return [device_out(d) for d in list_devices(db, user, request, patient_id=patient_id)]
