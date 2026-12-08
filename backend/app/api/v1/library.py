"""Templates, template comparisons, clause library, checklists, risk rules, knowledge base."""
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import BadRequest, Conflict, NotFound
from app.document_processing.clauses import CATEGORY_LABELS, segment_clauses
from app.document_processing.ooxml import parse_docx
from app.document_processing.pdf import parse_pdf
from app.models import (AgreementTemplate, AgreementVersion, ChecklistItem, ClauseLibrary, DocumentChunk, DocumentClause,
                        KnowledgeDocument, ReviewChecklist, RiskRule, TemplateDeviation, TemplateVersion, User)
from app.schemas.requests import ChecklistIn, ClauseIn, RiskRuleIn
from app.schemas.serializers import iso
from app.security.auth import get_agreement_for, get_current_user, require
from app.services import review_engines as engines
from app.services.common import audit
from app.services.knowledge import index_knowledge_document, sync_clause_library
from app.services.processing import store_file, validate_file
from app.services.vector_store import semantic_search
from app.services.jobs import index_knowledge_in_background

router = APIRouter(tags=["knowledge"])


@router.get("/clause-categories")
def categories(user: User = Depends(get_current_user)):
    return [{"value": k, "label": v} for k, v in CATEGORY_LABELS.items()]


# ---------------------------------------------------------------- templates
def _extract_clauses(data: bytes, kind: str) -> tuple[str, list[dict]]:
    if kind == "docx":
        p = parse_docx(data)
        blocks = [{"id": x.id, "text": x.revised_text, "style": x.style} for x in p.paragraphs]
    else:
        blocks = parse_pdf(data).blocks
    cl = segment_clauses(blocks)
    return "\n".join(b["text"] for b in blocks), [{"clause_ref": c.clause_ref, "title": c.title, "category": c.category, "text": c.text} for c in cl]


def template_out(t: AgreementTemplate) -> dict:
    cv = next((v for v in t.versions if v.id == t.current_version_id), None)
    return {"id": str(t.id), "name": t.name, "agreement_type": t.agreement_type, "description": t.description, "status": t.status,
            "is_demo": t.is_demo, "current_version": cv.version_number if cv else None, "created_at": iso(t.created_at),
            "updated_at": iso(t.updated_at),
            "versions": [{"id": str(v.id), "version_number": v.version_number, "status": v.status, "change_note": v.change_note,
                          "approved_at": iso(v.approved_at), "clause_count": len(v.clauses or []), "created_at": iso(v.created_at)} for v in t.versions]}


@router.get("/templates")
def list_templates(agreement_type: str = "", status: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(AgreementTemplate)
    if agreement_type:
        stmt = stmt.where(AgreementTemplate.agreement_type == agreement_type)
    if status:
        stmt = stmt.where(AgreementTemplate.status == status)
    return [template_out(t) for t in db.scalars(stmt.order_by(AgreementTemplate.name)).all()]


@router.get("/templates/{template_id}")
def get_template(template_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    t = db.get(AgreementTemplate, template_id)
    if not t:
        raise NotFound("Template")
    out = template_out(t)
    cv = db.get(TemplateVersion, t.current_version_id) if t.current_version_id else (t.versions[-1] if t.versions else None)
    out["clauses"] = cv.clauses if cv else []
    return out


@router.post("/templates", status_code=201)
async def upload_template(file: UploadFile = File(...), name: str = Form(...), agreement_type: str = Form(...), description: str = Form(""),
                          template_id: str = Form(""), change_note: str = Form(""), db: Session = Depends(get_db),
                          user: User = Depends(require("templates.manage"))):
    data = await file.read(settings.max_upload_bytes + 1)
    kind = validate_file(file.filename or "", data)
    if template_id:
        t = db.get(AgreementTemplate, uuid.UUID(template_id))
        if not t:
            raise NotFound("Template")
    else:
        t = AgreementTemplate(name=name, agreement_type=agreement_type, description=description, created_by=user.id)
        db.add(t)
        db.flush()
    f = store_file(db, data, file.filename or "template", kind, user, f"templates/{t.id}")
    text, clauses = _extract_clauses(data, kind)
    n = max([v.version_number for v in t.versions], default=0) + 1
    tv = TemplateVersion(template_id=t.id, version_number=n, file_id=f.id, plain_text=text, clauses=clauses, change_note=change_note)
    t.versions.append(tv)
    audit(db, user, "template.version_uploaded", "template", t.id, {"version": n})
    db.commit()
    return template_out(t)


@router.post("/templates/{template_id}/versions/{version_id}/approve")
def approve_template(template_id: uuid.UUID, version_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("clauses.approve"))):
    t = db.get(AgreementTemplate, template_id)
    tv = db.get(TemplateVersion, version_id)
    if not t or not tv or tv.template_id != t.id:
        raise NotFound("Template version")
    for other in db.scalars(select(AgreementTemplate).where(AgreementTemplate.agreement_type == t.agreement_type,
                                                            AgreementTemplate.status == "approved", AgreementTemplate.id != t.id)).all():
        raise Conflict(f"'{other.name}' is already the approved template for {t.agreement_type}. Archive it first.")
    tv.status, tv.approved_by, tv.approved_at = "approved", user.id, datetime.now(timezone.utc)
    t.current_version_id, t.status = tv.id, "approved"
    audit(db, user, "template.approved", "template", t.id, {"version": tv.version_number})
    db.commit()
    return template_out(t)


@router.post("/templates/{template_id}/archive")
def archive_template(template_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("templates.manage"))):
    t = db.get(AgreementTemplate, template_id)
    if not t:
        raise NotFound("Template")
    t.status = "archived"
    audit(db, user, "template.archived", "template", t.id)
    db.commit()
    return template_out(t)


@router.post("/template-comparisons")
def run_template_comparison(version_id: uuid.UUID, template_id: uuid.UUID | None = None, db: Session = Depends(get_db),
                            user: User = Depends(get_current_user)):
    v = db.get(AgreementVersion, version_id)
    if not v:
        raise NotFound("Version")
    ag = get_agreement_for(db, user, v.agreement_id)
    tv = engines.approved_template_version(db, ag.agreement_type, template_id)
    if not tv:
        raise BadRequest("No approved template is available for this agreement type")
    db.execute(delete(TemplateDeviation).where(TemplateDeviation.version_id == v.id))
    clauses = db.scalars(select(DocumentClause).where(DocumentClause.version_id == v.id).order_by(DocumentClause.order_index)).all()
    cl = db.scalar(select(ReviewChecklist).where(ReviewChecklist.agreement_type == ag.agreement_type))
    mandatory = {i.clause_category for i in cl.items if i.is_mandatory} if cl else set()
    devs = engines.compare_to_template(db, version_id=v.id, clauses=clauses, tv=tv, mandatory_categories=mandatory)
    db.add_all(devs)
    audit(db, user, "template.compared", "agreement_version", v.id, {"template_version": str(tv.id), "deviations": len(devs)})
    db.commit()
    return {"ok": True, "deviations": len(devs)}


# ---------------------------------------------------------------- clause library
def clause_out(c: ClauseLibrary) -> dict:
    return {"id": str(c.id), "title": c.title, "category": c.category, "clause_text": c.clause_text, "alternative_wording": c.alternative_wording,
            "fallbacks": c.fallbacks or [], "red_lines": c.red_lines or [], "guidance": c.guidance or "", "source": c.source or "",
            "agreement_types": c.agreement_types, "risk_category": c.risk_category, "approval_status": c.approval_status,
            "approved_by": str(c.approved_by) if c.approved_by else None, "approved_at": iso(c.approved_at),
            "effective_date": iso(c.effective_date), "version": c.version, "lineage_id": str(c.lineage_id), "is_latest": c.is_latest,
            "is_demo": c.is_demo, "updated_at": iso(c.updated_at)}


@router.get("/clause-library")
def list_clauses(q: str = "", category: str = "", status: str = "", agreement_type: str = "", include_history: bool = False,
                 db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(ClauseLibrary)
    if not include_history:
        stmt = stmt.where(ClauseLibrary.is_latest.is_(True))
    if q:
        stmt = stmt.where(or_(ClauseLibrary.title.ilike(f"%{q}%"), ClauseLibrary.clause_text.ilike(f"%{q}%"),
                              ClauseLibrary.guidance.ilike(f"%{q}%")))
    if category:
        stmt = stmt.where(ClauseLibrary.category == category)
    if status:
        stmt = stmt.where(ClauseLibrary.approval_status == status)
    rows = db.scalars(stmt.order_by(ClauseLibrary.category, ClauseLibrary.title)).all()
    if agreement_type:
        rows = [r for r in rows if not r.agreement_types or agreement_type in r.agreement_types]
    return [clause_out(r) for r in rows]


@router.get("/clause-library/{clause_id}/history")
def clause_history(clause_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = db.get(ClauseLibrary, clause_id)
    if not c:
        raise NotFound("Clause")
    return [clause_out(r) for r in db.scalars(select(ClauseLibrary).where(ClauseLibrary.lineage_id == c.lineage_id).order_by(ClauseLibrary.version)).all()]


@router.post("/clause-library", status_code=201)
def create_clause(body: ClauseIn, db: Session = Depends(get_db), user: User = Depends(require("clauses.manage"))):
    c = ClauseLibrary(**body.to_model(), created_by=user.id, approval_status="draft")
    db.add(c)
    db.flush()
    audit(db, user, "clause.created", "clause_library", c.id)
    db.commit()
    return clause_out(c)


@router.put("/clause-library/{clause_id}")
def edit_clause(clause_id: uuid.UUID, body: ClauseIn, db: Session = Depends(get_db), user: User = Depends(require("clauses.manage"))):
    """Edits create a new draft version; the previous version is retained in history."""
    old = db.get(ClauseLibrary, clause_id)
    if not old or not old.is_latest:
        raise NotFound("Clause (latest version)")
    old.is_latest = False
    new = ClauseLibrary(**body.to_model(), lineage_id=old.lineage_id, version=old.version + 1, created_by=user.id, approval_status="draft")
    db.add(new)
    db.flush()
    audit(db, user, "clause.edited", "clause_library", new.id, {"version": new.version})
    db.commit()
    return clause_out(new)


@router.post("/clause-library/{clause_id}/approve")
def approve_clause(clause_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("clauses.approve"))):
    c = db.get(ClauseLibrary, clause_id)
    if not c:
        raise NotFound("Clause")
    c.approval_status, c.approved_by, c.approved_at = "approved", user.id, datetime.now(timezone.utc)
    c.effective_date = c.effective_date or date.today()
    audit(db, user, "clause.approved", "clause_library", c.id)
    db.commit()
    sync_clause_library(db)
    return clause_out(c)


@router.post("/clause-library/{clause_id}/archive")
def archive_clause(clause_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("clauses.manage"))):
    c = db.get(ClauseLibrary, clause_id)
    if not c:
        raise NotFound("Clause")
    c.approval_status = "archived"
    audit(db, user, "clause.archived", "clause_library", c.id)
    db.commit()
    sync_clause_library(db)
    return clause_out(c)


# ---------------------------------------------------------------- checklists
def checklist_out(c: ReviewChecklist) -> dict:
    return {"id": str(c.id), "name": c.name, "agreement_type": c.agreement_type, "description": c.description, "is_active": c.is_active,
            "items": [{"id": str(i.id), "clause_category": i.clause_category, "title": i.title, "is_mandatory": i.is_mandatory,
                       "guidance": i.guidance, "required_terms": i.required_terms, "order_index": i.order_index} for i in c.items]}


@router.get("/checklists")
def list_checklists(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [checklist_out(c) for c in db.scalars(select(ReviewChecklist).order_by(ReviewChecklist.agreement_type)).all()]


@router.post("/checklists", status_code=201)
def create_checklist(body: ChecklistIn, db: Session = Depends(get_db), user: User = Depends(require("checklists.manage"))):
    c = ReviewChecklist(name=body.name, agreement_type=body.agreement_type, description=body.description, is_active=body.is_active,
                        items=[ChecklistItem(order_index=i, **it.model_dump()) for i, it in enumerate(body.items)])
    db.add(c)
    db.flush()
    audit(db, user, "checklist.created", "checklist", c.id)
    db.commit()
    return checklist_out(c)


@router.put("/checklists/{checklist_id}")
def update_checklist(checklist_id: uuid.UUID, body: ChecklistIn, db: Session = Depends(get_db), user: User = Depends(require("checklists.manage"))):
    c = db.get(ReviewChecklist, checklist_id)
    if not c:
        raise NotFound("Checklist")
    c.name, c.agreement_type, c.description, c.is_active = body.name, body.agreement_type, body.description, body.is_active
    existing = {(i.clause_category, i.title): i for i in c.items}
    new_items = []
    for idx, it in enumerate(body.items):
        row = existing.pop((it.clause_category, it.title), None) or ChecklistItem(clause_category=it.clause_category, title=it.title)
        row.is_mandatory, row.guidance, row.required_terms, row.order_index = it.is_mandatory, it.guidance, it.required_terms, idx
        new_items.append(row)
    c.items = new_items
    audit(db, user, "checklist.updated", "checklist", c.id, {"items": len(new_items)})
    db.commit()
    return checklist_out(c)


# ---------------------------------------------------------------- risk rules
def rule_out(r: RiskRule) -> dict:
    return {"id": str(r.id), "code": r.code, "title": r.title, "category": r.category, "description": r.description, "severity": r.severity,
            "weight": r.weight, "condition_type": r.condition_type, "config": r.config, "applies_to": r.applies_to,
            "policy_reference": r.policy_reference, "business_impact": r.business_impact, "recommended_action": r.recommended_action,
            "suggested_clause_category": r.suggested_clause_category, "is_active": r.is_active, "updated_at": iso(r.updated_at)}


@router.get("/risk-rules")
def list_rules(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [rule_out(r) for r in db.scalars(select(RiskRule).order_by(RiskRule.category, RiskRule.code)).all()]


@router.post("/risk-rules", status_code=201)
def create_rule(body: RiskRuleIn, db: Session = Depends(get_db), user: User = Depends(require("risk_rules.manage"))):
    if db.scalar(select(RiskRule).where(RiskRule.code == body.code)):
        raise Conflict("Rule code already exists")
    _validate_rule(body)
    r = RiskRule(**body.model_dump())
    db.add(r)
    db.flush()
    audit(db, user, "risk_rule.created", "risk_rule", r.id, {"code": r.code})
    db.commit()
    return rule_out(r)


def _validate_rule(body: RiskRuleIn):
    import re
    for p in body.config.get("patterns", []) + body.config.get("required_patterns", []):
        try:
            re.compile(p)
        except re.error as exc:
            raise BadRequest(f"Invalid regular expression '{p}': {exc}")
    if body.condition_type == "numeric_threshold" and not {"signal", "op", "value"} <= set(body.config):
        raise BadRequest("numeric_threshold rules need config.signal, config.op and config.value")
    if body.condition_type == "clause_missing" and "category" not in body.config:
        raise BadRequest("clause_missing rules need config.category")


@router.put("/risk-rules/{rule_id}")
def update_rule(rule_id: uuid.UUID, body: RiskRuleIn, db: Session = Depends(get_db), user: User = Depends(require("risk_rules.manage"))):
    r = db.get(RiskRule, rule_id)
    if not r:
        raise NotFound("Rule")
    _validate_rule(body)
    before = rule_out(r)
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    audit(db, user, "risk_rule.updated", "risk_rule", r.id, {"code": r.code, "weight": [before["weight"], r.weight],
                                                             "severity": [before["severity"], r.severity], "active": r.is_active})
    db.commit()
    return rule_out(r)


# ---------------------------------------------------------------- knowledge base
def kb_out(d: KnowledgeDocument) -> dict:
    return {"id": str(d.id), "title": d.title, "doc_type": d.doc_type, "description": d.description, "approval_status": d.approval_status,
            "is_current": d.is_current, "access_level": d.access_level, "index_status": d.index_status, "indexed_at": iso(d.indexed_at),
            "chunk_count": d.chunk_count, "error": d.error, "department_id": str(d.department_id) if d.department_id else None,
            "is_demo": d.is_demo, "created_at": iso(d.created_at), "has_file": bool(d.file_id)}


def _kb_visible(user: User, d: KnowledgeDocument) -> bool:
    if d.access_level == "all" or "knowledge.manage" in user.permission_codes:
        return True
    if d.access_level == "legal":
        return bool({"Legal Reviewer", "Legal Admin", "Super Admin"} & set(user.role_names))
    return d.department_id == user.department_id


@router.get("/knowledge-base")
def list_kb(q: str = "", doc_type: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(KnowledgeDocument)
    if q:
        stmt = stmt.where(KnowledgeDocument.title.ilike(f"%{q}%"))
    if doc_type:
        stmt = stmt.where(KnowledgeDocument.doc_type == doc_type)
    rows = [d for d in db.scalars(stmt.order_by(KnowledgeDocument.created_at.desc())).all() if _kb_visible(user, d)]
    return [kb_out(d) for d in rows]


@router.get("/knowledge-base/search")
def search_kb(q: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    kb_levels = ["all"] + (["legal"] if {"Legal Admin", "Legal Reviewer", "Super Admin"} & set(user.role_names) else [])
    hits = semantic_search(db, q, k=10, allowed_agreements=[], kb_levels=kb_levels, department_id=user.department_id)
    return [{"chunk_id": str(c.id), "document_id": str(c.knowledge_document_id), "title": c.meta.get("title"), "doc_type": c.meta.get("doc_type"),
             "clause_title": c.meta.get("clause_title"), "text": c.text, "score": round(s, 3)} for c, s in hits if c.source_kind == "knowledge"]


@router.get("/knowledge-base/{doc_id}")
def get_kb(doc_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    d = db.get(KnowledgeDocument, doc_id)
    if not d or not _kb_visible(user, d):
        raise NotFound("Knowledge document")
    chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.knowledge_document_id == d.id).order_by(DocumentChunk.chunk_index)).all()
    return {**kb_out(d), "preview": (d.plain_text or "")[:20000],
            "chunks": [{"index": c.chunk_index, "clause_ref": c.clause_ref, "text": c.text[:400], "embedding_model": c.embedding_model} for c in chunks]}


@router.post("/knowledge-base", status_code=201)
async def upload_kb(file: UploadFile = File(...), title: str = Form(...), doc_type: str = Form("policy"), description: str = Form(""),
                    access_level: str = Form("all"), department_id: str = Form(""), is_current: bool = Form(True),
                    db: Session = Depends(get_db), user: User = Depends(require("knowledge.manage"))):
    if doc_type not in ("policy", "guideline", "template", "approved_agreement", "historical_agreement", "clause", "checklist"):
        raise BadRequest("Invalid document type")
    if access_level not in ("all", "department", "legal"):
        raise BadRequest("Invalid access level")
    data = await file.read(settings.max_upload_bytes + 1)
    kind = validate_file(file.filename or "", data)
    d = KnowledgeDocument(title=title, doc_type=doc_type, description=description, access_level=access_level,
                          department_id=uuid.UUID(department_id) if department_id else None, is_current=is_current, uploaded_by=user.id)
    db.add(d)
    db.flush()
    d.file_id = store_file(db, data, file.filename or "knowledge", kind, user, f"knowledge/{d.id}").id
    audit(db, user, "knowledge.uploaded", "knowledge_document", d.id, {"doc_type": doc_type})
    db.commit()
    index_knowledge_in_background(d.id)
    return kb_out(d)


@router.post("/knowledge-base/{doc_id}/reindex")
def reindex(doc_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("knowledge.manage"))):
    d = db.get(KnowledgeDocument, doc_id)
    if not d:
        raise NotFound("Knowledge document")
    d.index_status = "pending"
    audit(db, user, "knowledge.reindex", "knowledge_document", d.id)
    db.commit()
    index_knowledge_in_background(d.id)
    return kb_out(d)


@router.delete("/knowledge-base/{doc_id}")
def delete_kb(doc_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("knowledge.manage"))):
    d = db.get(KnowledgeDocument, doc_id)
    if not d:
        raise NotFound("Knowledge document")
    db.execute(delete(DocumentChunk).where(DocumentChunk.knowledge_document_id == d.id))
    audit(db, user, "knowledge.deleted", "knowledge_document", d.id, {"title": d.title})
    db.delete(d)
    db.commit()
    return {"ok": True}
