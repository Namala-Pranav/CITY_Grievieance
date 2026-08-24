"""Router for GHMC Grievance Portal Automation."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import CivicIssue, StatusEvent
from ..schemas import (
    GhmcHandoffResponse,
    GhmcPreparedForm,
    GhmcRecordIdRequest,
    GhmcRecordIdResponse,
    GhmcSendOtpRequest,
    GhmcSendOtpResponse,
    GhmcSubmitRequest,
    GhmcSubmitResponse,
    GhmcVerifyOtpRequest,
    GhmcVerifyOtpResponse,
)
from ..services.ghmc_agent import (
    GHMC_PORTAL_URL,
    build_grievance_text,
    build_landmark,
    ghmc_agent,
    resolve_ghmc_category_subcategory,
    resolve_ghmc_zone_circle,
)

router = APIRouter(prefix="/api/issues", tags=["ghmc"])


def _get_issue(db: Session, issue_id: uuid.UUID) -> CivicIssue:
    issue = db.get(CivicIssue, issue_id)
    if issue is None:
        raise HTTPException(404, "Issue not found.")
    return issue


@router.post("/{issue_id}/ghmc/send-otp", response_model=GhmcSendOtpResponse)
async def send_ghmc_otp(
    issue_id: uuid.UUID,
    payload: GhmcSendOtpRequest,
    db: Session = Depends(get_db),
) -> GhmcSendOtpResponse:
    """Initiate an OTP request on the official GHMC portal for this issue."""
    _get_issue(db, issue_id)

    session_id = await ghmc_agent.send_otp(payload.mobile_number)
    return GhmcSendOtpResponse(
        session_id=session_id,
        status="otp_sent",
        message=f"OTP sent to {payload.mobile_number[-10:-4]}****{payload.mobile_number[-2:]} via GHMC portal.",
    )


@router.post("/{issue_id}/ghmc/verify-otp", response_model=GhmcVerifyOtpResponse)
async def verify_ghmc_otp(
    issue_id: uuid.UUID,
    payload: GhmcVerifyOtpRequest,
    db: Session = Depends(get_db),
) -> GhmcVerifyOtpResponse:
    """Verify the OTP and fill the GHMC form. Nothing is submitted at this step."""
    issue = _get_issue(db, issue_id)

    result = await ghmc_agent.verify_otp(
        session_id=payload.session_id,
        otp=payload.otp,
        issue=issue,
    )

    return GhmcVerifyOtpResponse(
        session_id=payload.session_id,
        status=result["status"],
        prepared=GhmcPreparedForm(**result["prepared"]),
        available_wards=result.get("available_wards", []),
        preview_image=result.get("preview_image"),
        is_mock=result.get("is_mock", False),
        message=(
            "Review the details below. Nothing has been sent to GHMC yet - "
            "the complaint is only filed when you press Submit."
        ),
    )


@router.post("/{issue_id}/ghmc/submit", response_model=GhmcSubmitResponse)
async def submit_ghmc_grievance(
    issue_id: uuid.UUID,
    payload: GhmcSubmitRequest,
    db: Session = Depends(get_db),
) -> GhmcSubmitResponse:
    """Submit the reviewed grievance. Only ever called from an explicit citizen action."""
    issue = _get_issue(db, issue_id)

    result = await ghmc_agent.submit(
        session_id=payload.session_id,
        citizen_name=payload.citizen_name,
        ward=payload.ward,
    )

    ticket_id = result.get("ghmc_ticket_id")
    is_mock = result.get("is_mock", False)

    if result["status"] == "rejected":
        # GHMC bounced the form back. Nothing was filed, and the browser session
        # is still open so the citizen can correct a field and try again.
        return GhmcSubmitResponse(
            status="rejected",
            ghmc_ticket_id=None,
            is_mock=False,
            result_image=result.get("result_image"),
            message=result["message"],
            session_still_open=True,
        )

    if is_mock:
        # A simulated run must not leave a filing record on the real timeline.
        return GhmcSubmitResponse(
            status=result["status"],
            ghmc_ticket_id=ticket_id,
            is_mock=True,
            result_image=None,
            message=result["message"],
        )

    routing = f"{result.get('zone', 'GHMC')}/{result.get('circle', '')} - {result.get('category', '')}"
    notes = (
        f"Official GHMC Complaint ID: #{ticket_id} ({routing})"
        if ticket_id
        else f"Submitted to GHMC ({routing}); no complaint ID returned by the portal."
    )

    db.add(
        StatusEvent(
            issue_id=issue.id,
            status="filed_with_authority",
            source="ghmc_agent",
            notes=notes,
        )
    )

    if issue.status == "reported":
        issue.status = "acknowledged"

    db.commit()
    db.refresh(issue)

    return GhmcSubmitResponse(
        status=result["status"],
        ghmc_ticket_id=ticket_id,
        is_mock=False,
        result_image=result.get("result_image"),
        message=result["message"],
    )


@router.get("/{issue_id}/ghmc/handoff", response_model=GhmcHandoffResponse)
def ghmc_handoff(
    issue_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> GhmcHandoffResponse:
    """What to enter if the citizen files on GHMC themselves.

    Deliberately browser-free: it works before OTP, after the automation is
    refused, and when the portal is unreachable. The text is the same
    `build_grievance_text` the agent types, so the two can never disagree.
    """
    issue = _get_issue(db, issue_id)

    zone, circle = resolve_ghmc_zone_circle(issue.ward, issue.address)
    category, subcategory = resolve_ghmc_category_subcategory(
        issue.category, issue.title, issue.description
    )

    return GhmcHandoffResponse(
        portal_url=GHMC_PORTAL_URL,
        zone=zone,
        circle=circle,
        category=category,
        subcategory=subcategory,
        landmark=build_landmark(issue),
        description=build_grievance_text(issue),
        ward_note=(
            "Pick your own Ward on the portal. We do not hold a ward map, and GHMC's "
            "\"Know Your Ward\" map is currently failing to load on their side."
        ),
        disclaimer=(
            "AskMyCity is not affiliated with GHMC and cannot file on your behalf or "
            "promise a resolution."
        ),
    )


@router.post("/{issue_id}/ghmc/record-id", response_model=GhmcRecordIdResponse)
def record_ghmc_complaint_id(
    issue_id: uuid.UUID,
    payload: GhmcRecordIdRequest,
    db: Session = Depends(get_db),
) -> GhmcRecordIdResponse:
    """Record a complaint ID the citizen filed by hand.

    Kept distinct from the agent's own filing: `source="citizen"` and wording that
    says the ID is reported, not verified. We never checked it against GHMC.
    """
    issue = _get_issue(db, issue_id)

    existing = (
        db.query(StatusEvent)
        .filter(
            StatusEvent.issue_id == issue.id,
            StatusEvent.status == "filed_with_authority",
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(
            409,
            "This issue already carries a filing record. Two complaint IDs for one "
            "issue would contradict each other.",
        )

    complaint_id = payload.complaint_id.strip()

    db.add(
        StatusEvent(
            issue_id=issue.id,
            status="filed_with_authority",
            source="citizen",
            notes=(
                f"GHMC Complaint ID: #{complaint_id} - reported by the citizen after "
                f"filing on igs.ghmc.gov.in. Not verified by AskMyCity."
            ),
        )
    )

    if issue.status == "reported":
        issue.status = "acknowledged"

    db.commit()
    db.refresh(issue)

    return GhmcRecordIdResponse(
        status="recorded",
        complaint_id=complaint_id,
        verified=False,
        message=(
            f"Recorded complaint ID {complaint_id} on this issue's timeline, marked as "
            "reported by you rather than verified by us."
        ),
    )
