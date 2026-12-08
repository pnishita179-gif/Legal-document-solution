import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import Timestamps, UUIDPk


class WordComment(UUIDPk, Timestamps, Base):
    """A reviewer comment. source='word' rows come from OOXML; source='app' rows were created in the system."""
    __tablename__ = "word_comments"
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(10), default="word")
    word_comment_id: Mapped[str | None] = mapped_column(String(20))
    para_id: Mapped[str | None] = mapped_column(String(20))
    durable_id: Mapped[str | None] = mapped_column(String(20))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("word_comments.id", ondelete="CASCADE"), index=True)
    author: Mapped[str] = mapped_column(String(160), default="Unknown")
    initials: Mapped[str | None] = mapped_column(String(20))
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewer_department: Mapped[str | None] = mapped_column(String(60))
    commented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    text: Mapped[str] = mapped_column(Text)
    referenced_text: Mapped[str | None] = mapped_column(Text)
    paragraph_ids: Mapped[list] = mapped_column(JSON, default=list)
    paragraph_text: Mapped[str | None] = mapped_column(Text)
    clause_ref: Mapped[str | None] = mapped_column(String(40))
    clause_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_clauses.id", ondelete="SET NULL"))
    in_table: Mapped[bool] = mapped_column(Boolean, default=False)
    word_done: Mapped[bool | None] = mapped_column(Boolean)  # None = Word status unknown/unavailable
    anchor_status: Mapped[str] = mapped_column(String(20), default="anchored")  # anchored | point | orphaned
    unknown_fields: Mapped[list] = mapped_column(JSON, default=list)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    is_new_observation: Mapped[bool] = mapped_column(Boolean, default=True)
    # Same Word comment retained in a later version's file (matched by durable id or author+text)
    carried_from_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("word_comments.id", ondelete="SET NULL"))

    replies: Mapped[list["WordComment"]] = relationship(order_by="WordComment.commented_at", lazy="selectin",
                                                        foreign_keys=[parent_id])


class CommentThread(UUIDPk, Timestamps, Base):
    __tablename__ = "comment_threads"
    __table_args__ = (UniqueConstraint("root_comment_id"),)
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    root_comment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("word_comments.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | closed
    reply_count: Mapped[int] = mapped_column(Integer, default=0)
    replies: Mapped[list["CommentReply"]] = relationship(order_by="CommentReply.created_at", lazy="selectin",
                                                         cascade="all, delete-orphan")


class CommentReply(UUIDPk, Timestamps, Base):
    __tablename__ = "comment_replies"
    thread_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("comment_threads.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(10), default="app")  # word | app
    word_comment_row_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("word_comments.id", ondelete="CASCADE"))
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    author_name: Mapped[str] = mapped_column(String(160))
    text: Mapped[str] = mapped_column(Text)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TrackedChange(UUIDPk, Timestamps, Base):
    __tablename__ = "tracked_changes"
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    revision_id: Mapped[str | None] = mapped_column(String(20))
    change_type: Mapped[str] = mapped_column(String(30), index=True)  # insertion | deletion | move_from | move_to | run_format | paragraph_format
    text: Mapped[str] = mapped_column(Text, default="")
    author: Mapped[str] = mapped_column(String(160), default="Unknown")
    changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paragraph_id: Mapped[str | None] = mapped_column(String(40))
    paragraph_original: Mapped[str | None] = mapped_column(Text)
    paragraph_revised: Mapped[str | None] = mapped_column(Text)
    clause_ref: Mapped[str | None] = mapped_column(String(40))
    clause_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_clauses.id", ondelete="SET NULL"))
    in_table: Mapped[bool] = mapped_column(Boolean, default=False)
    move_name: Mapped[str | None] = mapped_column(String(80))
    format_details: Mapped[dict | None] = mapped_column(JSON)
    origin: Mapped[str] = mapped_column(String(30), default="retained_in_file")
    is_significant: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_impact: Mapped[dict | None] = mapped_column(JSON)
    unknown_fields: Mapped[list] = mapped_column(JSON, default=list)


class VersionComparison(UUIDPk, Timestamps, Base):
    __tablename__ = "version_comparisons"
    __table_args__ = (UniqueConstraint("base_version_id", "target_version_id"),)
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    base_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"))
    target_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"))
    stats: Mapped[dict] = mapped_column(JSON, default=dict)
    risk_changes: Mapped[dict] = mapped_column(JSON, default=dict)
    mode: Mapped[str] = mapped_column(String(20), default="deterministic")
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    items: Mapped[list["ComparisonItem"]] = relationship(order_by="ComparisonItem.order_index", lazy="selectin",
                                                         cascade="all, delete-orphan")


class ComparisonItem(UUIDPk, Base):
    __tablename__ = "comparison_items"
    comparison_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("version_comparisons.id", ondelete="CASCADE"), index=True)
    order_index: Mapped[int] = mapped_column(Integer)
    change_type: Mapped[str] = mapped_column(String(20))  # added | deleted | modified | moved | unchanged
    category: Mapped[str | None] = mapped_column(String(60))
    base_clause_ref: Mapped[str | None] = mapped_column(String(40))
    target_clause_ref: Mapped[str | None] = mapped_column(String(40))
    base_title: Mapped[str | None] = mapped_column(String(500))
    target_title: Mapped[str | None] = mapped_column(String(500))
    base_text: Mapped[str | None] = mapped_column(Text)
    target_text: Mapped[str | None] = mapped_column(Text)
    similarity: Mapped[float | None] = mapped_column(Float)
    diff_ops: Mapped[list] = mapped_column(JSON, default=list)
    semantic_change: Mapped[dict | None] = mapped_column(JSON)  # {kind, before, after, explanation, mode}
    is_material: Mapped[bool] = mapped_column(Boolean, default=False)


class CommentResolution(UUIDPk, Timestamps, Base):
    __tablename__ = "comment_resolutions"
    __table_args__ = (UniqueConstraint("comment_id", "evaluated_version_id"),)
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    comment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("word_comments.id", ondelete="CASCADE"), index=True)
    origin_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"))
    evaluated_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"), index=True)
    intent: Mapped[dict] = mapped_column(JSON, default=dict)
    requested_modification: Mapped[str] = mapped_column(Text, default="")
    original_clause_ref: Mapped[str | None] = mapped_column(String(40))
    original_clause_text: Mapped[str | None] = mapped_column(Text)
    revised_clause_ref: Mapped[str | None] = mapped_column(String(40))
    revised_clause_text: Mapped[str | None] = mapped_column(Text)
    ai_status: Mapped[str] = mapped_column(String(30), index=True)
    ai_explanation: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    mode: Mapped[str] = mapped_column(String(20), default="deterministic")
    word_status: Mapped[str] = mapped_column(String(20), default="unknown")  # resolved | open | unknown | comment_removed
    human_status: Mapped[str | None] = mapped_column(String(30))
    human_reason: Mapped[str | None] = mapped_column(Text)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    conflict_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("feedback_conflicts.id", ondelete="SET NULL"))

    comment: Mapped["WordComment"] = relationship(lazy="joined")

    @property
    def effective_status(self) -> str:
        return self.human_status or self.ai_status


class ResolutionHistory(UUIDPk, Timestamps, Base):
    __tablename__ = "resolution_history"
    resolution_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("comment_resolutions.id", ondelete="CASCADE"), index=True)
    comment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("word_comments.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(30))
    status_source: Mapped[str] = mapped_column(String(10))  # ai | human
    reason: Mapped[str | None] = mapped_column(Text)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class FeedbackConflict(UUIDPk, Timestamps, Base):
    __tablename__ = "feedback_conflicts"
    agreement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreements.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agreement_versions.id", ondelete="CASCADE"))
    topic: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)
    comment_ids: Mapped[list] = mapped_column(JSON, default=list)
    positions: Mapped[list] = mapped_column(JSON, default=list)  # [{comment_id, author, department, requested}]
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | resolved
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    agreed_requirement: Mapped[str | None] = mapped_column(Text)
    discussion: Mapped[list] = mapped_column(JSON, default=list)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
