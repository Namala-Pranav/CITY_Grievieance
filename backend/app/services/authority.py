"""Civic Portal Finder — resolves (city, category) to a verified authority row.

Everything returned here comes from the Authority Registry table. If the city
isn't covered we say so plainly rather than guessing a department name.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Authority


def resolve_authority(db: Session, city: str | None, category: str) -> Authority | None:
    if not city:
        return None

    normalized = city.strip().lower()

    # Exact category match for the city.
    stmt = select(Authority).where(
        func.lower(Authority.city) == normalized,
        Authority.issue_category == category,
    )
    match = db.execute(stmt).scalars().first()
    if match:
        return match

    # Fall back to the city's catch-all row before giving up.
    stmt = select(Authority).where(
        func.lower(Authority.city) == normalized,
        Authority.issue_category == "other",
    )
    return db.execute(stmt).scalars().first()


def coverage_note(authority: Authority | None, city: str | None) -> str:
    """Honest, user-facing explanation of what we could and could not resolve."""
    if authority is None:
        where = city or "this location"
        return (
            f"AskMyCity does not yet have a verified authority registry entry for {where}. "
            "You can still create the issue — it will appear publicly and gather community "
            "support while we add the routing."
        )
    if authority.issue_category == "other":
        return (
            f"Routed to {authority.authority_name}'s general grievance channel. We do not yet "
            "have a department-specific entry for this category in this city."
        )
    return f"Verified from {authority.source} (last checked {authority.last_verified})."
