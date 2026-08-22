"""Civic Priority Score — explainable by construction.

Every component is returned alongside the total so the issue page can show
*why* a number is what it is. The weights are deliberately simple and legible;
a black-box score would defeat the point.
"""
from __future__ import annotations

from datetime import datetime, timezone

from ..models import CivicIssue

SEVERITY_POINTS = {"low": 8, "medium": 18, "high": 30, "critical": 40}

MAX_AFFECTED_POINTS = 25
MAX_VERIFICATION_POINTS = 15
MAX_AGE_POINTS = 10
SAFETY_POINTS = 10


def _affected_points(affected_count: int) -> int:
    """Diminishing returns: the 2nd citizen matters more than the 40th."""
    if affected_count <= 1:
        return 0
    # Actual curve: 2 -> 4, 3 -> 6, 5 -> 10, 10 -> 15, 20 -> 19, 30 -> 21, 100 -> 24.
    # Asymptotic toward MAX_AFFECTED_POINTS: rounding only reaches 25 at ~295 citizens,
    # so treat 25 as a limit, not a milestone a real issue will hit.
    scaled = MAX_AFFECTED_POINTS * (1 - 1 / (1 + (affected_count - 1) / 6))
    return min(MAX_AFFECTED_POINTS, round(scaled))


def compute_priority(issue: CivicIssue) -> tuple[int, dict]:
    """Return (score 0-100, breakdown)."""
    verifications = sum(1 for s in issue.support if s.verification_type == "still_there")
    disputes = sum(1 for s in issue.support if s.verification_type == "incorrect")

    created = issue.created_at or datetime.now(timezone.utc)
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    age_days = max(0.0, (datetime.now(timezone.utc) - created).total_seconds() / 86_400)

    severity = SEVERITY_POINTS.get(issue.severity, SEVERITY_POINTS["medium"])
    affected = _affected_points(issue.affected_count)
    verified = min(MAX_VERIFICATION_POINTS, verifications * 5)
    # An unaddressed issue climbs, but age alone can never dominate the score.
    age = min(MAX_AGE_POINTS, round(age_days / 3))
    safety = SAFETY_POINTS if issue.safety_risk else 0
    # Citizens flagging the report as wrong pull it back down.
    dispute_penalty = min(20, disputes * 7)

    total = severity + affected + verified + age + safety - dispute_penalty
    total = max(0, min(100, total))

    breakdown = {
        "severity": {"points": severity, "label": f"AI severity: {issue.severity}"},
        "affected": {"points": affected, "label": f"{issue.affected_count} citizens affected"},
        "verification": {"points": verified, "label": f"{verifications} confirmed still present"},
        "age": {"points": age, "label": f"Open for {int(age_days)} day(s)"},
        "safety": {"points": safety, "label": "Immediate safety risk" if safety else "No immediate safety risk"},
        "disputes": {"points": -dispute_penalty, "label": f"{disputes} marked incorrect"},
        "total": total,
    }
    return total, breakdown


def refresh_priority(issue: CivicIssue) -> int:
    score, breakdown = compute_priority(issue)
    issue.priority_score = score
    issue.priority_breakdown = breakdown
    return score
