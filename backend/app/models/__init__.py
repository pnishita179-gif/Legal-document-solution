from app.models.identity import Department, PasswordResetToken, Permission, Role, User, UserRole, UserSession, role_permissions  # noqa
from app.models.agreements import (  # noqa
    AISummary, Agreement, AgreementLink, AgreementVersion, Brand, ChecklistItem, ChecklistResult, DocumentChunk, DocumentClause,
    DocumentFile, DocumentProcessingJob, DocumentSection, ExtractedMetadata, ReviewChecklist, RiskFinding, RiskRule)
from app.models.review import (  # noqa
    CommentReply, CommentResolution, CommentThread, ComparisonItem, FeedbackConflict, ResolutionHistory,
    TrackedChange, VersionComparison, WordComment)
from app.models.knowledge import AgreementDraft, AgreementTemplate, ClauseLibrary, KnowledgeDocument, TemplateDeviation, TemplateVersion  # noqa
from app.models.workflow import ApprovalRecord, ApprovalTask, ContractRequest, ReviewAssignment, Workflow, WorkflowStep  # noqa
from app.models.ops import (  # noqa
    AIProcessingRun, AuditLog, ChatMessage, ChatSession, ContractReminder, Notification, SystemSetting)
from app.models.tracking import Objection, Obligation, ReviewCycle  # noqa
