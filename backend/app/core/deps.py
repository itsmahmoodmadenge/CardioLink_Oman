"""Request dependencies: authentication, current user, permission checks."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.db import DbSession
from app.core.errors import Forbidden, Unauthorized
from app.core.permissions import Perm, has_perm
from app.core.security import decode_token
from app.models.enums import Role
from app.models.identity import User
from app.modules.audit import service as audit

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    role: str
    hospital_id: uuid.UUID | None

    @property
    def is_platform_admin(self) -> bool:
        return self.role == Role.PLATFORM_ADMIN

    def hospital_scope(self) -> uuid.UUID:
        """The single hospital this user may access clinical data for."""
        if self.hospital_id is None:
            raise Forbidden("This account has no hospital scope")
        return self.hospital_id


def get_current_user(
    request: Request,
    db: DbSession,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> CurrentUser:
    if creds is None or creds.scheme.lower() != "bearer":
        raise Unauthorized()
    try:
        payload = decode_token(creds.credentials, "access")
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise Unauthorized("Invalid or expired token") from exc
    # Re-check account state every request so deactivation takes effect immediately.
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Account is not active")
    current = CurrentUser(id=user.id, role=user.role, hospital_id=user.hospital_id)
    request.state.user = current
    return current


def require(perm: Perm) -> Callable[..., CurrentUser]:
    def _dep(request: Request, user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not has_perm(user.role, perm):
            audit.record_independent(
                "authz.denied", outcome="denied", actor_user_id=user.id, actor_role=user.role,
                hospital_id=user.hospital_id, request=request, details={"permission": perm.value},
            )
            raise Forbidden()
        return user

    return _dep
