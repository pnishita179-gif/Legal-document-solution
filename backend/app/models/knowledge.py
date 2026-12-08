import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import Timestamps, UUIDPk


class AgreementTemplate(UUIDPk, Timestamps, Base):
    __tablename__ = "agreement_templates"
    name: Mapped[str] = mapped_column(String(200))
    agreement_type: Mapped[str] = mapped_column(String(60), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft | approved | archived
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("template_versions.id", ondelete="SET NULL", use_alter=True, name="fk_template_current_version"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    versions: Mapped[list["TemplateVersion"]] = relationship(
        foreign_keys="TemplateVersion.template_id", order_by="TemplateVersion.version_number", lazy="selectin",
        cascade="all, delete-orphan")


class TemplateVersion(UUIDPk, Timestamps, Base):
    __tablename__ = "template_versions"
    __table_args__ = (UniqueConstraint("template_id", "version_number"),)
    template_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_templates.id", ondelete="CASCADE"), index=True)
    version_number: Mapped[int] = mapped_column(Integer)
    file_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_files.id", ondelete="SET NULL"))
    plain_text: Mapped[str] = mapped_column(Text, default="")
    clauses: Mapped[list] = mapped_column(JSON, default=list)  # [{clause_ref,title,category,text}]
    status: Mapped[str] = mapped_column(String(20), default="draft")
    change_note: Mapped[str] = mapped_column(Text, default="")
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TemplateDeviation(UUIDPk, Timestamps, Base):
    __tablename__ = "template_deviations"
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    template_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("template_versions.id", ondelete="CASCADE"))
    deviation_type: Mapped[str] = mapped_column(String(40))  # modified | removed | additional | missing_mandatory | non_standard_financial
    clause_category: Mapped[str | None] = mapped_column(String(60))
    template_clause_ref: Mapped[str | None] = mapped_column(String(40))
    actual_clause_ref: Mapped[str | None] = mapped_column(String(40))
    template_text: Mapped[str | None] = mapped_column(Text)
    actual_text: Mapped[str | None] = mapped_column(Text)
    similarity: Mapped[float | None] = mapped_column(Float)
    explanation: Mapped[str] = mapped_column(Text, default="")
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    requires_legal_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    mode: Mapped[str] = mapped_column(String(20), default="deterministic")


class ClauseLibrary(UUIDPk, Timestamps, Base):
    __tablename__ = "clause_library"
    title: Mapped[str] = mapped_column(String(200), index=True)
    category: Mapped[str] = mapped_column(String(60), index=True)
    clause_text: Mapped[str] = mapped_column(Text)  # preferred wording
    alternative_wording: Mapped[list] = mapped_column(JSON, default=list)  # kept in step with fallbacks[].text for older readers
    fallbacks: Mapped[list] = mapped_column(JSON, default=list)  # [{text, approver, note}] acceptable if the other side pushes back
    red_lines: Mapped[list] = mapped_column(JSON, default=list)  # [{position, signals: [phrases that indicate it]}] never accept
    guidance: Mapped[str] = mapped_column(Text, default="")  # why it matters and how to negotiate
    source: Mapped[str] = mapped_column(String(40), default="")  # "starter" = shipped with the system, review before relying on it
    agreement_types: Mapped[list] = mapped_column(JSON, default=list)
    risk_category: Mapped[str | None] = mapped_column(String(60))
    approval_status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft | approved | archived
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    effective_date: Mapped[date | None] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, default=1)
    lineage_id: Mapped[uuid.UUID] = mapped_column(index=True, default=uuid.uuid4)
    is_latest: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class KnowledgeDocument(UUIDPk, Timestamps, Base):
    __tablename__ = "knowledge_documents"
    title: Mapped[str] = mapped_column(String(255))
    doc_type: Mapped[str] = mapped_column(String(40))  # policy | guideline | template | approved_agreement | historical_agreement | clause | checklist
    description: Mapped[str] = mapped_column(Text, default="")
    file_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_files.id", ondelete="SET NULL"))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    approval_status: Mapped[str] = mapped_column(String(20), default="approved")
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    access_level: Mapped[str] = mapped_column(String(20), default="all")  # all | department | legal
    index_status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | indexing | indexed | failed
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    plain_text: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class AgreementDraft(UUIDPk, Timestamps, Base):
    """How a contract was created in the system: the template, the intake answers and the clause chosen for each section."""
    __tablename__ = "agreement_drafts"
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), unique=True, index=True)
    version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agreement_versions.id", ondelete="SET NULL"))
    template_key: Mapped[str] = mapped_column(String(60))
    template_title: Mapped[str] = mapped_column(String(200))
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    sections: Mapped[list] = mapped_column(JSON, default=list)  # [{number, key, heading, source, bank_clause_id, choice, approver, reason}]
    approvals_needed: Mapped[list] = mapped_column(JSON, default=list)  # [{approver, reason}]
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
