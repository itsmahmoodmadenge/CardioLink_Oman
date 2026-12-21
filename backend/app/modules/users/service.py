import uuid

from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.core.deps import CurrentUser
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.core.security import hash_password
from app.models.enums import Role
from app.models.identity import Hospital, User, UserSession
from app.modules.audit import service as audit
from app.modules.users.schemas import UserCreate

STAFF_ROLES = {Role.PHYSICIAN.value, Role.NURSE.value}


def get_user_for_self(db: Session, current: CurrentUser) -> User:
    user = db.get(User, current.id)
    if user is None:
        raise NotFound()
    return user


def create_user(db: Session, data: UserCreate, actor: CurrentUser, request: Request) -> User:
    if actor.is_platform_admin:
        if data.role != Role.HOSPITAL_ADMIN.value:
            raise Forbidden("Platform admins create hospital admins only")
        if data.hospital_id is None:
            raise ValidationFailed("hospital_id is required")
        hospital_id = data.hospital_id
    elif actor.role == Role.HOSPITAL_ADMIN:
        if data.role not in STAFF_ROLES:
            raise Forbidden("Hospital admins create physician or nurse accounts only")
        hospital_id = actor.hospital_scope()  # never trust a client-supplied hospital
    else:
        raise Forbidden()

    hospital = db.get(Hospital, hospital_id)
    if hospital is None or not hospital.is_active:
        raise NotFound("Hospital not found")
    email = data.email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("A user with this email already exists")

    user = User(
        email=email, password_hash=hash_password(data.password), role=data.role,
        full_name=data.full_name, full_name_ar=data.full_name_ar,
        license_number=data.license_number, preferred_language=data.preferred_language,
        hospital_id=hospital_id, is_demo=hospital.is_demo,
    )
    db.add(user)
    db.flush()
    audit.record(db, "user.create", actor_user_id=actor.id, actor_role=actor.role,
                 hospital_id=hospital_id, resource_type="user", resource_id=user.id,
                 request=request, details={"role": data.role})
    return user


def list_users(db: Session, actor: CurrentUser, hospital_id: uuid.UUID | None,
               role: str | None, limit: int, offset: int) -> list[User]:
    stmt = select(User).order_by(User.created_at)
    if actor.is_platform_admin:
        if hospital_id:
            stmt = stmt.where(User.hospital_id == hospital_id)
    else:
        stmt = stmt.where(User.hospital_id == actor.hospital_scope())
    if role:
        stmt = stmt.where(User.role == role)
    return list(db.scalars(stmt.limit(limit).offset(offset)))


def get_user(db: Session, actor: CurrentUser, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None or (not actor.is_platform_admin
                        and user.hospital_id != actor.hospital_scope()):
        raise NotFound("User not found")  # 404, not 403: do not reveal other tenants' ids
    return user


def deactivate_user(db: Session, actor: CurrentUser, user_id: uuid.UUID,
                    request: Request) -> User:
    user = get_user(db, actor, user_id)
    if user.id == actor.id:
        raise Forbidden("You cannot deactivate your own account")
    if user.role == Role.PLATFORM_ADMIN:
        raise Forbidden()
    if actor.role == Role.HOSPITAL_ADMIN and user.role not in STAFF_ROLES:
        raise Forbidden("Hospital admins can deactivate physician or nurse accounts only")
    user.is_active = False
    db.execute(update(UserSession).where(UserSession.user_id == user.id,
                                         UserSession.revoked_at.is_(None))
               .values(revoked_at=utcnow()))
    audit.record(db, "user.deactivate", actor_user_id=actor.id, actor_role=actor.role,
                 hospital_id=user.hospital_id, resource_type="user", resource_id=user.id,
                 request=request)
    return user
