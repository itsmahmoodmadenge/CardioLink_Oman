from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.core.db import SessionLocal, engine
from app.models import AuditLog, Patient
from tests.conftest import API, actor

DEMO_PATIENT: dict[str, Any] = {
    "mrn": "DEMO-0001", "first_name": "Demo", "last_name": "Patient-One",
    "first_name_ar": "تجريبي", "last_name_ar": "مريض", "date_of_birth": "1958-03-14",
    "sex": "male", "national_id": "99-000-001", "phone": "+968 9000 0001",
}


def register(client: TestClient, headers: dict[str, str], **overrides: Any) -> Any:
    return client.post(f"{API}/patients", headers=headers, json={**DEMO_PATIENT, **overrides})


def test_register_patient_masks_and_encrypts_identifiers(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a_id, _ = two_hospitals
    nurse = actor(client, "nurse", a_id)
    r = register(client, nurse.headers)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["hospital_id"] == str(a_id)
    assert body["national_id_masked"] == "****0001"
    assert "national_id" not in body and "phone" not in body
    assert body["is_demo"] is True
    with engine.connect() as c:
        raw = c.execute(text("SELECT national_id_enc, phone_enc, national_id_bidx FROM patients"
                             )).one()
    assert b"99000001" not in raw[0] and b"9000" not in raw[1]
    assert len(raw[2]) == 64


def test_duplicate_mrn_and_national_id_rejected(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a_id, b_id = two_hospitals
    doc_a = actor(client, "physician", a_id)
    assert register(client, doc_a.headers).status_code == 201
    assert register(client, doc_a.headers, national_id=None).status_code == 409  # same MRN
    assert register(client, doc_a.headers, mrn="DEMO-0002",
                    national_id="99000001").status_code == 409  # same NID, other format
    # The same MRN at a different hospital is a different record (MRNs are per hospital).
    doc_b = actor(client, "physician", b_id)
    assert register(client, doc_b.headers).status_code == 201


@pytest.mark.parametrize("field,value", [
    ("date_of_birth", "2999-01-01"), ("sex", "x"), ("national_id", "<script>"),
    ("mrn", ""), ("phone", "call me"),
])
def test_patient_validation(client: TestClient, two_hospitals, field: str, value: str) -> None:  # type: ignore[no-untyped-def]
    doc = actor(client, "physician", two_hospitals[0])
    r = register(client, doc.headers, **{field: value})
    assert r.status_code == 422
    assert value not in r.text or value in ("x", "")  # submitted values are not echoed


def test_search(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a_id, b_id = two_hospitals
    doc_a, doc_b = actor(client, "physician", a_id), actor(client, "physician", b_id)
    register(client, doc_a.headers)
    register(client, doc_a.headers, mrn="DEMO-0002", last_name="Sample", last_name_ar="عينة",
             national_id=None)
    register(client, doc_b.headers, mrn="DEMO-B-1", last_name="Patient-One")
    r = client.get(f"{API}/patients", headers=doc_a.headers, params={"q": "patient-one"})
    assert r.json()["total"] == 1
    r = client.get(f"{API}/patients", headers=doc_a.headers, params={"q": "مريض"})
    assert r.json()["total"] == 1
    r = client.get(f"{API}/patients", headers=doc_a.headers,
                   params={"national_id": "99 000 001"})
    assert [p["mrn"] for p in r.json()["items"]] == ["DEMO-0001"]
    r = client.get(f"{API}/patients", headers=doc_a.headers, params={"limit": 1})
    assert r.json()["total"] == 2 and len(r.json()["items"]) == 1


def test_cross_hospital_patient_access_is_prevented(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a_id, b_id = two_hospitals
    doc_a, doc_b = actor(client, "physician", a_id), actor(client, "physician", b_id)
    pid = register(client, doc_a.headers).json()["id"]
    assert client.get(f"{API}/patients/{pid}", headers=doc_b.headers).status_code == 404
    assert client.patch(f"{API}/patients/{pid}", headers=doc_b.headers,
                        json={"last_name": "Hacked"}).status_code == 404
    assert client.get(f"{API}/patients", headers=doc_b.headers).json()["total"] == 0
    assert client.get(f"{API}/patients/{pid}/devices", headers=doc_b.headers).status_code == 404
    # A platform admin has no patient access at all.
    admin = actor(client, "platform_admin", None)
    assert client.get(f"{API}/patients/{pid}", headers=admin.headers).status_code == 403
    assert client.get(f"{API}/patients", headers=admin.headers).status_code == 403


def test_update_patient(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    doc = actor(client, "physician", two_hospitals[0])
    pid = register(client, doc.headers).json()["id"]
    r = client.patch(f"{API}/patients/{pid}", headers=doc.headers,
                     json={"national_id": "99000777", "preferred_language": "en"})
    assert r.status_code == 200
    assert r.json()["national_id_masked"] == "****0777"
    assert r.json()["preferred_language"] == "en"


def test_assign_doctor(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a_id, b_id = two_hospitals
    nurse = actor(client, "nurse", a_id)
    doc_a1, doc_a2 = actor(client, "physician", a_id), actor(client, "physician", a_id)
    doc_b = actor(client, "physician", b_id)
    pid = register(client, nurse.headers).json()["id"]
    # Nurses cannot assign physicians.
    assert client.post(f"{API}/patients/{pid}/doctors", headers=nurse.headers, json={
        "physician_id": str(doc_a1.user_id)}).status_code == 403
    r = client.post(f"{API}/patients/{pid}/doctors", headers=doc_a1.headers, json={
        "physician_id": str(doc_a1.user_id), "is_primary": True})
    assert r.status_code == 200 and r.json()["doctors"][0]["is_primary"]
    r = client.post(f"{API}/patients/{pid}/doctors", headers=doc_a1.headers, json={
        "physician_id": str(doc_a2.user_id), "is_primary": True})
    primaries = [d for d in r.json()["doctors"] if d["is_primary"]]
    assert len(r.json()["doctors"]) == 2 and len(primaries) == 1
    assert primaries[0]["physician_id"] == str(doc_a2.user_id)
    # Physician from another hospital cannot be assigned.
    assert client.post(f"{API}/patients/{pid}/doctors", headers=doc_a1.headers, json={
        "physician_id": str(doc_b.user_id)}).status_code == 422
    # Nurse is not a physician.
    assert client.post(f"{API}/patients/{pid}/doctors", headers=doc_a1.headers, json={
        "physician_id": str(nurse.user_id)}).status_code == 422


def test_patient_access_is_audited_without_phi(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a_id, b_id = two_hospitals
    doc = actor(client, "physician", a_id)
    other = actor(client, "physician", b_id)
    pid = register(client, doc.headers).json()["id"]
    client.get(f"{API}/patients/{pid}", headers=doc.headers)
    client.get(f"{API}/patients", headers=doc.headers, params={"q": "Patient-One"})
    client.get(f"{API}/patients/{pid}", headers=other.headers)  # denied (404)
    with SessionLocal() as s:
        rows = s.scalars(select(AuditLog).where(AuditLog.actor_user_id == doc.user_id)).all()
        actions = [r.action for r in rows]
        assert "patient.create" in actions and "patient.read" in actions
        assert "patient.search" in actions
        blob = " ".join(f"{r.details}" for r in rows)
        for phi in ("Patient-One", "Demo", "99000001", "1958", "9000 0001"):
            assert phi not in blob
        assert s.scalar(select(Patient.id)) is not None


def test_phi_not_written_to_application_logs(client: TestClient, two_hospitals, capsys) -> None:  # type: ignore[no-untyped-def]
    doc = actor(client, "physician", two_hospitals[0])
    capsys.readouterr()
    register(client, doc.headers)
    client.get(f"{API}/patients", headers=doc.headers,
               params={"q": "Patient-One", "national_id": "99000001"})
    out = capsys.readouterr().out
    assert out  # something was logged
    for phi in ("Patient-One", "Demo", "99000001", "99-000-001", "1958-03-14", "تجريبي"):
        assert phi not in out
