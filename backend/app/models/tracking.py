"""After-signing tracking and review rounds: obligations with owners, renewal/amendment cycles, and reviewer objections."""
import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import Timestamps, UUIDPk, utcnow


class Obligation(UUIDPk, Timestamps, Base):
    """Something a party must do under a signed contract. AI suggestions are not tracked until a person confirms them."""
    __tablename__ = "obligations"
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agreement_versions.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(20), default="obligation")  # deliverable | payment | report | notice | obligation
    party: Mapped[str] = mapped_column(String(20), default="counterparty")  # us | counterparty: who has to do it
    clause_ref: Mapped[str | None] = mapped_column(String(40))
    source_text: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    due_date: Mapped[date | None] = mapped_column(Date, index=True)
    recurrence: Mapped[str] = mapped_column(String(20), default="none")  # none | monthly | quarterly | half_yearly | yearly
    status: Mapped[str] = mapped_column(String(20), default="suggested", index=True)  # suggested | open | done | dismissed
    origin: Mapped[str] = mapped_column(String(20), default="manual")  # ai | manual | system
    note: Mapped[str] = mapped_column(Text, default="")
    last_done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_done_by: Mapped[str] = mapped_column(String(160), default="")
    owner = relationship("User", foreign_keys=[owner_id], lazy="joined")
    agreement = relationship("Agreement", lazy="joined")


class ReviewCycle(UUIDPk, Timestamps, Base):
    """One time an approved contract went back into review, for a renewal or an amendment. It stays in force meanwhile."""
    __tablename__ = "review_cycles"
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    cycle_number: Mapped[int] = mapped_column(Integer, default=1)
    reason: Mapped[str] = mapped_column(String(20))  # renewal | amendment
    note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)  # open | approved | not_renewed | withdrawn
    base_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agreement_versions.id", ondelete="SET NULL"))
    dates_before: Mapped[dict] = mapped_column(JSON, default=dict)  # the contract's dates when the cycle opened
    new_expiry_date: Mapped[date | None] = mapped_column(Date)  # applied to the contract on final approval
    opened_by_name: Mapped[str] = mapped_column(String(160), default="System")
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_by_name: Mapped[str] = mapped_column(String(160), default="")
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closing_note: Mapped[str] = mapped_column(Text, default="")


class Objection(UUIDPk, Timestamps, Base):
    """A reviewer's formal objection. Kept apart from comments so it survives re-analysis, and only a person can close it."""
    __tablename__ = "objections"
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agreement_versions.id", ondelete="SET NULL"))
    comment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("word_comments.id", ondelete="SET NULL"), index=True)
    clause_ref: Mapped[str | None] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default="app")  # app | word | signoff
    step_name: Mapped[str] = mapped_column(String(120), default="")  # the sign-off it came from
    raised_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    raised_by_name: Mapped[str] = mapped_column(String(160), default="")
    department: Mapped[str | None] = mapped_column(String(60))
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)  # who answers it
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)  # open | accepted | overruled | withdrawn
    decision_note: Mapped[str] = mapped_column(Text, default="")
    decided_by_name: Mapped[str] = mapped_column(String(160), default="")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discussion: Mapped[list] = mapped_column(JSON, default=list)  # [{author, text, at}]
    owner = relationship("User", foreign_keys=[owner_id], lazy="joined")
    agreement = relationship("Agreement", lazy="joined")
