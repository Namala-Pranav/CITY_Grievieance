"""Civic Priority Score.

The score is shown to citizens alongside a per-component breakdown, so the property
that actually matters is not any single weight — it is that the parts sum to the whole.
A breakdown that does not add up is a visibly wrong explanation, not just a wrong number.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.models import CivicIssue, IssueSupport
from app.services.priority import (
    MAX_AFFECTED_POINTS,
    SEVERITY_POINTS,
    _affected_points,
    compute_priority,
)


def _issue(**kw) -> CivicIssue:
    issue = CivicIssue(
        category="pothole",
        title="T",
        description="D",
        latitude=17.4,
        longitude=78.4,
        severity=kw.pop("severity", "medium"),
        safety_risk=kw.pop("safety_risk", False),
        affected_count=kw.pop("affected_count", 1),
        status="reported",
        created_at=kw.pop("created_at", datetime.now(timezone.utc)),
    )
    issue.support = kw.pop("support", [])
    assert not kw, f"unexpected kwargs {kw}"
    return issue


class TestAffectedPoints:
    def test_a_lone_reporter_scores_nothing(self):
        assert _affected_points(1) == 0
        assert _affected_points(0) == 0

    @pytest.mark.parametrize(
        "count,expected", [(2, 4), (3, 6), (5, 10), (10, 15), (20, 19), (30, 21), (100, 24)]
    )
    def test_matches_the_documented_curve(self, count, expected):
        """Guards the docstring in priority.py, which was wrong once already."""
        assert _affected_points(count) == expected

    def test_diminishing_returns_are_monotonic(self):
        points = [_affected_points(n) for n in range(1, 200)]
        assert points == sorted(points)
        gaps = [b - a for a, b in zip(points, points[1:])]
        assert gaps[0] >= gaps[-1], "later citizens must not be worth more than earlier ones"

    def test_never_exceeds_the_cap(self):
        assert all(_affected_points(n) <= MAX_AFFECTED_POINTS for n in [1, 50, 500, 100_000])


class TestComputePriority:
    def test_breakdown_components_sum_to_the_total(self):
        """The UI renders each component as its true proportion of the total."""
        issue = _issue(
            severity="high",
            safety_risk=True,
            affected_count=12,
            created_at=datetime.now(timezone.utc) - timedelta(days=20),
            support=[IssueSupport(verification_type="still_there") for _ in range(3)],
        )
        score, breakdown = compute_priority(issue)
        parts = sum(v["points"] for k, v in breakdown.items() if k != "total")
        assert parts == score == breakdown["total"]

    def test_score_stays_inside_zero_and_one_hundred(self):
        worst = _issue(
            severity="critical",
            safety_risk=True,
            affected_count=10_000,
            created_at=datetime.now(timezone.utc) - timedelta(days=900),
            support=[IssueSupport(verification_type="still_there") for _ in range(50)],
        )
        assert 0 <= compute_priority(worst)[0] <= 100

        disputed = _issue(
            support=[IssueSupport(verification_type="incorrect") for _ in range(20)]
        )
        assert compute_priority(disputed)[0] >= 0

    def test_disputes_reduce_the_score(self):
        base = _issue(affected_count=10)
        contested = _issue(
            affected_count=10,
            support=[IssueSupport(verification_type="incorrect") for _ in range(3)],
        )
        assert compute_priority(contested)[0] < compute_priority(base)[0]

    def test_severity_ordering_is_respected(self):
        scores = [compute_priority(_issue(severity=s))[0] for s in SEVERITY_POINTS]
        assert scores == sorted(scores)

    def test_unknown_severity_falls_back_to_medium(self):
        assert (
            compute_priority(_issue(severity="banana"))[0]
            == compute_priority(_issue(severity="medium"))[0]
        )

    def test_naive_created_at_is_treated_as_utc(self):
        """SQLite hands back naive datetimes; a crash here would break every read."""
        issue = _issue(created_at=datetime.now(timezone.utc).replace(tzinfo=None))
        assert compute_priority(issue)[0] >= 0

    def test_age_component_grows_with_time(self):
        fresh = compute_priority(_issue())[1]["age"]["points"]
        old = compute_priority(
            _issue(created_at=datetime.now(timezone.utc) - timedelta(days=60))
        )[1]["age"]["points"]
        assert old > fresh
