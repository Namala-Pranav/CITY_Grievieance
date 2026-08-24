"""Tests for GHMC Grievance Automation Agent and Endpoints."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.db import get_db
from app.models import CivicIssue, StatusEvent
from app.services.ghmc_agent import (
    build_grievance_text,
    build_landmark,
    classify_submission,
    extract_complaint_id,
    ghmc_agent,
    resolve_ghmc_category_subcategory,
    resolve_ghmc_zone_circle,
)


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def sample_issue(db):
    issue = CivicIssue(
        id=uuid.uuid4(),
        category="pothole",
        title="Severe pothole on Road No. 36",
        description="Dangerous crater right before the junction in Jubilee Hills.",
        latitude=17.4325,
        longitude=78.4071,
        address="Road No. 36, Jubilee Hills, Hyderabad",
        city="Hyderabad",
        ward="Jubilee Hills",
        status="reported",
        affected_count=1,
        created_at=datetime.now(timezone.utc),
    )
    db.add(issue)
    db.commit()
    db.refresh(issue)
    return issue


# ---------------------------------------------------------------------------
# Unit Tests: Hierarchy & Taxonomy Resolvers
# ---------------------------------------------------------------------------

def test_resolve_zone_circle_direct_match():
    zone, circle = resolve_ghmc_zone_circle("Jubilee Hills", "Road 36")
    assert zone == "Khairatabad"
    assert circle == "Jubilee Hills"

    zone, circle = resolve_ghmc_zone_circle(None, "Near Kapra Lake, ECIL")
    assert zone == "Uppal"
    assert circle == "Kapra"

    zone, circle = resolve_ghmc_zone_circle("Madhapur", "Hitech City Main Rd")
    assert zone == "Kukatpally"
    assert circle == "Madhapur"


def test_resolve_zone_circle_fallback():
    zone, circle = resolve_ghmc_zone_circle("Unknown Area", "Somewhere far")
    assert zone == "Khairatabad"
    assert circle == "Khairatabad"


def test_resolve_category_subcategory():
    cat, subcat = resolve_ghmc_category_subcategory("pothole", "Big crater", "Road damaged")
    assert cat == "Engineering"
    assert subcat == "Repairs to Road (Pot holes)"

    cat, subcat = resolve_ghmc_category_subcategory("drainage", "Water overflow", "Drain overflowing onto sidewalk")
    assert cat == "Engineering"
    assert subcat == "Overflowing of Nala / Drain"

    cat, subcat = resolve_ghmc_category_subcategory("streetlight", "Dark street", "Streetlight not working")
    assert cat == "Electrical"
    assert subcat == "Non Glowing of Street Lights"

    cat, subcat = resolve_ghmc_category_subcategory("garbage", "Trash mound", "Garbage burning near park")
    assert cat == "Sanitation"
    assert subcat == "Garbage Burning"


# ---------------------------------------------------------------------------
# Agent Unit Tests: OTP & Filing Workflow (Mock Mode)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_agent_send_otp_mock():
    session_id = await ghmc_agent.send_otp("9876543210", mock=True)
    assert session_id.startswith("ghmc_sess_")
    assert session_id in ghmc_agent._sessions
    assert ghmc_agent._sessions[session_id].is_mock is True


@pytest.mark.asyncio
async def test_agent_verify_otp_does_not_submit(sample_issue):
    session_id = await ghmc_agent.send_otp("9876543210", mock=True)
    result = await ghmc_agent.verify_otp(session_id, "123456", sample_issue)

    assert result["status"] == "ready_for_review"
    assert result["prepared"]["zone"] == "Khairatabad"
    assert result["prepared"]["circle"] == "Jubilee Hills"
    # The session survives verification: the citizen still has to press submit.
    assert session_id in ghmc_agent._sessions
    assert ghmc_agent._sessions[session_id].otp_verified is True


@pytest.mark.asyncio
async def test_agent_submit_requires_verified_session(sample_issue):
    session_id = await ghmc_agent.send_otp("9876543210", mock=True)

    with pytest.raises(HTTPException) as exc:
        await ghmc_agent.submit(session_id)
    assert exc.value.status_code == 400
    # The session survives: submit only consumes a session it actually filed.
    assert session_id in ghmc_agent._sessions


@pytest.mark.asyncio
async def test_agent_mock_submit_is_labelled_simulated(sample_issue):
    session_id = await ghmc_agent.send_otp("9876543210", mock=True)
    await ghmc_agent.verify_otp(session_id, "123456", sample_issue)
    result = await ghmc_agent.submit(session_id)

    assert result["status"] == "simulated"
    assert result["is_mock"] is True
    # A simulated reference must never look like a real GHMC complaint ID.
    assert result["ghmc_ticket_id"].startswith("MOCK-")
    assert session_id not in ghmc_agent._sessions


# ---------------------------------------------------------------------------
# API Integration Tests
# ---------------------------------------------------------------------------

def test_api_otp_then_review_then_submit_flow(client, sample_issue, monkeypatch):
    monkeypatch.setattr("app.services.ghmc_agent.GHMC_MOCK_MODE", True)

    # 1. Send OTP
    res = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/send-otp",
        json={"mobile_number": "9876543210"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "otp_sent"
    session_id = data["session_id"]

    # 2. Verify OTP: fills the form, submits nothing
    res2 = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/verify-otp",
        json={"session_id": session_id, "otp": "654321"},
    )
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["status"] == "ready_for_review"
    assert data2["prepared"]["category"] == "Engineering"
    assert data2["is_mock"] is True

    # Nothing filed yet, so no timeline event and no status change.
    mid = client.get(f"/api/issues/{sample_issue.id}").json()
    assert mid["status"] == "reported"
    assert not any(e["status"] == "filed_with_authority" for e in mid["events"])

    # 3. The citizen submits
    res3 = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/submit",
        json={"session_id": session_id},
    )
    assert res3.status_code == 200
    data3 = res3.json()
    assert data3["status"] == "simulated"
    assert data3["is_mock"] is True

    # A simulated filing must not be recorded as a real one on the timeline.
    after = client.get(f"/api/issues/{sample_issue.id}").json()
    assert after["status"] == "reported"
    assert not any(e["status"] == "filed_with_authority" for e in after["events"])


def test_api_send_otp_invalid_phone(client, sample_issue):
    res = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/send-otp",
        json={"mobile_number": "123"},
    )
    assert res.status_code == 422  # validation error


def test_api_verify_invalid_session(client, sample_issue):
    res = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/verify-otp",
        json={"session_id": "nonexistent_session", "otp": "123456"},
    )
    assert res.status_code == 400
    assert "session expired or invalid" in res.json()["detail"].lower()


def test_api_submit_invalid_session(client, sample_issue):
    res = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/submit",
        json={"session_id": "nonexistent_session"},
    )
    assert res.status_code == 400
    assert "expired" in res.json()["detail"].lower()


def test_api_submit_carries_citizen_name_and_ward(client, sample_issue, monkeypatch):
    """The two fields GHMC requires but we cannot infer come from the citizen."""
    monkeypatch.setattr("app.services.ghmc_agent.GHMC_MOCK_MODE", True)

    session_id = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/send-otp",
        json={"mobile_number": "9876543210"},
    ).json()["session_id"]

    verify = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/verify-otp",
        json={"session_id": session_id, "otp": "654321"},
    ).json()
    # Ward is offered as a choice, never guessed on the citizen's behalf.
    assert verify["prepared"]["ward"] == ""
    assert verify["available_wards"]

    res = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/submit",
        json={"session_id": session_id, "citizen_name": "A Citizen", "ward": "Ward 1 (simulated)"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "simulated"


# ---------------------------------------------------------------------------
# Reading GHMC's SweetAlert response
# ---------------------------------------------------------------------------

# Verbatim from the portal on a successful manual filing.
GHMC_SUCCESS_TEXT = (
    "Thanks for submitting the grievance. Your complaint ID: (2408266087001). "
    "You will hear from us soon!"
)
# Verbatim from the Grievance Status panel when its own Submit is clicked empty —
# the alert an earlier run tripped by clicking the wrong panel's button.
GHMC_STATUS_VALIDATION_TEXT = "Please enter Complaint ID or Mobile number"


def test_extract_complaint_id_from_success_alert():
    assert extract_complaint_id(GHMC_SUCCESS_TEXT) == "2408266087001"


def test_extract_complaint_id_handles_alphanumeric_reference():
    assert extract_complaint_id("Grievance ID: GHMC/2024/8821") == "GHMC/2024/8821"


def test_extract_complaint_id_returns_none_without_a_reference():
    """No reference means None — never a plausible-looking invented one."""
    assert extract_complaint_id(GHMC_STATUS_VALIDATION_TEXT) is None
    assert extract_complaint_id("Citizen Entry Form Zone Circle Ward Submit") is None
    assert extract_complaint_id("") is None


def test_classify_submission():
    assert classify_submission(GHMC_SUCCESS_TEXT) == "success"
    assert classify_submission(GHMC_STATUS_VALIDATION_TEXT) == "rejected"
    assert classify_submission("Please select Ward") == "rejected"
    assert classify_submission("") == "rejected"


def test_health_reports_ghmc_mode(client, monkeypatch):
    """Whether Submit files a real complaint must be checkable before testing."""
    data = client.get("/api/health").json()
    assert data["ghmc_mode"] in ("mock", "live")


# ---------------------------------------------------------------------------
# Manual handoff: filing on GHMC yourself
# ---------------------------------------------------------------------------

def test_handoff_matches_what_the_agent_would_type(client, sample_issue):
    """The handoff and the automation must never drift apart."""
    res = client.get(f"/api/issues/{sample_issue.id}/ghmc/handoff")
    assert res.status_code == 200
    data = res.json()

    zone, circle = resolve_ghmc_zone_circle(sample_issue.ward, sample_issue.address)
    category, subcategory = resolve_ghmc_category_subcategory(
        sample_issue.category, sample_issue.title, sample_issue.description
    )
    assert (data["zone"], data["circle"]) == (zone, circle)
    assert (data["category"], data["subcategory"]) == (category, subcategory)
    assert data["description"] == build_grievance_text(sample_issue)
    assert data["landmark"] == build_landmark(sample_issue)
    assert data["portal_url"].startswith("https://")
    # The ward is the citizen's call, and we say so.
    assert "ward" in data["ward_note"].lower()
    assert "not affiliated" in data["disclaimer"].lower()


def test_handoff_unknown_issue_404(client):
    res = client.get(f"/api/issues/{uuid.uuid4()}/ghmc/handoff")
    assert res.status_code == 404


def test_record_id_marks_the_filing_as_citizen_reported(client, sample_issue):
    res = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/record-id",
        json={"complaint_id": "2408266087001"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["complaint_id"] == "2408266087001"
    # We never checked this against GHMC, and the response says so.
    assert data["verified"] is False

    detail = client.get(f"/api/issues/{sample_issue.id}").json()
    assert detail["status"] == "acknowledged"
    event = next(e for e in detail["events"] if e["status"] == "filed_with_authority")
    assert event["source"] == "citizen"
    assert "2408266087001" in event["notes"]
    assert "not verified" in event["notes"].lower()


def test_record_id_rejects_a_malformed_id(client, sample_issue):
    res = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/record-id",
        json={"complaint_id": "nope!"},
    )
    assert res.status_code == 422


def test_record_id_refuses_a_second_filing(client, sample_issue):
    first = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/record-id",
        json={"complaint_id": "2408266087001"},
    )
    assert first.status_code == 200

    second = client.post(
        f"/api/issues/{sample_issue.id}/ghmc/record-id",
        json={"complaint_id": "2408266087999"},
    )
    assert second.status_code == 409
