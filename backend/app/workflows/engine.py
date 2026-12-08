"""Configurable review & approval workflow. AI never approves: approval requires an authorised human decision."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BadRequest, Conflict, Forbidden
from app.models import (Agreement, ApprovalRecord, CommentResolution, ReviewAssignment, RiskFinding, User, WordComment,
                        Workflow)
from app.services.common import audit, get_setting, notify, users_with_role

STATUSES = ["uploaded", "processing", "ai_review_completed", "assigned_for_legal_review", "under_review",
            "changes_requested", "revised_version_uploaded", "re_analysis", "awaiting_approval", "approved",
            "rejected", "archived", "processing_failed"]
LABELS = {s: s.replace("_", " ").title().replace("Ai ", "AI ") for s in STATUSES}

# transitions a user may request (system transitions happen in the processing pipeline)
TRANSITIONS: dict[str, set[str]] = {
    "ai_review_completed": {"assigned_for_legal_review", "under_review"},
    "assigned_for_legal_review": {"under_review"},
    "under_review": {"changes_requested", "awaiting_approval", "rejected"},
    "changes_requested": {"under_review"},
    "re_analysis": {"under_review", "awaiting_approval", "changes_requested"},
    "awaiting_approval": {"approved", "rejected", "changes_requested", "under_review"},
    "rejected": {"under_review"},
    "processing_failed": set(),
    "approved": set(),
}
DECISION_STATUSES = {"approved", "rejected"}


def default_workflow(db: Session, agreement_type: str | None) -> Workflow | None:
    return db.scalar(select(Workflow).where(Workflow.agreement_type == agreement_type, Workflow.is_active.is_(True))) or \
        db.scalar(select(Workflow).where(Workflow.is_default.is_(True)))


def record(db: Session, ag: Agreement, actor: User | None, action: str, frm: str | None, to: str | None, comment: str = "",
           warnings: list | None = None, system: bool = False) -> ApprovalRecord:
    rec = ApprovalRecord(agreement_id=ag.id, version_id=ag.current_version_id, actor_id=actor.id if actor else None,
                         actor_name=actor.full_name if actor else "System", action=action, from_status=frm, to_status=to,
                         comment=comment, warnings=warnings or [], is_system=system)
    db.add(rec)
    return rec


def system_transition(db: Session, ag: Agreement, to: str, comment: str = "") -> None:
    if ag.status == to:
        return
    frm = ag.status
    ag.status = to
    record(db, ag, None, "transition", frm, to, comment, system=True)


def approval_blockers(db: Session, ag: Agreement) -> list[dict]:
    """Unresolved high risks and mandatory reviewer comments on the current version."""
    out = []
    if not ag.current_version_id:
        return out
    highs = db.scalars(select(RiskFinding).where(RiskFinding.version_id == ag.current_version_id, RiskFinding.severity == "High",
                                                 RiskFinding.review_status.in_(["open", "accepted", "escalated", "modified"]))).all()
    for f in highs:
        out.append({"type": "high_risk", "id": str(f.id), "title": f.title, "status": f.review_status})
    res = db.scalars(select(CommentResolution).where(CommentResolution.agreement_id == ag.id,
                                                     CommentResolution.evaluated_version_id == ag.current_version_id)).all()
    for r in res:
        if r.effective_status != "Addressed" and r.comment and r.comment.is_mandatory:
            out.append({"type": "unresolved_comment", "id": str(r.id), "title": (r.comment.text or "")[:120],
                        "author": r.comment.author, "status": r.effective_status})
    return out


def transition(db: Session, ag: Agreement, user: User, to: str, comment: str = "", override_warnings: bool = False) -> ApprovalRecord:
    if to not in STATUSES:
        raise BadRequest(f"Unknown status '{to}'")
    allowed = TRANSITIONS.get(ag.status, set())
    if to not in allowed:
        raise Conflict(f"Cannot move from '{LABELS.get(ag.status, ag.status)}' to '{LABELS[to]}'",
                       {"allowed": sorted(allowed)})
    perms = user.permission_codes
    if to in DECISION_STATUSES and "approvals.decide" not in perms:
        raise Forbidden("Only an authorised approver can approve or reject an agreement")
    if to not in DECISION_STATUSES and "workflow.transition" not in perms:
        raise Forbidden("You cannot change the review stage")
    if to in ("changes_requested", "rejected") and not comment.strip():
        raise BadRequest("A comment is required when requesting changes or rejecting")
    wf = db.get(Workflow, ag.workflow_id) if ag.workflow_id else default_workflow(db, ag.agreement_type)
    rules = (wf.rules if wf else {}) or {}
    warnings = []
    if to in ("awaiting_approval", "approved"):
        blockers = approval_blockers(db, ag)
        if blockers:
            warnings = blockers
            block = (rules.get("block_on_open_high_risks", True) and any(b["type"] == "high_risk" for b in blockers)) or \
                    (rules.get("block_on_unresolved_mandatory_comments", True) and any(b["type"] == "unresolved_comment" for b in blockers))
            can_override = override_warnings and bool({"Legal Admin", "Super Admin"} & set(user.role_names))
            if to == "approved" and block and not can_override:
                raise Conflict("Approval blocked: unresolved high-risk findings or mandatory reviewer comments remain",
                               {"blockers": blockers})
            if to == "awaiting_approval" and not override_warnings and block:
                raise Conflict("Unresolved high-risk findings or mandatory comments remain. Confirm to proceed with warnings.",
                               {"blockers": blockers, "requires_confirmation": True})
        threshold = rules.get("require_management_approval_above_score")
        if to == "approved" and threshold is not None and (ag.risk_score or 0) >= threshold and "Management Approver" not in user.role_names \
                and "Super Admin" not in user.role_names:
            raise Forbidden(f"Risk score {ag.risk_score} requires approval by a Management Approver")
    frm = ag.status
    ag.status = to
    action = {"approved": "approved", "rejected": "rejected", "changes_requested": "changes_requested"}.get(to, "transition")
    rec = record(db, ag, user, action, frm, to, comment, warnings)
    audit(db, user, f"workflow.{action}", "agreement", ag.id, {"from": frm, "to": to, "warnings": len(warnings)})
    link = f"/agreements/{ag.id}"
    if to == "awaiting_approval":
        for u in users_with_role(db, "Management Approver") + users_with_role(db, "Legal Admin"):
            notify(db, u.id, "approval_request", f"Approval requested: {ag.title}", comment or "An agreement is awaiting approval.", link)
    elif to in ("approved", "rejected", "changes_requested"):
        for uid in {ag.owner_id, ag.assigned_reviewer_id} - {None, user.id}:
            notify(db, uid, "approval_decision", f"{LABELS[to]}: {ag.title}", comment, link)
    if to in ("approved", "rejected"):
        for a in db.scalars(select(ReviewAssignment).where(ReviewAssignment.agreement_id == ag.id,
                                                           ReviewAssignment.status.in_(["pending", "in_progress"]))).all():
            a.status, a.completed_at = "completed", datetime.now(timezone.utc)
    return rec


def assign_reviewer(db: Session, ag: Agreement, actor: User, reviewer: User, role: str, due: date | None, notes: str = "",
                    step_id=None) -> ReviewAssignment:
    due = due or (date.today() + timedelta(days=int(get_setting(db, "review.default_sla_days") or 5)))
    a = ReviewAssignment(agreement_id=ag.id, version_id=ag.current_version_id, reviewer_id=reviewer.id,
                         department_id=reviewer.department_id, role=role, due_date=due, assigned_by=actor.id if actor else None,
                         notes=notes, step_id=step_id)
    db.add(a)
    if role in ("Legal Reviewer",) or not ag.assigned_reviewer_id:
        ag.assigned_reviewer_id = reviewer.id
    if ag.status == "ai_review_completed":
        frm = ag.status
        ag.status = "assigned_for_legal_review"
        record(db, ag, actor, "transition", frm, ag.status, f"Assigned to {reviewer.full_name}")
    record(db, ag, actor, "assigned", ag.status, ag.status, f"{role}: {reviewer.full_name} (due {due.isoformat()})")
    notify(db, reviewer.id, "review_assignment", f"New review assignment: {ag.title}",
           f"You have been assigned as {role}. Due {due.isoformat()}.", f"/agreements/{ag.id}")
    audit(db, actor, "review.assigned", "agreement", ag.id, {"reviewer": str(reviewer.id), "role": role})
    return a


def open_comment_count(db: Session, agreement_id) -> int:
    return len([c for c in db.scalars(select(WordComment).where(WordComment.agreement_id == agreement_id,
                                                                 WordComment.parent_id.is_(None))).all()])
