"""Test fixtures. Tests run against a real PostgreSQL database (cardiolink_test).

The schema is built by running the real Alembic migration once per session, so
the migration itself is under test.
"""

import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

os.environ.setdefault(
    "CARDIOLINK_DATABASE_URL",
    "postgresql+psycopg://cardiolink:cardiolink_dev@localhost:5432/cardiolink_test",
)
os.environ["CARDIOLINK_ENVIRONMENT"] = "test"
os.environ["CARDIOLINK_MFA_ENFORCED"] = "true"
os.environ["CARDIOLINK_LOGIN_RATE_LIMIT_PER_MINUTE"] = "1000"

import pyotp  # noqa: E402
import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.db import SessionLocal, engine  # noqa: E402
from app.core.rate_limit import login_limiter  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Hospital, User  # noqa: E402

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASSWORD = "Str0ng!Passw0rd"
API = "/api/v1"
MUTABLE_TABLES = [
    "report_reviews", "device_events", "device_measurements", "device_reports",
    "transmissions", "integration_connections", "appointments", "consents", "devices",
    "device_models", "manufacturers", "patient_search_tokens", "patient_doctors", "patients",
    "break_glass_grants", "user_sessions", "users",
    "hospitals",
]


@pytest.fixture(scope="session", autouse=True)
def migrated_db() -> Iterator[None]:
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND_DIR, "alembic"))
    cfg.attributes["url"] = get_settings().database_url
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_tables() -> Iterator[None]:
    # audit_logs is append-only (trigger blocks TRUNCATE) and is deliberately kept;
    # tests that inspect it filter by resource id or actor.
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(MUTABLE_TABLES)} RESTART IDENTITY CASCADE"))
    login_limiter.reset()
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@dataclass
class Actor:
    user_id: uuid.UUID
    email: str
    hospital_id: uuid.UUID | None
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


def make_hospital(code: str = "HOSP-A", is_demo: bool = True) -> uuid.UUID:
    with SessionLocal() as s, s.begin():
        h = Hospital(code=code, name_en=f"DEMO {code}", name_ar="مستشفى تجريبي",
                     is_demo=is_demo)
        s.add(h)
        s.flush()
        return h.id


def make_user(role: str, hospital_id: uuid.UUID | None, email: str | None = None,
              active: bool = True) -> tuple[uuid.UUID, str]:
    email = email or f"{role}.{uuid.uuid4().hex[:8]}@demo.example.org"
    with SessionLocal() as s, s.begin():
        u = User(email=email, password_hash=hash_password(PASSWORD), role=role,
                 full_name=f"DEMO {role}", hospital_id=hospital_id, is_demo=True,
                 is_active=active)
        s.add(u)
        s.flush()
        return u.id, email


def totp_code(secret: str, offset_steps: int = 0) -> str:
    t = pyotp.TOTP(secret)
    import time
    return t.at(int(time.time()) + offset_steps * t.interval)


def login_with_mfa(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, Any]:
    """Full clinical login: password -> TOTP enrollment -> verify. Returns token pair."""
    r = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "mfa_enrollment_required"
    enroll = client.post(f"{API}/auth/mfa/enroll", json={"mfa_token": body["mfa_token"]})
    assert enroll.status_code == 200, enroll.text
    secret = enroll.json()["secret"]
    code = totp_code(secret)
    v = client.post(f"{API}/auth/mfa/verify",
                    json={"mfa_token": body["mfa_token"], "code": code})
    assert v.status_code == 200, v.text
    tokens: dict[str, Any] = v.json()
    tokens["_totp_secret"] = secret
    tokens["_totp_code_used"] = code
    return tokens


def actor(client: TestClient, role: str, hospital_id: uuid.UUID | None) -> Actor:
    uid, email = make_user(role, hospital_id)
    tokens = login_with_mfa(client, email)
    return Actor(uid, email, hospital_id, tokens["access_token"])


@pytest.fixture
def two_hospitals() -> tuple[uuid.UUID, uuid.UUID]:
    return make_hospital("HOSP-A"), make_hospital("HOSP-B")


@pytest.fixture
def catalog() -> dict[str, uuid.UUID]:
    """DEMO manufacturer + models. Real manufacturer names, fictional model numbers."""
    from app.models import DeviceModel, Manufacturer
    with SessionLocal() as s, s.begin():
        m = Manufacturer(code="DEMO_MFR", name="DEMO Manufacturer")
        s.add(m)
        s.flush()
        crtd = DeviceModel(manufacturer_id=m.id, model_number="DEMO-CRTD-1",
                           model_name="DEMO CRT-D Alpha", device_type="CRT-D", is_demo=True)
        lead = DeviceModel(manufacturer_id=m.id, model_number="DEMO-LEAD-1",
                           model_name="DEMO LV Lead", device_type="LEAD", is_demo=True)
        s.add_all([crtd, lead])
        s.flush()
        return {"manufacturer": m.id, "crtd": crtd.id, "lead": lead.id}
