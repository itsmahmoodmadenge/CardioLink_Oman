from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.db import engine
from tests.conftest import API, actor
from tests.test_patients import register


def device(client: TestClient, headers: dict[str, str], model_id: Any, **kw: Any) -> Any:
    body = {"device_model_id": str(model_id), "serial_number": "DEMO-SN-0001", **kw}
    return client.post(f"{API}/devices", headers=headers, json=body)


def test_register_device_and_link_to_patient(client: TestClient, two_hospitals, catalog) -> None:  # type: ignore[no-untyped-def]
    doc = actor(client, "physician", two_hospitals[0])
    pid = register(client, doc.headers).json()["id"]
    r = device(client, doc.headers, catalog["crtd"], patient_id=pid, implant_date="2025-06-01")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["patient_id"] == pid and d["status"] == "active" and d["is_generator"]
    assert d["device_type"] == "CRT-D" and d["serial_number_masked"] == "****0001"
    assert d["monitoring_connection_status"] == "not_configured"
    assert d["is_demo"] is True
    devices = client.get(f"{API}/patients/{pid}/devices", headers=doc.headers).json()
    assert [x["id"] for x in devices] == [d["id"]]
    with engine.connect() as c:
        raw = c.execute(text("SELECT serial_number_enc FROM devices")).scalar_one()
    assert b"DEMO-SN-0001" not in raw and b"DEMOSN0001" not in raw


def test_one_active_generator_per_patient_but_leads_allowed(
        client: TestClient, two_hospitals, catalog) -> None:  # type: ignore[no-untyped-def]
    doc = actor(client, "physician", two_hospitals[0])
    pid = register(client, doc.headers).json()["id"]
    gen = device(client, doc.headers, catalog["crtd"], patient_id=pid,
                 implant_date="2020-01-01").json()
    second = device(client, doc.headers, catalog["crtd"], serial_number="DEMO-SN-0002",
                    patient_id=pid, implant_date="2025-01-01")
    assert second.status_code == 409
    lead = device(client, doc.headers, catalog["lead"], serial_number="DEMO-LD-0001",
                  patient_id=pid, implant_date="2020-01-01", lead_position="LV")
    assert lead.status_code == 201 and lead.json()["is_generator"] is False
    # Explant the generator (upgrade/replacement), then a new one can be implanted.
    r = client.post(f"{API}/devices/{gen['id']}/explant", headers=doc.headers,
                    json={"explant_date": "2025-01-01"})
    assert r.status_code == 200 and r.json()["status"] == "explanted"
    new = device(client, doc.headers, catalog["crtd"], serial_number="DEMO-SN-0002",
                 patient_id=pid, implant_date="2025-01-01")
    assert new.status_code == 201


def test_db_enforces_single_active_generator(client: TestClient, two_hospitals, catalog) -> None:  # type: ignore[no-untyped-def]
    """Defence in depth: the partial unique index rejects a race the service check missed."""
    doc = actor(client, "physician", two_hospitals[0])
    pid = register(client, doc.headers).json()["id"]
    device(client, doc.headers, catalog["crtd"], patient_id=pid, implant_date="2020-01-01")
    with pytest.raises(DBAPIError), engine.begin() as c:
        c.execute(text(
            "INSERT INTO devices (id, hospital_id, patient_id, device_model_id, manufacturer_id,"
            " is_generator, serial_number_enc, serial_number_bidx, serial_number_last4, status,"
            " is_demo) SELECT gen_random_uuid(), hospital_id, patient_id, device_model_id,"
            " manufacturer_id, true, serial_number_enc, 'x', '0000', 'active', true"
            " FROM devices LIMIT 1"))


def test_duplicate_serial_rejected_across_hospitals(client: TestClient, two_hospitals, catalog) -> None:  # type: ignore[no-untyped-def]
    a, b = two_hospitals
    doc_a, doc_b = actor(client, "physician", a), actor(client, "physician", b)
    assert device(client, doc_a.headers, catalog["crtd"]).status_code == 201
    r = device(client, doc_b.headers, catalog["crtd"], serial_number="demo-sn0001")
    assert r.status_code == 409


def test_unassigned_device_then_assign(client: TestClient, two_hospitals, catalog) -> None:  # type: ignore[no-untyped-def]
    nurse = actor(client, "nurse", two_hospitals[0])
    pid = register(client, nurse.headers).json()["id"]
    d = device(client, nurse.headers, catalog["crtd"]).json()
    assert d["status"] == "inactive" and d["patient_id"] is None
    r = client.post(f"{API}/devices/{d['id']}/assign", headers=nurse.headers,
                    json={"patient_id": pid, "implant_date": "2025-02-02"})
    assert r.status_code == 200 and r.json()["patient_id"] == pid
    again = client.post(f"{API}/devices/{d['id']}/assign", headers=nurse.headers,
                        json={"patient_id": pid, "implant_date": "2025-02-02"})
    assert again.status_code == 409
    found = client.get(f"{API}/devices", headers=nurse.headers,
                       params={"serial_number": "DEMO-SN-0001"}).json()
    assert [x["id"] for x in found] == [d["id"]]


def test_cross_hospital_device_access_prevented(client: TestClient, two_hospitals, catalog) -> None:  # type: ignore[no-untyped-def]
    a, b = two_hospitals
    doc_a, doc_b = actor(client, "physician", a), actor(client, "physician", b)
    pid_a = register(client, doc_a.headers).json()["id"]
    did_a = device(client, doc_a.headers, catalog["crtd"], patient_id=pid_a,
                   implant_date="2024-01-01").json()["id"]
    assert client.get(f"{API}/devices/{did_a}", headers=doc_b.headers).status_code == 404
    assert client.post(f"{API}/devices/{did_a}/explant", headers=doc_b.headers,
                       json={"explant_date": "2025-01-01"}).status_code == 404
    assert client.get(f"{API}/devices", headers=doc_b.headers).json() == []
    # Hospital B cannot attach its device to hospital A's patient.
    r = device(client, doc_b.headers, catalog["crtd"], serial_number="DEMO-SN-B1",
               patient_id=pid_a, implant_date="2024-01-01")
    assert r.status_code == 404


def test_device_validation(client: TestClient, two_hospitals, catalog) -> None:  # type: ignore[no-untyped-def]
    doc = actor(client, "physician", two_hospitals[0])
    pid = register(client, doc.headers).json()["id"]
    assert device(client, doc.headers, catalog["crtd"], patient_id=pid,
                  implant_date="2999-01-01").status_code == 422
    assert device(client, doc.headers, catalog["crtd"], lead_position="LV").status_code == 422
    assert device(client, doc.headers, catalog["crtd"],
                  implant_date="2024-01-01").status_code == 422  # implant date needs patient
    gen = device(client, doc.headers, catalog["crtd"], patient_id=pid,
                 implant_date="2024-01-01").json()
    assert client.post(f"{API}/devices/{gen['id']}/explant", headers=doc.headers,
                       json={"explant_date": "2023-01-01"}).status_code == 422


def test_catalogue_permissions(client: TestClient, two_hospitals, catalog) -> None:  # type: ignore[no-untyped-def]
    doc = actor(client, "physician", two_hospitals[0])
    admin = actor(client, "platform_admin", None)
    assert len(client.get(f"{API}/device-models", headers=doc.headers).json()) == 2
    assert client.post(f"{API}/manufacturers", headers=doc.headers,
                       json={"code": "X", "name": "X"}).status_code == 403
    r = client.post(f"{API}/device-models", headers=admin.headers, json={
        "manufacturer_id": str(catalog["manufacturer"]), "model_number": "DEMO-ICD-1",
        "model_name": "DEMO ICD", "device_type": "ICD", "is_demo": True})
    assert r.status_code == 201 and r.json()["manufacturer"]["code"] == "DEMO_MFR"
    # Platform admin manages the catalogue but cannot register patient devices.
    assert device(client, admin.headers, catalog["crtd"]).status_code == 403
