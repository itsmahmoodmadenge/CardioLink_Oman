"""Audit logging. Writes in the caller's transaction so audit and data commit together.

For denied/failed events (where the request transaction rolls back) use
`record_independent`, which commits in its own session.
"""

import ipaddress
import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models.audit import AuditLog


def client_ip(request: Request) -> str | None:
    """Client IP if it parses as an IP address (behind a proxy, configure trusted headers)."""
    host = request.client.host if request.client else None
    try:
        return str(ipaddress.ip_address(host)) if host else None
    except ValueError:
        return None


def _ctx(request: Request | None) -> dict[str, Any]:
    if request is None:
        return {}
    return {
        "ip_address": client_ip(request),
        "user_agent": (request.headers.get("user-agent") or "")[:300] or None,
        "request_id": getattr(request.state, "request_id", None),
    }


def _entry(action: str, *, outcome: str, actor_user_id: uuid.UUID | None,
           actor_role: str | None, hospital_id: uuid.UUID | None, resource_type: str | None,
           resource_id: uuid.UUID | str | None, request: Request | None,
           details: dict[str, Any] | None) -> AuditLog:
    return AuditLog(
        action=action, outcome=outcome, actor_user_id=actor_user_id, actor_role=actor_role,
        hospital_id=hospital_id, resource_type=resource_type,
        resource_id=str(resource_id) if resource_id else None, details=details or {},
        **_ctx(request),
    )


def record(db: Session, action: str, *, outcome: str = "success",
           actor_user_id: uuid.UUID | None = None, actor_role: str | None = None,
           hospital_id: uuid.UUID | None = None, resource_type: str | None = None,
           resource_id: uuid.UUID | str | None = None, request: Request | None = None,
           details: dict[str, Any] | None = None) -> None:
    db.add(_entry(action, outcome=outcome, actor_user_id=actor_user_id, actor_role=actor_role,
                  hospital_id=hospital_id, resource_type=resource_type,
                  resource_id=resource_id, request=request, details=details))


def record_independent(action: str, **kwargs: Any) -> None:
    with SessionLocal() as s, s.begin():
        record(s, action, **kwargs)
