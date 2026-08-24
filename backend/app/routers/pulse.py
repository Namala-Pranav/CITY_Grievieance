"""City Pulse — aggregate civic intelligence for one city."""
from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import CivicIssue, IssueSupport
from ..schemas import CityPulseOut

router = APIRouter(prefix="/api/pulse", tags=["pulse"])

# Only `reported` and `authority_identified` are ever written today. `awaiting_action`
# is listed deliberately, not by accident: it appears on Screen 6 of docs/PLAN.md and is
# reserved for when an authority-side signal exists. Keeping it here means adding that
# writer later cannot silently drop those issues out of the open count.
_OPEN_STATUSES = {"reported", "authority_identified", "awaiting_action"}


@router.get("", response_model=CityPulseOut)
def city_pulse(city: str = "Hyderabad", db: Session = Depends(get_db)) -> CityPulseOut:
    issues = list(
        db.execute(select(CivicIssue).where(CivicIssue.city.ilike(city))).scalars().unique()
    )

    total = len(issues)
    resolved = sum(1 for i in issues if i.status == "resolved")
    in_progress = sum(1 for i in issues if i.status == "in_progress")
    open_issues = sum(1 for i in issues if i.status in _OPEN_STATUSES)
    high_priority = sum(1 for i in issues if i.priority_score >= 70)
    # Every extra citizen on an issue is a complaint that was merged rather than filed.
    duplicates_merged = sum(max(0, i.affected_count - 1) for i in issues)

    issue_ids = [i.id for i in issues]
    citizens_engaged = 0
    if issue_ids:
        citizens_engaged = db.execute(
            select(func.count(IssueSupport.id)).where(IssueSupport.issue_id.in_(issue_ids))
        ).scalar_one()

    by_category = Counter(i.category for i in issues)
    by_ward = Counter(i.ward for i in issues if i.ward)

    # Pulse score: a city is healthy when issues get resolved and few stay urgent.
    if total == 0:
        pulse_score = 100
    else:
        resolution_rate = resolved / total
        urgency_rate = high_priority / total
        pulse_score = round(max(0, min(100, 100 * (0.6 * resolution_rate + 0.4 * (1 - urgency_rate)))))

    return CityPulseOut(
        city=city,
        pulse_score=pulse_score,
        total_issues=total,
        open_issues=open_issues,
        high_priority=high_priority,
        in_progress=in_progress,
        resolved=resolved,
        citizens_engaged=citizens_engaged,
        duplicates_merged=duplicates_merged,
        top_category=by_category.most_common(1)[0][0] if by_category else None,
        most_affected_ward=by_ward.most_common(1)[0][0] if by_ward else None,
        by_category=dict(by_category),
        demo_issue_count=sum(1 for i in issues if i.is_demo),
    )
