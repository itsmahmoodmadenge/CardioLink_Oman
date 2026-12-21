"""Structured JSON logging with PHI redaction.

Rule: application code logs identifiers (UUIDs) and event names, never patient
attributes. The redaction processor is a safety net for mistakes, not a licence
to log PHI.
"""

import logging
import sys
from collections.abc import MutableMapping
from typing import Any

import structlog

SENSITIVE_KEYS = {
    "password", "new_password", "token", "access_token", "refresh_token", "mfa_token",
    "authorization", "secret", "totp_secret", "code", "national_id", "serial_number",
    "first_name", "last_name", "first_name_ar", "last_name_ar", "full_name", "date_of_birth",
    "dob", "phone", "email", "mrn", "address", "name",
}


def redact_phi(_: Any, __: str, event_dict: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    for key in list(event_dict.keys()):
        if key.lower() in SENSITIVE_KEYS:
            event_dict[key] = "[REDACTED]"
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            redact_phi,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        cache_logger_on_first_use=True,
    )
