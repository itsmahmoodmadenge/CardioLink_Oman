import uuid
from datetime import date

from fastapi import Request
from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core import crypto
from app.core.deps import CurrentUser
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.models.clinical import Patient
from app.models.devices import Device, DeviceModel, Manufacturer
from app.models.enums import GENERATOR_TYPES, DeviceStatus, DeviceType, Role
from app.models.identity import Hospital, User
from app.modules.audit import service as audit
from app.modules.devices.schemas import (
    DeviceAssign,
    DeviceCreate,
    DeviceExplant,
    DeviceModelCreate,
    DeviceModelOut,
    DeviceOut,
    ManufacturerCreate,
)
from app.modules.patients.service import access_basis, assigned_patient_ids, is_care_team_restricted
from app.modules.patients.service import access_clause as patient_access_clause

SERIAL_CTX = "devices.serial_number"


def to_out(d: Device) -> DeviceOut:
    return DeviceOut(
        id=d.id, hospital_id=d.hospital_id, patient_id=d.patient_id,
        device_model=DeviceModelOut.model_validate(d.device_model),
        device_type=d.device_model.device_type, is_generator=d.is_generator,
        serial_number_masked="*" * 4 + d.serial_number_last4, implant_date=d.implant_date,
        explant_date=d.explant_date, status=d.status, lead_position=d.lead_position,
        is_demo=d.is_demo, created_at=d.created_at,
    )


def _audit(db: Session, action: str, actor: CurrentUser, device_id: uuid.UUID | None,
           request: Request, **details: object) -> None:
    audit.record(db, action, actor_user_id=actor.id, actor_role=actor.role,
                 hospital_id=actor.hospital_id, resource_type="device", resource_id=device_id,
                 request=request, details=dict(details))


# ---- Catalogue -------------------------------------------------------------------------

def create_manufacturer(db: Session, data: ManufacturerCreate, actor: CurrentUser,
                        request: Request) -> Manufacturer:
    if db.scalar(select(Manufacturer.id).where(Manufacturer.code == data.code)):
        raise Conflict("Manufacturer code already exists")
    m = Manufacturer(**data.model_dump())
    db.add(m)
    db.flush()
    audit.record(db, "manufacturer.create", actor_user_id=actor.id, actor_role=actor.role,
                 resource_type="manufacturer", resource_id=m.id, request=request)
    return m


def list_manufacturers(db: Session) -> list[Manufacturer]:
    return list(db.scalars(select(Manufacturer).order_by(Manufacturer.name)))


def create_device_model(db: Session, data: DeviceModelCreate, actor: CurrentUser,
                        request: Request) -> DeviceModel:
    if db.get(Manufacturer, data.manufacturer_id) is None:
        raise NotFound("Manufacturer not found")
    if db.scalar(select(DeviceModel.id).where(
            DeviceModel.manufacturer_id == data.manufacturer_id,
            DeviceModel.model_number == data.model_number)):
        raise Conflict("Model number already exists for this manufacturer")
    m = DeviceModel(**data.model_dump())
    db.add(m)
    db.flush()
    db.refresh(m, ["manufacturer"])
    audit.record(db, "device_model.create", actor_user_id=actor.id, actor_role=actor.role,
                 resource_type="device_model", resource_id=m.id, request=request)
    return m


def list_device_models(db: Session, manufacturer_id: uuid.UUID | None,
                       device_type: DeviceType | None) -> list[DeviceModel]:
    stmt = select(DeviceModel).options(joinedload(DeviceModel.manufacturer))
    if manufacturer_id:
        stmt = stmt.where(DeviceModel.manufacturer_id == manufacturer_id)
    if device_type:
        stmt = stmt.where(DeviceModel.device_type == device_type)
    return list(db.scalars(stmt.order_by(DeviceModel.model_name)))


# ---- Devices ---------------------------------------------------------------------------

def _scoped_patient(db: Session, actor: CurrentUser, patient_id: uuid.UUID) -> Patient:
    p = db.scalar(select(Patient).where(Patient.id == patient_id,
                                        patient_access_clause(actor)))
    if p is None:
        raise NotFound("Patient not found")
    if not p.is_active:
        raise ValidationFailed("Patient record is inactive")
    return p


def device_access_clause(actor: CurrentUser) -> ColumnElement[bool]:
    """Hospital admins: all hospital devices. Care-team staff: unassigned stock devices plus
    devices of patients on their care team (D-08)."""
    clause = Device.hospital_id == actor.hospital_scope()
    if is_care_team_restricted(actor):
        clause = and_(clause, or_(Device.patient_id.is_(None),
                                  Device.patient_id.in_(assigned_patient_ids(actor))))
    return clause


def _ensure_no_active_generator(db: Session, patient_id: uuid.UUID,
                                exclude: uuid.UUID | None = None) -> None:
    stmt = select(Device.id).where(Device.patient_id == patient_id, Device.is_generator,
                                   Device.status == DeviceStatus.ACTIVE)
    if exclude:
        stmt = stmt.where(Device.id != exclude)
    if db.scalar(stmt):
        raise Conflict("Patient already has an active generator. Explant it first.")


def get_scoped(db: Session, actor: CurrentUser, device_id: uuid.UUID) -> Device:
    d = db.scalar(select(Device).options(
        joinedload(Device.device_model).joinedload(DeviceModel.manufacturer)).where(
        Device.id == device_id, device_access_clause(actor)))
    if d is None:
        raise NotFound("Device not found")
    return d


def register_device(db: Session, data: DeviceCreate, actor: CurrentUser,
                    request: Request) -> Device:
    hospital_id = actor.hospital_scope()
    model = db.scalar(select(DeviceModel).options(joinedload(DeviceModel.manufacturer))
                      .where(DeviceModel.id == data.device_model_id))
    if model is None:
        raise NotFound("Device model not found")
    is_generator = DeviceType(model.device_type) in GENERATOR_TYPES
    if is_generator and data.lead_position:
        raise ValidationFailed("lead_position applies to leads only")

    serial = crypto.normalize_identifier(data.serial_number)
    bidx = crypto.blind_index(f"{model.manufacturer_id}:{serial}", context=SERIAL_CTX)
    if db.scalar(select(Device.id).where(Device.manufacturer_id == model.manufacturer_id,
                                         Device.serial_number_bidx == bidx)):
        # Serial numbers are globally unique per manufacturer. Transfer between hospitals
        # is an open product decision (D-07), so we do not say where it is registered.
        raise Conflict("A device with this serial number is already registered")

    if data.patient_id:
        _scoped_patient(db, actor, data.patient_id)
        if is_generator:
            _ensure_no_active_generator(db, data.patient_id)
    if data.implanting_physician_id:
        doc = db.get(User, data.implanting_physician_id)
        if doc is None or doc.hospital_id != hospital_id or doc.role != Role.PHYSICIAN:
            raise ValidationFailed("implanting_physician_id must be a physician in this hospital")

    hospital = db.get(Hospital, hospital_id)
    d = Device(
        hospital_id=hospital_id, patient_id=data.patient_id, device_model_id=model.id,
        manufacturer_id=model.manufacturer_id, is_generator=is_generator,
        serial_number_enc=crypto.encrypt(serial, context=SERIAL_CTX),
        serial_number_bidx=bidx, serial_number_last4=serial[-4:],
        implant_date=data.implant_date, lead_position=data.lead_position,
        implanting_physician_id=data.implanting_physician_id,
        status=DeviceStatus.ACTIVE if data.patient_id else DeviceStatus.INACTIVE,
        is_demo=bool(hospital and hospital.is_demo) or model.is_demo,
    )
    db.add(d)
    db.flush()
    _audit(db, "device.register", actor, d.id, request,
           patient_id=str(data.patient_id) if data.patient_id else None)
    return get_scoped(db, actor, d.id)


def list_devices(db: Session, actor: CurrentUser, request: Request,
                 patient_id: uuid.UUID | None = None, serial_number: str | None = None,
                 status: str | None = None) -> list[Device]:
    stmt = select(Device).options(
        joinedload(Device.device_model).joinedload(DeviceModel.manufacturer)).where(
        device_access_clause(actor))
    if patient_id:
        stmt = stmt.where(Device.patient_id == patient_id)
    if status:
        stmt = stmt.where(Device.status == status)
    if serial_number:
        # Blind index is keyed per manufacturer, so compute one candidate per manufacturer.
        serial = crypto.normalize_identifier(serial_number)
        candidates = [crypto.blind_index(f"{mid}:{serial}", context=SERIAL_CTX)
                      for mid in db.scalars(select(Manufacturer.id))]
        stmt = stmt.where(Device.serial_number_bidx.in_(candidates))
    rows = list(db.scalars(stmt.order_by(Device.created_at)))
    _audit(db, "device.list", actor, None, request, result_count=len(rows),
           patient_id=str(patient_id) if patient_id else None)
    return rows


def read_device(db: Session, actor: CurrentUser, device_id: uuid.UUID,
                request: Request) -> Device:
    d = get_scoped(db, actor, device_id)
    _audit(db, "device.read", actor, d.id, request,
           access=access_basis(db, actor, d.patient_id) if d.patient_id else "stock_device")
    return d


def assign_device(db: Session, actor: CurrentUser, device_id: uuid.UUID, data: DeviceAssign,
                  request: Request) -> Device:
    d = get_scoped(db, actor, device_id)
    if d.patient_id is not None:
        raise Conflict("Device is already linked to a patient")
    if d.status not in (DeviceStatus.INACTIVE,):
        raise Conflict("Only unassigned devices can be linked")
    if data.implant_date > date.today():
        raise ValidationFailed("implant_date cannot be in the future")
    _scoped_patient(db, actor, data.patient_id)
    if d.is_generator:
        _ensure_no_active_generator(db, data.patient_id)
    d.patient_id, d.implant_date, d.status = data.patient_id, data.implant_date, "active"
    db.flush()
    _audit(db, "device.assign", actor, d.id, request, patient_id=str(data.patient_id))
    return d


def explant_device(db: Session, actor: CurrentUser, device_id: uuid.UUID, data: DeviceExplant,
                   request: Request) -> Device:
    d = get_scoped(db, actor, device_id)
    if d.status != DeviceStatus.ACTIVE or d.patient_id is None:
        raise Conflict("Only active implanted devices can be explanted")
    if d.implant_date and data.explant_date < d.implant_date:
        raise ValidationFailed("explant_date must be on or after implant_date")
    d.explant_date, d.status = data.explant_date, data.status
    db.flush()
    _audit(db, "device.explant", actor, d.id, request, status=data.status)
    return d
