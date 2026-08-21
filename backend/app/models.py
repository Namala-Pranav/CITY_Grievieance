"""SQLAlchemy models. The authoritative DDL lives in backend/sql/schema.sql —
keep the two in step when you change a column."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _pk()
    name: Mapped[str | None] = mapped_column(String)
    contact: Mapped[str | None] = mapped_column(String, unique=True)
    city: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Authority(Base):
    __tablename__ = "authorities"
    __table_args__ = (UniqueConstraint("city", "issue_category", "department"),)

    id: Mapped[uuid.UUID] = _pk()
    city: Mapped[str] = mapped_column(String, nullable=False)
    authority_name: Mapped[str] = mapped_column(String, nullable=False)
    department: Mapped[str] = mapped_column(String, nullable=False)
    issue_category: Mapped[str] = mapped_column(String, nullable=False)
    submission_channel: Mapped[str | None] = mapped_column(String)
    official_url: Mapped[str | None] = mapped_column(String)
    phone: Mapped[str | None] = mapped_column(String)
    sla_days: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String, nullable=False)
    last_verified: Mapped[date] = mapped_column(Date, nullable=False)


class CivicIssue(Base):
    __tablename__ = "civic_issues"
    # The duplicate engine prefilters on a lat/long bounding box, so the geo index is
    # load-bearing, not decorative. Mirrors sql/schema.sql so the SQLite dev path gets it too.
    __table_args__ = (Index("civic_issues_geo_idx", "latitude", "longitude"),)

    id: Mapped[uuid.UUID] = _pk()
    category: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    image_url: Mapped[str | None] = mapped_column(String)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    address: Mapped[str | None] = mapped_column(String)
    city: Mapped[str | None] = mapped_column(String)
    ward: Mapped[str | None] = mapped_column(String)
    severity: Mapped[str] = mapped_column(String, default="medium")
    ai_confidence: Mapped[float | None] = mapped_column(Float)
    ai_provider: Mapped[str | None] = mapped_column(String)
    safety_risk: Mapped[bool] = mapped_column(Boolean, default=False)
    priority_score: Mapped[int] = mapped_column(Integer, default=0)
    priority_breakdown: Mapped[dict | None] = mapped_column(JSON)
    authority_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("authorities.id"))
    status: Mapped[str] = mapped_column(String, default="reported")
    affected_count: Mapped[int] = mapped_column(Integer, default=1)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    authority: Mapped[Authority | None] = relationship(lazy="joined")
    support: Mapped[list["IssueSupport"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan"
    )
    events: Mapped[list["StatusEvent"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan", order_by="StatusEvent.created_at"
    )


class IssueSupport(Base):
    __tablename__ = "issue_support"
    # One signal of each type per person per issue. Mirrors sql/schema.sql so the
    # SQLite dev path enforces it too. NULL identities slip past a UNIQUE index in
    # both engines, so the router also pre-checks before inserting.
    __table_args__ = (
        UniqueConstraint("issue_id", "anon_key", "verification_type", name="issue_support_anon_uq"),
        UniqueConstraint("issue_id", "user_id", "verification_type", name="issue_support_user_uq"),
    )

    id: Mapped[uuid.UUID] = _pk()
    issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("civic_issues.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    anon_key: Mapped[str | None] = mapped_column(String)
    verification_type: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    issue: Mapped[CivicIssue] = relationship(back_populates="support")


class StatusEvent(Base):
    __tablename__ = "status_events"
    __table_args__ = (Index("status_events_issue_idx", "issue_id", "created_at"),)

    id: Mapped[uuid.UUID] = _pk()
    issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("civic_issues.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String, nullable=False)
    source: Mapped[str] = mapped_column(String, default="system")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    issue: Mapped[CivicIssue] = relationship(back_populates="events")


class Feedback(Base):
    __tablename__ = "feedback"
    # One response per person per report. Both columns are NOT NULL so the constraint
    # actually fires -- see IssueSupport for the NULL-identity trap this avoids.
    __table_args__ = (
        UniqueConstraint("issue_id", "anon_key", name="feedback_issue_anon_uq"),
        Index("feedback_created_idx", "created_at"),
    )

    id: Mapped[uuid.UUID] = _pk()
    issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("civic_issues.id", ondelete="CASCADE"), nullable=False
    )
    anon_key: Mapped[str] = mapped_column(String, nullable=False)
    useful: Mapped[bool] = mapped_column(Boolean, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# Expression indexes must reference mapped columns, so they are declared after the classes.
# Both mirror sql/schema.sql; lookups go through lower(city), so a plain column index
# on `city` would not be used.
Index("authorities_lookup_idx", func.lower(Authority.city), Authority.issue_category)
Index("civic_issues_city_idx", func.lower(CivicIssue.city), CivicIssue.status)
