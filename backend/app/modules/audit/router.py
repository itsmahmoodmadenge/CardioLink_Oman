from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.db import DbSession
from app.core.deps import CurrentUser, require
from app.core.permissions import Perm
from app.models.audit import AuditLog
from app.modules.audit.schemas import AuditLogOut

router = APIRouter(prefix="/audit-logs", tags=["Audit"])


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(db: DbSession,
                    user: CurrentUser = Depends(require(Perm.AUDIT_READ_OWN_HOSPITAL)),
                    action: str | None = None, resource_id: str | None = None,
                    since: datetime | None = None,
                    limit: int = Query(100, ge=1, le=500)) -> list[AuditLogOut]:
    """Audit trail for the caller's hospital, newest first."""
    stmt = select(AuditLog).where(AuditLog.hospital_id == user.hospital_scope())
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if resource_id:
        stmt = stmt.where(AuditLog.resource_id == resource_id)
    if since:
        stmt = stmt.where(AuditLog.occurred_at >= since)
    rows = db.scalars(stmt.order_by(AuditLog.seq.desc()).limit(limit))
    return [AuditLogOut.model_validate(r) for r in rows]
