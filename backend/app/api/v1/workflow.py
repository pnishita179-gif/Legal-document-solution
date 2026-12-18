import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BadRequest, Forbidden, NotFound
from app.models import Agreement, ApprovalTask, ReviewAssignment, User, Workflow, WorkflowStep
from app.schemas.requests import AssignIn, AssignmentUpdate, SignOffIn, TransitionIn, WorkflowIn
from app.schemas.serializers import agreement_out, iso, user_out
from app.security.auth import agreement_access_filter, get_agreement_for, get_current_user, require
from app.services.common import audit, notify
from app.workflows.engine import (LABELS, STATUSES, TRANSITIONS, approval_blockers, assign_reviewer, can_sign, chain_for,
                                  open_approval_chain, sign_off, task_out, transition)

router = APIRouter(tags=["workflow"])


def wf_out(w: Workflow) -> dict:
    return {"id": str(w.id), "name": w.name, "agreement_type": w.agreement_type, "description": w.description, "is_default": w.is_default,
            "is_active": w.is_active, "rules": w.rules,
            "steps": [{"id": str(s.id), "order_index": s.order_index, "name": s.name, "step_type": s.step_type, "role_required": s.role_required,
                       "is_mandatory": s.is_mandatory, "sla_days": s.sla_days} for s in w.steps]}


@router.get("/workflows")
def list_workflows(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"workflows": [wf_out(w) for w in db.scalars(select(Workflow).order_by(Workflow.name)).all()],
            "statuses": [{"value": s, "label": LABELS[s], "next": sorted(TRANSITIONS.get(s, []))} for s in STATUSES]}


@router.post("/workflows", status_code=201)
def create_workflow(body: WorkflowIn, db: Session = Depends(get_db), user: User = Depends(require("workflow.assign"))):
    if body.is_default:
        for w in db.scalars(select(Workflow).where(Workflow.is_default.is_(True))).all():
            w.is_default = False
    w = Workflow(name=body.name, agreement_type=body.agreement_type, description=body.description, is_default=body.is_default, rules=body.rules,
                 steps=[WorkflowStep(**s.model_dump()) for s in body.steps])
    db.add(w)
    db.flush()
    audit(db, user, "workflow.created", "workflow", w.id)
    db.commit()
    return wf_out(w)


@router.put("/workflows/{workflow_id}")
def update_workflow(workflow_id: uuid.UUID, body: WorkflowIn, db: Session = Depends(get_db), user: User = Depends(require("workflow.assign"))):
    w = db.get(Workflow, workflow_id)
    if not w:
        raise NotFound("Workflow")
    if body.is_default:
        for o in db.scalars(select(Workflow).where(Workflow.is_default.is_(True), Workflow.id != w.id)).all():
            o.is_default = False
    w.name, w.agreement_type, w.description, w.is_default, w.rules = body.name, body.agreement_type, body.description, body.is_default, body.rules
    w.steps = [WorkflowStep(**s.model_dump()) for s in body.steps]
    audit(db, user, "workflow.updated", "workflow", w.id, {"rules": body.rules})
    db.commit()
    return wf_out(w)


@router.post("/agreements/{agreement_id}/transition")
def do_transition(agreement_id: uuid.UUID, body: TransitionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    rec = transition(db, ag, user, body.to_status, body.comment, body.override_warnings)
    db.commit()
    return {"agreement": agreement_out(ag), "record": {"id": str(rec.id), "from": rec.from_status, "to": rec.to_status, "warnings": rec.warnings}}


def chain_view(db: Session, ag: Agreement, user: User) -> dict:
    if ag.status == "awaiting_approval" and not chain_for(db, ag):  # reached approval before the chain existed
        open_approval_chain(db, ag, notify_people=False)
        db.commit()
    tasks = chain_for(db, ag)
    is_legal_head = bool({"Legal Admin", "Super Admin"} & set(user.role_names))
    open_round = ag.status == "awaiting_approval"
    return {"tasks": [task_out(t) | {"can_sign": open_round and can_sign(user, t, ag),
                                     "can_skip": open_round and is_legal_head and not t.is_final and t.status == "pending"}
                      for t in tasks],
            "waiting_for": [t.step_name for t in tasks if not t.is_final and t.status == "pending"],
            "ready_for_final": open_round and bool(tasks) and all(t.status != "pending" for t in tasks if not t.is_final),
            "can_give_final": "approvals.decide" in user.permission_codes}


@router.get("/approvals/pending")
def pending_approvals(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Agreements awaiting approval. Approvers and monitors (Legal Head, management) see all they can access;
    Finance and business owners see the ones waiting for their sign-off."""
    stmt = select(Agreement).where(Agreement.status == "awaiting_approval", Agreement.is_archived.is_(False))
    acc = agreement_access_filter(user)
    if acc is not None:
        stmt = stmt.where(acc)
    out = []
    sees_all = bool({"approvals.decide", "agreements.read_all"} & user.permission_codes)
    for a in db.scalars(stmt).unique().all():
        chain = chain_view(db, a, user)
        mine = any(t["can_sign"] for t in chain["tasks"])
        if sees_all or mine:
            out.append(agreement_out(a, {"blockers": approval_blockers(db, a), "approval_chain": chain, "my_signoff": mine}))
    return sorted(out, key=lambda x: (not x["my_signoff"], not x["approval_chain"]["ready_for_final"]))


@router.get("/agreements/{agreement_id}/approval-chain")
def approval_chain(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return chain_view(db, get_agreement_for(db, user, agreement_id), user)


@router.post("/agreements/{agreement_id}/approval-tasks/{task_id}")
def decide_signoff(agreement_id: uuid.UUID, task_id: uuid.UUID, body: SignOffIn, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    t = db.get(ApprovalTask, task_id)
    if not t or t.agreement_id != ag.id:
        raise NotFound("Sign-off")
    sign_off(db, ag, t, user, body.decision, body.comment)
    db.commit()
    return {"agreement": agreement_out(ag), "chain": chain_view(db, ag, user)}


@router.get("/review-assignments")
def list_assignments(mine: bool = True, status: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(ReviewAssignment)
    if mine or "workflow.assign" not in user.permission_codes:
        stmt = stmt.where(ReviewAssignment.reviewer_id == user.id)
    if status:
        stmt = stmt.where(ReviewAssignment.status.in_(status.split(",")))
    rows = db.scalars(stmt.order_by(ReviewAssignment.due_date.nullslast())).all()
    today = date.today()
    return [{"id": str(a.id), "agreement": agreement_out(a.agreement), "reviewer": user_out(a.reviewer), "role": a.role, "status": a.status,
             "due_date": iso(a.due_date), "overdue": bool(a.due_date and a.due_date < today and a.status in ("pending", "in_progress")),
             "escalated": a.escalated, "notes": a.notes, "created_at": iso(a.created_at), "completed_at": iso(a.completed_at)} for a in rows]


@router.post("/review-assignments", status_code=201)
def create_assignment(body: AssignIn, db: Session = Depends(get_db), user: User = Depends(require("workflow.assign"))):
    ag = get_agreement_for(db, user, body.agreement_id)
    reviewer = db.get(User, body.reviewer_id)
    if not reviewer or not reviewer.is_active:
        raise BadRequest("Reviewer not found or inactive")
    a = assign_reviewer(db, ag, user, reviewer, body.role, body.due_date, body.notes)
    db.commit()
    return {"id": str(a.id), "status": a.status, "due_date": iso(a.due_date)}


@router.patch("/review-assignments/{assignment_id}")
def update_assignment(assignment_id: uuid.UUID, body: AssignmentUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    a = db.get(ReviewAssignment, assignment_id)
    if not a:
        raise NotFound("Assignment")
    ag = get_agreement_for(db, user, a.agreement_id)
    is_admin = "workflow.assign" in user.permission_codes
    if a.reviewer_id != user.id and not is_admin:
        raise Forbidden()
    if body.reviewer_id and body.reviewer_id != a.reviewer_id:
        if not is_admin:
            raise Forbidden("Only workflow administrators can reassign tasks")
        new = db.get(User, body.reviewer_id)
        if not new:
            raise BadRequest("Reviewer not found")
        old = a.reviewer_id
        a.status = "reassigned"
        na = assign_reviewer(db, ag, user, new, a.role, body.due_date or a.due_date, body.notes or a.notes, a.step_id)
        notify(db, old, "review_assignment", f"Task reassigned: {ag.title}", f"Reassigned to {new.full_name}", f"/agreements/{ag.id}")
        audit(db, user, "review.reassigned", "review_assignment", a.id, {"to": str(new.id)})
        db.commit()
        return {"id": str(na.id), "status": na.status}
    if body.status:
        a.status = body.status
        if body.status == "completed":
            a.completed_at = datetime.now(timezone.utc)
        if body.status == "in_progress" and ag.status in ("assigned_for_legal_review", "ai_review_completed") and \
                "workflow.transition" in user.permission_codes:  # only Legal moves the agreement itself
            from app.workflows.engine import record
            frm = ag.status
            ag.status = "under_review"
            record(db, ag, user, "transition", frm, "under_review", "Review started")
    if body.due_date:
        a.due_date, a.escalated = body.due_date, False
    if body.notes is not None:
        a.notes = body.notes
    audit(db, user, "review.assignment_updated", "review_assignment", a.id, {"status": a.status})
    db.commit()
    return {"id": str(a.id), "status": a.status, "due_date": iso(a.due_date)}
