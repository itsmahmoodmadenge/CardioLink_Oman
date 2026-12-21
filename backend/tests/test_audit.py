import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.db import engine
from tests.conftest import API, actor


def test_audit_log_is_append_only(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    actor(client, "physician", two_hospitals[0])  # generates audit rows
    with pytest.raises(DBAPIError), engine.begin() as c:
        c.execute(text("UPDATE audit_logs SET action = 'tampered'"))
    with pytest.raises(DBAPIError), engine.begin() as c:
        c.execute(text("DELETE FROM audit_logs"))
    with pytest.raises(DBAPIError), engine.begin() as c:
        c.execute(text("TRUNCATE audit_logs"))


def test_permission_denials_are_audited(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    nurse = actor(client, "nurse", two_hospitals[0])
    assert client.get(f"{API}/users", headers=nurse.headers).status_code == 403
    with engine.connect() as c:
        n = c.execute(text("SELECT count(*) FROM audit_logs WHERE action = 'authz.denied' "
                           "AND actor_user_id = :u"), {"u": nurse.user_id}).scalar_one()
    assert n == 1


def test_hospital_admin_reads_only_own_hospital_audit(client: TestClient, two_hospitals) -> None:  # type: ignore[no-untyped-def]
    a, b = two_hospitals
    actor(client, "physician", b)
    ha = actor(client, "hospital_admin", a)
    rows = client.get(f"{API}/audit-logs", headers=ha.headers).json()
    assert rows and all(r["hospital_id"] == str(a) for r in rows)
    doc = actor(client, "physician", a)
    assert client.get(f"{API}/audit-logs", headers=doc.headers).status_code == 403
