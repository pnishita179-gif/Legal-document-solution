import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import Timestamps, UUIDPk


class Workflow(UUIDPk, Timestamps, Base):
    __tablename__ = "workflows"
    name: Mapped[str] = mapped_column(String(160))
    agreement_type: Mapped[str | None] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text, default="")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # approval rules: {"block_on_open_high_risks": bool, "block_on_unresolved_mandatory_comments": bool,
    #                  "require_management_approval_above_score": int}
    rules: Mapped[dict] = mapped_column(JSON, default=dict)
    steps: Mapped[list["WorkflowStep"]] = relationship(order_by="WorkflowStep.order_index", lazy="selectin",
                                                       cascade="all, delete-orphan")


class WorkflowStep(UUIDPk, Base):
    __tablename__ = "workflow_steps"
    workflow_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workflows.id", ondelete="CASCADE"), index=True)
    order_index: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(120))
    step_type: Mapped[str] = mapped_column(String(20))  # review | approval
    role_required: Mapped[str] = mapped_column(String(60))
    parallel_group: Mapped[int] = mapped_column(Integer, default=0)  # steps sharing order_index run in parallel
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    sla_days: Mapped[int] = mapped_column(Integer, default=5)


class ReviewAssignment(UUIDPk, Timestamps, Base):
    __tablename__ = "review_assignments"
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agreement_versions.id", ondelete="SET NULL"))
    step_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("workflow_steps.id", ondelete="SET NULL"))
    reviewer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    role: Mapped[str] = mapped_column(String(60), default="Legal Reviewer")
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    due_date: Mapped[date | None] = mapped_column(Date, index=True)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str] = mapped_column(Text, default="")
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewer = relationship("User", foreign_keys=[reviewer_id], lazy="joined")
    agreement = relationship("Agreement", lazy="joined")


class ApprovalRecord(UUIDPk, Timestamps, Base):
    __tablename__ = "approval_records"
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agreement_versions.id", ondelete="SET NULL"))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    actor_name: Mapped[str] = mapped_column(String(160), default="System")
    action: Mapped[str] = mapped_column(String(40))  # transition | approved | rejected | changes_requested | assigned
    from_status: Mapped[str | None] = mapped_column(String(40))
    to_status: Mapped[str | None] = mapped_column(String(40))
    comment: Mapped[str] = mapped_column(Text, default="")
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)


class ApprovalTask(UUIDPk, Timestamps, Base):
    """One sign-off in the approval chain for one version: Finance, the business owner, then the Legal Head's final approval."""
    __tablename__ = "approval_tasks"
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agreement_versions.id", ondelete="SET NULL"), index=True)
    step_name: Mapped[str] = mapped_column(String(120))
    approver_role: Mapped[str] = mapped_column(String(60))
    approver_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)  # None: anyone with the role
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    round: Mapped[int] = mapped_column(Integer, default=1)  # each request for approval starts a new round
    is_final: Mapped[bool] = mapped_column(Boolean, default=False)
    # pending | approved | changes_requested | skipped | cancelled
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decided_by_name: Mapped[str] = mapped_column(String(160), default="")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    comment: Mapped[str] = mapped_column(Text, default="")
    approver = relationship("User", foreign_keys=[approver_id], lazy="joined")


class ContractRequest(UUIDPk, Timestamps, Base):
    """A business owner's request for a new contract, checked for missing information before it reaches Legal."""
    __tablename__ = "contract_requests"
    request_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255), default="")
    contract_type: Mapped[str] = mapped_column(String(60), default="")
    counterparty: Mapped[str] = mapped_column(String(255), default="")
    our_entity: Mapped[str] = mapped_column(String(255), default="")
    contract_value: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    value_not_applicable: Mapped[bool] = mapped_column(Boolean, default=False)
    purpose: Mapped[str] = mapped_column(Text, default="")
    jurisdiction: Mapped[str] = mapped_column(String(120), default="")
    required_by: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(Text, default="")
    # draft | submitted | more_info_needed | accepted | declined | contract_uploaded
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
    requester_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"), index=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    legal_note: Mapped[str] = mapped_column(Text, default="")
    handled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    agreement_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agreements.id", ondelete="SET NULL"), index=True)
    requester = relationship("User", foreign_keys=[requester_id], lazy="joined")
    handler = relationship("User", foreign_keys=[handled_by], lazy="joined")
    department = relationship("Department", lazy="joined")
    agreement = relationship("Agreement", lazy="joined")
