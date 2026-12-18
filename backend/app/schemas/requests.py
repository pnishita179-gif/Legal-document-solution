"""Validated request bodies."""
from __future__ import annotations

import uuid
from datetime import date

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

# Format check only: internal/demo domains (e.g. .local) must be accepted.
EmailStr = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class RefreshIn(BaseModel):
    refresh_token: str


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str
    new_password: str = Field(min_length=10, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=128)


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=10, max_length=128)
    roles: list[str] = Field(min_length=1)
    department_id: uuid.UUID | None = None
    job_title: str = ""


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    roles: list[str] | None = None
    department_id: uuid.UUID | None = None
    job_title: str | None = None
    is_active: bool | None = None


class PrefsIn(BaseModel):
    notification_prefs: dict[str, dict[str, bool]]


class RolePermsIn(BaseModel):
    permissions: list[str]


class DepartmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=20)


class AgreementUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    agreement_type: str | None = None
    counterparty: str | None = None
    department_id: uuid.UUID | None = None
    description: str | None = None
    tags: list[str] | None = None
    review_deadline: date | None = None
    effective_date: date | None = None
    expiry_date: date | None = None
    renewal_date: date | None = None
    renewal_type: str | None = None
    notice_period_days: int | None = Field(default=None, ge=0, le=3650)
    dates_verified: bool | None = None
    brands: list[str] | None = Field(default=None, max_length=50)
    molecule: str | None = Field(default=None, max_length=200)
    therapy_area: str | None = Field(default=None, max_length=80)
    plant: str | None = Field(default=None, max_length=120)
    counterparty_role: str | None = Field(default=None, max_length=60)


class BulkIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    action: str = Field(pattern="^(archive|unarchive|delete|assign)$")
    reviewer_id: uuid.UUID | None = None


class RiskActionIn(BaseModel):
    action: str = Field(pattern="^(accept|dismiss|modify|escalate|reopen)$")
    note: str = ""
    severity: str | None = Field(default=None, pattern="^(High|Medium|Low)$")
    recommended_action: str | None = None


class ManualRiskIn(BaseModel):
    title: str = Field(min_length=3)
    category: str
    severity: str = Field(pattern="^(High|Medium|Low)$")
    reason: str = Field(min_length=3)
    clause_ref: str | None = None
    recommended_action: str = ""


class CommentIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    paragraph_ids: list[str] = []
    referenced_text: str | None = None
    clause_ref: str | None = None
    is_mandatory: bool = True
    is_objection: bool = False


class ReplyIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class MetadataVerifyIn(BaseModel):
    value: str | None = None
    status: str = Field(pattern="^(verified|corrected|rejected)$")


class OverrideIn(BaseModel):
    status: str
    reason: str = Field(min_length=5, max_length=2000)


class ConflictUpdateIn(BaseModel):
    owner_id: uuid.UUID | None = None
    agreed_requirement: str | None = None
    message: str | None = None
    resolve: bool = False


class CompareIn(BaseModel):
    base_version_id: uuid.UUID
    target_version_id: uuid.UUID
    refresh: bool = False


class SignOffIn(BaseModel):
    decision: str = Field(pattern="^(approve|changes_requested|skip)$")
    comment: str = Field(default="", max_length=4000)


class TransitionIn(BaseModel):
    to_status: str
    comment: str = ""
    override_warnings: bool = False


class AssignIn(BaseModel):
    agreement_id: uuid.UUID
    reviewer_id: uuid.UUID
    role: str = "Legal Reviewer"
    due_date: date | None = None
    notes: str = ""


class AssignmentUpdate(BaseModel):
    status: str | None = Field(default=None, pattern="^(pending|in_progress|completed|changes_requested)$")
    reviewer_id: uuid.UUID | None = None
    due_date: date | None = None
    notes: str | None = None


class WorkflowStepIn(BaseModel):
    order_index: int
    name: str
    step_type: str = Field(pattern="^(review|approval)$")
    role_required: str
    is_mandatory: bool = True
    sla_days: int = 5


class WorkflowIn(BaseModel):
    name: str
    agreement_type: str | None = None
    description: str = ""
    is_default: bool = False
    rules: dict = {}
    steps: list[WorkflowStepIn] = []


class FallbackIn(BaseModel):
    text: str = Field(min_length=5)
    approver: str = "Head of Legal"
    note: str = ""


class RedLineIn(BaseModel):
    position: str = Field(min_length=3)  # what must never be accepted, in plain words
    signals: list[str] = []  # phrases that show a contract has taken that position


class ClauseIn(BaseModel):
    title: str = Field(min_length=2)
    category: str
    clause_text: str = Field(min_length=5)  # preferred wording
    alternative_wording: list[str] = []  # older clients; turned into fallbacks when no fallbacks are sent
    fallbacks: list[FallbackIn] = []
    red_lines: list[RedLineIn] = []
    guidance: str = ""
    agreement_types: list[str] = []
    risk_category: str | None = None
    effective_date: date | None = None

    def to_model(self) -> dict:
        d = self.model_dump()
        fb = d["fallbacks"] or [{"text": a, "approver": "Head of Legal", "note": ""} for a in d["alternative_wording"]]
        rl = [{"position": r["position"].strip(), "signals": [x.strip() for x in r["signals"] if x.strip()]} for r in d["red_lines"]]
        return {**d, "fallbacks": fb, "red_lines": rl, "alternative_wording": [f["text"] for f in fb]}


class ChecklistItemIn(BaseModel):
    clause_category: str
    title: str
    is_mandatory: bool = True
    guidance: str = ""
    required_terms: list[str] = []


class ChecklistIn(BaseModel):
    name: str
    agreement_type: str
    description: str = ""
    is_active: bool = True
    items: list[ChecklistItemIn] = []


class RiskRuleIn(BaseModel):
    code: str = Field(pattern="^[A-Z0-9_]{3,60}$")
    title: str
    category: str
    description: str = ""
    severity: str = Field(pattern="^(High|Medium|Low)$")
    weight: float = Field(ge=0, le=100)
    condition_type: str = Field(pattern="^(pattern_present|clause_missing|numeric_threshold|clause_lacks_terms)$")
    config: dict = {}
    applies_to: list[str] = []
    policy_reference: str = ""
    business_impact: str = ""
    recommended_action: str = ""
    suggested_clause_category: str | None = None
    is_active: bool = True


class SettingIn(BaseModel):
    value: object


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: uuid.UUID | None = None
    agreement_id: uuid.UUID | None = None


class SummaryRegenerateIn(BaseModel):
    summary_type: str = Field(default="detailed", pattern="^(concise|detailed)$")


class ContractRequestIn(BaseModel):
    title: str = Field(default="", max_length=255)
    contract_type: str = Field(default="", max_length=60)
    counterparty: str = Field(default="", max_length=255)
    our_entity: str = Field(default="", max_length=255)
    contract_value: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", max_length=3)
    value_not_applicable: bool = False
    purpose: str = Field(default="", max_length=8000)
    jurisdiction: str = Field(default="", max_length=120)
    required_by: date | None = None
    notes: str = Field(default="", max_length=8000)
    department_id: uuid.UUID | None = None
    submit: bool = False


class RequestDecisionIn(BaseModel):
    action: str = Field(pattern="^(accept|more_info|decline)$")
    note: str = Field(default="", max_length=4000)


class NoteIn(BaseModel):
    note: str = Field(default="", max_length=4000)


KIND = "^(deliverable|payment|report|notice|obligation)$"
PARTY = "^(us|counterparty)$"
RECURS = "^(none|monthly|quarterly|half_yearly|yearly)$"


class ObligationIn(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    owner_id: uuid.UUID
    due_date: date | None = None
    kind: str = Field(default="obligation", pattern=KIND)
    party: str = Field(default="us", pattern=PARTY)
    recurrence: str = Field(default="none", pattern=RECURS)
    clause_ref: str | None = Field(default=None, max_length=40)
    note: str = Field(default="", max_length=4000)


class ObligationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=255)
    owner_id: uuid.UUID | None = None
    due_date: date | None = None
    kind: str | None = Field(default=None, pattern=KIND)
    party: str | None = Field(default=None, pattern=PARTY)
    recurrence: str | None = Field(default=None, pattern=RECURS)
    note: str | None = Field(default=None, max_length=4000)
    status: str | None = Field(default=None, pattern="^(open|dismissed)$")


class ObjectionDecisionIn(BaseModel):
    action: str = Field(pattern="^(accept|overrule|withdraw|reopen)$")
    note: str = Field(default="", max_length=4000)


class ObjectionUpdateIn(BaseModel):
    owner_id: uuid.UUID


class CycleIn(BaseModel):
    reason: str = Field(pattern="^(renewal|amendment)$")
    note: str = Field(default="", max_length=4000)


class NewEndDateIn(BaseModel):
    new_expiry_date: date | None


class CycleEndIn(BaseModel):
    outcome: str = Field(pattern="^(not_renewed|withdrawn)$")
    note: str = Field(min_length=1, max_length=4000)
