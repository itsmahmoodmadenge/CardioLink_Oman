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


def test_care_team_management(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a_id, b_id = two_hospitals
    nurse = actor(client, "nurse", a_id)
    doc_a1, doc_a2 = actor(client, "physician", a_id), actor(client, "physician", a_id)
    doc_b = actor(client, "physician", b_id)
    ha = actor(client, "hospital_admin", a_id)
    pid = register(client, nurse.headers).json()["id"]
    url = f"{API}/patients/{pid}/care-team"
    # Nurses cannot change the care team, even for their own patient.
    assert client.post(url, headers=nurse.headers, json={
        "staff_user_id": str(doc_a1.user_id)}).status_code == 403
    # A physician who is not on the care team cannot see the patient to assign themselves.
    assert client.post(url, headers=doc_a1.headers, json={
        "staff_user_id": str(doc_a1.user_id)}).status_code == 404
    # The hospital admin assigns doc_a1 as primary.
    r = client.post(url, headers=ha.headers, json={
        "staff_user_id": str(doc_a1.user_id), "is_primary": True})
    assert r.status_code == 200
    team = {m["staff_user_id"]: m for m in r.json()["care_team"]}
    assert team[str(nurse.user_id)]["care_role"] == "nurse"
    assert team[str(doc_a1.user_id)]["is_primary"] is True
    # doc_a1 (now on the team) moves primary to doc_a2.
    r = client.post(url, headers=doc_a1.headers, json={
        "staff_user_id": str(doc_a2.user_id), "is_primary": True})
    primaries = [m for m in r.json()["care_team"] if m["is_primary"]]
    assert len(r.json()["care_team"]) == 3 and len(primaries) == 1
    assert primaries[0]["staff_user_id"] == str(doc_a2.user_id)
    # Only physicians can be primary; other hospitals' staff cannot be added.
    assert client.post(url, headers=ha.headers, json={
        "staff_user_id": str(nurse.user_id), "is_primary": True}).status_code == 422
    assert client.post(url, headers=ha.headers, json={
        "staff_user_id": str(doc_b.user_id)}).status_code == 422
    assert client.post(url, headers=ha.headers, json={
        "staff_user_id": str(ha.user_id)}).status_code == 422
    # Removing doc_a2 revokes their access immediately.
    assert client.get(f"{API}/patients/{pid}", headers=doc_a2.headers).status_code == 200
    r = client.delete(f"{url}/{doc_a2.user_id}", headers=ha.headers)
    assert r.status_code == 200
    assert client.get(f"{API}/patients/{pid}", headers=doc_a2.headers).status_code == 404
    assert client.delete(f"{url}/{doc_a2.user_id}", headers=ha.headers).status_code == 404


def test_staff_see_only_assigned_patients(client: TestClient, two_hospitals, catalog) -> None:  # type: ignore[no-untyped-def]
    a_id, _ = two_hospitals
    doc1, doc2 = actor(client, "physician", a_id), actor(client, "physician", a_id)
    nurse = actor(client, "nurse", a_id)
    ha = actor(client, "hospital_admin", a_id)
    pid = register(client, doc1.headers).json()["id"]
    did = client.post(f"{API}/devices", headers=doc1.headers, json={
        "device_model_id": str(catalog["crtd"]), "serial_number": "DEMO-SN-9",
        "patient_id": pid, "implant_date": "2024-01-01"}).json()["id"]
    # Same hospital, not on the care team: invisible everywhere.
    for who in (doc2, nurse):
        assert client.get(f"{API}/patients/{pid}", headers=who.headers).status_code == 404
        assert client.get(f"{API}/patients", headers=who.headers).json()["total"] == 0
        assert client.get(f"{API}/devices/{did}", headers=who.headers).status_code == 404
        assert client.get(f"{API}/devices", headers=who.headers).json() == []
        assert client.patch(f"{API}/patients/{pid}", headers=who.headers,
                            json={"last_name": "X"}).status_code == 404
        assert client.post(f"{API}/devices", headers=who.headers, json={
            "device_model_id": str(catalog["lead"]), "serial_number": "DEMO-LD-9",
            "patient_id": pid, "implant_date": "2024-01-01"}).status_code == 404
    # The hospital admin sees the whole hospital registry.
    assert client.get(f"{API}/patients", headers=ha.headers).json()["total"] == 1
    assert client.get(f"{API}/devices/{did}", headers=ha.headers).status_code == 200
    # Once assigned, the nurse can see the patient and the device.
    client.post(f"{API}/patients/{pid}/care-team", headers=doc1.headers,
                json={"staff_user_id": str(nurse.user_id)})
    assert client.get(f"{API}/patients/{pid}", headers=nurse.headers).status_code == 200
    assert client.get(f"{API}/devices/{did}", headers=nurse.headers).status_code == 200
    # Unassigned stock devices (no patient, no PHI) stay visible to hospital staff.
    stock = client.post(f"{API}/devices", headers=ha.headers, json={
        "device_model_id": str(catalog["crtd"]), "serial_number": "DEMO-STOCK-1"}).json()
    assert client.get(f"{API}/devices/{stock['id']}", headers=doc2.headers).status_code == 200


def test_names_and_dob_encrypted_and_searchable(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    doc = actor(client, "physician", two_hospitals[0])
    pid = register(client, doc.headers, first_name="Mohammed", last_name="Al-Balushi",
                   first_name_ar="مُحَمَّد", last_name_ar="البلوشي").json()["id"]
    register(client, doc.headers, mrn="DEMO-0002", first_name="Mohammed",
             last_name="Al-Harthi", national_id=None, date_of_birth="1970-01-01")
    with engine.connect() as c:
        dump = c.execute(text("SELECT p::text FROM patients p")).scalars().all()
        tokens = c.execute(text("SELECT token_bidx FROM patient_search_tokens")).scalars().all()
    blob = " ".join(dump)
    for plain in ("Mohammed", "Balushi", "البلوشي", "1958-03-14"):
        assert plain not in blob
    assert tokens

    def search(**params: str) -> list[str]:
        r = client.get(f"{API}/patients", headers=doc.headers, params=params)
        return [p["id"] for p in r.json()["items"]]

    assert len(search(q="mohammed")) == 2
    assert search(q="MOHAMMED balushi") == [pid]       # every word must match
    assert search(q="محمد") == [pid]                    # diacritics folded
    assert search(q="Balush") == []                     # whole words only (by design)
    assert search(date_of_birth="1958-03-14") == [pid]
    assert search(q="DEMO-0001") == [pid]               # MRN partial match still works
    got = client.get(f"{API}/patients/{pid}", headers=doc.headers).json()
    assert got["first_name"] == "Mohammed" and got["date_of_birth"] == "1958-03-14"
    # Renaming rebuilds the search tokens.
    client.patch(f"{API}/patients/{pid}", headers=doc.headers, json={"last_name": "Al-Rawahi"})
    assert search(q="balushi") == [] and search(q="rawahi") == [pid]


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
        assert "patient.care_team.assign" not in actions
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
