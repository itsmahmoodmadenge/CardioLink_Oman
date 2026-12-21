import uuid

from fastapi import APIRouter, Depends, Query, Request, status

from app.core.db import DbSession
from app.core.deps import CurrentUser, get_current_user, require
from app.core.errors import Forbidden
from app.core.permissions import Perm, has_perm
from app.modules.break_glass import service
from app.modules.break_glass.schemas import BreakGlassGrantOut, BreakGlassRequest, BreakGlassReview

router = APIRouter(prefix="/break-glass", tags=["Emergency access"])


@router.post("", response_model=BreakGlassGrantOut, status_code=status.HTTP_201_CREATED)
def request_access(body: BreakGlassRequest, request: Request, db: DbSession,
                   user: CurrentUser = Depends(require(Perm.BREAK_GLASS_REQUEST)),
                   ) -> BreakGlassGrantOut:
    """Emergency access to a patient outside your care team. Requires a reason; lasts at
    most 4 hours; every use is audited and reviewed by a hospital admin."""
    return service.to_out(service.request_access(db, user, body, request))


@router.get("", response_model=list[BreakGlassGrantOut])
def list_grants(db: DbSession, user: CurrentUser = Depends(get_current_user),
                pending_review: bool | None = Query(
                    None, description="true = review queue, false = reviewed"),
                limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                ) -> list[BreakGlassGrantOut]:
    """Hospital admins: all grants in the hospital (the review queue). Physicians: their own."""
    if not (has_perm(user.role, Perm.BREAK_GLASS_REVIEW)
            or has_perm(user.role, Perm.BREAK_GLASS_REQUEST)):
        raise Forbidden()
    return [service.to_out(g)
            for g in service.list_grants(db, user, pending_review, limit, offset)]


@router.post("/{grant_id}/end", response_model=BreakGlassGrantOut)
def end_access(grant_id: uuid.UUID, request: Request, db: DbSession,
               user: CurrentUser = Depends(require(Perm.BREAK_GLASS_REQUEST)),
               ) -> BreakGlassGrantOut:
    """End your emergency access early."""
    return service.to_out(service.end_access(db, user, grant_id, request))


@router.post("/{grant_id}/review", response_model=BreakGlassGrantOut)
def review(grant_id: uuid.UUID, body: BreakGlassReview, request: Request, db: DbSession,
           user: CurrentUser = Depends(require(Perm.BREAK_GLASS_REVIEW))) -> BreakGlassGrantOut:
    """Record the review outcome. Marking access inappropriate ends it immediately."""
    return service.to_out(service.review(db, user, grant_id, body, request))
