"""Provider-agnostic contract for the AI Civic Interpreter.

Every provider takes an image (plus optional citizen note and place label) and
returns the same `CivicAnalysis`. Nothing downstream — authority routing,
duplicate detection, priority scoring — knows which model produced it.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Literal

from pydantic import BaseModel, Field

# Kept in sync with authority registry `issue_category` values.
CATEGORIES = [
    "pothole",
    "garbage",
    "streetlight",
    "drainage",
    "water_leakage",
    "illegal_dumping",
    "broken_signal",
    "damaged_road",
    "other",
]

Severity = Literal["low", "medium", "high", "critical"]


class CivicAnalysis(BaseModel):
    """What the interpreter returns for one photo."""

    category: str = Field(description="One of the supported civic categories.")
    title: str = Field(description="Short human-readable issue title.")
    description: str = Field(description="Two to three sentences describing the problem.")
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0, description="Model confidence in the category.")
    safety_risk: bool = Field(description="True if the issue poses immediate danger to people.")
    is_civic_issue: bool = Field(description="False if the photo shows no reportable civic problem.")

    provider: str = "unknown"


class CivicVisionProvider(ABC):
    """Implement this to plug in a new vision model."""

    name: str = "unknown"

    @abstractmethod
    async def analyze(
        self,
        image_bytes: bytes,
        media_type: str,
        note: str | None = None,
        place_label: str | None = None,
    ) -> CivicAnalysis:
        """Classify a civic problem from a photo."""


SYSTEM_PROMPT = """You are the AI Civic Interpreter for AskMyCity, an Indian civic-reporting platform.

A citizen has photographed a public problem. Identify it so the platform can route \
it to the correct municipal authority.

Rules:
- Pick exactly one category from: {categories}.
- Use "other" only when the problem is genuinely civic but fits no listed category.
- Set is_civic_issue to false for selfies, indoor photos, private property, or \
anything a municipal body would not act on.
- description must be factual and submission-ready: what the problem is, roughly how \
large, and what it affects. No speculation about who is at fault, no blame, no \
emotional language.
- severity reflects public impact: low (cosmetic), medium (daily inconvenience), \
high (damage or health risk), critical (immediate danger to life).
- safety_risk is true only for immediate physical danger, e.g. an open manhole, a \
live exposed wire, or a collapsed road.
- confidence is your honest certainty in the category. The citizen sees it and can \
correct you, so do not inflate it."""


# Hand-written rather than derived from CivicAnalysis: structured-output modes require
# `additionalProperties: false` and an explicit `required` list, and this schema is part
# of the API contract with every provider, so it should be readable in one place.
# `provider` is deliberately absent -- the adapter stamps that, the model never sets it.
ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": CATEGORIES},
        "title": {"type": "string"},
        "description": {"type": "string"},
        "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
        "confidence": {"type": "number"},
        "safety_risk": {"type": "boolean"},
        "is_civic_issue": {"type": "boolean"},
    },
    "required": [
        "category",
        "title",
        "description",
        "severity",
        "confidence",
        "safety_risk",
        "is_civic_issue",
    ],
    "additionalProperties": False,
}
