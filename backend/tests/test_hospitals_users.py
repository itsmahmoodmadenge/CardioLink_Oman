from fastapi.testclient import TestClient

from tests.conftest import API, PASSWORD, actor, make_hospital


def test_platform_admin_creates_hospital(client: TestClient) -> None:
    admin = actor(client, "platform_admin", None)
    r = client.post(f"{API}/hospitals", headers=admin.headers, json={
        "code": "DEMO-MCT-01", "name_en": "DEMO Muscat Heart Centre",
        "name_ar": "مركز مسقط للقلب (تجريبي)", "governorate": "Muscat", "is_demo": True})
    assert r.status_code == 201, r.text
    assert r.json()["country_code"] == "OM" and r.json()["timezone"] == "Asia/Muscat"
    dup = client.post(f"{API}/hospitals", headers=admin.headers,
                      json={"code": "DEMO-MCT-01", "name_en": "Other"})
    assert dup.status_code == 409


def test_hospital_creation_validation(client: TestClient) -> None:
    admin = actor(client, "platform_admin", None)
    r = client.post(f"{API}/hospitals", headers=admin.headers, json={"code": "bad code!"})
    assert r.status_code == 422
    assert "errors" in r.json()


def test_non_platform_roles_cannot_create_hospitals(client: TestClient) -> None:
    hid = make_hospital()
    for role in ("hospital_admin", "physician", "nurse"):
        a = actor(client, role, hid)
        r = client.post(f"{API}/hospitals", headers=a.headers,
                        json={"code": "X-1", "name_en": "Nope"})
        assert r.status_code == 403, role


def test_hospital_users_see_only_their_hospital(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a_id, b_id = two_hospitals
    doc = actor(client, "physician", a_id)
    listed = client.get(f"{API}/hospitals", headers=doc.headers).json()
    assert [h["id"] for h in listed] == [str(a_id)]
    assert client.get(f"{API}/hospitals/{b_id}", headers=doc.headers).status_code == 404
    admin = actor(client, "platform_admin", None)
    assert len(client.get(f"{API}/hospitals", headers=admin.headers).json()) == 2


def test_user_provisioning_chain(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a_id, b_id = two_hospitals
    admin = actor(client, "platform_admin", None)
    # Platform admin -> hospital admin
    r = client.post(f"{API}/users", headers=admin.headers, json={
        "email": "ha@demo.example.org", "password": PASSWORD, "role": "hospital_admin",
        "full_name": "DEMO Hospital Admin", "hospital_id": str(a_id)})
    assert r.status_code == 201, r.text
    # Platform admin cannot create clinicians directly
    r = client.post(f"{API}/users", headers=admin.headers, json={
        "email": "x@demo.example.org", "password": PASSWORD, "role": "physician",
        "full_name": "X", "hospital_id": str(a_id)})
    assert r.status_code == 403

    from tests.conftest import Actor, login_with_mfa
    t = login_with_mfa(client, "ha@demo.example.org")
    ha = Actor(r.json().get("id"), "ha@demo.example.org", a_id, t["access_token"])
    # Hospital admin tries to create a physician in hospital B: hospital_id is ignored.
    r = client.post(f"{API}/users", headers=ha.headers, json={
        "email": "doc@demo.example.org", "password": PASSWORD, "role": "physician",
        "full_name": "DEMO Dr", "hospital_id": str(b_id)})
    assert r.status_code == 201 and r.json()["hospital_id"] == str(a_id)
    # Hospital admin cannot create another hospital admin
    r = client.post(f"{API}/users", headers=ha.headers, json={
        "email": "ha2@demo.example.org", "password": PASSWORD, "role": "hospital_admin",
        "full_name": "X"})
    assert r.status_code == 403
    # Weak password rejected
    r = client.post(f"{API}/users", headers=ha.headers, json={
        "email": "weak@demo.example.org", "password": "alllowercaseletters", "role": "nurse",
        "full_name": "X"})
    assert r.status_code == 422


def test_staff_cannot_create_users_and_admin_lists_only_own_hospital(
        client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a_id, b_id = two_hospitals
    nurse = actor(client, "nurse", a_id)
    r = client.post(f"{API}/users", headers=nurse.headers, json={
        "email": "n2@demo.example.org", "password": PASSWORD, "role": "nurse",
        "full_name": "X"})
    assert r.status_code == 403
    actor(client, "physician", b_id)
    ha = actor(client, "hospital_admin", a_id)
    users = client.get(f"{API}/users", headers=ha.headers).json()
    assert users and all(u["hospital_id"] == str(a_id) for u in users)


def test_deactivation(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a_id, b_id = two_hospitals
    ha = actor(client, "hospital_admin", a_id)
    doc = actor(client, "physician", a_id)
    other = actor(client, "physician", b_id)
    assert client.post(f"{API}/users/{other.user_id}/deactivate",
                       headers=ha.headers).status_code == 404
    assert client.post(f"{API}/users/{ha.user_id}/deactivate",
                       headers=ha.headers).status_code == 403
    r = client.post(f"{API}/users/{doc.user_id}/deactivate", headers=ha.headers)
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert client.get(f"{API}/auth/me", headers=doc.headers).status_code == 401
