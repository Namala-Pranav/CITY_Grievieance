"""Pydantic request/response models for the HTTP API."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

VerificationType = Literal["affected", "still_there", "work_started", "resolved", "incorrect"]


class AuthorityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    city: str
    authority_name: str
    department: str
    issue_category: str
    submission_channel: str | None
    official_url: str | None
    phone: str | None
    source: str
    last_verified: object


class AnalysisOut(BaseModel):
    category: str
    title: str
    description: str
    severity: str
    confidence: float
    safety_risk: bool
    is_civic_issue: bool
    provider: str


class LocationOut(BaseModel):
    latitude: float
    longitude: float
    address: str | None
    city: str | None
    ward: str | None


class DuplicateOut(BaseModel):
    issue_id: uuid.UUID
    title: str
    description: str
    distance_m: float
    match_score: float
    reason: str
    affected_count: int
    priority_score: int
    created_at: datetime | None


class AnalyzeResponse(BaseModel):
    """Everything Screens 2-4 need from a single upload."""

    image_url: str | None
    analysis: AnalysisOut
    location: LocationOut
    authority: AuthorityOut | None
    authority_note: str
    duplicates: list[DuplicateOut]


class IssueCreate(BaseModel):
    # The citizen may have corrected any AI field before confirming.
    category: str
    title: str
    description: str
    severity: str = "medium"
    latitude: float
    longitude: float
    image_url: str | None = None
    address: str | None = None
    city: str | None = None
    ward: str | None = None
    ai_confidence: float | None = None
    ai_provider: str | None = None
    safety_risk: bool = False
    anon_key: str | None = Field(default=None, description="Browser-local identity for vote dedup.")


class SupportCreate(BaseModel):
    verification_type: VerificationType = "affected"
    anon_key: str | None = None


class PriorityComponent(BaseModel):
    points: int
    label: str


class IssueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    category: str
    title: str
    description: str
    image_url: str | None
    latitude: float
    longitude: float
    address: str | None
    city: str | None
    ward: str | None
    severity: str
    ai_confidence: float | None
    ai_provider: str | None
    safety_risk: bool
    priority_score: int
    priority_breakdown: dict | None
    status: str
    affected_count: int
    is_demo: bool
    created_at: datetime | None
    updated_at: datetime | None
    authority: AuthorityOut | None = None


class StatusEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: str
    source: str
    notes: str | None
    created_at: datetime | None


class IssueDetailOut(IssueOut):
    events: list[StatusEventOut] = []
    verification_counts: dict[str, int] = {}


class ComplaintOut(BaseModel):
    complaint_text: str
    channel: str | None
    official_url: str | None
    phone: str | None
    instructions: str


class CityPulseOut(BaseModel):
    city: str
    pulse_score: int
    total_issues: int
    open_issues: int
    high_priority: int
    in_progress: int
    resolved: int
    citizens_engaged: int
    duplicates_merged: int
    top_category: str | None
    most_affected_ward: str | None
    by_category: dict[str, int]
    demo_issue_count: int
