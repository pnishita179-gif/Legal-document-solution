"""Tracker: objections, open comments, obligations and renewals across every contract the user may see (SOW: "an objections,
comments and renewals tracker"), plus the same records for one contract."""
import uuid
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BadRequest, Conflict, Forbidden, NotFound
from app.models import Agreement, CommentResolution, Objection, Obligation, ReviewCycle, User, WordComment
from app.schemas.requests import (CycleEndIn, CycleIn, NewEndDateIn, NoteIn, ObjectionDecisionIn, ObjectionUpdateIn, ObligationIn,
                                  ObligationUpdate, ReplyIn)
from app.schemas.serializers import agreement_out, iso
from app.security.auth import agreement_access_filter, get_agreement_for, get_current_user, require
from app.services import lifecycle, objections, obligations
from app.services.common import audit, notify

router = APIRouter(tags=["tracker"])


def _visible(user: User):
    stmt = select(Agreement.id).where(Agreement.is_archived.is_(False))
    acc = agreement_access_filter(user)
    return stmt if acc is None else stmt.where(acc)


# ---------------------------------------------------------------- objections
@router.get("/objections")
def list_objections(agreement_id: uuid.UUID | None = None, status: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Objection)
    if agreement_id:
        stmt = stmt.where(Objection.agreement_id == get_agreement_for(db, user, agreement_id).id)
    else:
        stmt = stmt.where(Objection.agreement_id.in_(_visible(user)))
    if status:
        stmt = stmt.where(Objection.status.in_(status.split(",")))
    rows = db.scalars(stmt.order_by(Objection.created_at.desc())).unique().all()
    return [objections.objection_out(o, user) for o in sorted(rows, key=lambda o: o.status != "open")]


def _objection(db: Session, user: User, objection_id) -> Objection:
    o = db.get(Objection, objection_id)
    if not o:
        raise NotFound("Objection")
    get_agreement_for(db, user, o.agreement_id)
    return o


@router.post("/comments/{comment_id}/objection", status_code=201)
def comment_to_objection(comment_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("reviews.comment"))):
    """Track an existing comment (for example one read from Word) as an objection."""
    c = db.get(WordComment, comment_id)
    if not c:
        raise NotFound("Comment")
    ag = get_agreement_for(db, user, c.agreement_id)
    if not (objections.is_legal(user) or c.author_user_id == user.id):
        raise Forbidden("Only the Legal team or the person who wrote the comment can do this")
    if c.parent_id:
        raise BadRequest("A reply cannot be tracked as an objection; use the comment it answers")
    if c.carried_from_id:  # the same Word comment kept in a later file: track the original
        c = db.get(WordComment, c.carried_from_id) or c
    o = objections.raise_objection(db, ag, user, c.text, comment=c)
    db.commit()
    return objections.objection_out(o, user)


@router.post("/objections/{objection_id}/decision")
def decide_objection(objection_id: uuid.UUID, body: ObjectionDecisionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    o = objections.decide(db, _objection(db, user, objection_id), user, body.action, body.note)
    db.commit()
    return objections.objection_out(o, user)


@router.post("/objections/{objection_id}/replies", status_code=201)
def reply_objection(objection_id: uuid.UUID, body: ReplyIn, db: Session = Depends(get_db), user: User = Depends(require("reviews.comment"))):
    o = objections.discuss(db, _objection(db, user, objection_id), user, body.text)
    db.commit()
    return objections.objection_out(o, user)


@router.patch("/objections/{objection_id}")
def assign_objection(objection_id: uuid.UUID, body: ObjectionUpdateIn, db: Session = Depends(get_db), user: User = Depends(require("reviews.verify"))):
    o = _objection(db, user, objection_id)
    owner = db.get(User, body.owner_id)
    if not owner or not owner.is_active or not objections.is_legal(owner):
        raise BadRequest("Choose an active member of the Legal team")
    o.owner_id = owner.id
    audit(db, user, "objection.assigned", "agreement", o.agreement_id, {"objection": str(o.id), "to": str(owner.id)})
    if owner.id != user.id:
        notify(db, owner.id, "objection", f"Objection to answer: {o.agreement.title}", o.text[:160], f"/agreements/{o.agreement_id}?tab=objections")
    db.commit()
    db.refresh(o)
    return objections.objection_out(o, user)


# ---------------------------------------------------------------- open comments
@router.get("/tracker/comments")
def open_comments(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Reviewer comments not yet addressed in the current version of each contract. Objections are listed separately."""
    rows = db.execute(select(CommentResolution, Agreement).join(Agreement, Agreement.id == CommentResolution.agreement_id).where(
        Agreement.id.in_(_visible(user)), CommentResolution.evaluated_version_id == Agreement.current_version_id)).unique().all()
    tracked = set(db.scalars(select(Objection.comment_id).where(Objection.comment_id.is_not(None))).all())
    legal = objections.is_legal(user)
    out = []
    for r, a in rows:
        c = r.comment
        if r.effective_status == "Addressed" or c.id in tracked:
            continue
        out.append({"id": str(r.id), "comment_id": str(c.id), "reviewer": c.author, "department": c.reviewer_department, "text": c.text,
                    "clause_ref": r.revised_clause_ref or r.original_clause_ref or c.clause_ref, "status": r.effective_status,
                    "is_mandatory": c.is_mandatory, "commented_at": iso(c.commented_at), "can_mark": legal or c.author_user_id == user.id,
                    "agreement": {"id": str(a.id), "title": a.title, "agreement_code": a.agreement_code, "status": a.status}})
    return sorted(out, key=lambda x: (x["agreement"]["title"], x["commented_at"] or ""))


# ---------------------------------------------------------------- obligations
def _obligation(db: Session, user: User, obligation_id) -> Obligation:
    o = db.get(Obligation, obligation_id)
    if not o:
        raise NotFound("Obligation")
    get_agreement_for(db, user, o.agreement_id)
    return o


def _managed(db: Session, user: User, agreement_id) -> Agreement:
    ag = get_agreement_for(db, user, agreement_id)
    if not obligations.can_manage(user, ag):
        raise Forbidden("Only Legal or the contract's business owner can manage its obligations")
    if not lifecycle.in_force(db, ag):
        raise Conflict("Obligations are tracked once the contract has been approved")
    return ag


def _check_complete(o: Obligation) -> None:
    if o.status == "open" and o.owner_id is None:
        raise BadRequest("Choose an owner")
    if o.status == "open" and o.recurrence != "none" and not o.due_date:
        raise BadRequest("A repeating obligation needs its first due date")


@router.get("/obligations")
def list_obligations(agreement_id: uuid.UUID | None = None, mine: bool = False, status: str = "", db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    stmt = select(Obligation)
    if agreement_id:
        stmt = stmt.where(Obligation.agreement_id == get_agreement_for(db, user, agreement_id).id)
    else:
        stmt = stmt.where(Obligation.agreement_id.in_(_visible(user)))
    if mine:
        stmt = stmt.where(Obligation.owner_id == user.id)
    if status:
        stmt = stmt.where(Obligation.status.in_(status.split(",")))
    order = {"open": 0, "suggested": 1, "done": 2, "dismissed": 3}
    rows = sorted(db.scalars(stmt).unique().all(), key=lambda o: (order.get(o.status, 9), o.due_date or date.max, o.created_at))
    return [obligations.obligation_out(o, user) for o in rows]


@router.post("/agreements/{agreement_id}/obligations/suggest")
def suggest_obligations(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = obligations.suggest(db, _managed(db, user, agreement_id), user)
    db.commit()
    return {"added": n}


@router.post("/agreements/{agreement_id}/obligations/dismiss-suggestions")
def dismiss_suggestions(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = _managed(db, user, agreement_id)
    rows = db.scalars(select(Obligation).where(Obligation.agreement_id == ag.id, Obligation.status == "suggested")).unique().all()
    for o in rows:
        o.status = "dismissed"
    audit(db, user, "obligations.dismissed", "agreement", ag.id, {"count": len(rows)})
    db.commit()
    return {"dismissed": len(rows)}


@router.post("/agreements/{agreement_id}/obligations", status_code=201)
def add_obligation(agreement_id: uuid.UUID, body: ObligationIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = _managed(db, user, agreement_id)
    obligations.check_owner(db, ag, user, body.owner_id)
    o = Obligation(agreement_id=ag.id, version_id=ag.current_version_id, status="open", origin="manual", **body.model_dump())
    _check_complete(o)
    db.add(o)
    db.flush()
    db.refresh(o)
    obligations.tell_owner(db, o, user)
    audit(db, user, "obligation.added", "agreement", ag.id, {"obligation": str(o.id)})
    db.commit()
    return obligations.obligation_out(o, user)


@router.patch("/obligations/{obligation_id}")
def update_obligation(obligation_id: uuid.UUID, body: ObligationUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Edit, confirm a suggestion (status=open), dismiss it, or reopen a finished one."""
    o = _obligation(db, user, obligation_id)
    ag = _managed(db, user, o.agreement_id)
    # Only the due date can be cleared; null for anything else means "leave as it is".
    ch = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None or k == "due_date"}
    before = (o.owner_id, o.status)
    if ch.get("owner_id") and ch["owner_id"] != o.owner_id:
        obligations.check_owner(db, ag, user, ch["owner_id"])
    for k, v in ch.items():
        setattr(o, k, v)
    _check_complete(o)
    db.flush()
    db.refresh(o)
    if (o.owner_id, o.status) != before:
        obligations.tell_owner(db, o, user)
    audit(db, user, "obligation.updated", "agreement", ag.id, {"obligation": str(o.id), "status": o.status})
    db.commit()
    return obligations.obligation_out(o, user)


@router.post("/obligations/{obligation_id}/complete")
def complete_obligation(obligation_id: uuid.UUID, body: NoteIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    o = obligations.complete(db, _obligation(db, user, obligation_id), user, body.note)
    db.commit()
    return obligations.obligation_out(o, user)


# ---------------------------------------------------------------- renewals and amendments
STATE_ORDER = {"due": 0, "in_review": 1, "upcoming": 2, "not_renewing": 3, "ended": 4, "no_end_date": 5}


@router.get("/renewals")
def renewals(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Every contract in force, with when its renewal must be decided and whether it is back in review."""
    by_ag: dict = defaultdict(list)
    for c in db.scalars(select(ReviewCycle).order_by(ReviewCycle.cycle_number.desc())).all():
        by_ag[c.agreement_id].append(c)
    out = []
    for a in db.scalars(select(Agreement).where(Agreement.id.in_(_visible(user)))).unique().all():
        cycles = by_ag.get(a.id, [])
        current = next((c for c in cycles if c.status == "open"), None)
        if a.status != "approved" and current is None:
            continue
        out.append({"id": str(a.id), **lifecycle.renewal_view(db, a, cycles), "agreement": agreement_out(a), "cycle": lifecycle.cycle_out(current)})
    return {"items": sorted(out, key=lambda r: (STATE_ORDER[r["state"]], r["agreement"]["expiry_date"] or "9999")),
            "can_start": "workflow.transition" in user.permission_codes}


@router.get("/agreements/{agreement_id}/cycles")
def agreement_cycles(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    vn = {v.id: v.version_number for v in ag.versions}
    return [lifecycle.cycle_out(c, vn) for c in lifecycle.cycles_of(db, ag)]


@router.post("/agreements/{agreement_id}/cycle", status_code=201)
def start_cycle(agreement_id: uuid.UUID, body: CycleIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    if ag.is_archived:
        raise Conflict("Unarchive the contract first")
    c = lifecycle.start_cycle(db, ag, user, body.reason, body.note)
    db.commit()
    return lifecycle.cycle_out(c)


@router.patch("/agreements/{agreement_id}/cycle")
def new_end_date(agreement_id: uuid.UUID, body: NewEndDateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = lifecycle.set_new_end_date(db, get_agreement_for(db, user, agreement_id), user, body.new_expiry_date)
    db.commit()
    return lifecycle.cycle_out(c)


@router.post("/agreements/{agreement_id}/cycle/end")
def end_cycle(agreement_id: uuid.UUID, body: CycleEndIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = lifecycle.end_cycle(db, get_agreement_for(db, user, agreement_id), user, body.outcome, body.note)
    db.commit()
    return lifecycle.cycle_out(c)
