"""Configurable review & approval workflow. AI never approves: approval requires an authorised human decision."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import BadRequest, Conflict, Forbidden
from app.models import (Agreement, ApprovalRecord, ApprovalTask, CommentResolution, Objection, ReviewAssignment, RiskFinding, User,
                        WordComment, Workflow)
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
    "approved": set(),  # leaves this stage only for a renewal or amendment (services/lifecycle.py)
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
    if frm == "awaiting_approval":
        cancel_open_tasks(db, ag, comment or "The agreement left the approval stage")


# ---------------------------------------------------------------- approval chain
# The SOW: "the system routes the agreement to the legal, finance and business approvers and tracks their status.
# The Legal team gives the final approval." Sign-offs come from the workflow's approval steps; the Legal Head's final
# approval is always last and is given through the normal "Approve" action once every sign-off is in.
FINAL_ROLE = "Legal Admin"
FINAL_STEP_NAME = "Legal Head final approval"
DEFAULT_APPROVAL_STEPS = [("Finance sign-off", "Finance Reviewer", 3), ("Business owner sign-off", "Department User", 3)]


def _approval_steps(wf: Workflow | None) -> list[tuple[str, str, int, bool]]:
    steps = [s for s in (wf.steps if wf else []) if s.step_type == "approval"]
    out = [(s.name, s.role_required, s.order_index, False) for s in steps if s.role_required != FINAL_ROLE]
    final = next((s for s in steps if s.role_required == FINAL_ROLE), None)
    last = max([o for _, _, o, _ in out], default=0)
    out.append((final.name if final else FINAL_STEP_NAME, FINAL_ROLE, max(last + 1, final.order_index if final else 0), True))
    return out


def _resolve_approver(db: Session, ag: Agreement, role: str) -> tuple[object | None, str]:
    """(approver id or None for "anyone with the role", reason to skip or "")."""
    if role == "Department User":
        if ag.owner and role in ag.owner.role_names:
            return ag.owner_id, ""
        pool = [u for u in users_with_role(db, role) if ag.department_id and u.department_id == ag.department_id]
        if not pool:
            return None, "No business owner for this agreement's department"
        return (pool[0].id if len(pool) == 1 else None), ""
    assigned = db.scalar(select(ReviewAssignment).where(ReviewAssignment.agreement_id == ag.id, ReviewAssignment.role == role,
                                                        ReviewAssignment.status != "reassigned")
                         .order_by(ReviewAssignment.created_at.desc()).limit(1))
    if assigned:
        return assigned.reviewer_id, ""
    pool = users_with_role(db, role)
    if not pool:
        return None, f"No active user has the {role} role"
    return (pool[0].id if len(pool) == 1 else None), ""


def chain_for(db: Session, ag: Agreement) -> list[ApprovalTask]:
    """The latest approval round on the current version (cancelled steps excluded). Earlier rounds stay in the history."""
    if not ag.current_version_id:
        return []
    here = (ApprovalTask.agreement_id == ag.id, ApprovalTask.version_id == ag.current_version_id)
    latest = select(func.max(ApprovalTask.round)).where(*here).scalar_subquery()
    return list(db.scalars(select(ApprovalTask).where(*here, ApprovalTask.round == latest, ApprovalTask.status != "cancelled")
                           .order_by(ApprovalTask.order_index, ApprovalTask.created_at)).all())


def pending_signoffs(db: Session, ag: Agreement) -> list[ApprovalTask]:
    return [t for t in chain_for(db, ag) if not t.is_final and t.status == "pending"]


def task_out(t: ApprovalTask) -> dict:
    return {"id": str(t.id), "step_name": t.step_name, "approver_role": t.approver_role, "is_final": t.is_final,
            "approver": {"id": str(t.approver.id), "full_name": t.approver.full_name} if t.approver else None,
            "status": t.status, "decided_by": t.decided_by_name or None,
            "decided_at": t.decided_at.isoformat() if t.decided_at else None, "comment": t.comment}


def who(t: ApprovalTask) -> str:
    return t.approver.full_name if t.approver else f"any {t.approver_role}"


def can_sign(user: User, t: ApprovalTask, ag: Agreement) -> bool:
    if t.is_final or t.status != "pending":
        return False
    if "Super Admin" in user.role_names:
        return True
    if t.approver_id:
        return t.approver_id == user.id
    if t.approver_role not in user.role_names:
        return False
    return t.approver_role != "Department User" or (user.department_id is not None and user.department_id == ag.department_id)


def _signoff_users(db: Session, ag: Agreement, t: ApprovalTask) -> list[User]:
    if t.approver:
        return [t.approver]
    return [u for u in users_with_role(db, t.approver_role)
            if t.approver_role != "Department User" or u.department_id == ag.department_id]


def open_approval_chain(db: Session, ag: Agreement, notify_people: bool = True) -> list[ApprovalTask]:
    """Create this version's sign-offs when the agreement reaches "Awaiting approval"."""
    cancel_open_tasks(db, ag, "A new approval round started")
    wf = db.get(Workflow, ag.workflow_id) if ag.workflow_id else default_workflow(db, ag.agreement_type)
    now = datetime.now(timezone.utc)
    rnd = (db.scalar(select(func.max(ApprovalTask.round)).where(ApprovalTask.agreement_id == ag.id)) or 0) + 1
    tasks = []
    for name, role, order, final in _approval_steps(wf):
        approver_id, skip = (None, "") if final else _resolve_approver(db, ag, role)
        t = ApprovalTask(agreement_id=ag.id, version_id=ag.current_version_id, step_name=name, approver_role=role,
                         approver_id=approver_id, order_index=order, round=rnd, is_final=final)
        if skip:
            t.status, t.comment, t.decided_by_name, t.decided_at = "skipped", skip, "System", now
        db.add(t)
        tasks.append(t)
    db.flush()
    if notify_people:
        link = f"/agreements/{ag.id}?tab=approvals"
        for t in tasks:
            if not t.is_final and t.status == "pending":
                for u in _signoff_users(db, ag, t):
                    notify(db, u.id, "approval_request", f"Sign-off needed: {ag.title}",
                           f"Your {t.step_name.lower()} is needed before the Legal Head's final approval.", link)
        waiting = [t for t in tasks if not t.is_final and t.status == "pending"]
        msg = (f"Waiting for {len(waiting)} sign-off(s): " + ", ".join(f"{t.step_name} ({who(t)})" for t in waiting)) if waiting \
            else "All sign-offs are in. Ready for your final approval."
        for u in users_with_role(db, FINAL_ROLE):
            notify(db, u.id, "approval_request", f"Approval requested: {ag.title}", msg, link)
    return tasks


def cancel_open_tasks(db: Session, ag: Agreement, reason: str) -> None:
    for t in db.scalars(select(ApprovalTask).where(ApprovalTask.agreement_id == ag.id, ApprovalTask.status == "pending")).all():
        t.status, t.comment = "cancelled", reason


def sign_off(db: Session, ag: Agreement, t: ApprovalTask, user: User, decision: str, comment: str = "") -> ApprovalTask:
    """A Finance / business owner sign-off: approve, request changes (sends the agreement back), or skip (Legal Head only)."""
    if ag.status != "awaiting_approval" or t.version_id != ag.current_version_id:
        raise Conflict("This sign-off is no longer open: the agreement is not awaiting approval on this version")
    if t.is_final:
        raise BadRequest("The Legal Head's final approval is given with the Approve action")
    if t.status != "pending":
        raise Conflict(f"This sign-off is already {t.status.replace('_', ' ')}")
    if decision not in ("approve", "changes_requested", "skip"):
        raise BadRequest("Decision must be approve, changes_requested or skip")
    if decision != "approve" and not comment.strip():
        raise BadRequest("Give a reason")
    if decision == "skip":
        if not {"Legal Admin", "Super Admin"} & set(user.role_names):
            raise Forbidden("Only the Legal Head can skip a sign-off")
    elif not can_sign(user, t, ag):
        raise Forbidden(f"This sign-off is for {who(t)}")
    t.status = {"approve": "approved", "changes_requested": "changes_requested", "skip": "skipped"}[decision]
    t.decided_by, t.decided_by_name, t.decided_at, t.comment = user.id, user.full_name, datetime.now(timezone.utc), comment
    label = {"approve": "signed off", "changes_requested": "requested changes", "skip": "skipped"}[decision]
    record(db, ag, user, "signoff", ag.status, ag.status, f"{t.step_name} {label}" + (f": {comment}" if comment else ""))
    audit(db, user, f"approval.signoff_{t.status}", "agreement", ag.id, {"step": t.step_name})
    link = f"/agreements/{ag.id}?tab=approvals"
    from app.services.objections import close_signoff_objections, raise_objection
    if decision == "changes_requested":
        raise_objection(db, ag, user, comment, source="signoff", step_name=t.step_name, tell=False)  # the people below are told already
        frm = ag.status
        ag.status = "changes_requested"
        record(db, ag, user, "changes_requested", frm, ag.status, f"{t.step_name}: {comment}")
        cancel_open_tasks(db, ag, f"{t.step_name} requested changes")
        for uid in {ag.owner_id, ag.assigned_reviewer_id} - {None, user.id}:
            notify(db, uid, "approval_decision", f"Changes requested: {ag.title}", f"{user.full_name} ({t.step_name}): {comment}", link)
        return t
    close_signoff_objections(db, ag, user, t.step_name, "accepted" if decision == "approve" else "overruled",
                             comment.strip() or f"{t.step_name} given")
    if not pending_signoffs(db, ag):
        for u in users_with_role(db, FINAL_ROLE):
            notify(db, u.id, "approval_request", f"Ready for final approval: {ag.title}", "All sign-offs are in.", link)
    return t


def approval_blockers(db: Session, ag: Agreement) -> list[dict]:
    """Unresolved high risks and mandatory reviewer comments on the current version, and open objections."""
    out = []
    if not ag.current_version_id:
        return out
    highs = db.scalars(select(RiskFinding).where(RiskFinding.version_id == ag.current_version_id, RiskFinding.severity == "High",
                                                 RiskFinding.review_status.in_(["open", "accepted", "escalated", "modified"]))).all()
    for f in highs:
        out.append({"type": "high_risk", "id": str(f.id), "title": f.title, "status": f.review_status})
    res = db.scalars(select(CommentResolution).where(CommentResolution.agreement_id == ag.id,
                                                     CommentResolution.evaluated_version_id == ag.current_version_id)).all()
    objections = db.scalars(select(Objection).where(Objection.agreement_id == ag.id)).unique().all()
    tracked = {o.comment_id for o in objections}  # these count as objections, which only a person can close
    for o in objections:
        if o.status == "open":
            out.append({"type": "open_objection", "id": str(o.id), "title": o.text[:120], "author": o.raised_by_name, "status": o.status})
    for r in res:
        if r.comment_id in tracked:
            continue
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
        raise Forbidden("Only the Legal team can change the review stage")
    if to in ("changes_requested", "rejected") and not comment.strip():
        raise BadRequest("A comment is required when requesting changes or rejecting")
    wf = db.get(Workflow, ag.workflow_id) if ag.workflow_id else default_workflow(db, ag.agreement_type)
    rules = (wf.rules if wf else {}) or {}
    warnings = []
    if to == "awaiting_approval":
        from app.services.lifecycle import check_ready_for_approval
        check_ready_for_approval(db, ag)
    if to in ("awaiting_approval", "approved"):
        blockers = approval_blockers(db, ag)
        if blockers:
            warnings = blockers
            block = (rules.get("block_on_open_high_risks", True) and any(b["type"] == "high_risk" for b in blockers)) or \
                    (rules.get("block_on_unresolved_mandatory_comments", True) and any(b["type"] in ("unresolved_comment", "open_objection") for b in blockers))
            can_override = override_warnings and bool({"Legal Admin", "Super Admin"} & set(user.role_names))
            if to == "approved" and block and not can_override:
                raise Conflict("Approval blocked: unresolved high-risk findings, objections or mandatory reviewer comments remain",
                               {"blockers": blockers})
            if to == "awaiting_approval" and not override_warnings and block:
                raise Conflict("Unresolved high-risk findings, objections or mandatory comments remain. Confirm to proceed with warnings.",
                               {"blockers": blockers, "requires_confirmation": True})
    if to == "approved":
        if not chain_for(db, ag):  # agreements that reached this stage before the approval chain existed
            open_approval_chain(db, ag, notify_people=False)
        waiting = pending_signoffs(db, ag)
        if waiting:
            raise Conflict("Waiting for sign-off from " + ", ".join(f"{t.step_name} ({who(t)})" for t in waiting),
                           {"pending_signoffs": [task_out(t) for t in waiting]})
    frm = ag.status
    ag.status = to
    action = {"approved": "approved", "rejected": "rejected", "changes_requested": "changes_requested"}.get(to, "transition")
    rec = record(db, ag, user, action, frm, to, comment, warnings)
    audit(db, user, f"workflow.{action}", "agreement", ag.id, {"from": frm, "to": to, "warnings": len(warnings)})
    link = f"/agreements/{ag.id}"
    if to == "awaiting_approval":
        open_approval_chain(db, ag)
    elif frm == "awaiting_approval" and to != "approved":
        cancel_open_tasks(db, ag, f"Moved to {LABELS[to]}")
    if to == "approved":
        for t in chain_for(db, ag):
            if t.is_final:
                t.status, t.decided_by, t.decided_by_name, t.decided_at, t.comment = \
                    "approved", user.id, user.full_name, datetime.now(timezone.utc), comment
        from app.services.lifecycle import complete_cycle
        complete_cycle(db, ag, user, comment)
    if to in ("approved", "rejected", "changes_requested"):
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
