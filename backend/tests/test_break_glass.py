from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, text, update

from app.core.db import SessionLocal, engine, utcnow
from app.models import AuditLog, BreakGlassGrant
from tests.conftest import API, actor
from tests.test_patients import register

REASON = "Patient in ED with repeated shocks; primary team unreachable"


def setup(client: TestClient, hid, catalog=None):  # type: ignore[no-untyped-def]
    owner = actor(client, "physician", hid)
    outsider = actor(client, "physician", hid)
    ha = actor(client, "hospital_admin", hid)
    pid = register(client, owner.headers).json()["id"]
    did = None
    if catalog:
        did = client.post(f"{API}/devices", headers=owner.headers, json={
            "device_model_id": str(catalog["crtd"]), "serial_number": "DEMO-SN-77",
            "patient_id": pid, "implant_date": "2024-01-01"}).json()["id"]
    return owner, outsider, ha, pid, did


def grant(client: TestClient, who, **body):  # type: ignore[no-untyped-def]
    payload = {"reason_category": "emergency", "reason": REASON, **body}
    return client.post(f"{API}/break-glass", headers=who.headers, json=payload)


def test_break_glass_grants_time_limited_audited_access(client: TestClient, two_hospitals, catalog) -> None:  # type: ignore[no-untyped-def]
    owner, outsider, ha, pid, did = setup(client, two_hospitals[0], catalog)
    assert client.get(f"{API}/patients/{pid}", headers=outsider.headers).status_code == 404
    r = grant(client, outsider, mrn="DEMO-0001", duration_minutes=60)
    assert r.status_code == 201, r.text
    g = r.json()
    assert g["patient_id"] == pid and g["is_active"] and g["reason"] == REASON
    assert g["review_outcome"] is None
    # Access to the patient and their device now works and is tagged in the audit log.
    assert client.get(f"{API}/patients/{pid}", headers=outsider.headers).status_code == 200
    assert client.get(f"{API}/devices/{did}", headers=outsider.headers).status_code == 200
    with SessionLocal() as s:
        rows = s.scalars(select(AuditLog).where(AuditLog.actor_user_id == outsider.user_id)).all()
    by_action = {r.action: r for r in rows}
    assert by_action["break_glass.grant"].details["flagged_for_review"] is True
    assert by_action["patient.read"].details["access"] == "break_glass"
    assert by_action["device.read"].details["access"] == "break_glass"
    assert all(REASON not in str(r.details) for r in rows)  # reason text never in audit log
    # A second grant while one is active is refused.
    assert grant(client, outsider, patient_id=pid).status_code == 409


def test_break_glass_expires(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    _, outsider, _, pid, _ = setup(client, two_hospitals[0])
    gid = grant(client, outsider, patient_id=pid).json()["id"]
    with engine.begin() as c:  # simulate the clock passing the expiry
        c.execute(update(BreakGlassGrant).where(BreakGlassGrant.id == gid).values(
            granted_at=utcnow() - timedelta(hours=5), expires_at=utcnow() - timedelta(hours=1)))
    assert client.get(f"{API}/patients/{pid}", headers=outsider.headers).status_code == 404
    mine = client.get(f"{API}/break-glass", headers=outsider.headers).json()
    assert [m["is_active"] for m in mine] == [False]


def test_end_early_and_review_queue(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    owner, outsider, ha, pid, _ = setup(client, two_hospitals[0])
    gid = grant(client, outsider, patient_id=pid).json()["id"]
    r = client.post(f"{API}/break-glass/{gid}/end", headers=outsider.headers)
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert client.get(f"{API}/patients/{pid}", headers=outsider.headers).status_code == 404
    # Other physicians cannot see or end someone else's grant.
    assert client.post(f"{API}/break-glass/{gid}/end", headers=owner.headers).status_code == 404
    assert client.get(f"{API}/break-glass", headers=owner.headers).json() == []
    # The hospital admin's queue holds it until reviewed.
    queue = client.get(f"{API}/break-glass", headers=ha.headers,
                       params={"pending_review": True}).json()
    assert [q["id"] for q in queue] == [gid]
    assert client.post(f"{API}/break-glass/{gid}/review", headers=outsider.headers,
                       json={"outcome": "appropriate"}).status_code == 403
    r = client.post(f"{API}/break-glass/{gid}/review", headers=ha.headers,
                    json={"outcome": "appropriate", "note": "Confirmed with ED rota"})
    assert r.status_code == 200 and r.json()["review_note"] == "Confirmed with ED rota"
    assert client.post(f"{API}/break-glass/{gid}/review", headers=ha.headers,
                       json={"outcome": "appropriate"}).status_code == 409
    assert client.get(f"{API}/break-glass", headers=ha.headers,
                      params={"pending_review": True}).json() == []


def test_inappropriate_review_revokes_access(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    _, outsider, ha, pid, _ = setup(client, two_hospitals[0])
    gid = grant(client, outsider, patient_id=pid).json()["id"]
    client.post(f"{API}/break-glass/{gid}/review", headers=ha.headers,
                json={"outcome": "inappropriate"})
    assert client.get(f"{API}/patients/{pid}", headers=outsider.headers).status_code == 404


def test_break_glass_rules(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a, b = two_hospitals
    owner, outsider, ha, pid, _ = setup(client, a)
    nurse = actor(client, "nurse", a)
    other_hosp = actor(client, "physician", b)
    assert grant(client, outsider, patient_id=pid, reason="too short").status_code == 422
    assert grant(client, outsider, patient_id=pid, mrn="DEMO-0001").status_code == 422
    assert grant(client, outsider, patient_id=pid, duration_minutes=600).status_code == 422
    assert grant(client, owner, patient_id=pid).status_code == 409      # already on care team
    assert grant(client, nurse, patient_id=pid).status_code == 403      # physicians only
    assert grant(client, ha, patient_id=pid).status_code == 403         # admins already have access
    assert grant(client, other_hosp, patient_id=pid).status_code == 404  # never across hospitals
    assert grant(client, outsider, mrn="NOPE-1").status_code == 404
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM break_glass_grants")).scalar_one() == 0
