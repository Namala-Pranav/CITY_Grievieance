"""Civic issue lifecycle: create, browse, support/verify, generate complaint."""
from __future__ import annotations

import uuid
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import CivicIssue, IssueSupport, StatusEvent, User
from ..ai import get_followup_provider
from ..ai.followup import FollowUpContext
from ..auth import AuthedUser, optional_user
from ..schemas import (
    ComplaintOut,
    FollowUpOut,
    IssueCreate,
    IssueDetailOut,
    IssueOut,
    SlaOut,
    SupportCreate,
)
from ..services.authority import resolve_authority
from ..services.complaint import CATEGORY_LABELS, generate_complaint, submission_guidance
from ..services.priority import refresh_priority
from ..services.sla import sla_status

router = APIRouter(prefix="/api/issues", tags=["issues"])

# Verifications that should move the issue's own status forward.
_STATUS_FROM_VERIFICATION = {
    "work_started": "in_progress",
    "resolved": "resolved",
}


class _AlreadyRecorded(Exception):
    """This person has already sent this signal for this issue."""


def _detail(issue: CivicIssue) -> IssueDetailOut:
    """Single builder for the detail payload so SLA and counts cannot drift apart."""
    counts = Counter(s.verification_type for s in issue.support)
    return IssueDetailOut(
        **IssueOut.model_validate(issue).model_dump(),
        events=issue.events,
        sla=SlaOut(**vars(sla_status(issue))),
        verification_counts=dict(counts),
    )


def _local_user(db: Session, user: AuthedUser | None) -> User | None:
    """Mirror a verified Supabase identity into our own users table.

    Supabase owns authentication; this row exists so `created_by` and
    `issue_support.user_id` have something to reference. The id is Supabase's, so
    the two never drift apart.
    """
    if user is None:
        return None

    user_id = uuid.UUID(user.id)
    row = db.get(User, user_id)
    contact = _free_contact(db, user.contact, user_id)

    if row is None:
        row = User(id=user_id, contact=contact)
        db.add(row)
        db.flush()
    elif contact and row.contact != contact:
        row.contact = contact
    return row


def _free_contact(db: Session, contact: str | None, user_id: uuid.UUID) -> str | None:
    """Return `contact` only if no other user already holds it.

    users.contact is UNIQUE. Phone numbers get recycled and people change them, so two
    Supabase accounts can legitimately present the same contact over time. The Supabase
    id is the identity that actually matters here; contact is decoration we do not read
    anywhere. Dropping it beats failing a citizen's report with a 500.
    """
    if not contact:
        return None

    clash = db.execute(
        select(User.id).where(User.contact == contact, User.id != user_id)
    ).first()
    return None if clash else contact


def _get_issue(db: Session, issue_id: uuid.UUID) -> CivicIssue:
    issue = db.get(CivicIssue, issue_id)
    if issue is None:
        raise HTTPException(404, "Issue not found.")
    return issue


@router.post("", response_model=IssueOut, status_code=201)
def create_issue(
    payload: IssueCreate,
    db: Session = Depends(get_db),
    user: AuthedUser | None = Depends(optional_user),
) -> CivicIssue:
    authority = resolve_authority(db, payload.city, payload.category)
    reporter = _local_user(db, user)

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
        created_by=reporter.id if reporter else None,
    )
    db.add(issue)
    db.flush()

    # The reporter counts as the first affected citizen.
    db.add(
        IssueSupport(
            issue_id=issue.id,
            anon_key=payload.anon_key,
            user_id=reporter.id if reporter else None,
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
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, description="Rows to skip. Paired with limit for paging."),
) -> list[CivicIssue]:
    stmt = select(CivicIssue)
    if city:
        stmt = stmt.where(CivicIssue.city.ilike(city))
    if category:
        stmt = stmt.where(CivicIssue.category == category)
    if status:
        stmt = stmt.where(CivicIssue.status == status)

    # id is the tiebreaker: without it, two issues on the same score and timestamp can
    # swap places between pages and a row is silently skipped or shown twice.
    stmt = (
        stmt.order_by(
            CivicIssue.priority_score.desc(),
            CivicIssue.created_at.desc(),
            CivicIssue.id,
        )
        .offset(offset)
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().unique())


@router.get("/{issue_id}", response_model=IssueDetailOut)
def get_issue(issue_id: uuid.UUID, db: Session = Depends(get_db)) -> IssueDetailOut:
    issue = _get_issue(db, issue_id)
    # The age component grows with wall-clock time, so a stored score goes stale on a
    # quiet issue. Recompute on read and persist only when it actually moved.
    before = issue.priority_score
    refresh_priority(issue)
    if issue.priority_score != before:
        db.commit()
        db.refresh(issue)

    return _detail(issue)


@router.post("/{issue_id}/support", response_model=IssueDetailOut)
def support_issue(
    issue_id: uuid.UUID,
    payload: SupportCreate,
    db: Session = Depends(get_db),
    user: AuthedUser | None = Depends(optional_user),
) -> IssueDetailOut:
    issue = _get_issue(db, issue_id)
    voter = _local_user(db, user)

    # Dedup on the strongest identity available. A signed-in citizen is matched on
    # user_id, which survives clearing browser storage and cannot be forged; everyone
    # else on anon_key, which SupportCreate requires so the pre-check and the UNIQUE
    # constraint always have something to match on.
    identity = (
        IssueSupport.user_id == voter.id
        if voter is not None
        else IssueSupport.anon_key == payload.anon_key
    )
    already_recorded = db.execute(
        select(IssueSupport.id).where(
            IssueSupport.issue_id == issue.id,
            identity,
            IssueSupport.verification_type == payload.verification_type,
        )
    ).first() is not None

    if not already_recorded:
        db.add(
            IssueSupport(
                issue_id=issue.id,
                anon_key=payload.anon_key,
                user_id=voter.id if voter else None,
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

    return _detail(issue)


@router.get("/{issue_id}/complaint", response_model=ComplaintOut)
def get_complaint(issue_id: uuid.UUID, db: Session = Depends(get_db)) -> ComplaintOut:
    issue = _get_issue(db, issue_id)
    return ComplaintOut(complaint_text=generate_complaint(issue), **submission_guidance(issue))


@router.post("/{issue_id}/follow-up", response_model=FollowUpOut)
async def generate_follow_up(issue_id: uuid.UUID, db: Session = Depends(get_db)) -> FollowUpOut:
    """Draft a follow-up — only once the published response window has actually passed.

    The gate is the point. An always-available follow-up button is a nagging tool; one
    that unlocks when the authority's own stated window has elapsed is an accountability
    tool, and it is the difference the plan's SLA Watch differentiator rests on.
    """
    issue = _get_issue(db, issue_id)
    sla = sla_status(issue)

    if not sla.follow_up_appropriate:
        raise HTTPException(409, f"A follow-up is not appropriate yet. {sla.note}")

    authority = issue.authority
    ctx = FollowUpContext(
        reference=str(issue.id),
        title=issue.title,
        category_label=CATEGORY_LABELS.get(issue.category, "civic issue"),
        description=issue.description,
        location=issue.address or f"{issue.latitude:.5f}, {issue.longitude:.5f}",
        authority=(
            f"{authority.department}, {authority.authority_name}"
            if authority
            else "the concerned civic authority"
        ),
        submission_channel=authority.submission_channel if authority else None,
        reported_on=issue.created_at.date().isoformat(),
        days_overdue=sla.days_overdue or 0,
        sla_days=sla.sla_days or 0,
        affected_count=issue.affected_count,
        status_label=issue.status.replace("_", " "),
    )

    provider = get_followup_provider()
    try:
        drafted = await provider.generate(ctx)
    except Exception as exc:  # a provider outage is not a client error
        raise HTTPException(502, f"Could not draft the follow-up: {exc}") from exc

    return FollowUpOut(
        subject=drafted.subject,
        body=drafted.body,
        provider=drafted.provider,
        submission_channel=authority.submission_channel if authority else None,
        official_url=authority.official_url if authority else None,
    )
