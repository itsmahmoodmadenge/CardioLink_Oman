"""Seed FICTIONAL development data. Every record is flagged DEMO.

Usage:  python -m app.seed
Refuses to run when CARDIOLINK_ENVIRONMENT=production.

Manufacturer names are real companies (needed for the catalogue) but every device
model below is FICTIONAL and labelled DEMO. No real model numbers, no real patients.
"""

import os
import sys
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import Device, DeviceModel, Hospital, Manufacturer, Patient, PatientDoctor, User
from app.models.enums import GENERATOR_TYPES, DeviceType
from app.modules.patients import service as patients_svc

PENDING_NOTE = ("PENDING: no official integration. Data only via manual upload or "
                "structured import until an authorized interface is contracted and tested.")

MANUFACTURERS = [
    ("ABBOTT", "Abbott"), ("MEDTRONIC", "Medtronic"),
    ("BOSTON_SCIENTIFIC", "Boston Scientific"), ("BIOTRONIK", "BIOTRONIK"),
]

DEMO_MODELS = [  # (model_number suffix, name, type)
    ("CRTD", "DEMO CRT-D (fictional)", "CRT-D"),
    ("CRTP", "DEMO CRT-P (fictional)", "CRT-P"),
    ("ICD", "DEMO ICD (fictional)", "ICD"),
    ("PM", "DEMO Pacemaker (fictional)", "PACEMAKER"),
    ("LEAD", "DEMO Lead (fictional)", "LEAD"),
]

HOSPITALS = [
    ("DEMO-MCT", "DEMO Muscat Cardiac Centre", "مركز مسقط للقلب (تجريبي)", "Muscat"),
    ("DEMO-SLL", "DEMO Salalah Heart Clinic", "عيادة صلالة للقلب (تجريبي)", "Dhofar"),
]

PATIENTS = [  # Fictional names; national IDs use the reserved DEMO prefix 99.
    ("DEMO-P-0001", "Demo", "Alpha", "تجريبي", "ألفا", date(1956, 4, 2), "male", "99000001"),
    ("DEMO-P-0002", "Demo", "Bravo", "تجريبي", "برافو", date(1963, 9, 17), "female", "99000002"),
    ("DEMO-P-0003", "Demo", "Charlie", "تجريبي", "تشارلي", date(1949, 1, 25), "male", "99000003"),
]


def _get_or_create(db: Session, model: Any, lookup: dict[str, Any], **values: Any) -> Any:
    obj = db.scalar(select(model).filter_by(**lookup))
    if obj is None:
        obj = model(**lookup, **values)
        db.add(obj)
        db.flush()
    return obj


def main() -> None:
    settings = get_settings()
    if settings.environment == "production":
        sys.exit("Refusing to seed DEMO data in production.")
    password = os.environ.get("CARDIOLINK_SEED_PASSWORD", "Demo!Passw0rd-2026")

    with SessionLocal() as db, db.begin():
        models: dict[str, list[DeviceModel]] = {}
        for code, name in MANUFACTURERS:
            m = _get_or_create(db, Manufacturer, {"code": code}, name=name,
                               integration_note=PENDING_NOTE)
            models[code] = [
                _get_or_create(db, DeviceModel, {"manufacturer_id": m.id,
                                                 "model_number": f"DEMO-{code}-{suffix}"},
                               model_name=f"{name} {label}", device_type=dtype, is_demo=True)
                for suffix, label, dtype in DEMO_MODELS
            ]

        _get_or_create(db, User, {"email": "platform.admin@demo.example.org"},
                       password_hash=hash_password(password), role="platform_admin",
                       full_name="DEMO Platform Admin", is_demo=True)

        for h_idx, (code, name_en, name_ar, gov) in enumerate(HOSPITALS):
            h = _get_or_create(db, Hospital, {"code": code}, name_en=name_en, name_ar=name_ar,
                               governorate=gov, is_demo=True)
            slug = code.lower()
            for role in ("hospital_admin", "physician", "nurse"):
                _get_or_create(db, User, {"email": f"{role}.{slug}@demo.example.org"},
                               password_hash=hash_password(password), role=role,
                               hospital_id=h.id, full_name=f"DEMO {role.replace('_', ' ')}",
                               is_demo=True)
            doctor = db.scalar(select(User).where(
                User.email == f"physician.{slug}@demo.example.org"))
            nurse = db.scalar(select(User).where(
                User.email == f"nurse.{slug}@demo.example.org"))
            assert doctor is not None and nurse is not None
            mfr_codes = list(models)
            for p_idx, (mrn, fn, ln, fn_ar, ln_ar, dob, sex, nid) in enumerate(PATIENTS):
                nid_h = f"{nid[:-1]}{h_idx}{nid[-1]}"
                p = db.scalar(select(Patient).where(Patient.hospital_id == h.id,
                                                    Patient.mrn == mrn))
                if p is None:
                    p = Patient(hospital_id=h.id, mrn=mrn, sex=sex, is_demo=True,
                                first_name_enc=b"", last_name_enc=b"")
                    patients_svc._set_dob(p, dob)
                    patients_svc._set_national_id(p, nid_h)
                    db.add(p)
                    patients_svc._set_names(db, p, {"first_name": fn, "last_name": ln,
                                                    "first_name_ar": fn_ar,
                                                    "last_name_ar": ln_ar})
                    # DEMO care team: the hospital's physician (primary) and nurse.
                    db.add_all([
                        PatientDoctor(hospital_id=h.id, patient_id=p.id,
                                      staff_user_id=doctor.id, care_role="physician",
                                      is_primary=True),
                        PatientDoctor(hospital_id=h.id, patient_id=p.id,
                                      staff_user_id=nurse.id, care_role="nurse"),
                    ])
                mfr = mfr_codes[(h_idx * 3 + p_idx) % len(mfr_codes)]
                for dm in (models[mfr][0], models[mfr][4]):  # CRT-D generator + lead
                    serial = f"DEMO{h_idx}{p_idx}{dm.device_type[:2]}".replace("-", "")
                    serial = crypto.normalize_identifier(serial)
                    bidx = crypto.blind_index(f"{dm.manufacturer_id}:{serial}",
                                              context="devices.serial_number")
                    if db.scalar(select(Device.id).where(Device.serial_number_bidx == bidx)):
                        continue
                    db.add(Device(
                        hospital_id=h.id, patient_id=p.id, device_model_id=dm.id,
                        manufacturer_id=dm.manufacturer_id,
                        is_generator=DeviceType(dm.device_type) in GENERATOR_TYPES,
                        serial_number_enc=crypto.encrypt(serial,
                                                         context="devices.serial_number"),
                        serial_number_bidx=bidx, serial_number_last4=serial[-4:],
                        implant_date=date(2023, 1 + p_idx, 10), status="active",
                        lead_position="LV" if dm.device_type == "LEAD" else None,
                        implanting_physician_id=doctor.id, is_demo=True))
    print("DEMO seed complete. Accounts use the password from CARDIOLINK_SEED_PASSWORD "
          "(default for development only). All clinical accounts must enroll TOTP MFA "
          "at first login.")


if __name__ == "__main__":
    main()
