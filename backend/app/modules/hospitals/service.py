import uuid

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser
from app.core.errors import Conflict, NotFound
from app.models.identity import Hospital
from app.modules.audit import service as audit
from app.modules.hospitals.schemas import HospitalCreate, HospitalUpdate


def create_hospital(db: Session, data: HospitalCreate, actor: CurrentUser,
                    request: Request) -> Hospital:
    if db.scalar(select(Hospital.id).where(Hospital.code == data.code)):
        raise Conflict("Hospital code already exists")
    hospital = Hospital(**data.model_dump())
    db.add(hospital)
    db.flush()
    audit.record(db, "hospital.create", actor_user_id=actor.id, actor_role=actor.role,
                 hospital_id=hospital.id, resource_type="hospital", resource_id=hospital.id,
                 request=request)
    return hospital


def list_hospitals(db: Session, actor: CurrentUser) -> list[Hospital]:
    stmt = select(Hospital).order_by(Hospital.code)
    if not actor.is_platform_admin:
        stmt = stmt.where(Hospital.id == actor.hospital_scope())
    return list(db.scalars(stmt))


def get_hospital(db: Session, actor: CurrentUser, hospital_id: uuid.UUID) -> Hospital:
    if not actor.is_platform_admin and hospital_id != actor.hospital_id:
        raise NotFound("Hospital not found")
    hospital = db.get(Hospital, hospital_id)
    if hospital is None:
        raise NotFound("Hospital not found")
    return hospital


def update_hospital(db: Session, actor: CurrentUser, hospital_id: uuid.UUID,
                    data: HospitalUpdate, request: Request) -> Hospital:
    hospital = get_hospital(db, actor, hospital_id)
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(hospital, k, v)
    audit.record(db, "hospital.update", actor_user_id=actor.id, actor_role=actor.role,
                 hospital_id=hospital.id, resource_type="hospital", resource_id=hospital.id,
                 request=request, details={"fields": sorted(changes)})
    return hospital
