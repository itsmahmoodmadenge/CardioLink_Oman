import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import AuditLog, User
from tests.conftest import API, PASSWORD, login_with_mfa, make_hospital, make_user, totp_code


def test_doctor_full_login_flow_with_mfa(client: TestClient) -> None:
    hid = make_hospital()
    uid, email = make_user("physician", hid)
    tokens = login_with_mfa(client, email)
    me = client.get(f"{API}/auth/me",
                    headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200
    assert me.json()["id"] == str(uid) and me.json()["mfa_enabled"] is True

    # Second login now requires a TOTP code (not enrollment).
    r = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert r.json()["status"] == "mfa_required" and r.json()["tokens"] is None
    # Replaying the code already used at enrollment is rejected...
    # (Reuse the exact code string: recomputing it could cross a 30 s step boundary.)
    replay = client.post(f"{API}/auth/mfa/verify", json={
        "mfa_token": r.json()["mfa_token"], "code": tokens["_totp_code_used"]})
    assert replay.status_code == 401
    # ...but a code from a later time-step is accepted.
    ok = client.post(f"{API}/auth/mfa/verify", json={
        "mfa_token": r.json()["mfa_token"], "code": totp_code(tokens["_totp_secret"], 1)})
    assert ok.status_code == 200, ok.text


def test_password_only_login_never_issues_tokens_to_clinical_users(client: TestClient) -> None:
    hid = make_hospital()
    _, email = make_user("nurse", hid)
    body = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).json()
    assert body["status"] == "mfa_enrollment_required" and body["tokens"] is None
    # The MFA token cannot be used as an access token.
    r = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {body['mfa_token']}"})
    assert r.status_code == 401


def test_wrong_password_and_unknown_user_give_same_error(client: TestClient) -> None:
    hid = make_hospital()
    _, email = make_user("physician", hid)
    a = client.post(f"{API}/auth/login", json={"email": email, "password": "wrong-Passw0rd!"})
    b = client.post(f"{API}/auth/login",
                    json={"email": "nobody@demo.example.org", "password": "x"})
    assert a.status_code == b.status_code == 401
    assert a.json()["detail"] == b.json()["detail"]


def test_account_lockout(client: TestClient) -> None:
    hid = make_hospital()
    uid, email = make_user("physician", hid)
    for _ in range(get_settings().login_max_failed_attempts):
        client.post(f"{API}/auth/login", json={"email": email, "password": "wrong-Passw0rd!"})
    # Correct password is refused while locked.
    r = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 401
    with SessionLocal() as s:
        assert s.get(User, uid).locked_until is not None  # type: ignore[union-attr]


def test_login_rate_limit(client: TestClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(get_settings(), "login_rate_limit_per_minute", 3)
    statuses = [client.post(f"{API}/auth/login",
                            json={"email": "x@demo.example.org", "password": "x"}).status_code
                for _ in range(5)]
    assert statuses[:3] == [401, 401, 401] and statuses[3:] == [429, 429]


def test_refresh_rotation_and_reuse_detection(client: TestClient) -> None:
    hid = make_hospital()
    _, email = make_user("physician", hid)
    t1 = login_with_mfa(client, email)
    r2 = client.post(f"{API}/auth/refresh", json={"refresh_token": t1["refresh_token"]})
    assert r2.status_code == 200
    t2 = r2.json()
    assert t2["refresh_token"] != t1["refresh_token"]
    # Reusing the rotated token is treated as theft: it fails and revokes t2 as well.
    assert client.post(f"{API}/auth/refresh",
                       json={"refresh_token": t1["refresh_token"]}).status_code == 401
    assert client.post(f"{API}/auth/refresh",
                       json={"refresh_token": t2["refresh_token"]}).status_code == 401


def test_logout_revokes_refresh(client: TestClient) -> None:
    hid = make_hospital()
    _, email = make_user("physician", hid)
    t = login_with_mfa(client, email)
    h = {"Authorization": f"Bearer {t['access_token']}"}
    assert client.post(f"{API}/auth/logout", json={"refresh_token": t["refresh_token"]},
                       headers=h).status_code == 204
    assert client.post(f"{API}/auth/refresh",
                       json={"refresh_token": t["refresh_token"]}).status_code == 401


def test_deactivated_user_access_token_stops_working(client: TestClient) -> None:
    hid = make_hospital()
    uid, email = make_user("physician", hid)
    t = login_with_mfa(client, email)
    with SessionLocal() as s, s.begin():
        s.get(User, uid).is_active = False  # type: ignore[union-attr]
    r = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {t['access_token']}"})
    assert r.status_code == 401


def test_auth_events_are_audited_without_secrets(client: TestClient) -> None:
    hid = make_hospital()
    uid, email = make_user("physician", hid)
    login_with_mfa(client, email)
    with SessionLocal() as s:
        rows = s.scalars(select(AuditLog).where(AuditLog.actor_user_id == uid)).all()
    actions = {r.action for r in rows}
    assert {"auth.mfa.enrolled", "auth.login"} <= actions
    blob = " ".join(str(r.details) for r in rows)
    assert PASSWORD not in blob and email not in blob
    assert all(isinstance(r.actor_user_id, uuid.UUID) for r in rows)
