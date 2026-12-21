import uuid
from datetime import timedelta

import jwt
from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import get_settings
from app.core.db import utcnow
from app.core.errors import TooManyRequests, Unauthorized, ValidationFailed
from app.core.rate_limit import login_limiter
from app.core.security import (
    create_token,
    decode_token,
    hash_password,
    needs_rehash,
    new_opaque_token,
    new_totp_secret,
    sha256_hex,
    totp_uri,
    verify_password,
    verify_totp,
)
from app.models.enums import CLINICAL_ROLES, Role
from app.models.identity import User, UserSession
from app.modules.audit import service as audit
from app.modules.auth.schemas import LoginResponse, MfaEnrollResponse, TokenPair

TOTP_CONTEXT = "users.totp_secret"
GENERIC_LOGIN_ERROR = "Invalid credentials"


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _issue_tokens(db: Session, user: User, request: Request) -> TokenPair:
    s = get_settings()
    refresh = new_opaque_token()
    now = utcnow()
    db.add(UserSession(
        user_id=user.id, refresh_token_hash=sha256_hex(refresh), created_at=now,
        expires_at=now + timedelta(seconds=s.refresh_token_ttl_seconds),
        ip_address=audit.client_ip(request),
        user_agent=(request.headers.get("user-agent") or "")[:300] or None,
    ))
    access = create_token(str(user.id), "access", s.access_token_ttl_seconds,
                          role=user.role, hid=str(user.hospital_id) if user.hospital_id else None)
    user.last_login_at = now
    return TokenPair(access_token=access, refresh_token=refresh,
                     expires_in=s.access_token_ttl_seconds)


def _register_failure(user: User) -> None:
    s = get_settings()
    user.failed_login_count += 1
    if user.failed_login_count >= s.login_max_failed_attempts:
        user.locked_until = utcnow() + timedelta(seconds=s.login_lockout_seconds)
        user.failed_login_count = 0


def _is_locked(user: User) -> bool:
    return user.locked_until is not None and user.locked_until > utcnow()


def login(db: Session, email: str, password: str, request: Request) -> LoginResponse:
    s = get_settings()
    email_norm = email.strip().lower()
    ip = _client_ip(request)
    if not (login_limiter.hit(f"ip:{ip}", s.login_rate_limit_per_minute)
            and login_limiter.hit(f"acct:{sha256_hex(email_norm)}",
                                  s.login_rate_limit_per_minute)):
        audit.record_independent("auth.login", outcome="rate_limited", request=request)
        raise TooManyRequests("Too many login attempts. Try again later.")

    user = db.scalar(select(User).where(User.email == email_norm))
    password_ok = verify_password(password, user.password_hash if user else None)

    if user is None or not user.is_active or _is_locked(user) or not password_ok:
        if user is not None and user.is_active and not _is_locked(user):
            _register_failure(user)
            db.commit()  # persist the failure counter even though we raise
        audit.record_independent(
            "auth.login", outcome="failure", actor_user_id=user.id if user else None,
            hospital_id=user.hospital_id if user else None, request=request,
            details={"reason": "locked" if user and _is_locked(user) else "bad_credentials"})
        raise Unauthorized(GENERIC_LOGIN_ERROR)

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    clinical = Role(user.role) in CLINICAL_ROLES
    if user.mfa_enabled:
        token = create_token(str(user.id), "mfa", s.mfa_token_ttl_seconds)
        audit.record(db, "auth.login.password_ok", actor_user_id=user.id, actor_role=user.role,
                     hospital_id=user.hospital_id, request=request)
        return LoginResponse(status="mfa_required", mfa_token=token)
    if clinical and s.mfa_enforced:
        token = create_token(str(user.id), "mfa_enroll", s.mfa_token_ttl_seconds)
        audit.record(db, "auth.login.mfa_enrollment_required", actor_user_id=user.id,
                     actor_role=user.role, hospital_id=user.hospital_id, request=request)
        return LoginResponse(status="mfa_enrollment_required", mfa_token=token)

    user.failed_login_count = 0
    tokens = _issue_tokens(db, user, request)
    audit.record(db, "auth.login", actor_user_id=user.id, actor_role=user.role,
                 hospital_id=user.hospital_id, request=request)
    return LoginResponse(status="authenticated", tokens=tokens)


def _user_from_mfa_token(db: Session, token: str, types: set[str]) -> tuple[User, str]:
    payload = None
    for t in types:
        try:
            payload = decode_token(token, t)
            break
        except jwt.PyJWTError:
            continue
    if payload is None:
        raise Unauthorized("Invalid or expired MFA token")
    user = db.get(User, uuid.UUID(payload["sub"]))
    if user is None or not user.is_active or _is_locked(user):
        raise Unauthorized("Invalid or expired MFA token")
    return user, payload["typ"]


def mfa_enroll(db: Session, mfa_token: str, request: Request) -> MfaEnrollResponse:
    user, _ = _user_from_mfa_token(db, mfa_token, {"mfa_enroll"})
    secret = new_totp_secret()
    user.totp_secret_enc = crypto.encrypt(secret, context=TOTP_CONTEXT)
    audit.record(db, "auth.mfa.enroll_started", actor_user_id=user.id, actor_role=user.role,
                 hospital_id=user.hospital_id, request=request)
    return MfaEnrollResponse(secret=secret, otpauth_uri=totp_uri(secret, user.email))


def mfa_verify(db: Session, mfa_token: str, code: str, request: Request) -> TokenPair:
    user, typ = _user_from_mfa_token(db, mfa_token, {"mfa", "mfa_enroll"})
    if user.totp_secret_enc is None:
        raise Unauthorized("MFA enrollment has not been started")
    secret = crypto.decrypt(user.totp_secret_enc, context=TOTP_CONTEXT)
    step = verify_totp(secret, code, user.totp_last_step)
    if step is None:
        _register_failure(user)
        db.commit()
        audit.record_independent("auth.mfa.verify", outcome="failure", actor_user_id=user.id,
                                 hospital_id=user.hospital_id, request=request)
        raise Unauthorized("Invalid MFA code")
    user.totp_last_step = step
    if typ == "mfa_enroll":
        user.mfa_enabled = True
        audit.record(db, "auth.mfa.enrolled", actor_user_id=user.id, actor_role=user.role,
                     hospital_id=user.hospital_id, request=request)
    user.failed_login_count = 0
    tokens = _issue_tokens(db, user, request)
    audit.record(db, "auth.login", actor_user_id=user.id, actor_role=user.role,
                 hospital_id=user.hospital_id, request=request, details={"mfa": True})
    return tokens


def refresh(db: Session, refresh_token: str, request: Request) -> TokenPair:
    token_hash = sha256_hex(refresh_token)
    session = db.scalar(select(UserSession).where(UserSession.refresh_token_hash == token_hash)
                        .with_for_update())
    now = utcnow()
    if session is None:
        raise Unauthorized("Invalid refresh token")
    if session.revoked_at is not None:
        # Reuse of a rotated/revoked token: assume theft, revoke every session of this user.
        db.execute(update(UserSession).where(UserSession.user_id == session.user_id,
                                             UserSession.revoked_at.is_(None))
                   .values(revoked_at=now))
        db.commit()
        audit.record_independent("auth.refresh.reuse_detected", outcome="denied",
                                 actor_user_id=session.user_id, request=request)
        raise Unauthorized("Invalid refresh token")
    if session.expires_at <= now:
        raise Unauthorized("Refresh token expired")
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Account is not active")
    tokens = _issue_tokens(db, user, request)
    db.flush()
    new_session = db.scalar(select(UserSession).where(
        UserSession.refresh_token_hash == sha256_hex(tokens.refresh_token)))
    session.revoked_at = now
    session.replaced_by_id = new_session.id if new_session else None
    audit.record(db, "auth.refresh", actor_user_id=user.id, actor_role=user.role,
                 hospital_id=user.hospital_id, request=request)
    return tokens


def logout(db: Session, refresh_token: str, user_id: uuid.UUID, request: Request) -> None:
    session = db.scalar(select(UserSession).where(
        UserSession.refresh_token_hash == sha256_hex(refresh_token),
        UserSession.user_id == user_id))
    if session and session.revoked_at is None:
        session.revoked_at = utcnow()
    audit.record(db, "auth.logout", actor_user_id=user_id, request=request)


def change_password(db: Session, user_id: uuid.UUID, current_password: str, new_password: str,
                    request: Request) -> None:
    """Change own password. Revokes every refresh session so other devices must log in again."""
    user = db.get(User, user_id)
    if user is None or not verify_password(current_password, user.password_hash):
        audit.record_independent("auth.password_change", outcome="failure",
                                 actor_user_id=user_id, request=request)
        raise Unauthorized("Current password is incorrect")
    if verify_password(new_password, user.password_hash):
        raise ValidationFailed("New password must differ from the current password")
    user.password_hash = hash_password(new_password)
    db.execute(update(UserSession).where(UserSession.user_id == user.id,
                                         UserSession.revoked_at.is_(None))
               .values(revoked_at=utcnow()))
    audit.record(db, "auth.password_change", actor_user_id=user.id, actor_role=user.role,
                 hospital_id=user.hospital_id, request=request)
