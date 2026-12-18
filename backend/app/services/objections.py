"""Objections tracker. Finance, Compliance and other reviewers raise objections; the Legal team accepts or overrules them.
An open objection blocks approval. The AI comment check never closes one."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BadRequest, Conflict, Forbidden
from app.models import Agreement, CommentResolution, Objection, User, WordComment
from app.services.common import audit, notify, users_with_role

DECISIONS = {"accept": "accepted", "overrule": "overruled", "withdraw": "withdrawn", "reopen": "open"}


def is_legal(user: User) -> bool:
    return "reviews.verify" in user.permission_codes


def objection_out(o: Objection, user: User) -> dict:
    ag = o.agreement
    end = o.decided_at.date() if o.decided_at and o.status != "open" else date.today()
    return {"id": str(o.id), "text": o.text, "clause_ref": o.clause_ref, "source": o.source, "step_name": o.step_name,
            "raised_by": o.raised_by_name, "department": o.department, "raised_at": o.created_at.isoformat(), "status": o.status,
            "days_open": max(0, (end - o.created_at.date()).days),
            "owner": {"id": str(o.owner.id), "full_name": o.owner.full_name} if o.owner else None,
            "decision_note": o.decision_note, "decided_by": o.decided_by_name or None,
            "decided_at": o.decided_at.isoformat() if o.decided_at else None, "discussion": o.discussion or [],
            "comment_id": str(o.comment_id) if o.comment_id else None,
            "agreement": {"id": str(ag.id), "title": ag.title, "agreement_code": ag.agreement_code, "counterparty": ag.counterparty,
                          "status": ag.status},
            "can_decide": is_legal(user), "can_withdraw": o.raised_by == user.id,
            "can_discuss": "reviews.comment" in user.permission_codes}


def _answerers(db: Session, o: Objection) -> set:
    return {o.owner_id} if o.owner_id else {u.id for u in users_with_role(db, "Legal Admin")}


def raise_objection(db: Session, ag: Agreement, user: User, text: str, *, comment: WordComment | None = None,
                    source: str = "app", step_name: str = "", tell: bool = True) -> Objection:
    """`user` is whoever records it. For an existing comment, the person who wrote the comment is the one objecting."""
    if comment is not None and db.scalar(select(Objection.id).where(Objection.comment_id == comment.id)):
        raise Conflict("This comment is already tracked as an objection")
    reviewer = ag.assigned_reviewer
    owner_id = reviewer.id if reviewer and reviewer.is_active and is_legal(reviewer) else None
    o = Objection(agreement_id=ag.id, version_id=ag.current_version_id, comment_id=comment.id if comment else None,
                  clause_ref=comment.clause_ref if comment else None, text=text.strip(),
                  source="word" if comment is not None and comment.source == "word" else source, step_name=step_name,
                  raised_by=comment.author_user_id if comment else user.id, raised_by_name=comment.author if comment else user.full_name,
                  department=comment.reviewer_department if comment else (user.department.name if user.department else None), owner_id=owner_id)
    db.add(o)
    db.flush()
    audit(db, user, "objection.raised", "agreement", ag.id, {"objection": str(o.id), "source": o.source, "clause": o.clause_ref})
    if tell:
        for uid in _answerers(db, o) - {user.id}:
            notify(db, uid, "objection", f"Objection on {ag.title}", f"{o.raised_by_name}: {o.text[:160]}", f"/agreements/{ag.id}?tab=objections")
    return o


def _sync_comment(db: Session, o: Objection, user: User, status: str, reason: str) -> None:
    """Keep the linked comment's check in step, so the comment lists and open points agree with the objection."""
    if not o.comment_id:
        return
    from app.services.resolutions import override
    r = db.scalar(select(CommentResolution).where(CommentResolution.comment_id == o.comment_id,
                                                  CommentResolution.evaluated_version_id == o.agreement.current_version_id))
    if r:
        override(db, r, user, status, reason)


def decide(db: Session, o: Objection, user: User, action: str, note: str = "") -> Objection:
    if action not in DECISIONS:
        raise BadRequest("Action must be accept, overrule, withdraw or reopen")
    note = note.strip()
    mine = o.raised_by == user.id
    if action in ("accept", "overrule") and not is_legal(user):
        raise Forbidden("Only the Legal team can accept or overrule an objection")
    if action == "withdraw" and not mine:
        raise Forbidden("Only the person who raised this objection can withdraw it")
    if action == "reopen" and not (mine or is_legal(user)):
        raise Forbidden("Only the Legal team or the person who raised this objection can reopen it")
    if (o.status == "open") == (action == "reopen"):
        raise Conflict("This objection is already open" if action == "reopen" else f"This objection is already {o.status}")
    if action != "withdraw" and len(note) < 5:
        raise BadRequest("Give a reason of at least 5 characters")
    now = datetime.now(timezone.utc)
    o.status = DECISIONS[action]
    if action == "reopen":
        o.discussion = list(o.discussion or []) + [{"author": user.full_name, "text": f"Reopened: {note}", "at": now.isoformat()}]
        o.decision_note, o.decided_by_name, o.decided_at = "", "", None
    else:
        o.decision_note, o.decided_by_name, o.decided_at = note, user.full_name, now
    _sync_comment(db, o, user, "Unresolved" if action == "reopen" else "Addressed",
                  f"Objection {'reopened' if action == 'reopen' else o.status}: {note or 'withdrawn by the person who raised it'}")
    audit(db, user, f"objection.{action}", "agreement", o.agreement_id, {"objection": str(o.id)})
    people = {o.raised_by} if action in ("accept", "overrule") else _answerers(db, o)
    for uid in people - {None, user.id}:
        notify(db, uid, "objection", f"Objection {'reopened' if action == 'reopen' else o.status}: {o.agreement.title}", note or o.text[:160],
               f"/agreements/{o.agreement_id}?tab=objections")
    return o


def discuss(db: Session, o: Objection, user: User, text: str) -> Objection:
    o.discussion = list(o.discussion or []) + [{"author": user.full_name, "text": text.strip(), "at": datetime.now(timezone.utc).isoformat()}]
    audit(db, user, "objection.replied", "agreement", o.agreement_id, {"objection": str(o.id)})
    for uid in ({o.raised_by} | _answerers(db, o)) - {None, user.id}:
        notify(db, uid, "objection", f"Reply on an objection: {o.agreement.title}", f"{user.full_name}: {text.strip()[:160]}",
               f"/agreements/{o.agreement_id}?tab=objections")
    return o


def close_signoff_objections(db: Session, ag: Agreement, user: User, step_name: str, status: str, note: str) -> None:
    """When a step that asked for changes later signs off (or the Legal Head skips it), its objection is answered."""
    for o in db.scalars(select(Objection).where(Objection.agreement_id == ag.id, Objection.status == "open", Objection.source == "signoff",
                                                Objection.step_name == step_name)).unique().all():
        o.status, o.decision_note, o.decided_by_name, o.decided_at = status, note, user.full_name, datetime.now(timezone.utc)
        audit(db, user, f"objection.{status}", "agreement", ag.id, {"objection": str(o.id)})
