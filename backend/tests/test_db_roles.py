"""Least-privilege runtime role. Needs a pre-created login role (an admin step), so it runs
only when CARDIOLINK_TEST_APP_ROLE / CARDIOLINK_TEST_APP_ROLE_PASSWORD are set (CI sets them)."""

import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.db_grants import apply, grant_statements

ROLE = os.environ.get("CARDIOLINK_TEST_APP_ROLE")
PASSWORD = os.environ.get("CARDIOLINK_TEST_APP_ROLE_PASSWORD")


def test_role_name_is_validated() -> None:
    with pytest.raises(ValueError):
        grant_statements('x"; DROP TABLE users; --')


@pytest.mark.skipif(not (ROLE and PASSWORD), reason="app role not provisioned")
def test_app_role_cannot_tamper_with_audit_or_schema(two_hospitals) -> None:  # type: ignore[no-untyped-def]
    assert ROLE and PASSWORD
    owner_url = get_settings().database_url
    apply(ROLE, owner_url)
    app_url = make_url(owner_url).set(username=ROLE, password=PASSWORD)
    engine = create_engine(app_url)
    try:
        with engine.begin() as c:  # ordinary row access works
            assert c.execute(text("SELECT count(*) FROM hospitals")).scalar_one() == 2
            c.execute(text("INSERT INTO audit_logs (id, action, outcome) "
                           "VALUES (gen_random_uuid(), 'test.role', 'success')"))
        for stmt in ("UPDATE audit_logs SET action = 'x'", "DELETE FROM audit_logs",
                     "TRUNCATE hospitals CASCADE", "CREATE TABLE evil (id int)",
                     "DROP TABLE patients", "DELETE FROM alembic_version"):
            with pytest.raises(DBAPIError, match="permission denied|must be owner"), \
                    engine.begin() as c:
                c.execute(text(stmt))
    finally:
        engine.dispose()
