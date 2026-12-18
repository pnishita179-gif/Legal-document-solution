"""Notifications, calendar, reports, audit logs, settings, signed downloads, global search, system status."""
import hmac
import time
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai.runner import ai_mode
from app.core.config import settings
from app.core.database import get_db
from app.core.errors import BadRequest, NotFound
from app.document_processing.pdf import ocr_available
from app.models import (AIProcessingRun, Agreement, AuditLog, ClauseLibrary, ContractReminder, KnowledgeDocument, Notification, Obligation,
                        SystemSetting, User)
from app.schemas.requests import SettingIn
from app.schemas.serializers import agreement_out, iso, page
from app.security.auth import agreement_access_filter, get_agreement_for, get_current_user, require
from app.services.common import DEFAULT_SETTINGS, audit, get_setting
from app.services.processing import schedule_reminders
from app.services.reports import AGREEMENT_REPORTS, PORTFOLIO_REPORTS, build_agreement_report, build_portfolio_report, render_pdf, render_xlsx
from app.services.storage import get_storage, sign_download

router = APIRouter(tags=["operations"])


# ---------------------------------------------------------------- notifications
@router.get("/notifications")
def notifications(unread: bool = False, type: str = "", page_no: int = Query(1, alias="page", ge=1), page_size: int = Query(20, le=100),
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread:
        stmt = stmt.where(Notification.is_read.is_(False))
    if type:
        stmt = stmt.where(Notification.type.in_(type.split(",")))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).offset((page_no - 1) * page_size).limit(page_size)).all()
    unread_count = db.scalar(select(func.count()).where(Notification.user_id == user.id, Notification.is_read.is_(False)))
    out = page([{"id": str(n.id), "type": n.type, "title": n.title, "message": n.message, "link": n.link, "is_read": n.is_read,
                 "email_status": n.email_status, "created_at": iso(n.created_at)} for n in rows], total, page_no, page_size)
    out["unread_count"] = unread_count
    return out


@router.post("/notifications/{notification_id}/read")
def mark_read(notification_id: uuid.UUID, read: bool = True, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = db.get(Notification, notification_id)
    if not n or n.user_id != user.id:
        raise NotFound("Notification")
    n.is_read = read
    db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    for n in db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False))).all():
        n.is_read = True
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- calendar
@router.get("/calendar")
def calendar(start: date | None = None, end: date | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    start = start or date.today().replace(day=1)
    end = end or start + timedelta(days=120)
    stmt = select(Agreement).where(Agreement.is_archived.is_(False))
    acc = agreement_access_filter(user)
    if acc is not None:
        stmt = stmt.where(acc)
    events = []
    for a in db.scalars(stmt).unique().all():
        for kind, d in (("expiry", a.expiry_date), ("renewal", a.renewal_date), ("notice_deadline", a.termination_notice_deadline),
                        ("review_deadline", a.review_deadline), ("effective", a.effective_date)):
            if d and start <= d <= end:
                events.append({"date": d.isoformat(), "type": kind, "agreement_id": str(a.id), "title": a.title, "code": a.agreement_code,
                               "verified": a.dates_verified or kind == "review_deadline", "risk_level": a.risk_level,
                               "days_left": (d - date.today()).days})
    for o in db.scalars(select(Obligation).where(Obligation.status == "open", Obligation.due_date >= start, Obligation.due_date <= end,
                                                 Obligation.agreement_id.in_(stmt.with_only_columns(Agreement.id)))).unique().all():
        events.append({"date": o.due_date.isoformat(), "type": "obligation", "agreement_id": str(o.agreement_id), "title": o.title,
                       "code": o.agreement.agreement_code, "verified": True, "risk_level": None, "days_left": (o.due_date - date.today()).days})
    reminders = db.scalars(select(ContractReminder).where(ContractReminder.remind_on >= start, ContractReminder.remind_on <= end)).all()
    visible = {e["agreement_id"] for e in events} | ({str(a.id) for a in db.scalars(stmt).unique().all()})
    return {"events": sorted(events, key=lambda e: e["date"]),
            "reminders": [{"id": str(r.id), "agreement_id": str(r.agreement_id), "type": r.reminder_type, "target_date": iso(r.target_date),
                           "days_before": r.days_before, "remind_on": iso(r.remind_on), "status": r.status}
                          for r in reminders if str(r.agreement_id) in visible],
            "reminder_days": get_setting(db, "reminders.days_before")}


@router.post("/calendar/reminders/rebuild")
def rebuild_reminders(db: Session = Depends(get_db), user: User = Depends(require("settings.manage"))):
    n = 0
    for a in db.scalars(select(Agreement).where(Agreement.is_archived.is_(False))).all():
        schedule_reminders(db, a)
        n += 1
    db.commit()
    return {"ok": True, "agreements": n}


# ---------------------------------------------------------------- reports
@router.get("/reports")
def report_types(user: User = Depends(require("reports.read"))):
    return {"agreement": [{"key": k, "title": v} for k, v in AGREEMENT_REPORTS.items()],
            "portfolio": [{"key": k, "title": v} for k, v in PORTFOLIO_REPORTS.items()]}


@router.get("/reports/{kind}")
def report(kind: str, agreement_id: uuid.UUID | None = None, format: str = "json", days: int = 90, base_version_id: uuid.UUID | None = None,
           db: Session = Depends(get_db), user: User = Depends(require("reports.read"))):
    if kind in AGREEMENT_REPORTS:
        if not agreement_id:
            raise BadRequest("agreement_id is required for this report")
        ag = get_agreement_for(db, user, agreement_id)
        rep = build_agreement_report(db, ag, kind, base_version_id)
        name = f"{kind}-{ag.agreement_code}"
    elif kind in PORTFOLIO_REPORTS:
        rep = build_portfolio_report(db, user, kind, days)
        name = kind
    else:
        raise NotFound("Report type")
    if format == "json":
        return rep
    audit(db, user, "report.exported", "report", agreement_id, {"kind": kind, "format": format})
    db.commit()
    if format == "pdf":
        return Response(render_pdf(rep), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    if format == "xlsx":
        return Response(render_xlsx(rep), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
    raise BadRequest("format must be json, pdf or xlsx")


# ---------------------------------------------------------------- audit logs
@router.get("/audit-logs")
def audit_logs(action: str = "", entity_type: str = "", actor: str = "", date_from: date | None = None, date_to: date | None = None,
               page_no: int = Query(1, alias="page", ge=1), page_size: int = Query(50, le=200), db: Session = Depends(get_db),
               user: User = Depends(require("audit.read"))):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action}%"))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if actor:
        stmt = stmt.where(AuditLog.actor_name.ilike(f"%{actor}%"))
    if date_from:
        stmt = stmt.where(AuditLog.created_at >= date_from)
    if date_to:
        stmt = stmt.where(AuditLog.created_at < date_to + timedelta(days=1))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc()).offset((page_no - 1) * page_size).limit(page_size)).all()
    return page([{"id": str(l.id), "at": iso(l.created_at), "actor": l.actor_name, "action": l.action, "entity_type": l.entity_type,
                  "entity_id": l.entity_id, "details": l.details, "ip_address": l.ip_address} for l in rows], total, page_no, page_size)


@router.get("/ai-runs")
def ai_runs(page_no: int = Query(1, alias="page", ge=1), page_size: int = Query(50, le=200), db: Session = Depends(get_db),
            user: User = Depends(require("audit.read"))):
    total = db.scalar(select(func.count(AIProcessingRun.id)))
    rows = db.scalars(select(AIProcessingRun).order_by(AIProcessingRun.created_at.desc()).offset((page_no - 1) * page_size).limit(page_size)).all()
    return page([{"id": str(r.id), "at": iso(r.created_at), "service": r.service, "mode": r.mode, "model_id": r.model_id, "status": r.status,
                  "duration_ms": r.duration_ms, "attempts": r.attempts, "error": r.error} for r in rows], total, page_no, page_size)


# ---------------------------------------------------------------- settings
@router.get("/settings")
def get_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = {s.key: s for s in db.scalars(select(SystemSetting)).all()}
    from app.ai.prompts import TEMPLATES
    out = [{"key": k, "value": rows[k].value if k in rows else v, "description": d, "is_default": k not in rows}
           for k, (v, d) in DEFAULT_SETTINGS.items()]
    out += [{"key": f"prompt.{k}", "value": rows[f"prompt.{k}"].value if f"prompt.{k}" in rows else t, "description": f"Prompt template: {k}",
             "is_default": f"prompt.{k}" not in rows} for k, t in TEMPLATES.items()]
    return {"settings": out, "system": system_status()}


def system_status() -> dict:
    return {"ai_mode": ai_mode(), "watsonx_configured": settings.watsonx_configured, "watsonx_model": settings.WATSONX_MODEL_ID,
            "embedding_model": settings.WATSONX_EMBEDDING_MODEL_ID if settings.watsonx_configured else "local-feature-hash-384 (demo)",
            "search_backend": "Built into the database", "storage_backend": "Server disk (Docker volume)", "background_jobs": "Inside the API",
            "smtp_configured": bool(settings.SMTP_HOST), "ocr_available": ocr_available(),
            "max_upload_mb": settings.MAX_UPLOAD_MB, "environment": settings.ENVIRONMENT}


@router.get("/system/status")
def status(user: User = Depends(get_current_user)):
    return system_status()


@router.put("/settings/{key}")
def put_setting(key: str, body: SettingIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    is_prompt = key.startswith("prompt.")
    risk_key = key.startswith("risk.")
    perms = user.permission_codes
    if not (("settings.manage" in perms) or (risk_key and "risk_rules.manage" in perms) or (is_prompt and "risk_rules.manage" in perms)):
        raise HTTPException(403, "You do not have permission to change this setting")
    from app.ai.prompts import TEMPLATES
    if key not in DEFAULT_SETTINGS and not (is_prompt and key[7:] in TEMPLATES):
        raise NotFound("Setting")
    if is_prompt:
        if not isinstance(body.value, str):
            raise BadRequest("Prompt templates must be strings")
        import string
        fields = {f for _, f, _, _ in string.Formatter().parse(body.value) if f}
        expected = {f for _, f, _, _ in string.Formatter().parse(TEMPLATES[key[7:]]) if f}
        if fields - expected:
            raise BadRequest(f"Unknown placeholders: {', '.join(fields - expected)}")
    if key == "risk.thresholds" and not (isinstance(body.value, dict) and 0 < body.value.get("medium", 0) < body.value.get("high", 0) <= 100):
        raise BadRequest("Thresholds must satisfy 0 < medium < high <= 100")
    row = db.get(SystemSetting, key) or SystemSetting(key=key, description=DEFAULT_SETTINGS.get(key, (None, ""))[1])
    before = row.value
    row.value, row.updated_by = body.value, user.id
    db.add(row)
    audit(db, user, "settings.updated", "system_setting", key, {"changed": before != body.value})
    db.commit()
    return {"key": key, "value": row.value}


@router.delete("/settings/{key}")
def reset_setting(key: str, db: Session = Depends(get_db), user: User = Depends(require("settings.manage"))):
    row = db.get(SystemSetting, key)
    if row:
        db.delete(row)
        audit(db, user, "settings.reset", "system_setting", key)
        db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- signed local downloads
@router.get("/files/download")
def signed_download(key: str, exp: int, sig: str):
    if exp < time.time() or not hmac.compare_digest(sig, sign_download(key, exp)):
        raise HTTPException(403, "Download link has expired or is invalid")
    data = get_storage().get(key)
    name = key.rsplit("/", 1)[-1].split("-", 1)[-1]
    ct = "application/pdf" if name.lower().endswith(".pdf") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(data, media_type=ct, headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------------------------------------------------------------- global search
@router.get("/search")
def search(q: str = Query(min_length=2), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Agreement).where(or_(Agreement.title.ilike(f"%{q}%"), Agreement.agreement_code.ilike(f"%{q}%"), Agreement.counterparty.ilike(f"%{q}%")))
    acc = agreement_access_filter(user)
    if acc is not None:
        stmt = stmt.where(acc)
    ags = db.scalars(stmt.limit(8)).unique().all()
    clauses = db.scalars(select(ClauseLibrary).where(ClauseLibrary.is_latest.is_(True), or_(ClauseLibrary.title.ilike(f"%{q}%"),
                                                                                           ClauseLibrary.category.ilike(f"%{q}%"))).limit(5)).all()
    kb = db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.title.ilike(f"%{q}%"), KnowledgeDocument.access_level == "all").limit(5)).all()
    return {"agreements": [agreement_out(a) for a in ags],
            "clauses": [{"id": str(c.id), "title": c.title, "category": c.category} for c in clauses],
            "knowledge": [{"id": str(k.id), "title": k.title, "doc_type": k.doc_type} for k in kb]}
