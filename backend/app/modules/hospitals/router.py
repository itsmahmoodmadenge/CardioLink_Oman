import uuid

from fastapi import APIRouter, Depends, Request, status

from app.core.db import DbSession
from app.core.deps import CurrentUser, get_current_user, require
from app.core.errors import Forbidden
from app.core.permissions import Perm, has_perm
from app.modules.hospitals import service
from app.modules.hospitals.schemas import HospitalCreate, HospitalOut, HospitalUpdate

router = APIRouter(prefix="/hospitals", tags=["Hospitals"])


def _can_read(user: CurrentUser) -> None:
    if not (has_perm(user.role, Perm.HOSPITAL_READ_ALL)
            or has_perm(user.role, Perm.HOSPITAL_READ_OWN)):
        raise Forbidden()


@router.post("", response_model=HospitalOut, status_code=status.HTTP_201_CREATED)
def create_hospital(body: HospitalCreate, request: Request, db: DbSession,
                    user: CurrentUser = Depends(require(Perm.HOSPITAL_CREATE))) -> HospitalOut:
    return HospitalOut.model_validate(service.create_hospital(db, body, user, request))


@router.get("", response_model=list[HospitalOut])
def list_hospitals(db: DbSession,
                   user: CurrentUser = Depends(get_current_user)) -> list[HospitalOut]:
    """Platform admins see all hospitals; hospital users see only their own."""
    _can_read(user)
    return [HospitalOut.model_validate(h) for h in service.list_hospitals(db, user)]


@router.get("/{hospital_id}", response_model=HospitalOut)
def get_hospital(hospital_id: uuid.UUID, db: DbSession,
                 user: CurrentUser = Depends(get_current_user)) -> HospitalOut:
    _can_read(user)
    return HospitalOut.model_validate(service.get_hospital(db, user, hospital_id))


@router.patch("/{hospital_id}", response_model=HospitalOut)
def update_hospital(hospital_id: uuid.UUID, body: HospitalUpdate, request: Request,
                    db: DbSession,
                    user: CurrentUser = Depends(require(Perm.HOSPITAL_UPDATE))) -> HospitalOut:
    return HospitalOut.model_validate(
        service.update_hospital(db, user, hospital_id, body, request))
