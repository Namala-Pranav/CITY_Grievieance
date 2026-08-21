"""Generates a submission-ready complaint from a stored issue.

Deliberately template-driven rather than model-generated: the text must be
predictable, factual, and free of anything the citizen would not want to put
their name to on an official channel.
"""
from __future__ import annotations

from ..models import CivicIssue

CATEGORY_LABELS = {
    "pothole": "pothole on a public road",
    "garbage": "uncollected garbage accumulation",
    "streetlight": "non-functional streetlight",
    "drainage": "blocked or damaged drainage",
    "water_leakage": "water supply leakage",
    "illegal_dumping": "illegal dumping of waste",
    "broken_signal": "non-functional traffic signal",
    "damaged_road": "damaged road surface",
    "other": "civic issue",
}


def generate_complaint(issue: CivicIssue) -> str:
    authority = issue.authority
    addressee = (
        f"{authority.department}, {authority.authority_name}"
        if authority
        else "the concerned civic authority"
    )
    location = issue.address or f"{issue.latitude:.5f}, {issue.longitude:.5f}"
    label = CATEGORY_LABELS.get(issue.category, "civic issue")

    # None marks a line to drop; "" is a deliberate blank line.
    lines: list[str | None] = [
        f"To: {addressee}",
        f"Subject: {issue.title} — {location}",
        "",
        "Sir/Madam,",
        "",
        f"I wish to report a {label} at the following location.",
        "",
        f"Location: {location}",
        f"Coordinates: {issue.latitude:.6f}, {issue.longitude:.6f}",
        f"Reported on: {issue.created_at:%d %B %Y}" if issue.created_at else None,
        "",
        "Description:",
        issue.description,
        "",
    ]

    if issue.affected_count > 1:
        lines += [
            f"{issue.affected_count} citizens have independently confirmed that they are "
            "affected by this issue at the same location.",
            "",
        ]

    if issue.safety_risk:
        lines += [
            "This issue has been flagged as posing an immediate safety risk to the public "
            "and merits urgent attention.",
            "",
        ]

    lines += [
        "I request that the issue be inspected and resolved at the earliest. Kindly share a "
        "complaint reference number for follow-up.",
        "",
        "Thank you,",
        "",
        "[Your name]",
        "[Your contact number]",
        "",
        "---",
        f"Reported via AskMyCity · Issue reference: {issue.id}",
        "AskMyCity is an independent civic-technology platform and is not affiliated with "
        "any government body.",
    ]

    return "\n".join(line for line in lines if line is not None)


def submission_guidance(issue: CivicIssue) -> dict:
    """What the citizen should do next, and where."""
    authority = issue.authority
    if not authority:
        return {
            "channel": None,
            "official_url": None,
            "phone": None,
            "instructions": (
                "We have not yet mapped an official channel for this city and category. "
                "Copy the complaint text and submit it through your local municipal "
                "grievance portal or helpline."
            ),
        }

    return {
        "channel": authority.submission_channel,
        "official_url": authority.official_url,
        "phone": authority.phone,
        "instructions": (
            f"Copy the complaint below and submit it to {authority.department}, "
            f"{authority.authority_name} using the official channel. AskMyCity does not "
            "submit on your behalf."
        ),
    }
