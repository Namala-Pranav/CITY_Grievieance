"""Duplicate Issue Engine.

The engine's whole purpose is to turn N reports of one pothole into one issue with N
supporters. Both failure directions are costly: a miss fragments the civic signal, a
false match merges two genuinely different problems and buries one of them.
"""
from __future__ import annotations

import pytest

from app.models import CivicIssue
from app.services.duplicates import (
    MATCH_THRESHOLD,
    SEARCH_RADIUS_M,
    find_duplicates,
    haversine_m,
)

KPHB = (17.4849, 78.3889)
DESC = "A large pothole across the left lane, roughly a metre wide and deep enough to jolt a car."


def _add(db, lat, lon, *, category="pothole", description=DESC, status="reported", title="P"):
    issue = CivicIssue(
        category=category,
        title=title,
        description=description,
        latitude=lat,
        longitude=lon,
        status=status,
        severity="high",
        affected_count=1,
    )
    db.add(issue)
    db.commit()
    db.refresh(issue)
    return issue


def _offset(lat, lon, metres_north):
    return lat + metres_north / 111_320, lon


class TestHaversine:
    def test_zero_distance(self):
        assert haversine_m(*KPHB, *KPHB) == pytest.approx(0, abs=1e-6)

    def test_known_offset(self):
        lat, lon = _offset(*KPHB, 100)
        assert haversine_m(*KPHB, lat, lon) == pytest.approx(100, rel=0.01)

    def test_is_symmetric(self):
        a, b = KPHB, (12.9716, 77.5946)
        assert haversine_m(*a, *b) == pytest.approx(haversine_m(*b, *a))


class TestFindDuplicates:
    def test_finds_the_same_problem_a_few_metres_away(self, db):
        original = _add(db, *KPHB)
        lat, lon = _offset(*KPHB, 20)
        found = find_duplicates(
            db, latitude=lat, longitude=lon, category="pothole", description=DESC
        )
        assert [c.issue.id for c in found] == [original.id]
        assert found[0].distance_m == pytest.approx(20, rel=0.05)
        assert found[0].score >= MATCH_THRESHOLD

    def test_ignores_a_different_category_at_the_same_spot(self, db):
        _add(db, *KPHB, category="garbage")
        found = find_duplicates(
            db, latitude=KPHB[0], longitude=KPHB[1], category="pothole", description=DESC
        )
        assert found == []

    def test_ignores_anything_beyond_the_radius(self, db):
        lat, lon = _offset(*KPHB, SEARCH_RADIUS_M * 3)
        _add(db, lat, lon)
        found = find_duplicates(
            db, latitude=KPHB[0], longitude=KPHB[1], category="pothole", description=DESC
        )
        assert found == []

    def test_ignores_settled_issues(self, db):
        """A resolved pothole that reappears is a new problem, not a duplicate."""
        for status in ("resolved", "rejected"):
            _add(db, *KPHB, status=status)
        found = find_duplicates(
            db, latitude=KPHB[0], longitude=KPHB[1], category="pothole", description=DESC
        )
        assert found == []

    def test_unrelated_description_still_matches_at_touching_distance(self, db):
        """Documents a real property of the weights, not an accident.

        Proximity alone is worth 0.65, which already clears the 0.55 threshold. So
        within ~23 m a same-category report matches however different the wording is --
        text similarity cannot veto it. That is defensible (two reports at one spot in
        one category usually *are* the same problem, and the citizen can still choose
        "This is a different problem") but it means the 35% text weight does nothing at
        close range. If that ever stops being intended, this test fails first.
        """
        _add(db, *KPHB, description="Streetlight pole leaning over the footpath after the storm.")
        found = find_duplicates(
            db,
            latitude=KPHB[0],
            longitude=KPHB[1],
            category="pothole",
            description="Sewage overflowing across the junction all week.",
        )
        assert len(found) == 1
        assert found[0].score >= MATCH_THRESHOLD

    def test_unrelated_description_is_rejected_once_proximity_weakens(self, db):
        """Past ~23 m the text weight starts mattering again."""
        _add(db, *_offset(*KPHB, 60),
             description="Streetlight pole leaning over the footpath after the storm.")
        found = find_duplicates(
            db,
            latitude=KPHB[0],
            longitude=KPHB[1],
            category="pothole",
            description="Sewage overflowing across the junction all week.",
        )
        assert found == []

    def test_effective_radius_is_smaller_than_the_search_radius(self, db):
        """SEARCH_RADIUS_M is the SQL prefilter, not the distance at which things match.

        Proximity is weighted 0.65, so even a word-for-word identical description scores
        only 0.393 at 140 m -- below the 0.55 threshold. The furthest a perfect text match
        can survive is ~104 m; with no text overlap it is ~23 m. Roughly a third of the
        advertised 150 m radius can never produce a match at any wording.
        """
        _add(db, *_offset(*KPHB, 140))
        found = find_duplicates(
            db, latitude=KPHB[0], longitude=KPHB[1], category="pothole", description=DESC
        )
        assert found == [], "identical text at 140 m should still fall below threshold"

        _add(db, *_offset(*KPHB, 90))
        found = find_duplicates(
            db, latitude=KPHB[0], longitude=KPHB[1], category="pothole", description=DESC
        )
        assert len(found) == 1, "identical text at 90 m is inside the effective radius"

    def test_results_are_ranked_best_first(self, db):
        _add(db, *_offset(*KPHB, 90))
        _add(db, *_offset(*KPHB, 10))
        found = find_duplicates(
            db, latitude=KPHB[0], longitude=KPHB[1], category="pothole", description=DESC
        )
        assert len(found) == 2
        assert found[0].distance_m < found[1].distance_m
        assert found[0].score >= found[1].score

    def test_returns_at_most_five(self, db):
        for i in range(9):
            _add(db, *_offset(*KPHB, 5 + i), title=f"P{i}")
        found = find_duplicates(
            db, latitude=KPHB[0], longitude=KPHB[1], category="pothole", description=DESC
        )
        assert len(found) <= 5

    def test_empty_database_is_not_an_error(self, db):
        found = find_duplicates(
            db, latitude=KPHB[0], longitude=KPHB[1], category="pothole", description=DESC
        )
        assert found == []

    def test_reason_string_is_human_readable(self, db):
        _add(db, *_offset(*KPHB, 18))
        found = find_duplicates(
            db, latitude=KPHB[0], longitude=KPHB[1], category="pothole", description=DESC
        )
        assert "m away" in found[0].reason
        assert "%" in found[0].reason
