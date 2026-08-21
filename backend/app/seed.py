"""Loads the Authority Registry and optional demo issues.

    python -m app.seed              # authorities only
    python -m app.seed --demo       # authorities + labelled demo issues

Demo issues are written with is_demo=True and surface as "demo data" in the UI.
Never seed rows that could be mistaken for real citizen reports.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select

from .db import SessionLocal, engine
from .models import Authority, Base, CivicIssue, IssueSupport, StatusEvent
from .services.priority import refresh_priority

DATA_DIR = Path(__file__).resolve().parent / "data"

# Clustered around KPHB, Hyderabad so the duplicate engine has something to find.
DEMO_ISSUES = [
    {
        "category": "pothole",
        "title": "Large pothole on KPHB main road",
        "description": (
            "A large pothole has formed on the carriageway near the KPHB main road junction. "
            "It spans roughly a metre and exposes the road base. Two-wheelers are swerving "
            "to avoid it."
        ),
        "severity": "high",
        "safety_risk": True,
        "latitude": 17.4948,
        "longitude": 78.3996,
        "ward": "Kukatpally",
        "age_days": 6,
        "supporters": 30,
        "still_there": 4,
    },
    {
        "category": "garbage",
        "title": "Uncollected garbage near KPHB market",
        "description": (
            "Household waste has accumulated at the roadside near the market and has not been "
            "cleared for several days. The pile has spread onto the footpath."
        ),
        "severity": "medium",
        "safety_risk": False,
        "latitude": 17.4921,
        "longitude": 78.3958,
        "ward": "Kukatpally",
        "age_days": 3,
        "supporters": 11,
        "still_there": 2,
    },
    {
        "category": "streetlight",
        "title": "Streetlights not working on Road No. 5",
        "description": (
            "A stretch of streetlights on Road No. 5 is not working. The road remains unlit "
            "after dark, affecting pedestrian safety."
        ),
        "severity": "medium",
        "safety_risk": False,
        "latitude": 17.4885,
        "longitude": 78.3921,
        "ward": "Kukatpally",
        "age_days": 12,
        "supporters": 7,
        "still_there": 1,
    },
    {
        "category": "drainage",
        "title": "Blocked stormwater drain at Madhapur junction",
        "description": (
            "A stormwater drain is blocked and stagnant water has collected across the road "
            "surface. The blockage is likely to worsen during rainfall."
        ),
        "severity": "high",
        "safety_risk": False,
        "latitude": 17.4483,
        "longitude": 78.3915,
        "ward": "Serilingampally",
        "age_days": 9,
        "supporters": 18,
        "still_there": 3,
    },
    {
        "category": "water_leakage",
        "title": "Pipeline leakage at Gachibowli",
        "description": (
            "Water is leaking continuously from a supply pipeline and flowing onto the road. "
            "Treated water is being wasted and the road surface is being damaged."
        ),
        "severity": "high",
        "safety_risk": False,
        "latitude": 17.4401,
        "longitude": 78.3489,
        "ward": "Serilingampally",
        "age_days": 2,
        "supporters": 5,
        "still_there": 1,
    },
]


def seed_authorities(db) -> int:
    rows = json.loads((DATA_DIR / "authorities.json").read_text(encoding="utf-8"))
    added = 0
    for row in rows:
        exists = db.execute(
            select(Authority).where(
                func.lower(Authority.city) == row["city"].lower(),
                Authority.issue_category == row["issue_category"],
                Authority.department == row["department"],
            )
        ).scalars().first()
        if exists:
            continue
        db.add(
            Authority(
                **{**row, "last_verified": date.fromisoformat(row["last_verified"])}
            )
        )
        added += 1
    db.commit()
    return added


def seed_demo_issues(db) -> int:
    if db.execute(select(func.count(CivicIssue.id)).where(CivicIssue.is_demo)).scalar_one():
        print("Demo issues already present — skipping.")
        return 0

    from .services.authority import resolve_authority

    now = datetime.now(timezone.utc)
    for spec in DEMO_ISSUES:
        authority = resolve_authority(db, "Hyderabad", spec["category"])
        created = now - timedelta(days=spec["age_days"])

        issue = CivicIssue(
            category=spec["category"],
            title=spec["title"],
            description=spec["description"],
            severity=spec["severity"],
            safety_risk=spec["safety_risk"],
            latitude=spec["latitude"],
            longitude=spec["longitude"],
            city="Hyderabad",
            ward=spec["ward"],
            address=f"{spec['ward']}, Hyderabad, Telangana",
            ai_confidence=0.91,
            ai_provider="demo",
            authority_id=authority.id if authority else None,
            status="authority_identified" if authority else "reported",
            affected_count=spec["supporters"],
            is_demo=True,
            created_at=created,
            updated_at=created,
        )
        db.add(issue)
        db.flush()

        for n in range(spec["supporters"]):
            db.add(
                IssueSupport(
                    issue_id=issue.id, anon_key=f"demo-{issue.id}-{n}", verification_type="affected"
                )
            )
        for n in range(spec["still_there"]):
            db.add(
                IssueSupport(
                    issue_id=issue.id,
                    anon_key=f"demo-{issue.id}-v{n}",
                    verification_type="still_there",
                )
            )
        db.add(StatusEvent(issue_id=issue.id, status="reported", source="citizen"))
        if authority:
            db.add(
                StatusEvent(
                    issue_id=issue.id,
                    status="authority_identified",
                    source="system",
                    notes=f"{authority.department}, {authority.authority_name}",
                )
            )

        db.flush()
        db.refresh(issue)
        refresh_priority(issue)

    db.commit()
    return len(DEMO_ISSUES)


def main() -> None:
    # No-op against Supabase where schema.sql has already been applied.
    Base.metadata.create_all(engine)

    with SessionLocal() as db:
        print(f"Authorities added: {seed_authorities(db)}")
        if "--demo" in sys.argv:
            print(f"Demo issues added: {seed_demo_issues(db)}")


if __name__ == "__main__":
    main()
