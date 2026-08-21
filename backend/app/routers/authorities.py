"""Read access to the Authority Registry — the Civic Portal Finder's data."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Authority
from ..schemas import AuthorityOut

router = APIRouter(prefix="/api/authorities", tags=["authorities"])


@router.get("", response_model=list[AuthorityOut])
def list_authorities(
    db: Session = Depends(get_db),
    city: str | None = None,
    category: str | None = None,
) -> list[Authority]:
    stmt = select(Authority)
    if city:
        stmt = stmt.where(func.lower(Authority.city) == city.strip().lower())
    if category:
        stmt = stmt.where(Authority.issue_category == category)
    return list(db.execute(stmt.order_by(Authority.city, Authority.issue_category)).scalars())


@router.get("/cities", response_model=list[str])
def covered_cities(db: Session = Depends(get_db)) -> list[str]:
    return list(db.execute(select(Authority.city).distinct().order_by(Authority.city)).scalars())
