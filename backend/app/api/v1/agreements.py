import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from app.ai import services as ai
from app.core.config import settings
from app.core.database import get_db
from app.core.errors import BadRequest, Forbidden, NotFound
from app.models import (AISummary, Agreement, AgreementVersion, ApprovalRecord, AuditLog, ChecklistItem, ChecklistResult,
                        CommentReply, CommentResolution, CommentThread, DocumentClause, DocumentProcessingJob, DocumentSection,
                        ContractRequest, ExtractedMetadata, Objection, Obligation, ReviewAssignment, RiskFinding, TemplateDeviation,
                        TrackedChange, User, WordComment)
from app.schemas.requests import (AgreementUpdate, BulkIn, CommentIn, ManualRiskIn, MetadataVerifyIn, ReplyIn, RiskActionIn,
                                  SummaryRegenerateIn)
from app.schemas.serializers import agreement_out, comment_out, iso, job_out, page, risk_out, user_out, version_out
from app.security.auth import agreement_access_filter, get_agreement_for, get_current_user, require
from app.services import lifecycle, review_engines as engines
from app.services.common import audit, notify
from app.services.obligations import can_manage
from app.services.processing import create_upload, schedule_reminders
from app.services.storage import get_storage
from app.services.taxonomy import family_of
from app.services.jobs import enqueue_job
from app.workflows.engine import approval_blockers, assign_reviewer

router = APIRouter(tags=["agreements"])
SORTS = {"title": Agreement.title, "agreement_code": Agreement.agreement_code, "agreement_type": Agreement.agreement_type,
         "counterparty": Agreement.counterparty, "status": Agreement.status, "risk_score": Agreement.risk_score,
         "effective_date": Agreement.effective_date, "expiry_date": Agreement.expiry_date, "updated_at": Agreement.updated_at,
         "created_at": Agreement.created_at}


def version_for(db: Session, user: User, version_id) -> tuple[AgreementVersion, Agreement]:
    v = db.get(AgreementVersion, version_id)
    if not v:
        raise NotFound("Document version")
    return v, get_agreement_for(db, user, v.agreement_id)


# ---------------------------------------------------------------- repository
@router.get("/agreements")
def list_agreements(q: str = "", status: str = "", risk_level: str = "", agreement_type: str = "", department_id: str = "",
                    document_family: str = "", brand: str = "", therapy_area: str = "", plant: str = "", counterparty_role: str = "",
                    reviewer_id: str = "", archived: bool = False, expiring_within: int | None = None, mine: bool = False,
                    sort: str = "updated_at", order: str = "desc", page_no: int = Query(1, alias="page", ge=1),
                    page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Agreement).where(Agreement.is_archived.is_(archived))
    acc = agreement_access_filter(user)
    if acc is not None:
        stmt = stmt.where(acc)
    if q:
        stmt = stmt.where(or_(Agreement.title.ilike(f"%{q}%"), Agreement.agreement_code.ilike(f"%{q}%"),
                              Agreement.counterparty.ilike(f"%{q}%"), cast(Agreement.brands, String).ilike(f"%{q}%"),
                              Agreement.molecule.ilike(f"%{q}%")))
    if brand:  # brands are a JSON list of names; match the quoted name so "Dilo" does not match "Dilo-BM"
        stmt = stmt.where(cast(Agreement.brands, String).ilike(f'%"{brand}"%'))
    for col, val in ((Agreement.status, status), (Agreement.risk_level, risk_level), (Agreement.agreement_type, agreement_type),
                     (Agreement.document_family, document_family), (Agreement.therapy_area, therapy_area), (Agreement.plant, plant),
                     (Agreement.counterparty_role, counterparty_role)):
        if val:
            stmt = stmt.where(col.in_(val.split(",")))
    if department_id:
        stmt = stmt.where(Agreement.department_id == uuid.UUID(department_id))
    if reviewer_id:
        stmt = stmt.where(Agreement.assigned_reviewer_id == uuid.UUID(reviewer_id))
    if mine:
        stmt = stmt.where(or_(Agreement.owner_id == user.id, Agreement.assigned_reviewer_id == user.id))
    if expiring_within is not None:
        stmt = stmt.where(Agreement.expiry_date.is_not(None), Agreement.expiry_date <= date.today() + timedelta(days=expiring_within),
                          Agreement.expiry_date >= date.today())
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    col = SORTS.get(sort, Agreement.updated_at)
    stmt = stmt.order_by(col.desc().nullslast() if order == "desc" else col.asc().nullslast())
    rows = db.scalars(stmt.offset((page_no - 1) * page_size).limit(page_size)).unique().all()
    ids = [a.id for a in rows]
    open_comments = dict(db.execute(select(CommentResolution.agreement_id, func.count()).where(
        CommentResolution.agreement_id.in_(ids), CommentResolution.ai_status != "Addressed",
        CommentResolution.human_status.is_(None)).group_by(CommentResolution.agreement_id)).all()) if ids else {}
    return page([agreement_out(a, {"open_comments": open_comments.get(a.id, 0)}) for a in rows], total, page_no, page_size)


@router.get("/agreements/{agreement_id}")
def get_agreement(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    versions = sorted(ag.versions, key=lambda v: v.version_number)
    cv = ag.current_version_id
    counts = {
        "risks": db.scalar(select(func.count()).where(RiskFinding.version_id == cv)) if cv else 0,
        "high_risks": db.scalar(select(func.count()).where(RiskFinding.version_id == cv, RiskFinding.severity == "High",
                                                           RiskFinding.review_status != "dismissed")) if cv else 0,
        "comments": db.scalar(select(func.count()).where(WordComment.version_id == cv)) if cv else 0,
        "tracked_changes": db.scalar(select(func.count()).where(TrackedChange.version_id == cv)) if cv else 0,
        "unresolved_comments": db.scalar(select(func.count()).where(CommentResolution.evaluated_version_id == cv,
                                                                    CommentResolution.ai_status != "Addressed",
                                                                    or_(CommentResolution.human_status.is_(None),
                                                                        CommentResolution.human_status != "Addressed"))) if cv else 0,
        "open_objections": db.scalar(select(func.count()).where(Objection.agreement_id == ag.id, Objection.status == "open")),
        "open_obligations": db.scalar(select(func.count()).where(Obligation.agreement_id == ag.id, Obligation.status.in_(["open", "suggested"]))),
    }
    cycles = lifecycle.cycles_of(db, ag)
    current = next((c for c in cycles if c.status == "open"), None)
    job = db.scalar(select(DocumentProcessingJob).where(DocumentProcessingJob.version_id == cv)
                    .order_by(DocumentProcessingJob.created_at.desc()).limit(1)) if cv else None
    assignments = db.scalars(select(ReviewAssignment).where(ReviewAssignment.agreement_id == ag.id)
                             .order_by(ReviewAssignment.created_at.desc())).all()
    perms = user.permission_codes
    req = db.scalar(select(ContractRequest).where(ContractRequest.agreement_id == ag.id).limit(1))
    return agreement_out(ag, {
        "versions": [version_out(v) for v in versions], "counts": counts, "latest_job": job_out(job) if job else None,
        "request": {"id": str(req.id), "request_code": req.request_code, "purpose": req.purpose, "contract_value": req.contract_value,
                    "currency": req.currency, "jurisdiction": req.jurisdiction, "required_by": iso(req.required_by),
                    "requester": req.requester.full_name if req.requester else None} if req else None,
        "blockers": approval_blockers(db, ag),
        "cycle": lifecycle.cycle_out(current, {v.id: v.version_number for v in versions}),
        "renewal": lifecycle.renewal_view(db, ag, cycles) if ag.status == "approved" or current else None,
        "assignments": [{"id": str(a.id), "reviewer": user_out(a.reviewer), "role": a.role, "status": a.status,
                         "due_date": iso(a.due_date), "escalated": a.escalated, "notes": a.notes, "created_at": iso(a.created_at)}
                        for a in assignments],
        "capabilities": {"edit": "agreements.update" in perms or ag.owner_id == user.id, "archive": "agreements.archive" in perms,
                         "delete": "agreements.delete" in perms, "verify": "reviews.verify" in perms,
                         "override": "resolutions.override" in perms, "assign": "workflow.assign" in perms,
                         "transition": "workflow.transition" in perms, "decide": "approvals.decide" in perms,
                         "comment": "reviews.comment" in perms, "upload": "agreements.create" in perms, "reanalyze": "ai.run" in perms,
                         "obligations": can_manage(user, ag)},
    })


@router.patch("/agreements/{agreement_id}")
def update_agreement(agreement_id: uuid.UUID, body: AgreementUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    if "agreements.update" not in user.permission_codes and ag.owner_id != user.id:
        raise Forbidden()
    ch = body.model_dump(exclude_unset=True)
    if "brands" in ch:
        ch["brands"] = list(dict.fromkeys(b.strip() for b in ch["brands"] or [] if b.strip()))
    for k, v in ch.items():
        setattr(ag, k, v)
    if "agreement_type" in ch:
        ag.document_family = family_of(ag.agreement_type)
    if {"expiry_date", "renewal_date", "notice_period_days", "dates_verified"} & set(ch):
        if ag.expiry_date and ag.notice_period_days:
            ag.termination_notice_deadline = ag.expiry_date - timedelta(days=ag.notice_period_days)
        schedule_reminders(db, ag)
    audit(db, user, "agreement.updated", "agreement", ag.id, {"fields": sorted(ch)})
    db.commit()
    return agreement_out(ag)


def _archive(db, user, ag, value: bool):
    if "agreements.archive" not in user.permission_codes:
        raise Forbidden()
    ag.is_archived = value
    audit(db, user, "agreement.archived" if value else "agreement.unarchived", "agreement", ag.id)


@router.post("/agreements/{agreement_id}/archive")
def archive(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    _archive(db, user, ag, True)
    db.commit()
    return agreement_out(ag)


@router.post("/agreements/{agreement_id}/unarchive")
def unarchive(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    _archive(db, user, ag, False)
    db.commit()
    return agreement_out(ag)


def _delete(db: Session, user: User, ag: Agreement):
    if "agreements.delete" not in user.permission_codes:
        raise Forbidden("Only administrators can permanently delete agreements")
    keys = [v.file.storage_key for v in ag.versions]
    audit(db, user, "agreement.deleted", "agreement", ag.id, {"code": ag.agreement_code, "versions": len(keys)})
    ag.current_version_id = None
    db.flush()
    db.delete(ag)
    db.flush()
    for k in keys:
        try:
            get_storage().delete(k)
        except OSError:
            pass


@router.delete("/agreements/{agreement_id}")
def delete_agreement(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    _delete(db, user, ag)
    db.commit()
    return {"ok": True}


@router.post("/agreements/bulk")
def bulk(body: BulkIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    done = 0
    for aid in body.ids:
        ag = get_agreement_for(db, user, aid)
        if body.action in ("archive", "unarchive"):
            _archive(db, user, ag, body.action == "archive")
        elif body.action == "delete":
            _delete(db, user, ag)
        elif body.action == "assign":
            if "workflow.assign" not in user.permission_codes:
                raise Forbidden()
            reviewer = db.get(User, body.reviewer_id) if body.reviewer_id else None
            if not reviewer:
                raise BadRequest("reviewer_id is required")
            assign_reviewer(db, ag, user, reviewer, "Legal Reviewer", None)
        done += 1
    db.commit()
    return {"ok": True, "processed": done}


@router.get("/agreements/{agreement_id}/versions")
def versions(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    return [version_out(v) for v in sorted(ag.versions, key=lambda v: v.version_number)]


@router.get("/agreements/{agreement_id}/versions/{version_id}/download")
def download(agreement_id: uuid.UUID, version_id: uuid.UUID, request: Request, db: Session = Depends(get_db),
             user: User = Depends(require("documents.download"))):
    ag = get_agreement_for(db, user, agreement_id)
    v = db.get(AgreementVersion, version_id)
    if not v or v.agreement_id != ag.id:
        raise NotFound("Version")
    url = get_storage().presigned_url(v.file.storage_key, v.file.original_filename)
    audit(db, user, "document.download", "agreement_version", v.id, {"agreement_id": str(ag.id)},
          request.client.host if request.client else None)
    db.commit()
    return {"url": url, "expires_in": settings.DOWNLOAD_URL_SECONDS, "filename": v.file.original_filename}


@router.get("/agreements/{agreement_id}/activity")
def activity(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    ids = [str(ag.id)] + [str(v.id) for v in ag.versions]
    logs = db.scalars(select(AuditLog).where(AuditLog.entity_id.in_(ids)).order_by(AuditLog.created_at.desc()).limit(200)).all()
    recs = db.scalars(select(ApprovalRecord).where(ApprovalRecord.agreement_id == ag.id).order_by(ApprovalRecord.created_at.desc())).all()
    items = [{"kind": "audit", "at": iso(l.created_at), "actor": l.actor_name, "action": l.action, "details": l.details} for l in logs]
    items += [{"kind": "workflow", "at": iso(r.created_at), "actor": r.actor_name, "action": r.action,
               "details": {"from": r.from_status, "to": r.to_status, "comment": r.comment}} for r in recs]
    return sorted(items, key=lambda x: x["at"] or "", reverse=True)


@router.get("/agreements/{agreement_id}/approvals")
def approvals(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    recs = db.scalars(select(ApprovalRecord).where(ApprovalRecord.agreement_id == ag.id).order_by(ApprovalRecord.created_at)).all()
    vn = {v.id: v.version_number for v in ag.versions}
    return [{"id": str(r.id), "at": iso(r.created_at), "actor": r.actor_name, "action": r.action, "from_status": r.from_status,
             "to_status": r.to_status, "comment": r.comment, "warnings": r.warnings, "is_system": r.is_system,
             "version": vn.get(r.version_id)} for r in recs]


# ---------------------------------------------------------------- upload & processing
@router.post("/documents/upload", status_code=201)
async def upload(request: Request, files: list[UploadFile] = File(...), title: str = Form(""), agreement_type: str = Form("Other"),
                 department_id: str = Form(""), counterparty: str = Form(""), assigned_reviewer_id: str = Form(""),
                 review_deadline: str = Form(""), description: str = Form(""), tags: str = Form(""),
                 agreement_id: str = Form(""), change_note: str = Form(""), brands: str = Form(""), molecule: str = Form(""),
                 therapy_area: str = Form(""), plant: str = Form(""), counterparty_role: str = Form(""),
                 is_signed_copy: bool = Form(False), request_id: str = Form(""),
                 db: Session = Depends(get_db), user: User = Depends(require("agreements.create"))):
    if not files:
        raise BadRequest("Select at least one file")
    if (agreement_id or request_id) and len(files) > 1:
        raise BadRequest("Upload one file per revised version or contract request")
    if request_id and not agreement_id:
        from app.api.v1.requests import linkable_request
        linkable_request(db, user, request_id)
    existing = get_agreement_for(db, user, uuid.UUID(agreement_id)) if agreement_id else None
    reviewer = None
    if assigned_reviewer_id:
        reviewer = db.get(User, uuid.UUID(assigned_reviewer_id))
        if not reviewer:
            raise BadRequest("Assigned reviewer not found")
    deadline = date.fromisoformat(review_deadline) if review_deadline else None
    results = []
    for f in files:
        data = await f.read(settings.max_upload_bytes + 1)
        meta = {"title": (title if len(files) == 1 else "") or f.filename.rsplit(".", 1)[0], "agreement_type": agreement_type,
                "department_id": uuid.UUID(department_id) if department_id else None, "counterparty": counterparty,
                "assigned_reviewer_id": reviewer.id if reviewer else None, "review_deadline": deadline, "description": description,
                "tags": [t.strip() for t in tags.split(",") if t.strip()], "change_note": change_note,
                "brands": list(dict.fromkeys(b.strip() for b in brands.split(",") if b.strip())), "molecule": molecule.strip(),
                "therapy_area": therapy_area, "plant": plant, "counterparty_role": counterparty_role,
                "is_signed_copy": is_signed_copy}
        ag, v, job = create_upload(db, user, data=data, filename=f.filename or "document", meta=meta, agreement=existing)
        if reviewer and not existing:
            assign_reviewer(db, ag, user, reviewer, "Legal Reviewer", deadline)
        if request_id and not existing:
            from app.api.v1.requests import link_upload
            link_upload(db, user, request_id, ag)
        db.commit()
        enqueue_job(db, job)
        results.append({"agreement": agreement_out(ag), "version": version_out(v), "job": job_out(job)})
    return {"items": results}


@router.get("/processing/jobs")
def jobs(status: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(DocumentProcessingJob, AgreementVersion, Agreement).join(AgreementVersion, AgreementVersion.id == DocumentProcessingJob.version_id) \
        .join(Agreement, Agreement.id == AgreementVersion.agreement_id)
    acc = agreement_access_filter(user)
    if acc is not None:
        stmt = stmt.where(acc)
    if status:
        stmt = stmt.where(DocumentProcessingJob.status.in_(status.split(",")))
    rows = db.execute(stmt.order_by(DocumentProcessingJob.created_at.desc()).limit(100)).all()
    return [{**job_out(j), "agreement_id": str(a.id), "agreement_title": a.title, "version_number": v.version_number,
             "file_name": v.file.original_filename} for j, v, a in rows]


@router.get("/processing/jobs/{job_id}")
def job(job_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    j = db.get(DocumentProcessingJob, job_id)
    if not j or not j.version_id:
        raise NotFound("Job")
    v, ag = version_for(db, user, j.version_id)
    return {**job_out(j), "agreement_id": str(ag.id), "agreement_title": ag.title, "version_number": v.version_number}


@router.post("/processing/jobs/{job_id}/retry")
def retry(job_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    j = db.get(DocumentProcessingJob, job_id)
    if not j or not j.version_id:
        raise NotFound("Job")
    v, ag = version_for(db, user, j.version_id)
    if j.status != "failed":
        raise BadRequest("Only failed jobs can be retried")
    if ag.owner_id != user.id and "ai.run" not in user.permission_codes:
        raise Forbidden()
    j.stage_log = list(j.stage_log or []) + [{"stage": "retry_requested", "at": datetime.now(timezone.utc).isoformat()}]
    audit(db, user, "processing.retry", "agreement_version", v.id)
    enqueue_job(db, j)
    return job_out(j)


@router.post("/documents/{version_id}/reanalyze")
def reanalyze(version_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("ai.run"))):
    v, ag = version_for(db, user, version_id)
    j = DocumentProcessingJob(version_id=v.id, status="queued", stage="queued", created_by=user.id, job_type="reanalysis",
                              stage_log=[{"stage": "reanalysis_requested", "at": datetime.now(timezone.utc).isoformat()}])
    db.add(j)
    audit(db, user, "ai.reanalysis_requested", "agreement_version", v.id)
    db.commit()
    enqueue_job(db, j)
    return job_out(j)


# ---------------------------------------------------------------- document content
@router.get("/documents/{version_id}/content")
def content(version_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v, ag = version_for(db, user, version_id)
    sections = db.scalars(select(DocumentSection).where(DocumentSection.version_id == v.id).order_by(DocumentSection.order_index)).all()
    clauses = db.scalars(select(DocumentClause).where(DocumentClause.version_id == v.id).order_by(DocumentClause.order_index)).all()
    para_clause = {pid: c.clause_ref for c in clauses for pid in (c.paragraph_ids or [])}
    risks = db.scalars(select(RiskFinding).where(RiskFinding.version_id == v.id)).all()
    comments = db.scalars(select(WordComment).where(WordComment.version_id == v.id, WordComment.parent_id.is_(None))).all()
    return {"version": version_out(v), "agreement_id": str(ag.id), "content": v.content, "paragraph_clause": para_clause,
            "sections": [{"heading": s.heading, "level": s.level, "anchor_id": s.anchor_id, "page": s.page_number} for s in sections],
            "clauses": [{"id": str(c.id), "clause_ref": c.clause_ref, "title": c.title, "category": c.category,
                         "paragraph_ids": c.paragraph_ids, "page": c.page_number} for c in clauses],
            "risk_anchors": [{"id": str(f.id), "severity": f.severity, "title": f.title, "paragraph_ids": (f.source_ref or {}).get("paragraph_ids", []),
                              "clause_text": f.clause_text} for f in risks if (f.source_ref or {}).get("paragraph_ids")],
            "comment_anchors": [{"id": str(c.id), "author": c.author, "paragraph_ids": c.paragraph_ids, "word_comment_id": c.word_comment_id,
                                 "referenced_text": c.referenced_text} for c in comments],
            "download_available": "documents.download" in user.permission_codes}


@router.get("/documents/{version_id}/file")
def file_inline(version_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("documents.download"))):
    """Streams the original (unmodified) file for in-browser PDF preview."""
    v, ag = version_for(db, user, version_id)
    data = get_storage().get(v.file.storage_key)
    audit(db, user, "document.preview", "agreement_version", v.id)
    db.commit()
    return Response(data, media_type=v.file.content_type, headers={"Content-Disposition": f'inline; filename="{v.file.original_filename}"',
                                                                   "Cache-Control": "private, max-age=60"})


@router.get("/documents/{version_id}/clauses")
def clauses(version_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v, _ = version_for(db, user, version_id)
    rows = db.scalars(select(DocumentClause).where(DocumentClause.version_id == v.id).order_by(DocumentClause.order_index)).all()
    return [{"id": str(c.id), "clause_ref": c.clause_ref, "title": c.title, "category": c.category, "text": c.text,
             "original_text": c.original_text, "paragraph_ids": c.paragraph_ids, "page": c.page_number} for c in rows]


@router.get("/documents/{version_id}/metadata")
def metadata(version_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v, _ = version_for(db, user, version_id)
    rows = db.scalars(select(ExtractedMetadata).where(ExtractedMetadata.version_id == v.id)).all()
    order = {n: i for i, n in enumerate(ai.META_FIELDS)}
    return [{"id": str(m.id), "field_name": m.field_name, "value": m.value, "normalized_value": m.normalized_value,
             "source_text": m.source_text, "section_ref": m.section_ref, "page_number": m.page_number, "confidence": m.confidence,
             "verification_status": m.verification_status, "extraction_mode": m.extraction_mode, "version": v.version_number}
            for m in sorted(rows, key=lambda m: order.get(m.field_name, 99))]


@router.patch("/documents/{version_id}/metadata/{field_name}")
def verify_metadata(version_id: uuid.UUID, field_name: str, body: MetadataVerifyIn, db: Session = Depends(get_db),
                    user: User = Depends(require("reviews.verify"))):
    v, ag = version_for(db, user, version_id)
    m = db.scalar(select(ExtractedMetadata).where(ExtractedMetadata.version_id == v.id, ExtractedMetadata.field_name == field_name))
    if not m:
        raise NotFound("Metadata field")
    before = m.value
    if body.status == "corrected":
        m.value = body.value
    m.verification_status, m.verified_by = body.status, user.id
    if field_name in ("effective_date", "expiry_date") and body.status in ("verified", "corrected") and m.value:
        try:
            setattr(ag, field_name, date.fromisoformat(m.value))
        except ValueError:
            raise BadRequest("Dates must use YYYY-MM-DD")
        others = db.scalars(select(ExtractedMetadata).where(ExtractedMetadata.version_id == v.id,
                                                            ExtractedMetadata.field_name.in_(["effective_date", "expiry_date"]))).all()
        if all(o.verification_status in ("verified", "corrected") or not o.value for o in others):
            ag.dates_verified = True
        schedule_reminders(db, ag)
    audit(db, user, "metadata.verified", "agreement_version", v.id, {"field": field_name, "status": body.status, "changed": before != m.value})
    db.commit()
    return {"field_name": m.field_name, "value": m.value, "verification_status": m.verification_status}


@router.get("/documents/{version_id}/summary")
def summary(version_id: uuid.UUID, summary_type: str = "detailed", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v, _ = version_for(db, user, version_id)
    s = db.scalar(select(AISummary).where(AISummary.version_id == v.id, AISummary.summary_type == summary_type,
                                          AISummary.is_current.is_(True)).order_by(AISummary.created_at.desc()))
    if not s:
        return {"available": False}
    return {"available": True, "summary_type": s.summary_type, "content": s.content, "mode": s.mode, "generated_at": iso(s.created_at),
            "version": v.version_number}


def _summary_inputs(db, v):
    clauses = db.scalars(select(DocumentClause).where(DocumentClause.version_id == v.id).order_by(DocumentClause.order_index)).all()
    md = db.scalars(select(ExtractedMetadata).where(ExtractedMetadata.version_id == v.id)).all()
    risks = db.scalars(select(RiskFinding).where(RiskFinding.version_id == v.id, RiskFinding.review_status != "dismissed")).all()
    ck = db.execute(select(ChecklistResult, ChecklistItem).join(ChecklistItem).where(ChecklistResult.version_id == v.id)).all()
    return ([{"clause_ref": c.clause_ref, "title": c.title, "category": c.category, "text": c.text} for c in clauses],
            [{"field_name": m.field_name, "value": m.value} for m in md], [{"title": r.title, "severity": r.severity} for r in risks],
            [{"title": i.title, "status": r.status} for r, i in ck])


@router.post("/documents/{version_id}/summary/regenerate")
def regenerate_summary(version_id: uuid.UUID, body: SummaryRegenerateIn, db: Session = Depends(get_db), user: User = Depends(require("ai.run"))):
    v, _ = version_for(db, user, version_id)
    cl, md, rk, ck = _summary_inputs(db, v)
    s = ai.summarize(db, clauses=cl, full_text=v.plain_text or "", metadata=md, risks=rk, checklist=ck, length=body.summary_type, version_id=v.id)
    for old in db.scalars(select(AISummary).where(AISummary.version_id == v.id, AISummary.summary_type == body.summary_type)).all():
        old.is_current = False
    row = AISummary(version_id=v.id, summary_type=body.summary_type, content=s.data.model_dump(), mode=s.mode, ai_run_id=s.run_id)
    db.add(row)
    audit(db, user, "ai.summary_regenerated", "agreement_version", v.id, {"mode": s.mode})
    db.commit()
    return {"available": True, "summary_type": row.summary_type, "content": row.content, "mode": row.mode, "generated_at": iso(row.created_at)}


@router.get("/documents/{version_id}/checklist")
def checklist(version_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v, _ = version_for(db, user, version_id)
    rows = db.execute(select(ChecklistResult, ChecklistItem).join(ChecklistItem, ChecklistItem.id == ChecklistResult.item_id)
                      .where(ChecklistResult.version_id == v.id).order_by(ChecklistItem.order_index)).all()
    from app.models import ClauseLibrary
    out = []
    for r, i in rows:
        lib = db.get(ClauseLibrary, r.recommended_clause_id) if r.recommended_clause_id else None
        c = db.get(DocumentClause, r.clause_id) if r.clause_id else None
        out.append({"id": str(r.id), "item": i.title, "category": i.clause_category, "is_mandatory": i.is_mandatory, "status": r.status,
                    "explanation": r.explanation, "evidence": r.evidence, "recommendation": r.recommendation,
                    "clause_ref": c.clause_ref if c else None, "paragraph_ids": c.paragraph_ids if c else [],
                    "recommended_clause": {"id": str(lib.id), "title": lib.title, "text": lib.clause_text} if lib else None})
    return out


# ---------------------------------------------------------------- risks
@router.get("/documents/{version_id}/risks")
def risks(version_id: uuid.UUID, severity: str = "", status: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v, ag = version_for(db, user, version_id)
    stmt = select(RiskFinding).where(RiskFinding.version_id == v.id)
    if severity:
        stmt = stmt.where(RiskFinding.severity.in_(severity.split(",")))
    if status:
        stmt = stmt.where(RiskFinding.review_status.in_(status.split(",")))
    order = {"High": 0, "Medium": 1, "Low": 2}
    rows = sorted(db.scalars(stmt).all(), key=lambda f: (order[f.severity], f.title))
    return {"score": v.risk_score, "level": ag.risk_level if v.id == ag.current_version_id else None, "breakdown": v.risk_breakdown or [],
            "findings": [risk_out(f) for f in rows], "disclaimer": "AI- and rule-generated risks are proposals for legal review, not legal conclusions."}


@router.post("/documents/{version_id}/risks", status_code=201)
def add_risk(version_id: uuid.UUID, body: ManualRiskIn, db: Session = Depends(get_db), user: User = Depends(require("reviews.verify"))):
    v, ag = version_for(db, user, version_id)
    c = db.scalar(select(DocumentClause).where(DocumentClause.version_id == v.id, DocumentClause.clause_ref == body.clause_ref)) if body.clause_ref else None
    f = RiskFinding(version_id=v.id, agreement_id=ag.id, title=body.title, category=body.category, severity=body.severity,
                    reason=body.reason, recommended_action=body.recommended_action, origin="manual", weight=15,
                    clause_text=c.text[:500] if c else None, clause_id=c.id if c else None, review_status="accepted",
                    source_ref={"clause_ref": c.clause_ref, "paragraph_ids": c.paragraph_ids} if c else {}, reviewer_id=user.id)
    db.add(f)
    db.flush()
    _rescore(db, v, ag)
    audit(db, user, "risk.manual_added", "risk_finding", f.id, {"severity": body.severity})
    db.commit()
    return risk_out(f)


def _rescore(db, v, ag):
    fs = db.scalars(select(RiskFinding).where(RiskFinding.version_id == v.id)).all()
    score, level, breakdown = engines.compute_score(db, fs)
    v.risk_score, v.risk_breakdown = score, breakdown
    if ag.current_version_id == v.id:
        ag.risk_score, ag.risk_level = score, level


@router.patch("/risks/{risk_id}")
def risk_action(risk_id: uuid.UUID, body: RiskActionIn, db: Session = Depends(get_db), user: User = Depends(require("reviews.verify"))):
    f = db.get(RiskFinding, risk_id)
    if not f:
        raise NotFound("Risk finding")
    v, ag = version_for(db, user, f.version_id)
    if body.action in ("dismiss", "modify") and not body.note.strip():
        raise BadRequest("A note is required to dismiss or modify a finding")
    before = (f.review_status, f.severity)
    f.review_status = {"accept": "accepted", "dismiss": "dismissed", "modify": "modified", "escalate": "escalated", "reopen": "open"}[body.action]
    f.reviewer_note, f.reviewer_id = body.note or f.reviewer_note, user.id
    if body.action == "modify":
        if body.severity:
            f.severity = body.severity
        if body.recommended_action:
            f.recommended_action = body.recommended_action
    if body.action == "escalate":
        from app.services.common import users_with_role
        for adm in users_with_role(db, "Legal Admin"):
            notify(db, adm.id, "high_risk", f"Risk escalated: {f.title}", body.note or ag.title, f"/agreements/{ag.id}?tab=risks")
    _rescore(db, v, ag)
    audit(db, user, f"risk.{body.action}", "risk_finding", f.id, {"before": before, "after": (f.review_status, f.severity)})
    db.commit()
    return risk_out(f)


# ---------------------------------------------------------------- comments
@router.get("/documents/{version_id}/comments")
def comments(version_id: uuid.UUID, reviewer: str = "", q: str = "", word_status: str = "", all_versions: bool = False,
             db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v, ag = version_for(db, user, version_id)
    vn = {x.id: x.version_number for x in ag.versions}
    stmt = select(WordComment).where(WordComment.agreement_id == ag.id) if all_versions else select(WordComment).where(WordComment.version_id == v.id)
    rows = db.scalars(stmt.order_by(WordComment.commented_at.nullslast(), WordComment.created_at)).all()
    roots = [c for c in rows if c.parent_id is None]
    if reviewer:
        roots = [c for c in roots if c.author == reviewer or any(r.author == reviewer for r in c.replies)]
    if q:
        roots = [c for c in roots if q.lower() in (c.text + (c.referenced_text or "")).lower()]
    if word_status:
        roots = [c for c in roots if {True: "resolved", False: "open", None: "unknown"}[c.word_done] == word_status]
    threads = {t.root_comment_id: t for t in db.scalars(select(CommentThread).where(CommentThread.root_comment_id.in_([c.id for c in roots]))).all()} if roots else {}
    tracked = {o.comment_id: o for o in db.scalars(select(Objection).where(Objection.agreement_id == ag.id,
                                                                           Objection.comment_id.is_not(None))).unique().all()}
    can_object, legal = "reviews.comment" in user.permission_codes, "reviews.verify" in user.permission_codes
    out = []
    for c in roots:
        t = threads.get(c.id)
        item = comment_out(c, vn.get(c.version_id))
        o = tracked.get(c.id) or tracked.get(c.carried_from_id)
        item["objection"] = {"id": str(o.id), "status": o.status} if o else None
        item["can_mark_objection"] = o is None and can_object and (legal or c.author_user_id == user.id)
        item["replies"] = [comment_out(r, vn.get(r.version_id)) for r in c.replies]
        item["app_replies"] = [{"id": str(r.id), "author": r.author_name, "text": r.text, "created_at": iso(r.created_at)}
                               for r in (t.replies if t else []) if r.source == "app"]
        item["thread_id"] = str(t.id) if t else None
        out.append(item)
    reviewers = sorted({c.author for c in rows})
    return {"items": out, "reviewers": reviewers, "total": len(out)}


@router.post("/documents/{version_id}/comments", status_code=201)
def add_comment(version_id: uuid.UUID, body: CommentIn, db: Session = Depends(get_db), user: User = Depends(require("reviews.comment"))):
    v, ag = version_for(db, user, version_id)
    if body.is_objection and v.id != ag.current_version_id:
        raise BadRequest("Raise objections on the current version")
    clause = None
    if body.paragraph_ids:
        clause = next((c for c in db.scalars(select(DocumentClause).where(DocumentClause.version_id == v.id)).all()
                       if set(body.paragraph_ids) & set(c.paragraph_ids or [])), None)
    elif body.clause_ref:
        clause = db.scalar(select(DocumentClause).where(DocumentClause.version_id == v.id, DocumentClause.clause_ref == body.clause_ref))
    c = WordComment(version_id=v.id, agreement_id=ag.id, source="app", author=user.full_name, author_user_id=user.id,
                    initials="".join(p[0] for p in user.full_name.split()[:2]).upper(),
                    reviewer_department=user.department.name if user.department else None, commented_at=datetime.now(timezone.utc),
                    text=body.text, referenced_text=body.referenced_text, paragraph_ids=body.paragraph_ids or (clause.paragraph_ids if clause else []),
                    clause_ref=clause.clause_ref if clause else None, clause_id=clause.id if clause else None,
                    is_mandatory=body.is_mandatory, word_done=None, anchor_status="anchored" if clause else "orphaned",
                    is_new_observation=True)
    db.add(c)
    db.flush()
    db.add(CommentThread(agreement_id=ag.id, version_id=v.id, root_comment_id=c.id))
    objection = None
    if body.is_objection:
        from app.services.objections import raise_objection
        objection = raise_objection(db, ag, user, body.text, comment=c)
    told = {objection.owner_id} if objection else set()  # already told about the objection
    for uid in {ag.owner_id, ag.assigned_reviewer_id} - {None, user.id} - told:
        notify(db, uid, "new_comment", f"New comment on {ag.title}", f"{user.full_name}: {body.text[:120]}", f"/agreements/{ag.id}?tab=comments")
    audit(db, user, "comment.created", "word_comment", c.id, {"version": v.version_number})
    from app.services.resolutions import run_resolution
    run_resolution(db, ag)
    db.commit()
    return comment_out(c, v.version_number) | {"objection": {"id": str(objection.id), "status": objection.status} if objection else None}


@router.post("/comments/{comment_id}/replies", status_code=201)
def reply(comment_id: uuid.UUID, body: ReplyIn, db: Session = Depends(get_db), user: User = Depends(require("reviews.comment"))):
    c = db.get(WordComment, comment_id)
    if not c:
        raise NotFound("Comment")
    v, ag = version_for(db, user, c.version_id)
    t = db.scalar(select(CommentThread).where(CommentThread.root_comment_id == c.id))
    if not t:
        t = CommentThread(agreement_id=ag.id, version_id=v.id, root_comment_id=c.id)
        db.add(t)
        db.flush()
    r = CommentReply(thread_id=t.id, source="app", author_id=user.id, author_name=user.full_name, text=body.text)
    db.add(r)
    t.reply_count += 1
    if c.author_user_id and c.author_user_id != user.id:
        notify(db, c.author_user_id, "new_comment", f"Reply on {ag.title}", f"{user.full_name}: {body.text[:120]}", f"/agreements/{ag.id}?tab=comments")
    audit(db, user, "comment.replied", "word_comment", c.id)
    db.commit()
    return {"id": str(r.id), "author": r.author_name, "text": r.text, "created_at": iso(r.created_at)}


@router.get("/documents/{version_id}/tracked-changes")
def tracked_changes(version_id: uuid.UUID, author: str = "", change_type: str = "", clause_ref: str = "",
                    db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v, _ = version_for(db, user, version_id)
    stmt = select(TrackedChange).where(TrackedChange.version_id == v.id)
    all_rows = db.scalars(stmt).all()
    rows = [t for t in all_rows if (not author or t.author == author) and (not change_type or t.change_type in change_type.split(","))
            and (not clause_ref or t.clause_ref == clause_ref)]
    return {"items": [{"id": str(t.id), "revision_id": t.revision_id, "change_type": t.change_type, "text": t.text, "author": t.author,
                       "changed_at": iso(t.changed_at), "paragraph_id": t.paragraph_id, "paragraph_original": t.paragraph_original,
                       "paragraph_revised": t.paragraph_revised, "clause_ref": t.clause_ref, "in_table": t.in_table,
                       "format_details": t.format_details, "origin": t.origin, "is_significant": t.is_significant, "ai_impact": t.ai_impact,
                       "unknown_fields": t.unknown_fields} for t in rows],
            "authors": sorted({t.author for t in all_rows}), "clauses": sorted({t.clause_ref for t in all_rows if t.clause_ref}),
            "types": sorted({t.change_type for t in all_rows}),
            "original_text": v.original_text, "revised_text": v.revised_text,
            "note": "These revisions are retained in the uploaded file. Revisions accepted or rejected before upload cannot be recovered; "
                    "use Version Comparison to see differences inferred between versions."}


@router.get("/documents/{version_id}/template-comparison")
def template_comparison(version_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v, ag = version_for(db, user, version_id)
    rows = db.scalars(select(TemplateDeviation).where(TemplateDeviation.version_id == v.id)).all()
    from app.models import AgreementTemplate, TemplateVersion
    tv = db.get(TemplateVersion, rows[0].template_version_id) if rows else engines.approved_template_version(db, ag.agreement_type)
    t = db.get(AgreementTemplate, tv.template_id) if tv else None
    return {"template": {"id": str(t.id), "name": t.name, "version": tv.version_number} if t else None,
            "items": [{"id": str(d.id), "deviation_type": d.deviation_type, "category": d.clause_category,
                       "template_clause_ref": d.template_clause_ref, "actual_clause_ref": d.actual_clause_ref,
                       "template_text": d.template_text, "actual_text": d.actual_text, "similarity": d.similarity,
                       "explanation": d.explanation, "recommended_action": d.recommended_action,
                       "requires_legal_approval": d.requires_legal_approval, "mode": d.mode} for d in rows]}


@router.get("/risks")
def portfolio_risks(severity: str = "", status: str = "", category: str = "", q: str = "", page_no: int = Query(1, alias="page", ge=1),
                    page_size: int = Query(25, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Findings on the current version of every agreement the user may access."""
    stmt = select(RiskFinding, Agreement).join(Agreement, Agreement.id == RiskFinding.agreement_id).where(
        RiskFinding.version_id == Agreement.current_version_id, Agreement.is_archived.is_(False))
    acc = agreement_access_filter(user)
    if acc is not None:
        stmt = stmt.where(acc)
    if severity:
        stmt = stmt.where(RiskFinding.severity.in_(severity.split(",")))
    if status:
        stmt = stmt.where(RiskFinding.review_status.in_(status.split(",")))
    if category:
        stmt = stmt.where(RiskFinding.category == category)
    if q:
        stmt = stmt.where(or_(RiskFinding.title.ilike(f"%{q}%"), Agreement.title.ilike(f"%{q}%")))
    rows = db.execute(stmt).all()
    order = {"High": 0, "Medium": 1, "Low": 2}
    rows.sort(key=lambda r: (order[r[0].severity], r[1].title))
    summary = {s: sum(1 for f, _ in rows if f.severity == s) for s in ("High", "Medium", "Low")}
    by_cat: dict[str, int] = {}
    for f, _ in rows:
        by_cat[f.category] = by_cat.get(f.category, 0) + 1
    items = [{**risk_out(f), "agreement_id": str(a.id), "agreement_title": a.title, "agreement_code": a.agreement_code}
             for f, a in rows[(page_no - 1) * page_size: page_no * page_size]]
    out = page(items, len(rows), page_no, page_size)
    out.update(summary=summary, by_category=by_cat)
    return out
