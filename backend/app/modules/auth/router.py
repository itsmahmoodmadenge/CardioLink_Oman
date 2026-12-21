from fastapi import APIRouter, Depends, Request, status

from app.core.db import DbSession
from app.core.deps import CurrentUser, get_current_user
from app.modules.auth import service
from app.modules.auth.schemas import (
    LoginRequest,
    LoginResponse,
    MfaEnrollRequest,
    MfaEnrollResponse,
    MfaVerifyRequest,
    PasswordChangeRequest,
    RefreshRequest,
    TokenPair,
)
from app.modules.users.schemas import UserOut
from app.modules.users.service import get_user_for_self

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, request: Request, db: DbSession) -> LoginResponse:
    """Password step. Clinical accounts then complete TOTP MFA via `/auth/mfa/*`."""
    return service.login(db, body.email, body.password, request)


@router.post("/mfa/enroll", response_model=MfaEnrollResponse)
def mfa_enroll(body: MfaEnrollRequest, request: Request,
               db: DbSession) -> MfaEnrollResponse:
    """Start TOTP enrollment using the `mfa_token` from a `mfa_enrollment_required` login."""
    return service.mfa_enroll(db, body.mfa_token, request)


@router.post("/mfa/verify", response_model=TokenPair)
def mfa_verify(body: MfaVerifyRequest, request: Request,
               db: DbSession) -> TokenPair:
    """Verify a TOTP code (completes enrollment if pending) and issue tokens."""
    return service.mfa_verify(db, body.mfa_token, body.code, request)


@router.post("/refresh", response_model=TokenPair)
def refresh(body: RefreshRequest, request: Request, db: DbSession) -> TokenPair:
    """Rotate the refresh token. Reusing an old refresh token revokes all sessions."""
    return service.refresh(db, body.refresh_token, request)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(body: RefreshRequest, request: Request, db: DbSession,
           user: CurrentUser = Depends(get_current_user)) -> None:
    service.logout(db, body.refresh_token, user.id, request)


@router.get("/me", response_model=UserOut)
def me(db: DbSession, user: CurrentUser = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(get_user_for_self(db, user))


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(body: PasswordChangeRequest, request: Request, db: DbSession,
                    user: CurrentUser = Depends(get_current_user)) -> None:
    """Change own password. All refresh sessions are revoked; log in again everywhere."""
    service.change_password(db, user.id, body.current_password, body.new_password, request)
