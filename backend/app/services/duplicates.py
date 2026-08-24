"""Duplicate Issue Engine.

Three signals, per the Day-2 plan: GPS proximity, category match, and text
similarity. No embeddings — a bounding-box prefilter in SQL plus scoring in
Python is fast enough at city scale and has no extra infrastructure.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import CivicIssue

SEARCH_RADIUS_M = 150.0
MATCH_THRESHOLD = 0.55
EARTH_RADIUS_M = 6_371_000.0

# Issues in these states are settled; a new report is a genuinely new problem.
# `rejected` is not written yet -- no flow marks an issue false, though enough `incorrect`
# verifications arguably should. It stays listed so that adding that flow cannot silently
# start matching new reports against issues the community has already dismissed.
_CLOSED_STATUSES = {"resolved", "rejected"}


@dataclass
class DuplicateCandidate:
    issue: CivicIssue
    distance_m: float
    score: float

    @property
    def reason(self) -> str:
        return (
            f"Same category, {self.distance_m:.0f} m away, "
            f"{int(self.score * 100)}% description match."
        )


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def find_duplicates(
    db: Session,
    latitude: float,
    longitude: float,
    category: str,
    description: str,
    radius_m: float = SEARCH_RADIUS_M,
    limit: int = 5,
) -> list[DuplicateCandidate]:
    """Return open issues that plausibly describe the same civic problem."""
    # Degrees of latitude are ~constant; longitude narrows with latitude.
    lat_delta = radius_m / 111_320.0
    lon_delta = radius_m / (111_320.0 * max(math.cos(math.radians(latitude)), 0.01))

    stmt = select(CivicIssue).where(
        CivicIssue.category == category,
        CivicIssue.status.notin_(_CLOSED_STATUSES),
        CivicIssue.latitude.between(latitude - lat_delta, latitude + lat_delta),
        CivicIssue.longitude.between(longitude - lon_delta, longitude + lon_delta),
    )

    candidates: list[DuplicateCandidate] = []
    for issue in db.execute(stmt).scalars().unique():
        distance = haversine_m(latitude, longitude, issue.latitude, issue.longitude)
        if distance > radius_m:
            continue  # bounding box is a square; the radius is a circle

        text_similarity = SequenceMatcher(
            None, description.lower(), issue.description.lower()
        ).ratio()
        # Proximity dominates: two potholes 10 m apart are almost certainly one
        # pothole regardless of how differently the two citizens described it.
        proximity = 1.0 - (distance / radius_m)
        score = 0.65 * proximity + 0.35 * text_similarity

        if score >= MATCH_THRESHOLD:
            candidates.append(DuplicateCandidate(issue, distance, score))

    candidates.sort(key=lambda c: c.score, reverse=True)
    return candidates[:limit]
