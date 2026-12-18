"""Obligations after signing. SOW: "the system records key dates, deliverables, notice periods and renewal dates, and alerts the
owners before they fall due." Suggestions come from the contract text (always quoted, with the clause); a person confirms each
one and gives it an owner and a date before it is tracked."""
from __future__ import annotations

import re
from datetime import date, datetime, timezone

from dateutil.relativedelta import relativedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import services as ai
from app.core.errors import BadRequest, Conflict, Forbidden
from app.models import Agreement, DocumentClause, Obligation, User
from app.security.auth import can_access_agreement
from app.services.common import audit, get_setting, notify

RECURRENCE = {"none": None, "monthly": relativedelta(months=1), "quarterly": relativedelta(months=3),
              "half_yearly": relativedelta(months=6), "yearly": relativedelta(years=1)}


def can_manage(user: User, ag: Agreement) -> bool:
    """Legal, or the business owner of the contract."""
    return "agreements.update" in user.permission_codes or ag.owner_id == user.id


def obligation_out(o: Obligation, user: User, today: date | None = None) -> dict:
    today = today or date.today()
    ag = o.agreement
    manage = can_manage(user, ag)
    return {"id": str(o.id), "title": o.title, "kind": o.kind, "party": o.party, "clause_ref": o.clause_ref, "source_text": o.source_text,
            "owner": {"id": str(o.owner.id), "full_name": o.owner.full_name} if o.owner else None,
            "due_date": o.due_date.isoformat() if o.due_date else None, "recurrence": o.recurrence, "status": o.status, "origin": o.origin,
            "note": o.note, "overdue": bool(o.status == "open" and o.due_date and o.due_date < today),
            "days_left": (o.due_date - today).days if o.due_date else None,
            "last_done_at": o.last_done_at.isoformat() if o.last_done_at else None, "last_done_by": o.last_done_by or None,
            "agreement": {"id": str(ag.id), "title": ag.title, "agreement_code": ag.agreement_code, "counterparty": ag.counterparty},
            "can_manage": manage, "can_complete": o.status == "open" and (manage or o.owner_id == user.id)}


def _key(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())[:300]


def suggest(db: Session, ag: Agreement, actor: User | None) -> int:
    """Read the current version and add new suggestions. Anything already listed (even dismissed) is not suggested again."""
    v = ag.current_version
    if not v or v.processing_status != "completed":
        raise Conflict("The current version has not finished processing")
    clauses = db.scalars(select(DocumentClause).where(DocumentClause.version_id == v.id).order_by(DocumentClause.order_index)).all()
    found = ai.find_obligations(db, clauses=[{"clause_ref": c.clause_ref, "title": c.title, "category": c.category, "text": c.text} for c in clauses],
                                full_text=v.plain_text or "", company=get_setting(db, "company.name"), version_id=v.id)
    known = {_key(o.source_text) for o in db.scalars(select(Obligation).where(Obligation.agreement_id == ag.id)).unique().all()}
    n = 0
    for s in found:
        k = _key(s["source_text"])
        if not k or k in known:
            continue
        known.add(k)
        db.add(Obligation(agreement_id=ag.id, version_id=v.id, owner_id=ag.owner_id, status="suggested", origin="ai", **s))
        n += 1
    audit(db, actor, "obligations.suggested", "agreement", ag.id, {"count": n})
    if n and not (actor and actor.id == ag.owner_id):
        notify(db, ag.owner_id, "obligation_due", f"{n} obligation(s) to confirm: {ag.title}",
               "Check each one, then give it an owner and a due date to get reminders.", f"/agreements/{ag.id}?tab=obligations")
    return n


def check_owner(db: Session, ag: Agreement, user: User, owner_id) -> None:
    owner = db.get(User, owner_id) if owner_id else None
    if not owner or not owner.is_active:
        raise BadRequest("Choose an active user as the owner")
    # Owning an obligation gives access to the contract, so only Legal may bring in someone who does not have it.
    if "agreements.update" not in user.permission_codes and not can_access_agreement(db, owner, ag):
        raise Forbidden(f"{owner.full_name} cannot open this contract. Ask Legal to assign them.")


def tell_owner(db: Session, o: Obligation, by: User) -> None:
    if o.owner_id and o.owner_id != by.id and o.status == "open":
        due = f"Due {o.due_date.isoformat()}." if o.due_date else "No due date set."
        notify(db, o.owner_id, "obligation_due", f"You own an obligation: {o.title}"[:255], f"{o.agreement.title}. {due}",
               f"/agreements/{o.agreement_id}?tab=obligations")


def complete(db: Session, o: Obligation, user: User, note: str = "") -> Obligation:
    if not (can_manage(user, o.agreement) or o.owner_id == user.id):
        raise Forbidden("Only the owner of this obligation, Legal or the contract's business owner can mark it done")
    if o.status != "open":
        raise Conflict("This obligation is not open")
    o.last_done_at, o.last_done_by = datetime.now(timezone.utc), user.full_name
    if note.strip():
        o.note = note.strip()
    done_for = o.due_date
    step = RECURRENCE.get(o.recurrence)
    if step and o.due_date:
        o.due_date = o.due_date + step  # the next one; earlier completions are in the activity log
    else:
        o.status = "done"
    audit(db, user, "obligation.done", "agreement", o.agreement_id,
          {"obligation": str(o.id), "due": done_for.isoformat() if done_for else None, "next_due": o.due_date.isoformat() if o.status == "open" else None})
    return o


def add_notice_task(db: Session, ag: Agreement) -> Obligation:
    """The contract renews by itself unless notice is sent, so a decision not to renew becomes a dated task."""
    o = Obligation(agreement_id=ag.id, version_id=ag.current_version_id, title=f"Send notice of non-renewal to {ag.counterparty or 'the other party'}"[:255],
                   kind="notice", party="us", owner_id=ag.owner_id, due_date=ag.termination_notice_deadline, status="open", origin="system",
                   note="The contract renews automatically unless notice is given by this date.")
    db.add(o)
    db.flush()
    notify(db, ag.owner_id, "obligation_due", o.title, f"{ag.title}. Due {o.due_date.isoformat()}.", f"/agreements/{ag.id}?tab=obligations")
    return o


def remind(db: Session, today: date | None = None) -> int:
    """Scheduler: one alert per step (e.g. 30, 7 and 1 days before), then one when it becomes overdue."""
    today = today or date.today()
    steps = sorted(int(d) for d in (get_setting(db, "reminders.obligation_days_before") or [30, 7, 1]))
    sent = 0
    for o in db.scalars(select(Obligation).where(Obligation.status == "open", Obligation.due_date.is_not(None))).unique().all():
        ag = o.agreement
        left = (o.due_date - today).days
        step = "overdue" if left < 0 else next((s for s in steps if left <= s), None)
        if ag.is_archived or step is None:
            continue
        people = {o.owner_id or ag.owner_id}
        if step == "overdue":
            people |= {ag.owner_id, ag.assigned_reviewer_id}
        title = f"Overdue: {o.title}" if step == "overdue" else f"Due in {left} day(s): {o.title}" if left else f"Due today: {o.title}"
        for uid in people - {None}:
            if notify(db, uid, "obligation_due", title[:255], f"{ag.title}. Due {o.due_date.isoformat()}.", f"/agreements/{ag.id}?tab=obligations",
                      dedupe_key=f"obl:{o.id}:{o.due_date.isoformat()}:{step}"):
                sent += 1
    return sent
