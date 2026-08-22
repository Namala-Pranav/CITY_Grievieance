"""Civic SLA Watch.

Two things are being protected here: that the follow-up gate only opens once the
authority's own published window has actually passed, and that no string this module
produces reads as a promise made on the authority's behalf.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.models import Authority, CivicIssue
from app.services.sla import sla_status


def _issue(days_old: float, *, sla_days: int | None = 7, status: str = "reported", authority: bool = True):
    issue = CivicIssue(
        category="pothole",
        title="T",
        description="D",
        latitude=17.4,
        longitude=78.4,
        status=status,
        affected_count=1,
        created_at=datetime.now(timezone.utc) - timedelta(days=days_old),
    )
    issue.authority = (
        Authority(
            city="Hyderabad",
            authority_name="GHMC",
            department="Engineering Department (Roads)",
            issue_category="pothole",
            sla_days=sla_days,
            source="SEED",
            last_verified=datetime.now(timezone.utc).date(),
        )
        if authority
        else None
    )
    return issue


@pytest.mark.parametrize(
    "days_old,expected",
    [
        (0.5, "within_window"),
        (5, "within_window"),
        (6.9, "due_soon"),
        (7.5, "overdue"),
        (40, "overdue"),
    ],
)
def test_state_transitions_on_the_published_window(days_old, expected):
    assert sla_status(_issue(days_old)).state == expected


def test_follow_up_unlocks_only_once_overdue():
    assert sla_status(_issue(1)).follow_up_appropriate is False
    assert sla_status(_issue(6.9)).follow_up_appropriate is False
    assert sla_status(_issue(9)).follow_up_appropriate is True


@pytest.mark.parametrize("status", ["resolved", "rejected"])
def test_closed_issues_are_not_tracked(status):
    result = sla_status(_issue(90, status=status))
    assert result.state == "closed"
    assert result.follow_up_appropriate is False


def test_unknown_when_there_is_no_published_window():
    for issue in (_issue(90, sla_days=None), _issue(90, authority=False)):
        result = sla_status(issue)
        assert result.state == "unknown"
        assert result.follow_up_appropriate is False
        assert result.due_at is None


def test_never_promises_a_response():
    """Section 21 of the plan: the product must not claim a guaranteed response."""
    banned = ("will be resolved", "guarantee", "we will fix", "must respond", "on behalf")
    for days in (1, 6.9, 9, 60):
        note = sla_status(_issue(days)).note.lower()
        assert not any(phrase in note for phrase in banned), note


def test_note_attributes_the_window_to_the_authority():
    assert "states a" in sla_status(_issue(1)).note


def test_overdue_days_are_never_zero_or_negative():
    for days in (7.01, 8, 30, 365):
        assert sla_status(_issue(days)).days_overdue >= 1


def test_naive_created_at_is_handled():
    """SQLite hands back naive datetimes; a crash here would break every issue read."""
    issue = _issue(10)
    issue.created_at = issue.created_at.replace(tzinfo=None)
    assert sla_status(issue).state == "overdue"


def test_windows_are_read_from_the_registry_row():
    """A 2-day water window must go overdue long before a 7-day pothole window."""
    assert sla_status(_issue(3, sla_days=2)).state == "overdue"
    assert sla_status(_issue(3, sla_days=7)).state == "within_window"
