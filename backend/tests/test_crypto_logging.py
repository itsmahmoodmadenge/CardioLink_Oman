import json

import pytest

from app.core import crypto
from app.core.config import Settings
from app.core.logging import redact_phi


def test_encrypt_roundtrip_and_context_binding() -> None:
    token = crypto.encrypt("12345678", context="patients.national_id")
    assert b"12345678" not in token
    assert crypto.decrypt(token, context="patients.national_id") == "12345678"
    with pytest.raises(Exception):
        crypto.decrypt(token, context="devices.serial_number")


def test_encryption_is_randomised() -> None:
    a = crypto.encrypt("same", context="x")
    b = crypto.encrypt("same", context="x")
    assert a != b


def test_blind_index_normalises_and_separates_contexts() -> None:
    a = crypto.blind_index("ab-12 34", context="c1")
    assert a == crypto.blind_index("AB1234", context="c1")
    assert a != crypto.blind_index("AB1234", context="c2")


def test_log_redaction() -> None:
    out = redact_phi(None, "info", {"event": "x", "national_id": "123", "first_name": "A",
                                    "patient_id": "uuid-ok"})
    assert out["national_id"] == "[REDACTED]" and out["first_name"] == "[REDACTED]"
    assert out["patient_id"] == "uuid-ok"
    json.dumps(dict(out))


def test_production_refuses_dev_secrets() -> None:
    s = Settings(environment="production")
    with pytest.raises(RuntimeError):
        s.assert_production_safe()
