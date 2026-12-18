import uuid
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import (Agreement, ApprovalRecord, AuditLog, CommentResolution, Department, Obligation, ResolutionHistory,
                        ReviewAssignment, User)
from app.schemas.serializers import agreement_out, iso, user_out
from app.security.auth import agreement_access_filter, get_current_user
from app.services.taxonomy import family_of
from app.workflows.engine import LABELS

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
REVIEW = {"assigned_for_legal_review", "under_review", "changes_requested", "re_analysis", "revised_version_uploaded"}


def _naive(d):
    return d.replace(tzinfo=None) if d and d.tzinfo else d


def _activity_target(entity_id: str | None, by_ag: dict, by_ver: dict) -> dict:
    """The contract an activity entry is about, so Home can show a readable line instead of an ID."""
    a = by_ver.get(entity_id or "")
    if a is None:
        try:
            a = by_ag.get(uuid.UUID(entity_id)) if entity_id else None
        except ValueError:
            a = None
    return {"agreement_id": str(a.id), "agreement_title": a.title} if a else {"agreement_id": None, "agreement_title": None}


def _ref(a: Agreement) -> dict:
    return {"agreement_id": str(a.id), "title": a.title, "counterparty": a.counterparty, "code": a.agreement_code}


def _focus(ags: list, pend: list, duties: list, today: date) -> list[dict]:
    """A short, ranked to-do list for Home: what needs a person now, most urgent first."""
    items = []
    for a in ags:
        if a.status == "awaiting_approval":
            items.append({"kind": "approve", "rank": 1, "detail": "Waiting for a final decision", "date": iso(a.updated_at), **_ref(a)})
        if a.status == "processing_failed":
            items.append({"kind": "failed", "rank": 2, "detail": "The file could not be read. Retry or upload again.", "date": iso(a.updated_at), **_ref(a)})
        if a.risk_level == "High" and a.status not in ("approved", "rejected"):
            items.append({"kind": "risk", "rank": 3, "detail": f"High risk, score {round(a.risk_score or 0)}", "score": a.risk_score, "date": None, **_ref(a)})
        if a.expiry_date and today <= a.expiry_date <= today + timedelta(days=30):
            items.append({"kind": "renew", "rank": 4, "detail": f"Expires in {(a.expiry_date - today).days} days", "date": iso(a.expiry_date), **_ref(a)})
    for p in pend:
        if p.due_date and p.due_date < today:
            items.append({"kind": "review", "rank": 5, "detail": f"Review overdue, assigned to {p.reviewer.full_name}", "date": iso(p.due_date),
                          "agreement_id": str(p.agreement_id), "title": p.agreement.title, "counterparty": p.agreement.counterparty, "code": p.agreement.agreement_code})
    for o in duties:
        if o.due_date < today:
            items.append({"kind": "obligation", "rank": 5, "detail": f"{o.title}{' (' + o.owner.full_name + ')' if o.owner else ''}",
                          "date": iso(o.due_date), **_ref(o.agreement)})
    items.sort(key=lambda i: (i["rank"], i["date"] or ""))
    return items[:12]


def _risk_matrix(ags: list) -> list[dict]:
    """Contracts per document family and risk level, for the heatmap."""
    m = defaultdict(lambda: {"High": 0, "Medium": 0, "Low": 0, "Not scored": 0})
    for a in ags:
        fam = a.document_family or family_of(a.agreement_type) or "Other"
        m[fam][a.risk_level or "Not scored"] += 1
    return [{"family": f, **c} for f, c in sorted(m.items(), key=lambda kv: -sum(kv[1].values()))]


def _deadlines(ags: list, pend: list, duties: list, today: date) -> list[dict]:
    """Dates from two weeks ago to 90 days ahead, for the timeline."""
    lo, hi = today - timedelta(days=14), today + timedelta(days=90)
    out = []
    for a in ags:
        for kind, d in (("expiry", a.expiry_date), ("notice", a.termination_notice_deadline), ("renewal", a.renewal_date)):
            if d and lo <= d <= hi:
                out.append({"kind": kind, "date": iso(d), "verified": bool(a.dates_verified), **_ref(a)})
    for p in pend:
        if p.due_date and lo <= p.due_date <= hi:
            out.append({"kind": "review", "date": iso(p.due_date), "verified": True, "agreement_id": str(p.agreement_id), "title": p.agreement.title,
                        "counterparty": p.agreement.counterparty, "code": p.agreement.agreement_code, "who": p.reviewer.full_name})
    for o in duties:
        if lo <= o.due_date <= hi:
            out.append({"kind": "obligation", "date": iso(o.due_date), "verified": True, **_ref(o.agreement), "title": o.title,
                        "who": o.owner.full_name if o.owner else None})
    out.sort(key=lambda x: x["date"])
    return out


@router.get("")
def dashboard(date_from: date | None = None, date_to: date | None = None, department_id: str = "", agreement_type: str = "",
              reviewer_id: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Agreement).where(Agreement.is_archived.is_(False))
    acc = agreement_access_filter(user)
    if acc is not None:
        stmt = stmt.where(acc)
    if department_id:
        stmt = stmt.where(Agreement.department_id == uuid.UUID(department_id))
    if agreement_type:
        stmt = stmt.where(Agreement.agreement_type == agreement_type)
    if reviewer_id:
        stmt = stmt.where(Agreement.assigned_reviewer_id == uuid.UUID(reviewer_id))
    ags = db.scalars(stmt).unique().all()
    if date_from:
        ags = [a for a in ags if _naive(a.created_at).date() >= date_from]
    if date_to:
        ags = [a for a in ags if _naive(a.created_at).date() <= date_to]
    ids = [a.id for a in ags]
    today = date.today()
    cur_versions = {a.current_version_id for a in ags if a.current_version_id}
    res = db.scalars(select(CommentResolution).where(CommentResolution.agreement_id.in_(ids))).all() if ids else []
    unresolved = sum(1 for r in res if r.evaluated_version_id in cur_versions and r.effective_status != "Addressed")
    # turnaround: upload -> approval
    approvals = db.scalars(select(ApprovalRecord).where(ApprovalRecord.agreement_id.in_(ids), ApprovalRecord.action == "approved")).all() if ids else []
    by_ag = {a.id: a for a in ags}
    turns = [(_naive(r.created_at) - _naive(by_ag[r.agreement_id].created_at)).total_seconds() / 86400 for r in approvals]
    kpis = {
        "total_agreements": len(ags),
        "pending_legal_reviews": sum(a.status in ("ai_review_completed", "assigned_for_legal_review") for a in ags),
        "under_review": sum(a.status in REVIEW for a in ags),
        "awaiting_approval": sum(a.status == "awaiting_approval" for a in ags),
        "approved": sum(a.status == "approved" for a in ags),
        "high_risk": sum(a.risk_level == "High" for a in ags),
        "unresolved_comments": unresolved,
        "expiring_soon": sum(1 for a in ags if a.expiry_date and today <= a.expiry_date <= today + timedelta(days=60)),
        "avg_turnaround_days": round(sum(turns) / len(turns), 1) if turns else None,
    }
    status_dist = Counter(a.status for a in ags)
    risk_dist = Counter(a.risk_level or "Not scored" for a in ags)
    months = [(today.replace(day=1) - timedelta(days=30 * i)).strftime("%Y-%m") for i in range(5, -1, -1)]
    up = Counter(_naive(a.created_at).strftime("%Y-%m") for a in ags)
    depts = {d.id: d.name for d in db.scalars(select(Department)).all()}
    dprog = defaultdict(lambda: {"pending": 0, "in_review": 0, "approved": 0, "other": 0})
    for a in ags:
        k = depts.get(a.department_id, "Unassigned")
        bucket = "approved" if a.status == "approved" else "in_review" if a.status in REVIEW | {"awaiting_approval"} else \
            "pending" if a.status in ("ai_review_completed", "uploaded", "processing") else "other"
        dprog[k][bucket] += 1
    hist = db.scalars(select(ResolutionHistory).where(ResolutionHistory.resolution_id.in_([r.id for r in res]))).all() if res else []
    trend = defaultdict(lambda: {"addressed": 0, "unresolved": 0, "reopened": 0})
    for h in hist:
        m = _naive(h.created_at).strftime("%Y-%m")
        key = "addressed" if h.status == "Addressed" else "reopened" if h.status == "Reopened" else "unresolved"
        trend[m][key] += 1
    expiring = sorted([a for a in ags if a.expiry_date and a.expiry_date >= today], key=lambda a: a.expiry_date)[:6]
    recent = sorted(ags, key=lambda a: a.created_at, reverse=True)[:6]
    pend = db.scalars(select(ReviewAssignment).where(ReviewAssignment.agreement_id.in_(ids), ReviewAssignment.status.in_(["pending", "in_progress"]))
                      .order_by(ReviewAssignment.due_date)).all() if ids else []
    duties = db.scalars(select(Obligation).where(Obligation.agreement_id.in_(ids), Obligation.status == "open",
                                                 Obligation.due_date.is_not(None))).unique().all() if ids else []
    by_ver = {str(a.current_version_id): a for a in ags if a.current_version_id}
    logs = db.scalars(select(AuditLog).where(AuditLog.entity_id.in_([str(i) for i in ids] + [str(v) for v in cur_versions]))
                      .where(AuditLog.action.notin_(["document.preview", "document.download"]))
                      .order_by(AuditLog.created_at.desc()).limit(12)).all() if ids else []
    return {
        "kpis": kpis,
        "status_distribution": [{"status": s, "label": LABELS.get(s, s), "count": c} for s, c in status_dist.most_common()],
        "risk_distribution": [{"level": k, "count": risk_dist.get(k, 0)} for k in ("High", "Medium", "Low", "Not scored")],
        "upload_trend": [{"month": m, "count": up.get(m, 0)} for m in months],
        "department_progress": [{"department": k, **v} for k, v in sorted(dprog.items())],
        "comment_resolution_trend": [{"month": m, **trend.get(m, {"addressed": 0, "unresolved": 0, "reopened": 0})} for m in months],
        "upcoming_expirations": [agreement_out(a, {"days_left": (a.expiry_date - today).days}) for a in expiring],
        "recent_agreements": [agreement_out(a) for a in recent],
        "pending_assignments": [{"id": str(p.id), "agreement_id": str(p.agreement_id), "agreement_title": p.agreement.title,
                                 "reviewer": user_out(p.reviewer), "role": p.role, "due_date": iso(p.due_date),
                                 "overdue": bool(p.due_date and p.due_date < today), "status": p.status} for p in pend[:8]],
        "activity": [{"at": iso(l.created_at), "actor": l.actor_name, "action": l.action, "entity_type": l.entity_type,
                      "entity_id": l.entity_id, **_activity_target(l.entity_id, by_ag, by_ver)} for l in logs],
        "focus": _focus(ags, pend, duties, today),
        "risk_matrix": _risk_matrix(ags),
        "deadlines": _deadlines(ags, pend, duties, today),
        "generated_at": datetime.now().isoformat(),
    }
