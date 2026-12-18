"""Renewals and amendments. SOW: "When a renewal or amendment is due, the agreement re-enters the review cycle."

An approved contract goes back to "Under review" in a ReviewCycle and returns to "Approved" either through the full approval
chain, or because the Legal Head decides not to renew it (or the round is withdrawn), which restores the version, risk score
and dates it had when it was last approved. The contract stays in force while a cycle is open.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import BadRequest, Conflict, Forbidden
from app.models import Agreement, AgreementVersion, ReviewAssignment, ReviewCycle, RiskFinding, User
from app.services.common import audit, get_setting, notify, users_with_role

REASONS = {"renewal": "Renewal", "amendment": "Amendment"}
DATE_FIELDS = ("effective_date", "expiry_date", "renewal_date", "renewal_type", "notice_period_days", "termination_notice_deadline",
               "dates_verified")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _snapshot(ag: Agreement) -> dict:
    return {f: (v.isoformat() if isinstance(v := getattr(ag, f), date) else v) for f in DATE_FIELDS}


def open_cycle(db: Session, ag: Agreement) -> ReviewCycle | None:
    return db.scalar(select(ReviewCycle).where(ReviewCycle.agreement_id == ag.id, ReviewCycle.status == "open")
                     .order_by(ReviewCycle.cycle_number.desc()).limit(1))


def cycles_of(db: Session, ag: Agreement) -> list[ReviewCycle]:
    return list(db.scalars(select(ReviewCycle).where(ReviewCycle.agreement_id == ag.id).order_by(ReviewCycle.cycle_number.desc())).all())


def in_force(db: Session, ag: Agreement) -> bool:
    """Approved, or approved earlier and now back in review."""
    return ag.status == "approved" or open_cycle(db, ag) is not None


def cycle_out(c: ReviewCycle | None, versions: dict | None = None) -> dict | None:
    if c is None:
        return None
    return {"id": str(c.id), "cycle_number": c.cycle_number, "reason": c.reason, "note": c.note, "status": c.status,
            "base_version": (versions or {}).get(c.base_version_id), "expiry_before": (c.dates_before or {}).get("expiry_date"),
            "new_expiry_date": c.new_expiry_date.isoformat() if c.new_expiry_date else None, "opened_by": c.opened_by_name,
            "opened_at": c.opened_at.isoformat(), "closed_by": c.closed_by_name or None,
            "closed_at": c.closed_at.isoformat() if c.closed_at else None, "closing_note": c.closing_note}


def renewal_view(db: Session, ag: Agreement, cycles: list[ReviewCycle], today: date | None = None) -> dict:
    """Where a contract in force stands: upcoming, due for review, in review, not being renewed, ended, or no end date."""
    today = today or date.today()
    expiry, notice = ag.expiry_date, ag.termination_notice_deadline
    # With automatic renewal the decision must be made before the notice deadline; otherwise before the contract ends.
    decide_by = notice if (ag.renewal_type == "automatic" and notice and notice >= today) else expiry
    lead = int(get_setting(db, "renewal.review_lead_days") or 60)
    same_term = [c for c in cycles if c.reason == "renewal" and expiry and (c.dates_before or {}).get("expiry_date") == expiry.isoformat()]
    if any(c.status == "open" for c in cycles):
        state = "in_review"
    elif not expiry:
        state = "no_end_date"
    elif expiry < today:
        state = "ended"
    elif same_term and same_term[0].status == "not_renewed":
        state = "not_renewing"
    elif decide_by - timedelta(days=lead) <= today:
        state = "due"
    else:
        state = "upcoming"
    return {"state": state, "decide_by": decide_by.isoformat() if decide_by else None,
            "review_from": (decide_by - timedelta(days=lead)).isoformat() if decide_by else None,
            "days_left": (expiry - today).days if expiry else None, "already_reviewed": bool(same_term)}


def start_cycle(db: Session, ag: Agreement, actor: User | None, reason: str, note: str = "", move_status: bool = True) -> ReviewCycle:
    """Send an approved contract back into review. `actor` is None when the scheduler does it."""
    from app.workflows.engine import assign_reviewer, record
    if reason not in REASONS:
        raise BadRequest("Reason must be renewal or amendment")
    if open_cycle(db, ag):
        raise Conflict("This contract is already back in review")
    if actor is not None and move_status and "workflow.transition" not in actor.permission_codes:
        raise Forbidden("Only the Legal team can send a contract back into review")
    if ag.status != "approved":
        raise Conflict("Only an approved contract can be sent back for a renewal or amendment")
    n = (db.scalar(select(func.max(ReviewCycle.cycle_number)).where(ReviewCycle.agreement_id == ag.id)) or 0) + 1
    c = ReviewCycle(agreement_id=ag.id, cycle_number=n, reason=reason, note=note.strip(), base_version_id=ag.current_version_id,
                    dates_before=_snapshot(ag), opened_by_name=actor.full_name if actor else "System", opened_at=_now())
    db.add(c)
    db.flush()
    audit(db, actor, f"cycle.{reason}_started", "agreement", ag.id, {"cycle": n})
    if not move_status:  # a revised version was uploaded; the upload itself moves the status
        return c
    frm, ag.status = ag.status, "under_review"
    text = f"{REASONS[reason]} review started" + (f": {c.note}" if c.note else "")
    record(db, ag, actor, "transition", frm, ag.status, text, system=actor is None)
    reviewer = ag.assigned_reviewer
    if reviewer and reviewer.is_active and "workflow.transition" in reviewer.permission_codes:
        assign_reviewer(db, ag, actor, reviewer, "Legal Reviewer", None, text)
        people = {ag.owner_id}
    else:
        people = {ag.owner_id, *(u.id for u in users_with_role(db, "Legal Admin"))}
    for uid in people - {None, actor.id if actor else None}:
        notify(db, uid, "renewal_deadline", f"{REASONS[reason]} review started: {ag.title}",
               (c.note + " " if c.note else "") + "The contract stays in force during the review.", f"/agreements/{ag.id}")
    return c


def check_ready_for_approval(db: Session, ag: Agreement) -> None:
    """A renewal needs a new end date before anyone is asked to approve it."""
    c = open_cycle(db, ag)
    before = (c.dates_before or {}).get("expiry_date") if c else None
    if c and c.reason == "renewal" and before and not c.new_expiry_date and ag.expiry_date and ag.expiry_date.isoformat() == before:
        raise Conflict("Enter the new end date for this renewal first, or choose “Do not renew”", {"needs_new_end_date": True})


def set_new_end_date(db: Session, ag: Agreement, user: User, value: date | None) -> ReviewCycle:
    c = open_cycle(db, ag)
    if not c:
        raise Conflict("There is no open renewal or amendment on this contract")
    if "workflow.transition" not in user.permission_codes:
        raise Forbidden("Only the Legal team can set the new end date")
    if ag.status == "awaiting_approval":
        raise Conflict("This is already out for approval. Move it back to review to change the end date.")
    before = (c.dates_before or {}).get("expiry_date")
    if value and before and c.reason == "renewal" and value <= date.fromisoformat(before):
        raise BadRequest("The new end date must be after the current one")
    if value and value <= date.today():
        raise BadRequest("The new end date must be in the future")
    c.new_expiry_date = value
    audit(db, user, "cycle.new_end_date", "agreement", ag.id, {"cycle": c.cycle_number, "date": value.isoformat() if value else None})
    return c


def complete_cycle(db: Session, ag: Agreement, user: User, comment: str = "") -> None:
    """Called when the Legal Head gives the final approval."""
    from app.services.processing import schedule_reminders
    c = open_cycle(db, ag)
    if not c:
        return
    c.status, c.closed_by_name, c.closed_at, c.closing_note = "approved", user.full_name, _now(), comment
    if c.new_expiry_date:  # typed in by Legal and approved, so it counts as checked
        ag.expiry_date, ag.dates_verified = c.new_expiry_date, True
        ag.renewal_date = ag.expiry_date + timedelta(days=1) if ag.renewal_type == "automatic" else None
        ag.termination_notice_deadline = ag.expiry_date - timedelta(days=ag.notice_period_days) if ag.notice_period_days else None
        schedule_reminders(db, ag)
    audit(db, user, f"cycle.{c.reason}_approved", "agreement", ag.id, {"cycle": c.cycle_number})


def _restore_base(db: Session, ag: Agreement, c: ReviewCycle) -> None:
    """Go back to the version that was last approved, with its risk score and dates."""
    from app.services.processing import schedule_reminders
    from app.services.review_engines import compute_score
    base = db.get(AgreementVersion, c.base_version_id) if c.base_version_id else None
    if base is None:
        raise Conflict("The last approved version is no longer available")
    ag.current_version_id = base.id
    fs = list(db.scalars(select(RiskFinding).where(RiskFinding.version_id == base.id)).all())
    ag.risk_score, ag.risk_level, _ = compute_score(db, fs)
    for f, v in (c.dates_before or {}).items():
        setattr(ag, f, date.fromisoformat(v) if v and f.endswith(("_date", "_deadline")) else v)
    schedule_reminders(db, ag)


def end_cycle(db: Session, ag: Agreement, user: User, outcome: str, note: str) -> ReviewCycle:
    """Stop the review without approving anything new: the last approved version stands."""
    from app.workflows.engine import cancel_open_tasks, record
    c = open_cycle(db, ag)
    if not c:
        raise Conflict("There is no open renewal or amendment on this contract")
    if outcome not in ("not_renewed", "withdrawn"):
        raise BadRequest("Outcome must be not_renewed or withdrawn")
    if outcome == "not_renewed" and c.reason != "renewal":
        raise BadRequest("Only a renewal can end in “Do not renew”")
    changed = ag.current_version_id != c.base_version_id
    if "workflow.transition" not in user.permission_codes:
        raise Forbidden("Only the Legal team can end this review")
    if (outcome == "not_renewed" or changed) and "approvals.decide" not in user.permission_codes:
        raise Forbidden("Only the Legal Head can do this")
    if not note.strip():
        raise BadRequest("Give a reason")
    if changed and ag.current_version and ag.current_version.processing_status not in ("completed", "failed"):
        raise Conflict("Wait until the new version has finished processing")
    frm = ag.status
    if changed:
        _restore_base(db, ag, c)
    ag.status = "approved"
    label = "Not renewing" if outcome == "not_renewed" else f"{REASONS[c.reason]} withdrawn"
    record(db, ag, user, "transition", frm, "approved", f"{label}: {note.strip()} (the last approved version stands)")
    cancel_open_tasks(db, ag, label)
    for a in db.scalars(select(ReviewAssignment).where(ReviewAssignment.agreement_id == ag.id,
                                                       ReviewAssignment.status.in_(["pending", "in_progress"]))).all():
        a.status, a.completed_at = "completed", _now()
    c.status, c.closed_by_name, c.closed_at, c.closing_note = outcome, user.full_name, _now(), note.strip()
    if outcome == "not_renewed" and ag.renewal_type == "automatic" and ag.termination_notice_deadline and \
            ag.termination_notice_deadline >= date.today():
        from app.services.obligations import add_notice_task
        add_notice_task(db, ag)
    audit(db, user, f"cycle.{outcome}", "agreement", ag.id, {"cycle": c.cycle_number})
    for uid in {ag.owner_id, ag.assigned_reviewer_id} - {None, user.id}:
        notify(db, uid, "renewal_deadline", f"{label}: {ag.title}", note.strip(), f"/agreements/{ag.id}")
    return c


def open_due_renewals(db: Session, today: date | None = None) -> int:
    """Scheduler: send contracts whose renewal decision is near back into review. Dates nobody has checked are not acted on;
    Legal is asked to check them instead, and the review starts once they are verified."""
    today = today or date.today()
    n = 0
    for ag in db.scalars(select(Agreement).where(Agreement.status == "approved", Agreement.is_archived.is_(False),
                                                 Agreement.expiry_date >= today)).unique().all():
        view = renewal_view(db, ag, cycles_of(db, ag), today)
        if view["state"] != "due" or view["already_reviewed"]:
            continue
        if ag.dates_verified:
            start_cycle(db, ag, None, "renewal", f"The contract ends on {ag.expiry_date.isoformat()}; decide by {view['decide_by']}.")
            n += 1
            continue
        for uid in {ag.assigned_reviewer_id, *(u.id for u in users_with_role(db, "Legal Admin"))} - {None}:
            notify(db, uid, "renewal_deadline", f"Check the dates: {ag.title}",
                   f"It appears to end on {ag.expiry_date.isoformat()}. Confirm the dates so the renewal review can start.",
                   f"/agreements/{ag.id}?tab=overview", dedupe_key=f"verify-dates:{ag.id}:{ag.expiry_date.isoformat()}")
    return n
