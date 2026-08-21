"""Deterministic stand-in for the vision model.

Lets the whole pipeline — routing, duplicates, priority, City Pulse — run and be
demoed with no API key. Keyed off the image bytes so the same photo always yields
the same analysis, which keeps duplicate-engine testing sane.
"""
from __future__ import annotations

import hashlib

from .base import CivicAnalysis, CivicVisionProvider

_FIXTURES = [
    ("pothole", "Pothole on carriageway", "high", True,
     "A large pothole has formed on the carriageway at the reported location. It spans "
     "roughly a metre and exposes the road base. Two-wheelers are swerving to avoid it."),
    ("garbage", "Uncollected garbage accumulation", "medium", False,
     "Household waste has accumulated at the roadside and has not been cleared. The pile "
     "has spread onto the footpath and is attracting stray animals."),
    ("streetlight", "Non-functional streetlight", "medium", False,
     "A streetlight at this location is not working. The stretch of road remains unlit "
     "after dark, affecting pedestrian safety."),
    ("drainage", "Blocked stormwater drain", "high", False,
     "A stormwater drain at this location is blocked and stagnant water has collected on "
     "the road surface. The blockage is likely to worsen during rainfall."),
    ("water_leakage", "Water pipeline leakage", "high", False,
     "Water is leaking continuously from a supply pipeline at this location and flowing "
     "onto the road. Treated water is being wasted and the road surface is being damaged."),
    ("broken_signal", "Traffic signal not operating", "critical", True,
     "The traffic signal at this junction is not operating. Vehicles are crossing without "
     "control, creating a collision risk at a busy intersection."),
]


class MockVisionProvider(CivicVisionProvider):
    name = "mock"

    async def analyze(
        self,
        image_bytes: bytes,
        media_type: str,
        note: str | None = None,
        place_label: str | None = None,
    ) -> CivicAnalysis:
        digest = hashlib.sha256(image_bytes).digest()
        category, title, severity, safety, description = _FIXTURES[digest[0] % len(_FIXTURES)]

        # If the citizen typed a note naming a category, honour it — mirrors how a real
        # model would weight the text alongside the image.
        if note:
            lowered = note.lower()
            for fixture in _FIXTURES:
                if fixture[0].replace("_", " ") in lowered:
                    category, title, severity, safety, description = fixture
                    break

        if place_label:
            description = f"{description} Reported near {place_label}."

        return CivicAnalysis(
            category=category,
            title=title,
            description=description,
            severity=severity,
            confidence=0.72 + (digest[1] % 25) / 100,  # 0.72–0.96
            safety_risk=safety,
            is_civic_issue=True,
            provider=self.name,
        )
