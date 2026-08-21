"""Citizen feedback on the report experience — Section 16 of docs/PLAN.md.

Deliberately narrow: one thumbs up/down plus an optional comment, tied to the
report the citizen just filed. The summary endpoint exists so the Section 17
metrics panel can show real counts instead of invented ones.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import CivicIssue, Feedback
from ..schemas import FeedbackCreate, FeedbackOut, FeedbackSummaryOut

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackOut, status_code=201)
def submit_feedback(payload: FeedbackCreate, db: Session = Depends(get_db)) -> Feedback:
    if db.get(CivicIssue, payload.issue_id) is None:
        raise HTTPException(404, "Issue not found.")

    comment = (payload.comment or "").strip() or None
    row = Feedback(
        issue_id=payload.issue_id,
        anon_key=payload.anon_key,
        useful=payload.useful,
        comment=comment,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        # Already answered for this report. Return what we stored rather than
        # erroring — the citizen changing their mind is not a failure state.
        db.rollback()
        existing = db.execute(
            select(Feedback).where(
                Feedback.issue_id == payload.issue_id,
                Feedback.anon_key == payload.anon_key,
            )
        ).scalar_one()
        return existing

    db.refresh(row)
    return row


@router.get("/summary", response_model=FeedbackSummaryOut)
def feedback_summary(db: Session = Depends(get_db)) -> FeedbackSummaryOut:
    total = db.execute(select(func.count()).select_from(Feedback)).scalar_one()
    useful = db.execute(
        select(func.count()).select_from(Feedback).where(Feedback.useful.is_(True))
    ).scalar_one()

    return FeedbackSummaryOut(
        responses=total,
        useful=useful,
        not_useful=total - useful,
        # None, not 0.0 — "no responses yet" and "nobody found it useful" are
        # different claims, and the UI must not blur them.
        useful_rate=round(useful / total, 3) if total else None,
    )
