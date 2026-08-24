"""Pydantic request/response models for the HTTP API."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

VerificationType = Literal["affected", "still_there", "work_started", "resolved", "incorrect"]

# An unkeyed vote cannot be de-duplicated: the pre-check has nothing to match on and the
# UNIQUE constraint does not fire on NULL in either Postgres or SQLite. Since affected_count
# feeds priority_score, which feeds City Pulse, an identity is required rather than optional.
AnonKey = Annotated[
    str,
    Field(
        min_length=1,
        max_length=128,
        description="Browser-local identity for vote dedup. Required.",
    ),
]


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
    sla_days: int | None
    source: str
    last_verified: date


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
    anon_key: AnonKey


class SupportCreate(BaseModel):
    verification_type: VerificationType = "affected"
    anon_key: AnonKey


class FeedbackCreate(BaseModel):
    """Plan section 16: thumbs up/down plus an optional comment, after a report."""

    issue_id: uuid.UUID
    anon_key: AnonKey
    useful: bool
    comment: str | None = Field(default=None, max_length=2000)


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    issue_id: uuid.UUID
    useful: bool
    comment: str | None
    created_at: datetime


class FeedbackSummaryOut(BaseModel):
    """Real counts for the plan section 17 metrics panel. Never fabricate these."""

    responses: int
    useful: int
    not_useful: int
    useful_rate: float | None = Field(
        default=None, description="null when there are no responses yet, never 0.0"
    )


SlaState = Literal["within_window", "due_soon", "overdue", "closed", "unknown"]


class SlaOut(BaseModel):
    """Civic SLA Watch. An interpretation of the authority's published window --
    never a promise made on the authority's behalf."""

    state: SlaState
    sla_days: int | None
    due_at: datetime | None
    days_remaining: int | None
    days_overdue: int | None
    follow_up_appropriate: bool
    note: str


class FollowUpOut(BaseModel):
    subject: str
    body: str
    provider: str
    submission_channel: str | None
    official_url: str | None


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
    sla: SlaOut | None = None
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


class GhmcSendOtpRequest(BaseModel):
    mobile_number: str = Field(..., pattern=r"^\d{10}$", description="10-digit Indian mobile number")


class GhmcSendOtpResponse(BaseModel):
    session_id: str
    status: str
    message: str


class GhmcVerifyOtpRequest(BaseModel):
    session_id: str
    otp: str = Field(..., min_length=4, max_length=8, description="SMS OTP received from GHMC")


class GhmcPreparedForm(BaseModel):
    """What is actually on the GHMC form right now, read back from the page."""

    citizen_name: str = ""
    mobile_number: str = ""
    zone: str = ""
    circle: str = ""
    ward: str = ""
    category: str = ""
    subcategory: str = ""
    landmark: str = ""
    description: str = ""
    photo_attached: bool = False
    photo_note: str = ""


class GhmcVerifyOtpResponse(BaseModel):
    """The GHMC form is filled but NOT submitted. The citizen submits it themselves."""

    session_id: str
    status: str
    prepared: GhmcPreparedForm
    available_wards: list[str] = []
    preview_image: str | None = None
    is_mock: bool = False
    message: str


class GhmcSubmitRequest(BaseModel):
    session_id: str
    citizen_name: str | None = Field(None, max_length=120)
    ward: str | None = Field(None, max_length=120)


class GhmcHandoffResponse(BaseModel):
    """Everything a citizen needs to file this grievance on GHMC themselves."""

    portal_url: str
    zone: str
    circle: str
    category: str
    subcategory: str
    landmark: str
    description: str
    ward_note: str
    disclaimer: str


class GhmcRecordIdRequest(BaseModel):
    complaint_id: str = Field(
        ...,
        pattern=r"^[A-Za-z0-9/_-]{6,20}$",
        description="The complaint ID GHMC showed after the citizen filed it themselves",
    )


class GhmcRecordIdResponse(BaseModel):
    status: str
    complaint_id: str
    verified: bool = False
    message: str


class GhmcSubmitResponse(BaseModel):
    status: str
    ghmc_ticket_id: str | None = None
    is_mock: bool = False
    result_image: str | None = None
    message: str
    session_still_open: bool = False

