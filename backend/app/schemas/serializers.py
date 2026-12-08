"""Response serialisers (plain dicts keep the JSON contract explicit and stable)."""
from __future__ import annotations

from app.models import (Agreement, AgreementVersion, CommentResolution, DocumentProcessingJob, RiskFinding, User,
                        WordComment)
from app.workflows.engine import LABELS


def iso(v):
    return v.isoformat() if v else None


def user_out(u: User | None, full: bool = False) -> dict | None:
    if not u:
        return None
    d = {"id": str(u.id), "full_name": u.full_name, "email": u.email, "roles": u.role_names,
         "department": u.department.name if u.department else None, "department_id": str(u.department_id) if u.department_id else None,
         "job_title": u.job_title, "is_active": u.is_active}
    if full:
        d.update(permissions=sorted(u.permission_codes), last_login_at=iso(u.last_login_at), is_demo=u.is_demo,
                 notification_prefs=u.notification_prefs or {})
    return d


def version_out(v: AgreementVersion) -> dict:
    return {"id": str(v.id), "version_number": v.version_number, "label": v.label, "change_note": v.change_note,
            "processing_status": v.processing_status, "extraction_method": v.extraction_method, "ocr_used": v.ocr_used,
            "page_count": v.page_count, "file_name": v.file.original_filename, "file_kind": v.file.file_kind,
            "size_bytes": v.file.size_bytes, "sha256": v.file.sha256, "risk_score": v.risk_score, "created_at": iso(v.created_at),
            "uploaded_by": str(v.uploaded_by) if v.uploaded_by else None, "detected_type": v.detected_type, "is_demo": v.is_demo,
            "is_signed_copy": bool(v.is_signed_copy)}


def agreement_out(a: Agreement, extra: dict | None = None) -> dict:
    cv = a.current_version
    d = {"id": str(a.id), "agreement_code": a.agreement_code, "title": a.title, "agreement_type": a.agreement_type,
         "counterparty": a.counterparty, "department": a.department.name if a.department else None,
         "department_id": str(a.department_id) if a.department_id else None, "description": a.description, "tags": a.tags or [],
         "status": a.status, "status_label": LABELS.get(a.status, a.status), "risk_level": a.risk_level, "risk_score": a.risk_score,
         "assigned_reviewer": user_out(a.assigned_reviewer), "owner": user_out(a.owner),
         "current_version": cv.version_number if cv else None, "current_version_id": str(a.current_version_id) if a.current_version_id else None,
         "processing_status": cv.processing_status if cv else None,
         "effective_date": iso(a.effective_date), "expiry_date": iso(a.expiry_date), "renewal_date": iso(a.renewal_date),
         "renewal_type": a.renewal_type, "notice_period_days": a.notice_period_days,
         "termination_notice_deadline": iso(a.termination_notice_deadline), "dates_verified": a.dates_verified,
         "review_deadline": iso(a.review_deadline), "is_archived": a.is_archived, "is_demo": a.is_demo,
         "document_family": a.document_family, "brands": a.brands or [], "molecule": a.molecule or "",
         "therapy_area": a.therapy_area, "plant": a.plant, "counterparty_role": a.counterparty_role,
         "created_at": iso(a.created_at), "updated_at": iso(a.updated_at)}
    if extra:
        d.update(extra)
    return d


def job_out(j: DocumentProcessingJob) -> dict:
    return {"id": str(j.id), "version_id": str(j.version_id) if j.version_id else None, "status": j.status, "stage": j.stage,
            "progress": j.progress, "error": j.error, "attempts": j.attempts, "stage_log": j.stage_log or [],
            "started_at": iso(j.started_at), "finished_at": iso(j.finished_at), "created_at": iso(j.created_at)}


def risk_out(f: RiskFinding) -> dict:
    return {"id": str(f.id), "version_id": str(f.version_id), "title": f.title, "category": f.category, "severity": f.severity,
            "clause_text": f.clause_text, "reason": f.reason, "business_impact": f.business_impact, "policy_reference": f.policy_reference,
            "recommended_action": f.recommended_action, "suggested_clause": f.suggested_clause, "source_ref": f.source_ref or {},
            "origin": f.origin, "weight": f.weight, "review_status": f.review_status, "reviewer_id": str(f.reviewer_id) if f.reviewer_id else None,
            "reviewer_note": f.reviewer_note, "is_new_in_version": f.is_new_in_version, "change_note": f.change_note,
            "rule_code": f.rule_code, "created_at": iso(f.created_at), "updated_at": iso(f.updated_at)}


def comment_out(c: WordComment, version_number: int | None = None) -> dict:
    return {"id": str(c.id), "version_id": str(c.version_id), "version_number": version_number, "source": c.source,
            "word_comment_id": c.word_comment_id, "durable_id": c.durable_id, "parent_id": str(c.parent_id) if c.parent_id else None,
            "author": c.author, "initials": c.initials, "department": c.reviewer_department, "commented_at": iso(c.commented_at),
            "text": c.text, "referenced_text": c.referenced_text, "paragraph_ids": c.paragraph_ids or [], "paragraph_text": c.paragraph_text,
            "clause_ref": c.clause_ref, "in_table": c.in_table,
            "word_status": {True: "resolved", False: "open", None: "unknown"}[c.word_done], "anchor_status": c.anchor_status,
            "unknown_fields": c.unknown_fields or [], "is_mandatory": c.is_mandatory, "is_new_observation": c.is_new_observation,
            "carried_from_id": str(c.carried_from_id) if c.carried_from_id else None}


def resolution_out(r: CommentResolution, vnums: dict) -> dict:
    return {"id": str(r.id), "comment_id": str(r.comment_id), "reviewer": r.comment.author, "department": r.comment.reviewer_department,
            "original_comment": r.comment.text, "comment_date": iso(r.comment.commented_at),
            "origin_version": vnums.get(r.origin_version_id), "evaluated_version": vnums.get(r.evaluated_version_id),
            "evaluated_version_id": str(r.evaluated_version_id),
            "original_clause_ref": r.original_clause_ref, "original_clause": r.original_clause_text,
            "requested_modification": r.requested_modification, "intent": r.intent,
            "revised_clause_ref": r.revised_clause_ref, "revised_clause": r.revised_clause_text,
            "ai_status": r.ai_status, "ai_explanation": r.ai_explanation, "evidence": r.evidence or [], "confidence": r.confidence,
            "mode": r.mode, "word_status": r.word_status, "human_status": r.human_status, "human_reason": r.human_reason,
            "verified_by": str(r.verified_by) if r.verified_by else None, "verified_at": iso(r.verified_at),
            "effective_status": r.effective_status, "conflict_id": str(r.conflict_id) if r.conflict_id else None,
            "is_new_observation": r.comment.is_new_observation, "paragraph_ids": r.comment.paragraph_ids or []}


def page(items: list, total: int, page_no: int, size: int) -> dict:
    return {"items": items, "total": total, "page": page_no, "page_size": size, "pages": max(1, -(-total // size))}
