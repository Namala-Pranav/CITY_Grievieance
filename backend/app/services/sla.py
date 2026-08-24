"""Civic SLA Watch — differentiator #6 in docs/PLAN.md.

The plan's promise is: "We don't just tell you 'Open.' We tell you what should happen
next." That is an *interpretation* of the authority's own published window, never a
promise on the authority's behalf. Section 21 is explicit that the product must not
claim a guaranteed response, so every string this module produces is phrased as what
the authority states, and `sla_days` carries the same unverified marker as the rest of
its registry row.

State machine:

    resolved issue                     -> closed
    no authority, or no published sla  -> unknown
    now < due                          -> within_window  (due_soon in the last 24h)
    now >= due                         -> overdue        (follow-up becomes appropriate)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from ..models import CivicIssue

# `rejected` is reserved, not yet written by any flow -- see services/duplicates.py.
CLOSED_STATUSES = {"resolved", "rejected"}
DUE_SOON_HOURS = 24


@dataclass
class SlaStatus:
    state: str
    sla_days: int | None
    due_at: datetime | None
    days_remaining: int | None
    days_overdue: int | None
    follow_up_appropriate: bool
    note: str


def _aware(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def sla_status(issue: CivicIssue, now: datetime | None = None) -> SlaStatus:
    """Interpret an issue's age against its authority's published response window."""
    now = _aware(now)
    authority = issue.authority

    if issue.status in CLOSED_STATUSES:
        return SlaStatus(
            state="closed",
            sla_days=authority.sla_days if authority else None,
            due_at=None,
            days_remaining=None,
            days_overdue=None,
            follow_up_appropriate=False,
            note="This issue is marked closed, so no response window is being tracked.",
        )

    if authority is None or authority.sla_days is None:
        return SlaStatus(
            state="unknown",
            sla_days=None,
            due_at=None,
            days_remaining=None,
            days_overdue=None,
            follow_up_appropriate=False,
            note=(
                "No published response window is on record for this authority, so we "
                "cannot say when a reply is due."
            ),
        )

    due_at = _aware(issue.created_at) + timedelta(days=authority.sla_days)
    delta_hours = (due_at - now).total_seconds() / 3600
    # Adjectival form: "a 7-day response window", never "a 7 days response window".
    window = f"{authority.sla_days}-day"

    if delta_hours <= 0:
        days_overdue = max(1, math.floor(-delta_hours / 24) + 1)
        return SlaStatus(
            state="overdue",
            sla_days=authority.sla_days,
            due_at=due_at,
            days_remaining=None,
            days_overdue=days_overdue,
            follow_up_appropriate=True,
            note=(
                f"{authority.department} states a {window} response window. That window "
                f"passed about {days_overdue} day{'s' if days_overdue != 1 else ''} ago, "
                "so following up is reasonable."
            ),
        )

    days_remaining = max(1, math.ceil(delta_hours / 24))
    if delta_hours <= DUE_SOON_HOURS:
        return SlaStatus(
            state="due_soon",
            sla_days=authority.sla_days,
            due_at=due_at,
            days_remaining=days_remaining,
            days_overdue=None,
            follow_up_appropriate=False,
            note=(
                f"{authority.department} states a {window} response window, which closes "
                "within a day."
            ),
        )

    return SlaStatus(
        state="within_window",
        sla_days=authority.sla_days,
        due_at=due_at,
        days_remaining=days_remaining,
        days_overdue=None,
        follow_up_appropriate=False,
        note=(
            f"{authority.department} states a {window} response window. About "
            f"{days_remaining} day{'s' if days_remaining != 1 else ''} of that window remain."
        ),
    )
