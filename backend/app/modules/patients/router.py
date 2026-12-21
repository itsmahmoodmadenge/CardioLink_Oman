import uuid

from fastapi import APIRouter, Depends, Query, Request, status

from app.core.db import DbSession
from app.core.deps import CurrentUser, require
from app.core.permissions import Perm
from app.modules.devices.schemas import DeviceOut
from app.modules.devices.service import list_devices
from app.modules.devices.service import to_out as device_out
from app.modules.patients import service
from app.modules.patients.schemas import (
    AssignDoctorRequest,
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
                                          description="MRN or name (EN/AR), partial match"),
                    national_id: str | None = Query(None, max_length=20,
                                                    description="Exact match"),
                    limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
                    ) -> PatientPage:
    rows, total = service.search_patients(db, user, request, q, national_id, limit, offset)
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


@router.post("/{patient_id}/doctors", response_model=PatientOut)
def assign_doctor(patient_id: uuid.UUID, body: AssignDoctorRequest, request: Request,
                  db: DbSession,
                  user: CurrentUser = Depends(require(Perm.PATIENT_ASSIGN_DOCTOR)),
                  ) -> PatientOut:
    return service.to_out(service.assign_doctor(db, user, patient_id, body, request))


@router.get("/{patient_id}/devices", response_model=list[DeviceOut])
def patient_devices(patient_id: uuid.UUID, request: Request, db: DbSession,
                    user: CurrentUser = Depends(require(Perm.DEVICE_READ))) -> list[DeviceOut]:
    service.get_scoped(db, user, patient_id)
    return [device_out(d) for d in list_devices(db, user, request, patient_id=patient_id)]
