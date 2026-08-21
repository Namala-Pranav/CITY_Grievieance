"""Civic issue lifecycle: create, browse, support/verify, generate complaint."""
from __future__ import annotations

import uuid
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import CivicIssue, IssueSupport, StatusEvent
from ..schemas import (
    ComplaintOut,
    IssueCreate,
    IssueDetailOut,
    IssueOut,
    SupportCreate,
)
from ..services.authority import resolve_authority
from ..services.complaint import generate_complaint, submission_guidance
from ..services.priority import refresh_priority

router = APIRouter(prefix="/api/issues", tags=["issues"])

# Verifications that should move the issue's own status forward.
_STATUS_FROM_VERIFICATION = {
    "work_started": "in_progress",
    "resolved": "resolved",
}


class _AlreadyRecorded(Exception):
    """This person has already sent this signal for this issue."""


def _get_issue(db: Session, issue_id: uuid.UUID) -> CivicIssue:
    issue = db.get(CivicIssue, issue_id)
    if issue is None:
        raise HTTPException(404, "Issue not found.")
    return issue


@router.post("", response_model=IssueOut, status_code=201)
def create_issue(payload: IssueCreate, db: Session = Depends(get_db)) -> CivicIssue:
    authority = resolve_authority(db, payload.city, payload.category)

    issue = CivicIssue(
        category=payload.category,
        title=payload.title,
        description=payload.description,
        severity=payload.severity,
        latitude=payload.latitude,
        longitude=payload.longitude,
        image_url=payload.image_url,
        address=payload.address,
        city=payload.city,
        ward=payload.ward,
        ai_confidence=payload.ai_confidence,
        ai_provider=payload.ai_provider,
        safety_risk=payload.safety_risk,
        authority_id=authority.id if authority else None,
        affected_count=1,
        status="reported",
    )
    db.add(issue)
    db.flush()

    # The reporter counts as the first affected citizen.
    db.add(
        IssueSupport(
            issue_id=issue.id,
            anon_key=payload.anon_key,
            verification_type="affected",
        )
    )
    db.add(StatusEvent(issue_id=issue.id, status="reported", source="citizen"))
    if authority:
        db.add(
            StatusEvent(
                issue_id=issue.id,
                status="authority_identified",
                source="system",
                notes=f"{authority.department}, {authority.authority_name}",
            )
        )

    db.flush()
    db.refresh(issue)
    refresh_priority(issue)
    db.commit()
    db.refresh(issue)
    return issue


@router.get("", response_model=list[IssueOut])
def list_issues(
    db: Session = Depends(get_db),
    city: str | None = None,
    category: str | None = None,
    status: str | None = None,
    limit: int = Query(100, le=500),
) -> list[CivicIssue]:
    stmt = select(CivicIssue)
    if city:
        stmt = stmt.where(CivicIssue.city.ilike(city))
    if category:
        stmt = stmt.where(CivicIssue.category == category)
    if status:
        stmt = stmt.where(CivicIssue.status == status)

    stmt = stmt.order_by(CivicIssue.priority_score.desc(), CivicIssue.created_at.desc()).limit(limit)
    return list(db.execute(stmt).scalars().unique())


@router.get("/{issue_id}", response_model=IssueDetailOut)
def get_issue(issue_id: uuid.UUID, db: Session = Depends(get_db)) -> IssueDetailOut:
    issue = _get_issue(db, issue_id)
    counts = Counter(s.verification_type for s in issue.support)
    return IssueDetailOut(
        **IssueOut.model_validate(issue).model_dump(),
        events=issue.events,
        verification_counts=dict(counts),
    )


@router.post("/{issue_id}/support", response_model=IssueDetailOut)
def support_issue(
    issue_id: uuid.UUID,
    payload: SupportCreate,
    db: Session = Depends(get_db),
) -> IssueDetailOut:
    issue = _get_issue(db, issue_id)

    already_recorded = payload.anon_key is not None and db.execute(
        select(IssueSupport.id).where(
            IssueSupport.issue_id == issue.id,
            IssueSupport.anon_key == payload.anon_key,
            IssueSupport.verification_type == payload.verification_type,
        )
    ).first() is not None

    if not already_recorded:
        db.add(
            IssueSupport(
                issue_id=issue.id,
                anon_key=payload.anon_key,
                verification_type=payload.verification_type,
            )
        )

    try:
        if already_recorded:
            raise _AlreadyRecorded
        db.flush()
    except (IntegrityError, _AlreadyRecorded):
        # Same person, same signal, already counted — not an error worth surfacing.
        db.rollback()
        issue = _get_issue(db, issue_id)
    else:
        if payload.verification_type == "affected":
            issue.affected_count += 1

        new_status = _STATUS_FROM_VERIFICATION.get(payload.verification_type)
        if new_status and issue.status != new_status:
            issue.status = new_status
            db.add(
                StatusEvent(
                    issue_id=issue.id,
                    status=new_status,
                    source="citizen",
                    notes="Reported by community verification.",
                )
            )
        db.flush()
        db.refresh(issue)
        refresh_priority(issue)
        db.commit()
        db.refresh(issue)

    counts = Counter(s.verification_type for s in issue.support)
    return IssueDetailOut(
        **IssueOut.model_validate(issue).model_dump(),
        events=issue.events,
        verification_counts=dict(counts),
    )


@router.get("/{issue_id}/complaint", response_model=ComplaintOut)
def get_complaint(issue_id: uuid.UUID, db: Session = Depends(get_db)) -> ComplaintOut:
    issue = _get_issue(db, issue_id)
    return ComplaintOut(complaint_text=generate_complaint(issue), **submission_guidance(issue))
