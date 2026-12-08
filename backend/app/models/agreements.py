import uuid
from datetime import date, datetime

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import Timestamps, UUIDPk


class DocumentFile(UUIDPk, Timestamps, Base):
    __tablename__ = "document_files"
    storage_key: Mapped[str] = mapped_column(String(512), unique=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120))
    file_kind: Mapped[str] = mapped_column(String(20))  # docx | pdf
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class Agreement(UUIDPk, Timestamps, Base):
    __tablename__ = "agreements"
    agreement_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255), index=True)
    agreement_type: Mapped[str] = mapped_column(String(60), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"), index=True)
    counterparty: Mapped[str] = mapped_column(String(255), default="", index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(40), default="uploaded", index=True)
    risk_level: Mapped[str | None] = mapped_column(String(10), index=True)
    risk_score: Mapped[float | None] = mapped_column(Float)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    assigned_reviewer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agreement_versions.id", ondelete="SET NULL", use_alter=True, name="fk_agreement_current_version"))
    workflow_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("workflows.id", ondelete="SET NULL"))
    review_deadline: Mapped[date | None] = mapped_column(Date)
    effective_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date, index=True)
    renewal_date: Mapped[date | None] = mapped_column(Date)
    renewal_type: Mapped[str | None] = mapped_column(String(40))
    notice_period_days: Mapped[int | None] = mapped_column(Integer)
    termination_notice_deadline: Mapped[date | None] = mapped_column(Date)
    dates_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    # Pharma tags (see app/services/taxonomy.py)
    document_family: Mapped[str | None] = mapped_column(String(60), index=True)
    brands: Mapped[list] = mapped_column(JSON, default=list)
    molecule: Mapped[str] = mapped_column(String(200), default="")
    therapy_area: Mapped[str | None] = mapped_column(String(80), index=True)
    plant: Mapped[str | None] = mapped_column(String(120), index=True)
    counterparty_role: Mapped[str | None] = mapped_column(String(60), index=True)

    department = relationship("Department", lazy="joined")
    assigned_reviewer = relationship("User", foreign_keys=[assigned_reviewer_id], lazy="joined")
    owner = relationship("User", foreign_keys=[owner_id], lazy="joined")
    versions: Mapped[list["AgreementVersion"]] = relationship(
        back_populates="agreement", foreign_keys="AgreementVersion.agreement_id",
        order_by="AgreementVersion.version_number", cascade="all, delete-orphan")
    current_version: Mapped["AgreementVersion | None"] = relationship(foreign_keys=[current_version_id], post_update=True)


class AgreementVersion(UUIDPk, Timestamps, Base):
    """The uploaded file and its extraction are immutable; re-analysis creates new derived records."""
    __tablename__ = "agreement_versions"
    __table_args__ = (UniqueConstraint("agreement_id", "version_number"),)
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    version_number: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(120), default="")
    change_note: Mapped[str] = mapped_column(Text, default="")
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_files.id", ondelete="RESTRICT"))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    processing_status: Mapped[str] = mapped_column(String(30), default="uploaded", index=True)
    extraction_method: Mapped[str | None] = mapped_column(String(40))
    ocr_used: Mapped[bool] = mapped_column(Boolean, default=False)
    page_count: Mapped[int | None] = mapped_column(Integer)
    content: Mapped[dict | None] = mapped_column(JSON)  # structured blocks for the viewer
    plain_text: Mapped[str | None] = mapped_column(Text)  # current text (tracked insertions accepted)
    original_text: Mapped[str | None] = mapped_column(Text)  # all tracked changes rejected
    revised_text: Mapped[str | None] = mapped_column(Text)  # all tracked changes accepted
    detected_type: Mapped[str | None] = mapped_column(String(60))
    risk_score: Mapped[float | None] = mapped_column(Float)
    risk_breakdown: Mapped[list | None] = mapped_column(JSON)
    is_signed_copy: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    agreement: Mapped[Agreement] = relationship(back_populates="versions", foreign_keys=[agreement_id])
    file: Mapped[DocumentFile] = relationship(lazy="joined")


class DocumentProcessingJob(UUIDPk, Timestamps, Base):
    __tablename__ = "document_processing_jobs"
    version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    knowledge_document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"))
    job_type: Mapped[str] = mapped_column(String(40), default="agreement_version")
    status: Mapped[str] = mapped_column(String(30), default="queued", index=True)
    stage: Mapped[str] = mapped_column(String(60), default="queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    task_id: Mapped[str | None] = mapped_column(String(80))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stage_log: Mapped[list] = mapped_column(JSON, default=list)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class DocumentSection(UUIDPk, Base):
    __tablename__ = "document_sections"
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    order_index: Mapped[int] = mapped_column(Integer)
    heading: Mapped[str] = mapped_column(String(500))
    level: Mapped[int] = mapped_column(Integer, default=1)
    anchor_id: Mapped[str] = mapped_column(String(40))
    page_number: Mapped[int | None] = mapped_column(Integer)


class DocumentClause(UUIDPk, Base):
    __tablename__ = "document_clauses"
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    order_index: Mapped[int] = mapped_column(Integer)
    clause_ref: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(500), default="")
    category: Mapped[str | None] = mapped_column(String(60), index=True)
    text: Mapped[str] = mapped_column(Text)
    original_text: Mapped[str | None] = mapped_column(Text)
    paragraph_ids: Mapped[list] = mapped_column(JSON, default=list)
    page_number: Mapped[int | None] = mapped_column(Integer)


class DocumentChunk(UUIDPk, Timestamps, Base):
    __tablename__ = "document_chunks"
    version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    agreement_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    knowledge_document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True)
    clause_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_clauses.id", ondelete="SET NULL"))
    chunk_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    clause_ref: Mapped[str | None] = mapped_column(String(40))
    page_number: Mapped[int | None] = mapped_column(Integer)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    approval_status: Mapped[str | None] = mapped_column(String(30))
    source_kind: Mapped[str] = mapped_column(String(30), default="agreement")
    access_level: Mapped[str] = mapped_column(String(30), default="restricted")
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    embedding: Mapped[list | None] = mapped_column(JSON)
    embedding_model: Mapped[str | None] = mapped_column(String(120))


class ExtractedMetadata(UUIDPk, Timestamps, Base):
    __tablename__ = "extracted_metadata"
    __table_args__ = (UniqueConstraint("version_id", "field_name"),)
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    field_name: Mapped[str] = mapped_column(String(80))
    value: Mapped[str | None] = mapped_column(Text)
    normalized_value: Mapped[dict | list | str | None] = mapped_column(JSON)
    source_text: Mapped[str | None] = mapped_column(Text)
    page_number: Mapped[int | None] = mapped_column(Integer)
    section_ref: Mapped[str | None] = mapped_column(String(60))
    confidence: Mapped[float | None] = mapped_column(Float)
    verification_status: Mapped[str] = mapped_column(String(30), default="unverified")
    extraction_mode: Mapped[str] = mapped_column(String(20), default="deterministic")
    verified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class AISummary(UUIDPk, Timestamps, Base):
    __tablename__ = "ai_summaries"
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    summary_type: Mapped[str] = mapped_column(String(20))  # concise | detailed
    content: Mapped[dict] = mapped_column(JSON)
    mode: Mapped[str] = mapped_column(String(20))  # watsonx | demo
    ai_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ai_processing_runs.id", ondelete="SET NULL"))
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)


class RiskRule(UUIDPk, Timestamps, Base):
    __tablename__ = "risk_rules"
    code: Mapped[str] = mapped_column(String(60), unique=True)
    title: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(10))
    weight: Mapped[float] = mapped_column(Float, default=10)
    # pattern_present | clause_missing | numeric_threshold | clause_lacks_terms
    condition_type: Mapped[str] = mapped_column(String(40))
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    applies_to: Mapped[list] = mapped_column(JSON, default=list)  # agreement types; empty = all
    policy_reference: Mapped[str] = mapped_column(String(255), default="")
    business_impact: Mapped[str] = mapped_column(Text, default="")
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    suggested_clause_category: Mapped[str | None] = mapped_column(String(60))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class RiskFinding(UUIDPk, Timestamps, Base):
    __tablename__ = "risk_findings"
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("risk_rules.id", ondelete="SET NULL"))
    rule_code: Mapped[str | None] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(60), index=True)
    severity: Mapped[str] = mapped_column(String(10), index=True)
    clause_text: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    business_impact: Mapped[str] = mapped_column(Text, default="")
    policy_reference: Mapped[str] = mapped_column(String(255), default="")
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    suggested_clause: Mapped[str | None] = mapped_column(Text)
    source_ref: Mapped[dict] = mapped_column(JSON, default=dict)
    clause_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_clauses.id", ondelete="SET NULL"))
    origin: Mapped[str] = mapped_column(String(20), default="rule")  # rule | ai | manual
    weight: Mapped[float] = mapped_column(Float, default=0)
    review_status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewer_note: Mapped[str | None] = mapped_column(Text)
    is_new_in_version: Mapped[bool] = mapped_column(Boolean, default=False)
    change_note: Mapped[str | None] = mapped_column(Text)


class ReviewChecklist(UUIDPk, Timestamps, Base):
    __tablename__ = "review_checklists"
    name: Mapped[str] = mapped_column(String(160))
    agreement_type: Mapped[str] = mapped_column(String(60), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    items: Mapped[list["ChecklistItem"]] = relationship(back_populates="checklist", cascade="all, delete-orphan",
                                                        order_by="ChecklistItem.order_index", lazy="selectin")


class ChecklistItem(UUIDPk, Base):
    __tablename__ = "checklist_items"
    checklist_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("review_checklists.id", ondelete="CASCADE"), index=True)
    clause_category: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(160))
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    guidance: Mapped[str] = mapped_column(Text, default="")
    required_terms: Mapped[list] = mapped_column(JSON, default=list)  # terms a complete clause should mention
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    checklist: Mapped[ReviewChecklist] = relationship(back_populates="items")


class ChecklistResult(UUIDPk, Timestamps, Base):
    __tablename__ = "checklist_results"
    __table_args__ = (UniqueConstraint("version_id", "item_id"),)
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("checklist_items.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(30))  # present | missing | incomplete | deviated | requires_verification
    clause_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_clauses.id", ondelete="SET NULL"))
    evidence: Mapped[str | None] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text, default="")
    recommendation: Mapped[str | None] = mapped_column(Text)
    recommended_clause_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("clause_library.id", ondelete="SET NULL"))


class Brand(UUIDPk, Timestamps, Base):
    """The company's brand master list. Uploaded documents that mention a brand are tagged with it."""
    __tablename__ = "brands"
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    molecule: Mapped[str] = mapped_column(String(200), default="")
    therapy_area: Mapped[str | None] = mapped_column(String(80))
    source: Mapped[str] = mapped_column(String(160), default="")  # e.g. "Acquired from Bayer, Jul 2025"
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class AgreementLink(UUIDPk, Timestamps, Base):
    """A link between two documents, e.g. an amendment and the master agreement it changes."""
    __tablename__ = "agreement_links"
    __table_args__ = (UniqueConstraint("source_id", "target_id", "relation"),)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    target_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    relation: Mapped[str] = mapped_column(String(40))  # key of taxonomy.RELATIONS; read as "source <relation> target"
    note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
