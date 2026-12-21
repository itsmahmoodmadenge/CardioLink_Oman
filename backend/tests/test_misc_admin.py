from fastapi.testclient import TestClient

from tests.conftest import API, PASSWORD, actor, login_with_mfa, make_hospital, make_user


def test_password_change_revokes_sessions_and_enforces_policy(client: TestClient) -> None:
    hid = make_hospital()
    _, email = make_user("physician", hid)
    t = login_with_mfa(client, email)
    h = {"Authorization": f"Bearer {t['access_token']}"}
    new = "N3w!Passw0rd-xyz"
    assert client.post(f"{API}/auth/password", headers=h, json={
        "current_password": "wrong", "new_password": new}).status_code == 401
    assert client.post(f"{API}/auth/password", headers=h, json={
        "current_password": PASSWORD, "new_password": "short"}).status_code == 422
    assert client.post(f"{API}/auth/password", headers=h, json={
        "current_password": PASSWORD, "new_password": PASSWORD}).status_code == 422
    assert client.post(f"{API}/auth/password", headers=h, json={
        "current_password": PASSWORD, "new_password": new}).status_code == 204
    assert client.post(f"{API}/auth/refresh",
                       json={"refresh_token": t["refresh_token"]}).status_code == 401
    old = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert old.status_code == 401
    ok = client.post(f"{API}/auth/login", json={"email": email, "password": new})
    assert ok.json()["status"] == "mfa_required"


def test_hospital_update_by_platform_admin_only(client: TestClient) -> None:
    hid = make_hospital()
    admin = actor(client, "platform_admin", None)
    ha = actor(client, "hospital_admin", hid)
    r = client.patch(f"{API}/hospitals/{hid}", headers=admin.headers,
                     json={"governorate": "Dhofar", "name_ar": "مستشفى"})
    assert r.status_code == 200 and r.json()["governorate"] == "Dhofar"
    assert client.patch(f"{API}/hospitals/{hid}", headers=ha.headers,
                        json={"governorate": "X"}).status_code == 403
    assert client.get(f"{API}/hospitals/{hid}", headers=ha.headers).status_code == 200


def test_manufacturer_catalogue_management(client: TestClient) -> None:
    admin = actor(client, "platform_admin", None)
    r = client.post(f"{API}/manufacturers", headers=admin.headers,
                    json={"code": "DEMO_X", "name": "DEMO X"})
    assert r.status_code == 201
    assert client.post(f"{API}/manufacturers", headers=admin.headers,
                       json={"code": "DEMO_X", "name": "dup"}).status_code == 409
    names = [m["code"] for m in client.get(f"{API}/manufacturers", headers=admin.headers).json()]
    assert names == ["DEMO_X"]
