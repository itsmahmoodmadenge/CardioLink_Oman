import uuid

from fastapi import Request
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.core import crypto
from app.core.deps import CurrentUser
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.models.clinical import Patient, PatientDoctor
from app.models.enums import Role
from app.models.identity import Hospital, User
from app.modules.audit import service as audit
from app.modules.patients.schemas import (
    AssignDoctorRequest,
    AssignedDoctorOut,
    PatientCreate,
    PatientOut,
    PatientUpdate,
)

NID_CTX = "patients.national_id"
PHONE_CTX = "patients.phone"


def to_out(p: Patient) -> PatientOut:
    nid = crypto.decrypt(p.national_id_enc, context=NID_CTX) if p.national_id_enc else None
    return PatientOut(
        id=p.id, hospital_id=p.hospital_id, mrn=p.mrn, first_name=p.first_name,
        last_name=p.last_name, first_name_ar=p.first_name_ar, last_name_ar=p.last_name_ar,
        date_of_birth=p.date_of_birth, sex=p.sex,
        national_id_masked=crypto.mask(crypto.normalize_identifier(nid)) if nid else None,
        has_phone=p.phone_enc is not None, preferred_language=p.preferred_language,
        is_active=p.is_active, is_demo=p.is_demo,
        doctors=[AssignedDoctorOut.model_validate(d) for d in p.doctors],
        created_at=p.created_at, updated_at=p.updated_at,
    )


def _set_national_id(p: Patient, value: str | None) -> None:
    if value is None:
        p.national_id_enc, p.national_id_bidx = None, None
        return
    norm = crypto.normalize_identifier(value)
    p.national_id_enc = crypto.encrypt(norm, context=NID_CTX)
    p.national_id_bidx = crypto.blind_index(norm, context=NID_CTX)


def _audit(db: Session, action: str, actor: CurrentUser, patient_id: uuid.UUID | None,
           request: Request, **details: object) -> None:
    audit.record(db, action, actor_user_id=actor.id, actor_role=actor.role,
                 hospital_id=actor.hospital_id, resource_type="patient", resource_id=patient_id,
                 request=request, details=dict(details))


def get_scoped(db: Session, actor: CurrentUser, patient_id: uuid.UUID) -> Patient:
    """Fetch a patient only if it belongs to the actor's hospital; otherwise 404."""
    p = db.scalar(select(Patient).options(selectinload(Patient.doctors)).where(
        Patient.id == patient_id, Patient.hospital_id == actor.hospital_scope()))
    if p is None:
        raise NotFound("Patient not found")
    return p


def create_patient(db: Session, data: PatientCreate, actor: CurrentUser,
                   request: Request) -> Patient:
    hospital_id = actor.hospital_scope()
    hospital = db.get(Hospital, hospital_id)
    assert hospital is not None
    if db.scalar(select(Patient.id).where(Patient.hospital_id == hospital_id,
                                          Patient.mrn == data.mrn)):
        raise Conflict("A patient with this MRN already exists in this hospital")
    p = Patient(
        hospital_id=hospital_id, mrn=data.mrn, first_name=data.first_name,
        last_name=data.last_name, first_name_ar=data.first_name_ar,
        last_name_ar=data.last_name_ar, date_of_birth=data.date_of_birth, sex=data.sex,
        preferred_language=data.preferred_language, created_by_id=actor.id,
        is_demo=hospital.is_demo,
    )
    _set_national_id(p, data.national_id)
    if p.national_id_bidx and db.scalar(select(Patient.id).where(
            Patient.hospital_id == hospital_id, Patient.national_id_bidx == p.national_id_bidx)):
        raise Conflict("A patient with this national ID already exists in this hospital")
    if data.phone:
        p.phone_enc = crypto.encrypt(data.phone, context=PHONE_CTX)
    db.add(p)
    db.flush()
    _audit(db, "patient.create", actor, p.id, request)
    db.refresh(p, ["doctors"])
    return p


def search_patients(db: Session, actor: CurrentUser, request: Request, q: str | None,
                    national_id: str | None, limit: int, offset: int,
                    ) -> tuple[list[Patient], int]:
    stmt = select(Patient).where(Patient.hospital_id == actor.hospital_scope())
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Patient.mrn.ilike(like), Patient.first_name.ilike(like),
                              Patient.last_name.ilike(like), Patient.first_name_ar.ilike(like),
                              Patient.last_name_ar.ilike(like)))
    if national_id:
        stmt = stmt.where(Patient.national_id_bidx == crypto.blind_index(
            national_id, context=NID_CTX))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(db.scalars(stmt.options(selectinload(Patient.doctors))
                           .order_by(Patient.last_name, Patient.first_name, Patient.id)
                           .limit(limit).offset(offset)))
    # Audit the search without the query text (it may itself be PHI).
    _audit(db, "patient.search", actor, None, request, result_count=len(rows),
           used_name_query=bool(q), used_national_id=bool(national_id))
    return rows, total


def read_patient(db: Session, actor: CurrentUser, patient_id: uuid.UUID,
                 request: Request) -> Patient:
    p = get_scoped(db, actor, patient_id)
    _audit(db, "patient.read", actor, p.id, request)
    return p


def update_patient(db: Session, actor: CurrentUser, patient_id: uuid.UUID, data: PatientUpdate,
                   request: Request) -> Patient:
    p = get_scoped(db, actor, patient_id)
    changes = data.model_dump(exclude_unset=True)
    if "national_id" in changes:
        _set_national_id(p, changes.pop("national_id"))
        if p.national_id_bidx and db.scalar(select(Patient.id).where(
                Patient.hospital_id == p.hospital_id, Patient.id != p.id,
                Patient.national_id_bidx == p.national_id_bidx)):
            raise Conflict("A patient with this national ID already exists in this hospital")
    if "phone" in changes:
        phone = changes.pop("phone")
        p.phone_enc = crypto.encrypt(phone, context=PHONE_CTX) if phone else None
    for k, v in changes.items():
        setattr(p, k, v)
    fields = sorted(data.model_dump(exclude_unset=True))
    _audit(db, "patient.update", actor, p.id, request, fields=fields)
    db.flush()
    db.refresh(p)
    return p


def assign_doctor(db: Session, actor: CurrentUser, patient_id: uuid.UUID,
                  data: AssignDoctorRequest, request: Request) -> Patient:
    p = get_scoped(db, actor, patient_id)
    physician = db.get(User, data.physician_id)
    if (physician is None or physician.hospital_id != p.hospital_id
            or physician.role != Role.PHYSICIAN or not physician.is_active):
        raise ValidationFailed("physician_id must be an active physician in this hospital")
    if data.is_primary:
        db.execute(update(PatientDoctor).where(PatientDoctor.patient_id == p.id)
                   .values(is_primary=False))
    link = db.scalar(select(PatientDoctor).where(PatientDoctor.patient_id == p.id,
                                                 PatientDoctor.physician_id == physician.id))
    if link is None:
        db.add(PatientDoctor(hospital_id=p.hospital_id, patient_id=p.id,
                             physician_id=physician.id, is_primary=data.is_primary))
    else:
        link.is_primary = data.is_primary
    db.flush()
    _audit(db, "patient.assign_doctor", actor, p.id, request,
           physician_id=str(physician.id), is_primary=data.is_primary)
    db.expire(p, ["doctors"])
    return get_scoped(db, actor, p.id)
