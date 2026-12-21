"""Patient registry.

Access rules (D-08): hospital admins see every patient in their hospital; physicians and
nurses see only patients on whose care team they are (`patient_doctors`). Anything else
is reported as 404. Names and DOB are encrypted (D-06); search uses blind indexes.
"""

import uuid
from datetime import date

from fastapi import Request
from sqlalchemy import ColumnElement, and_, delete, func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.core import crypto
from app.core.deps import CurrentUser
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.models.clinical import BreakGlassGrant, Patient, PatientDoctor, PatientSearchToken
from app.models.enums import Role
from app.models.identity import Hospital, User
from app.modules.audit import service as audit
from app.modules.patients.schemas import (
    CareTeamAssignRequest,
    CareTeamMemberOut,
    PatientCreate,
    PatientOut,
    PatientUpdate,
)

NID_CTX = "patients.national_id"
PHONE_CTX = "patients.phone"
CARE_TEAM_ROLES = {Role.PHYSICIAN.value, Role.NURSE.value}
NAME_FIELDS = ("first_name", "last_name", "first_name_ar", "last_name_ar")


def _ctx(field: str) -> str:
    return f"patients.{field}"


def _enc(value: str, field: str) -> bytes:
    return crypto.encrypt(value, context=_ctx(field))


def _dec(value: bytes | None, field: str) -> str | None:
    return crypto.decrypt(value, context=_ctx(field)) if value else None


def dob_index(dob: date, hospital_id: uuid.UUID) -> str:
    return crypto.blind_index(dob.isoformat(), context=f"patients.dob:{hospital_id}")


def is_care_team_restricted(actor: CurrentUser) -> bool:
    return actor.role in CARE_TEAM_ROLES


def care_team_patient_ids(actor: CurrentUser):  # type: ignore[no-untyped-def]
    return select(PatientDoctor.patient_id).where(PatientDoctor.staff_user_id == actor.id)


def active_grant_patient_ids(actor: CurrentUser):  # type: ignore[no-untyped-def]
    """Patients this clinician holds an unexpired, un-ended break-glass grant for (D-15)."""
    return select(BreakGlassGrant.patient_id).where(
        BreakGlassGrant.user_id == actor.id, BreakGlassGrant.hospital_id == actor.hospital_id,
        BreakGlassGrant.ended_at.is_(None), BreakGlassGrant.expires_at > func.now())


def assigned_patient_ids(actor: CurrentUser):  # type: ignore[no-untyped-def]
    """Patients a care-team-restricted clinician may access: care team + break-glass."""
    return care_team_patient_ids(actor).union(active_grant_patient_ids(actor))


def access_basis(db: Session, actor: CurrentUser, patient_id: uuid.UUID) -> str:
    """Why the actor can see this patient, recorded in the audit log."""
    if not is_care_team_restricted(actor):
        return "hospital_admin"
    on_team = db.scalar(care_team_patient_ids(actor).where(
        PatientDoctor.patient_id == patient_id))
    return "care_team" if on_team else "break_glass"


def access_clause(actor: CurrentUser) -> ColumnElement[bool]:
    """SQL condition: patients this actor may see."""
    clause = Patient.hospital_id == actor.hospital_scope()
    if is_care_team_restricted(actor):
        clause = and_(clause, Patient.id.in_(assigned_patient_ids(actor)))
    return clause


def to_out(p: Patient) -> PatientOut:
    nid = crypto.decrypt(p.national_id_enc, context=NID_CTX) if p.national_id_enc else None
    dob = _dec(p.date_of_birth_enc, "date_of_birth")
    assert dob is not None
    return PatientOut(
        id=p.id, hospital_id=p.hospital_id, mrn=p.mrn,
        first_name=_dec(p.first_name_enc, "first_name") or "",
        last_name=_dec(p.last_name_enc, "last_name") or "",
        first_name_ar=_dec(p.first_name_ar_enc, "first_name_ar"),
        last_name_ar=_dec(p.last_name_ar_enc, "last_name_ar"),
        date_of_birth=date.fromisoformat(dob), sex=p.sex,
        national_id_masked=crypto.mask(crypto.normalize_identifier(nid)) if nid else None,
        has_phone=p.phone_enc is not None, preferred_language=p.preferred_language,
        is_active=p.is_active, is_demo=p.is_demo,
        care_team=[CareTeamMemberOut.model_validate(d) for d in p.doctors],
        created_at=p.created_at, updated_at=p.updated_at,
    )


def _set_names(db: Session, p: Patient, names: dict[str, str | None]) -> None:
    """Encrypt names and rebuild the patient's search tokens."""
    for field, value in names.items():
        setattr(p, f"{field}_enc", _enc(value, field) if value else None)
    current = {f: _dec(getattr(p, f"{f}_enc"), f) for f in NAME_FIELDS}
    db.flush()
    db.execute(delete(PatientSearchToken).where(PatientSearchToken.patient_id == p.id))
    for token in crypto.name_tokens(*current.values()):
        db.add(PatientSearchToken(patient_id=p.id, hospital_id=p.hospital_id,
                                  token_bidx=crypto.name_token_index(
                                      token, hospital_id=str(p.hospital_id))))


def _set_dob(p: Patient, dob: date) -> None:
    p.date_of_birth_enc = _enc(dob.isoformat(), "date_of_birth")
    p.dob_bidx = dob_index(dob, p.hospital_id)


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
    """Fetch a patient only if this actor may access it; otherwise 404."""
    p = db.scalar(select(Patient).options(selectinload(Patient.doctors))
                  .where(Patient.id == patient_id, access_clause(actor)))
    if p is None:
        raise NotFound("Patient not found")
    return p


def _add_to_care_team(db: Session, p: Patient, staff: User, is_primary: bool,
                      actor: CurrentUser) -> None:
    if is_primary:
        db.execute(update(PatientDoctor).where(PatientDoctor.patient_id == p.id)
                   .values(is_primary=False))
        db.flush()
    link = db.scalar(select(PatientDoctor).where(PatientDoctor.patient_id == p.id,
                                                 PatientDoctor.staff_user_id == staff.id))
    if link is None:
        db.add(PatientDoctor(hospital_id=p.hospital_id, patient_id=p.id,
                             staff_user_id=staff.id, care_role=staff.role,
                             is_primary=is_primary, assigned_by_id=actor.id))
    else:
        link.is_primary = is_primary
    db.flush()


def create_patient(db: Session, data: PatientCreate, actor: CurrentUser,
                   request: Request) -> Patient:
    hospital_id = actor.hospital_scope()
    hospital = db.get(Hospital, hospital_id)
    assert hospital is not None
    if db.scalar(select(Patient.id).where(Patient.hospital_id == hospital_id,
                                          Patient.mrn == data.mrn)):
        raise Conflict("A patient with this MRN already exists in this hospital")
    p = Patient(hospital_id=hospital_id, mrn=data.mrn, sex=data.sex,
                preferred_language=data.preferred_language, created_by_id=actor.id,
                is_demo=hospital.is_demo)
    _set_dob(p, data.date_of_birth)
    _set_national_id(p, data.national_id)
    if p.national_id_bidx and db.scalar(select(Patient.id).where(
            Patient.hospital_id == hospital_id, Patient.national_id_bidx == p.national_id_bidx)):
        raise Conflict("A patient with this national ID already exists in this hospital")
    if data.phone:
        p.phone_enc = crypto.encrypt(data.phone, context=PHONE_CTX)
    p.first_name_enc = _enc(data.first_name, "first_name")
    p.last_name_enc = _enc(data.last_name, "last_name")
    db.add(p)
    db.flush()
    _set_names(db, p, {f: getattr(data, f) for f in NAME_FIELDS})
    # The registering clinician joins the care team so they keep access (D-08).
    if is_care_team_restricted(actor):
        creator = db.get(User, actor.id)
        assert creator is not None
        _add_to_care_team(db, p, creator, is_primary=actor.role == Role.PHYSICIAN, actor=actor)
    _audit(db, "patient.create", actor, p.id, request)
    db.refresh(p, ["doctors"])
    return p


def search_patients(db: Session, actor: CurrentUser, request: Request, q: str | None,
                    national_id: str | None, date_of_birth: date | None, limit: int,
                    offset: int) -> tuple[list[Patient], int]:
    """`q` matches MRN (partial) or whole name words (all words must match, EN or AR)."""
    hospital_id = actor.hospital_scope()
    stmt = select(Patient).where(access_clause(actor))
    if q:
        tokens = crypto.name_tokens(q)
        name_match = and_(*[
            Patient.id.in_(select(PatientSearchToken.patient_id).where(
                PatientSearchToken.hospital_id == hospital_id,
                PatientSearchToken.token_bidx == crypto.name_token_index(
                    t, hospital_id=str(hospital_id))))
            for t in tokens]) if tokens else None
        mrn_match = Patient.mrn.ilike(f"%{q.strip()}%")
        stmt = stmt.where(or_(mrn_match, name_match) if name_match is not None else mrn_match)
    if national_id:
        stmt = stmt.where(Patient.national_id_bidx == crypto.blind_index(
            national_id, context=NID_CTX))
    if date_of_birth:
        stmt = stmt.where(Patient.dob_bidx == dob_index(date_of_birth, hospital_id))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    # Names are encrypted, so the database can only order by MRN.
    rows = list(db.scalars(stmt.options(selectinload(Patient.doctors))
                           .order_by(Patient.mrn, Patient.id).limit(limit).offset(offset)))
    # Audit the search without the query text (it may itself be PHI).
    _audit(db, "patient.search", actor, None, request, result_count=len(rows),
           used_name_query=bool(q), used_national_id=bool(national_id),
           used_date_of_birth=bool(date_of_birth))
    return rows, total


def read_patient(db: Session, actor: CurrentUser, patient_id: uuid.UUID,
                 request: Request) -> Patient:
    p = get_scoped(db, actor, patient_id)
    _audit(db, "patient.read", actor, p.id, request, access=access_basis(db, actor, p.id))
    return p


def update_patient(db: Session, actor: CurrentUser, patient_id: uuid.UUID, data: PatientUpdate,
                   request: Request) -> Patient:
    p = get_scoped(db, actor, patient_id)
    changes = data.model_dump(exclude_unset=True)
    fields = sorted(changes)
    if "national_id" in changes:
        _set_national_id(p, changes.pop("national_id"))
        if p.national_id_bidx and db.scalar(select(Patient.id).where(
                Patient.hospital_id == p.hospital_id, Patient.id != p.id,
                Patient.national_id_bidx == p.national_id_bidx)):
            raise Conflict("A patient with this national ID already exists in this hospital")
    if "phone" in changes:
        phone = changes.pop("phone")
        p.phone_enc = crypto.encrypt(phone, context=PHONE_CTX) if phone else None
    if "date_of_birth" in changes:
        dob = changes.pop("date_of_birth")
        if dob is None:
            raise ValidationFailed("date_of_birth cannot be removed")
        _set_dob(p, dob)
    names = {f: changes.pop(f) for f in NAME_FIELDS if f in changes}
    for required in ("first_name", "last_name"):
        if required in names and not names[required]:
            raise ValidationFailed(f"{required} cannot be removed")
    if names:
        _set_names(db, p, names)
    for k, v in changes.items():
        setattr(p, k, v)
    _audit(db, "patient.update", actor, p.id, request, fields=fields,
           access=access_basis(db, actor, p.id))
    db.flush()
    db.refresh(p)
    return p


def assign_care_team(db: Session, actor: CurrentUser, patient_id: uuid.UUID,
                     data: CareTeamAssignRequest, request: Request) -> Patient:
    p = get_scoped(db, actor, patient_id)
    staff = db.get(User, data.staff_user_id)
    if (staff is None or staff.hospital_id != p.hospital_id
            or staff.role not in CARE_TEAM_ROLES or not staff.is_active):
        raise ValidationFailed("staff_user_id must be an active physician or nurse "
                               "in this hospital")
    if data.is_primary and staff.role != Role.PHYSICIAN:
        raise ValidationFailed("Only a physician can be the primary physician")
    _add_to_care_team(db, p, staff, data.is_primary, actor)
    _audit(db, "patient.care_team.assign", actor, p.id, request,
           staff_user_id=str(staff.id), care_role=staff.role, is_primary=data.is_primary)
    db.expire(p, ["doctors"])
    return get_scoped(db, actor, p.id)


def remove_care_team_member(db: Session, actor: CurrentUser, patient_id: uuid.UUID,
                            staff_user_id: uuid.UUID, request: Request) -> Patient:
    p = get_scoped(db, actor, patient_id)
    link = db.scalar(select(PatientDoctor).where(PatientDoctor.patient_id == p.id,
                                                 PatientDoctor.staff_user_id == staff_user_id))
    if link is None:
        raise NotFound("Care team member not found")
    db.delete(link)
    db.flush()
    _audit(db, "patient.care_team.remove", actor, p.id, request,
           staff_user_id=str(staff_user_id))
    db.expire(p, ["doctors"])
    # The actor may have removed themselves; admins keep access, staff may not.
    refreshed = db.scalar(select(Patient).options(selectinload(Patient.doctors))
                          .where(Patient.id == p.id))
    assert refreshed is not None
    return refreshed
