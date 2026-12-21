"""Break-glass emergency access (D-15, ADR-0008).

A physician who is not on a patient's care team can open the record in an urgent case by
giving a reason. Access lasts at most `break_glass_max_minutes` (default 4 hours), can be
ended early, is audited on every use (`access=break_glass` on reads), and every grant waits
in the hospital admin's review queue until it is reviewed.
"""

import uuid
from datetime import timedelta

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import get_settings
from app.core.db import utcnow
from app.core.deps import CurrentUser
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.models.clinical import BreakGlassGrant, Patient
from app.models.enums import Role
from app.modules.audit import service as audit
from app.modules.break_glass.schemas import BreakGlassGrantOut, BreakGlassRequest, BreakGlassReview
from app.modules.patients.service import access_clause

REASON_CTX = "break_glass_grants.reason"
NOTE_CTX = "break_glass_grants.review_note"


def to_out(g: BreakGlassGrant) -> BreakGlassGrantOut:
    now = utcnow()
    return BreakGlassGrantOut(
        id=g.id, hospital_id=g.hospital_id, patient_id=g.patient_id, user_id=g.user_id,
        reason_category=g.reason_category,
        reason=crypto.decrypt(g.reason_enc, context=REASON_CTX),
        granted_at=g.granted_at, expires_at=g.expires_at, ended_at=g.ended_at,
        is_active=g.ended_at is None and g.expires_at > now,
        reviewed_at=g.reviewed_at, reviewed_by_id=g.reviewed_by_id,
        review_outcome=g.review_outcome,
        review_note=crypto.decrypt(g.review_note_enc, context=NOTE_CTX)
        if g.review_note_enc else None,
    )


def _audit(db: Session, action: str, actor: CurrentUser, grant: BreakGlassGrant,
           request: Request, **details: object) -> None:
    # The free-text reason is never copied into the audit log (it may contain PHI).
    audit.record(db, action, actor_user_id=actor.id, actor_role=actor.role,
                 hospital_id=grant.hospital_id, resource_type="patient",
                 resource_id=grant.patient_id, request=request,
                 details={"grant_id": str(grant.id), "flagged_for_review": True, **details})


def request_access(db: Session, actor: CurrentUser, data: BreakGlassRequest,
                   request: Request) -> BreakGlassGrant:
    s = get_settings()
    hospital_id = actor.hospital_scope()
    if len(data.reason.strip()) < s.break_glass_min_reason_chars:
        raise ValidationFailed(
            f"Reason must be at least {s.break_glass_min_reason_chars} characters")
    stmt = select(Patient).where(Patient.hospital_id == hospital_id, Patient.is_active)
    stmt = stmt.where(Patient.id == data.patient_id) if data.patient_id else stmt.where(
        Patient.mrn == data.mrn)
    patient = db.scalar(stmt)
    if patient is None:
        raise NotFound("Patient not found")
    if db.scalar(select(Patient.id).where(Patient.id == patient.id, access_clause(actor))):
        raise Conflict("You already have access to this patient")
    minutes = min(data.duration_minutes, s.break_glass_max_minutes)
    now = utcnow()
    grant = BreakGlassGrant(
        hospital_id=hospital_id, patient_id=patient.id, user_id=actor.id,
        reason_category=data.reason_category,
        reason_enc=crypto.encrypt(data.reason.strip(), context=REASON_CTX),
        granted_at=now, expires_at=now + timedelta(minutes=minutes),
    )
    db.add(grant)
    db.flush()
    _audit(db, "break_glass.grant", actor, grant, request,
           reason_category=data.reason_category, duration_minutes=minutes)
    return grant


def _get(db: Session, actor: CurrentUser, grant_id: uuid.UUID) -> BreakGlassGrant:
    g = db.scalar(select(BreakGlassGrant).where(
        BreakGlassGrant.id == grant_id, BreakGlassGrant.hospital_id == actor.hospital_scope()))
    if g is None or (actor.role != Role.HOSPITAL_ADMIN and g.user_id != actor.id):
        raise NotFound("Grant not found")
    return g


def end_access(db: Session, actor: CurrentUser, grant_id: uuid.UUID,
               request: Request) -> BreakGlassGrant:
    g = _get(db, actor, grant_id)
    if g.ended_at is None and g.expires_at > utcnow():
        g.ended_at = utcnow()
        _audit(db, "break_glass.end", actor, g, request)
    return g


def list_grants(db: Session, actor: CurrentUser, pending_review: bool | None,
                limit: int, offset: int) -> list[BreakGlassGrant]:
    """Hospital admins see every grant in their hospital; physicians see their own."""
    stmt = select(BreakGlassGrant).where(BreakGlassGrant.hospital_id == actor.hospital_scope())
    if actor.role != Role.HOSPITAL_ADMIN:
        stmt = stmt.where(BreakGlassGrant.user_id == actor.id)
    if pending_review is True:
        stmt = stmt.where(BreakGlassGrant.reviewed_at.is_(None))
    elif pending_review is False:
        stmt = stmt.where(BreakGlassGrant.reviewed_at.is_not(None))
    return list(db.scalars(stmt.order_by(BreakGlassGrant.granted_at.desc())
                           .limit(limit).offset(offset)))


def review(db: Session, actor: CurrentUser, grant_id: uuid.UUID, data: BreakGlassReview,
           request: Request) -> BreakGlassGrant:
    g = _get(db, actor, grant_id)
    if g.user_id == actor.id:
        raise Forbidden("You cannot review your own emergency access")
    if g.reviewed_at is not None:
        raise Conflict("This grant has already been reviewed")
    g.reviewed_at, g.reviewed_by_id, g.review_outcome = utcnow(), actor.id, data.outcome
    if data.note:
        g.review_note_enc = crypto.encrypt(data.note, context=NOTE_CTX)
    if data.outcome == "inappropriate" and g.ended_at is None and g.expires_at > utcnow():
        g.ended_at = utcnow()  # stop any remaining access immediately
    _audit(db, "break_glass.review", actor, g, request, outcome=data.outcome)
    return g
