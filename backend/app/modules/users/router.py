import uuid

from fastapi import APIRouter, Depends, Query, Request, status

from app.core.db import DbSession
from app.core.deps import CurrentUser, require
from app.core.errors import Forbidden
from app.core.permissions import Perm, has_perm
from app.modules.users import service
from app.modules.users.schemas import UserCreate, UserOut

router = APIRouter(prefix="/users", tags=["Users"])


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, request: Request, db: DbSession,
                user: CurrentUser = Depends(require(Perm.USER_READ))) -> UserOut:
    needed = (Perm.USER_CREATE_HOSPITAL_ADMIN if user.is_platform_admin
              else Perm.USER_CREATE_STAFF)
    if not has_perm(user.role, needed):
        raise Forbidden()
    return UserOut.model_validate(service.create_user(db, body, user, request))


@router.get("", response_model=list[UserOut])
def list_users(db: DbSession,
               user: CurrentUser = Depends(require(Perm.USER_READ)),
               hospital_id: uuid.UUID | None = None, role: str | None = None,
               limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
               ) -> list[UserOut]:
    return [UserOut.model_validate(u)
            for u in service.list_users(db, user, hospital_id, role, limit, offset)]


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: uuid.UUID, db: DbSession,
             user: CurrentUser = Depends(require(Perm.USER_READ))) -> UserOut:
    return UserOut.model_validate(service.get_user(db, user, user_id))


@router.post("/{user_id}/deactivate", response_model=UserOut)
def deactivate_user(user_id: uuid.UUID, request: Request, db: DbSession,
                    user: CurrentUser = Depends(require(Perm.USER_DEACTIVATE))) -> UserOut:
    return UserOut.model_validate(service.deactivate_user(db, user, user_id, request))
