"""Upload validation and the document processing pipeline (run on a background thread by app.services.jobs)."""
from __future__ import annotations

import hashlib
import logging
import re
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.ai import services as ai
from app.core.config import settings
from app.core.errors import BadRequest
from app.document_processing.clauses import segment_clauses
from app.document_processing.ooxml import parse_docx
from app.document_processing.pdf import parse_pdf
from app.document_processing.safe_zip import UnsafeDocumentError, open_safe_zip
from app.models import (AISummary, Agreement, AgreementVersion, Brand, ChecklistResult, CommentReply, CommentThread, ContractReminder,
                        Department, DocumentChunk, DocumentClause, DocumentFile, DocumentProcessingJob, DocumentSection,
                        ExtractedMetadata, ReviewChecklist, RiskFinding, TemplateDeviation, TrackedChange, User, WordComment)
from app.services import review_engines as engines
from app.services.common import audit, get_setting, notify
from app.services.comparisons import get_or_create_comparison
from app.services.resolutions import run_resolution
from app.services.storage import get_storage
from app.services.taxonomy import TYPE_ROLE, detect_plant, family_of
from app.services.vector_store import index_chunks
from app.workflows.engine import default_workflow, system_transition

log = logging.getLogger(__name__)
DOCX_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _now():
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------------------------------ upload
def validate_file(filename: str, data: bytes) -> str:
    name = (filename or "").lower()
    if not data:
        raise BadRequest("The uploaded file is empty")
    if len(data) > settings.max_upload_bytes:
        raise BadRequest(f"File exceeds the {settings.MAX_UPLOAD_MB} MB limit")
    if name.endswith(".docx"):
        if not data.startswith(b"PK\x03\x04"):
            raise BadRequest("File content is not a DOCX package")
        try:
            zf = open_safe_zip(data)
        except UnsafeDocumentError as exc:
            raise BadRequest(str(exc))
        if "[Content_Types].xml" not in zf.namelist():
            raise BadRequest("DOCX package is missing [Content_Types].xml")
        if any(n.lower().endswith("vbaproject.bin") for n in zf.namelist()):
            raise BadRequest("Macro-enabled documents are not accepted")
        return "docx"
    if name.endswith(".pdf"):
        if not data[:1024].lstrip().startswith(b"%PDF-"):
            raise BadRequest("File content is not a PDF")
        return "pdf"
    raise BadRequest("Only DOCX and PDF files are supported")


def _safe_name(name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1])[:120]
    return base or "document"


def store_file(db: Session, data: bytes, filename: str, kind: str, user: User | None, prefix: str) -> DocumentFile:
    key = f"{prefix}/{uuid.uuid4().hex}-{_safe_name(filename)}"
    get_storage().put(key, data, DOCX_CT if kind == "docx" else "application/pdf")
    f = DocumentFile(storage_key=key, original_filename=filename[:255], content_type=DOCX_CT if kind == "docx" else "application/pdf",
                     file_kind=kind, size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), uploaded_by=user.id if user else None)
    db.add(f)
    db.flush()
    return f


def next_agreement_code(db: Session) -> str:
    year = date.today().year
    n = db.scalar(select(func.count(Agreement.id))) or 0
    while True:
        n += 1
        code = f"AGR-{year}-{n:04d}"
        if not db.scalar(select(Agreement.id).where(Agreement.agreement_code == code)):
            return code


def create_upload(db: Session, user: User, *, data: bytes, filename: str, meta: dict, agreement: Agreement | None = None,
                  is_demo: bool = False) -> tuple[Agreement, AgreementVersion, DocumentProcessingJob]:
    kind = validate_file(filename, data)
    new = agreement is None
    if new:
        dept_id = meta.get("department_id") or user.department_id
        agreement = Agreement(agreement_code=next_agreement_code(db), title=meta.get("title") or filename.rsplit(".", 1)[0],
                              agreement_type=meta.get("agreement_type") or "Other", department_id=dept_id,
                              counterparty=meta.get("counterparty") or "", description=meta.get("description") or "",
                              tags=meta.get("tags") or [], owner_id=user.id, assigned_reviewer_id=meta.get("assigned_reviewer_id"),
                              review_deadline=meta.get("review_deadline"), status="uploaded", is_demo=is_demo,
                              brands=meta.get("brands") or [], therapy_area=meta.get("therapy_area") or None,
                              plant=meta.get("plant") or None, counterparty_role=meta.get("counterparty_role") or None,
                              molecule=meta.get("molecule") or "")
        agreement.document_family = family_of(agreement.agreement_type)
        wf = default_workflow(db, agreement.agreement_type)
        agreement.workflow_id = wf.id if wf else None
        db.add(agreement)
        db.flush()
    vnum = (db.scalar(select(func.max(AgreementVersion.version_number)).where(AgreementVersion.agreement_id == agreement.id)) or 0) + 1
    f = store_file(db, data, filename, kind, user, f"agreements/{agreement.id}/v{vnum}")
    version = AgreementVersion(agreement_id=agreement.id, version_number=vnum, label=meta.get("version_label") or f"Version {vnum}",
                               change_note=meta.get("change_note") or "", file_id=f.id, uploaded_by=user.id,
                               processing_status="queued", is_demo=is_demo)
    db.add(version)
    db.flush()
    signed = bool(meta.get("is_signed_copy")) and not new
    if not new and not signed and agreement.status == "approved":  # a new draft of a contract in force starts an amendment
        from app.services.lifecycle import start_cycle
        start_cycle(db, agreement, user, "amendment", f"Version {vnum} uploaded", move_status=False)
    agreement.current_version_id = version.id
    if signed:
        version.is_signed_copy = True
        version.label = meta.get("version_label") or "Signed copy"
    if not new and not signed:
        system_transition(db, agreement, "revised_version_uploaded", f"Version {vnum} uploaded by {user.full_name}")
    job = DocumentProcessingJob(version_id=version.id, status="queued", stage="queued", created_by=user.id,
                                stage_log=[{"stage": "uploaded", "at": _now().isoformat()}, {"stage": "queued", "at": _now().isoformat()}])
    db.add(job)
    audit(db, user, "document.upload", "agreement_version", version.id,
          {"agreement_id": str(agreement.id), "version": vnum, "kind": kind, "size": len(data), "sha256": f.sha256})
    db.flush()
    return agreement, version, job


# ------------------------------------------------------------------------------------------ pipeline
def _stage(db: Session, job: DocumentProcessingJob, status: str, stage: str, progress: int):
    job.status, job.stage, job.progress = status, stage, progress
    job.stage_log = list(job.stage_log or []) + [{"stage": stage, "status": status, "at": _now().isoformat()}]
    v = db.get(AgreementVersion, job.version_id)
    if v:
        v.processing_status = status
    db.commit()


def _clear_derived(db: Session, version_id):
    for model in (DocumentChunk, RiskFinding, ChecklistResult, TemplateDeviation, AISummary, ExtractedMetadata, TrackedChange):
        db.execute(delete(model).where(model.version_id == version_id))
    threads = db.scalars(select(CommentThread).where(CommentThread.version_id == version_id)).all()
    for t in threads:
        db.delete(t)
    db.flush()
    db.execute(delete(WordComment).where(WordComment.version_id == version_id, WordComment.source == "word"))
    db.execute(delete(DocumentSection).where(DocumentSection.version_id == version_id))
    db.execute(delete(DocumentClause).where(DocumentClause.version_id == version_id))
    db.flush()


def _clause_for_paragraphs(clauses: list[DocumentClause], pids: list[str]) -> DocumentClause | None:
    for pid in pids:
        for c in clauses:
            if pid in (c.paragraph_ids or []):
                return c
    return None


def _match_user(db: Session, author: str | None, initials: str | None) -> User | None:
    if not author or author == "Unknown":
        return None
    u = db.scalar(select(User).where(func.lower(User.full_name) == author.lower()))
    return u


def _chunks_for(clauses: list[DocumentClause], max_chars: int = 1200) -> list[tuple[DocumentClause, str]]:
    out = []
    for c in clauses:
        text = f"{c.title}\n{c.text}".strip()
        if len(text) <= max_chars:
            out.append((c, text))
            continue
        paras, buf = text.split("\n"), ""
        for p in paras:
            if len(buf) + len(p) > max_chars and buf:
                out.append((c, buf.strip()))
                buf = f"{c.title} (cont.)\n"
            buf += p + "\n"
        if buf.strip():
            out.append((c, buf.strip()))
    return out


def process_version(db: Session, job_id) -> None:
    job = db.get(DocumentProcessingJob, job_id)
    version = db.get(AgreementVersion, job.version_id)
    ag = db.get(Agreement, version.agreement_id)
    is_revision = version.version_number > 1
    job.attempts = (job.attempts or 0) + 1
    job.started_at, job.error, job.finished_at = _now(), None, None
    if not version.is_signed_copy:  # a signed copy is filed, not re-reviewed
        system_transition(db, ag, "re_analysis" if is_revision else "processing")
    try:
        _stage(db, job, "extracting", "extracting_text_and_structure", 10)
        _clear_derived(db, version.id)
        data = get_storage().get(version.file.storage_key)
        warnings: list[str] = []
        parsed_docx = None
        if version.file.file_kind == "docx":
            parsed_docx = parse_docx(data)
            blocks = [{"id": p.id, "text": p.revised_text, "original_text": p.original_text, "style": p.style,
                       "in_table": p.in_table} for p in parsed_docx.paragraphs]
            version.content = parsed_docx.to_content_json()
            version.plain_text = "\n".join(b["text"] for b in blocks)
            version.revised_text = version.plain_text
            version.original_text = "\n".join(b["original_text"] for b in blocks)
            version.extraction_method = "ooxml"
            warnings += parsed_docx.warnings
            title_hint = parsed_docx.core_properties.get("title")
        else:
            parsed = parse_pdf(data)
            if parsed.ocr_pages or parsed.ocr_unavailable_pages:
                _stage(db, job, "ocr_processing", "ocr_processing", 25)
            blocks = parsed.blocks
            version.content = parsed.to_content_json()
            version.plain_text = version.revised_text = version.original_text = parsed.text
            version.page_count = parsed.page_count
            version.ocr_used = bool(parsed.ocr_pages)
            version.extraction_method = "pymupdf+ocr" if parsed.ocr_pages else "pymupdf"
            warnings += parsed.warnings
            title_hint = parsed.metadata.get("title")
            if not parsed.text.strip():
                raise ValueError("No text could be extracted" + (" — the document is scanned and OCR is not available"
                                                                  if parsed.ocr_unavailable_pages else ""))
        # sections + clauses
        drafts = segment_clauses(blocks)
        clauses: list[DocumentClause] = []
        for i, d in enumerate(drafts):
            c = DocumentClause(version_id=version.id, order_index=i, clause_ref=d.clause_ref, title=d.title[:500], category=d.category,
                               text=d.text, original_text=d.original_text if d.original_text != d.text else None,
                               paragraph_ids=d.paragraph_ids, page_number=d.page_number)
            db.add(c)
            clauses.append(c)
            if d.clause_ref != "preamble":
                db.add(DocumentSection(version_id=version.id, order_index=i, heading=d.title[:500],
                                       level=d.clause_ref.count(".") + 1, anchor_id=d.paragraph_ids[0] if d.paragraph_ids else "",
                                       page_number=d.page_number))
        db.flush()
        _stage(db, job, "extracting", "extracting_comments_and_revisions", 30)
        if parsed_docx:
            _store_comments(db, ag, version, parsed_docx, clauses)
            _store_revisions(db, version, parsed_docx, clauses)
        # classification + metadata
        _stage(db, job, "analyzing", "classifying_and_extracting_metadata", 45)
        types = get_setting(db, "agreement.types")
        cls = ai.classify(db, [], version.plain_text, types, version.id)
        version.detected_type = cls.data.agreement_type
        if ag.agreement_type in (None, "", "Other") and cls.data.agreement_type != "Other":
            ag.agreement_type = cls.data.agreement_type
        _apply_pharma_tags(db, ag, version.plain_text or "")
        cl_dicts = [{"clause_ref": c.clause_ref, "title": c.title, "category": c.category, "text": c.text} for c in clauses]
        meta, meta_mode, _ = ai.extract_metadata(db, cl_dicts, version.plain_text, title_hint or ag.title, ag.agreement_type, version.id)
        for m in meta:
            db.add(ExtractedMetadata(version_id=version.id, field_name=m["field_name"], value=m["value"],
                                     normalized_value=m.get("normalized_value"), source_text=m.get("source_text"),
                                     section_ref=m.get("section_ref"), confidence=m.get("confidence"),
                                     verification_status=m.get("verification_status", "unverified"),
                                     extraction_mode=m.get("extraction_mode", meta_mode if meta_mode != "watsonx" else "deterministic"),
                                     page_number=None))
        _apply_dates(db, ag, meta)
        # chunks + embeddings
        _stage(db, job, "analyzing", "generating_embeddings", 55)
        chunk_rows = []
        for idx, (c, text) in enumerate(_chunks_for(clauses)):
            ch = DocumentChunk(version_id=version.id, agreement_id=ag.id, clause_id=c.id, chunk_index=idx, text=text,
                               clause_ref=c.clause_ref, page_number=c.page_number, department_id=ag.department_id,
                               approval_status=ag.status, source_kind="agreement", access_level="restricted",
                               meta={"version": version.version_number, "title": ag.title, "clause_title": c.title})
            db.add(ch)
            chunk_rows.append(ch)
        db.flush()
        index_chunks(db, chunk_rows)
        # risks
        _stage(db, job, "analyzing", "identifying_risks", 65)
        rule_findings = engines.evaluate_rules(db, clauses=clauses, full_text=version.plain_text, agreement_type=ag.agreement_type)
        prev = _previous_version(db, version)
        prev_codes = {}
        if prev:
            prev_codes = {(f.rule_code or f.title): f for f in db.scalars(select(RiskFinding).where(RiskFinding.version_id == prev.id)).all()}
        reviewer = ag.assigned_reviewer_id
        findings = []
        for f in rule_findings:
            key = f["rule_code"] or f["title"]
            rf = RiskFinding(version_id=version.id, agreement_id=ag.id, reviewer_id=reviewer, **f)
            if prev:
                rf.is_new_in_version = key not in prev_codes
                if key in prev_codes and (prev_codes[key].clause_text or "") != (f["clause_text"] or ""):
                    rf.change_note = "Clause text changed since the previous version; the risk remains."
            db.add(rf)
            findings.append(rf)
        ai_res = ai.ai_risks(db, clauses=cl_dicts, full_text=version.plain_text, rule_titles=[f["title"] for f in rule_findings],
                             categories=sorted({c.category for c in clauses}), company=get_setting(db, "company.name"), version_id=version.id)
        for r in ai_res.data.risks:
            c = next((x for x in clauses if x.clause_ref == r.clause_ref), None)
            rf = RiskFinding(version_id=version.id, agreement_id=ag.id, title=r.title, category=r.category, severity=r.severity,
                             clause_text=r.source_text, reason=r.reason, business_impact=r.business_impact,
                             recommended_action=r.recommended_action, origin="ai", weight=10,
                             source_ref={"clause_ref": c.clause_ref, "paragraph_ids": c.paragraph_ids} if c else {},
                             clause_id=c.id if c else None, reviewer_id=reviewer, is_new_in_version=bool(prev))
            db.add(rf)
            findings.append(rf)
        db.flush()
        # checklist + template
        _stage(db, job, "analyzing", "checking_clauses_and_template", 75)
        tv = engines.approved_template_version(db, ag.agreement_type)
        checklist = engines.evaluate_checklist(db, version_id=version.id, clauses=clauses, full_text=version.plain_text,
                                               agreement_type=ag.agreement_type, template_clauses=tv.clauses if tv else None)
        for r in checklist:
            db.add(r)
        if tv:
            cl = db.scalar(select(ReviewChecklist).where(ReviewChecklist.agreement_type == ag.agreement_type))
            mandatory = {i.clause_category for i in cl.items if i.is_mandatory} if cl else set()
            for d in engines.compare_to_template(db, version_id=version.id, clauses=clauses, tv=tv, mandatory_categories=mandatory):
                db.add(d)
        db.flush()
        score, level, breakdown = engines.compute_score(db, findings)
        version.risk_score, version.risk_breakdown = score, breakdown
        ag.risk_score, ag.risk_level = score, level
        # summaries
        _stage(db, job, "analyzing", "generating_summary", 85)
        item_titles = {i.id: i.title for c in db.scalars(select(ReviewChecklist)).all() for i in c.items}
        ck = [{"title": item_titles.get(r.item_id, ""), "status": r.status} for r in checklist]
        rk = [{"title": f.title, "severity": f.severity} for f in findings]
        for length in ("concise", "detailed"):
            s = ai.summarize(db, clauses=cl_dicts, full_text=version.plain_text, metadata=meta, risks=rk, checklist=ck,
                             length=length, version_id=version.id)
            db.add(AISummary(version_id=version.id, summary_type=length, content=s.data.model_dump(), mode=s.mode, ai_run_id=s.run_id))
        # tracked change impact
        for tc in db.scalars(select(TrackedChange).where(TrackedChange.version_id == version.id, TrackedChange.is_significant.is_(True))).all():
            imp = ai.change_impact(db, None, tc.paragraph_original, tc.paragraph_revised, version.id)
            tc.ai_impact = {"explanation": imp.data.explanation, "impact": imp.data.impact, "mode": imp.mode}
        # comparison + resolution
        _stage(db, job, "analyzing", "comparing_versions_and_resolving_comments", 92)
        version.processing_status = "completed"
        db.flush()
        if prev:
            get_or_create_comparison(db, prev, version, refresh=True)
        run_resolution(db, ag)
        if warnings:
            version.content = {**(version.content or {}), "warnings": warnings}
        job.status, job.stage, job.progress, job.finished_at = "completed", "completed", 100, _now()
        job.stage_log = list(job.stage_log or []) + [{"stage": "completed", "status": "completed", "at": _now().isoformat()}]
        if not is_revision:
            system_transition(db, ag, "ai_review_completed", "AI analysis completed — findings require human review")
            if ag.assigned_reviewer_id:
                system_transition(db, ag, "assigned_for_legal_review")
        link = f"/agreements/{ag.id}"
        for uid in {ag.owner_id, ag.assigned_reviewer_id} - {None}:
            notify(db, uid, "processing_complete", f"Analysis complete: {ag.title} v{version.version_number}",
                   f"Risk score {score} ({level}). {len(findings)} findings.", link)
        highs = [f for f in findings if f.severity == "High"]
        if highs and ag.assigned_reviewer_id:
            notify(db, ag.assigned_reviewer_id, "high_risk", f"{len(highs)} high-risk finding(s): {ag.title}",
                   ", ".join(f.title for f in highs[:3]), link + "?tab=risks")
        if version.is_signed_copy:
            _notify_signed_check(db, ag, link)
        elif is_revision and ag.assigned_reviewer_id:
            notify(db, ag.assigned_reviewer_id, "revised_upload", f"Revised version uploaded: {ag.title}",
                   f"Version {version.version_number} has been re-analysed. Review comment resolution.", link + "?tab=resolution")
            from app.models import CommentResolution
            open_res = [r for r in db.scalars(select(CommentResolution).where(CommentResolution.evaluated_version_id == version.id)).all()
                        if r.effective_status != "Addressed"]
            if open_res:
                statuses = sorted({r.effective_status for r in open_res})
                notify(db, ag.assigned_reviewer_id, "unresolved_comments", f"{len(open_res)} reviewer comment(s) not addressed: {ag.title}",
                       f"Statuses in v{version.version_number}: {', '.join(statuses)}.", link + "?tab=resolution")
        audit(db, None, "ai.analysis_completed", "agreement_version", version.id, {"risk_score": score, "findings": len(findings)})
        db.commit()
        if version.is_signed_copy and ag.status == "approved":
            _suggest_obligations(db, ag)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        job = db.get(DocumentProcessingJob, job_id)
        version = db.get(AgreementVersion, job.version_id)
        ag = db.get(Agreement, version.agreement_id)
        msg = str(exc) if isinstance(exc, (ValueError, UnsafeDocumentError)) else f"Processing error ({type(exc).__name__})"
        log.exception("Processing failed for version %s", version.id)
        job.status, job.stage, job.error, job.finished_at = "failed", "failed", msg[:1000], _now()
        job.stage_log = list(job.stage_log or []) + [{"stage": "failed", "status": "failed", "at": _now().isoformat()}]
        version.processing_status = "failed"
        system_transition(db, ag, "processing_failed", msg[:200])
        notify(db, ag.owner_id, "processing_failed", f"Processing failed: {ag.title}", msg[:300], f"/agreements/{ag.id}")
        audit(db, None, "ai.analysis_failed", "agreement_version", version.id, {"error": type(exc).__name__})
        db.commit()


def _previous_version(db: Session, version: AgreementVersion) -> AgreementVersion | None:
    return db.scalar(select(AgreementVersion).where(AgreementVersion.agreement_id == version.agreement_id,
                                                    AgreementVersion.version_number < version.version_number,
                                                    AgreementVersion.processing_status == "completed")
                     .order_by(AgreementVersion.version_number.desc()).limit(1))


def _store_comments(db: Session, ag: Agreement, version: AgreementVersion, parsed, clauses: list[DocumentClause]):
    prior = db.scalars(select(WordComment).where(WordComment.agreement_id == ag.id, WordComment.version_id != version.id,
                                                 WordComment.source == "word", WordComment.carried_from_id.is_(None))).all()
    row_by_wid: dict[str, WordComment] = {}
    for c in parsed.comments:
        clause = _clause_for_paragraphs(clauses, c["paragraph_ids"])
        user = _match_user(db, c["author"], c["initials"])
        carried = None
        for p in prior:
            # Same Word comment retained in the new file: same author and text (durable ids alone can collide across files)
            if p.author == c["author"] and " ".join(p.text.split()) == " ".join(c["text"].split()):
                carried = p
                break
        row = WordComment(version_id=version.id, agreement_id=ag.id, source="word", word_comment_id=c["word_comment_id"],
                          para_id=c["para_id"], durable_id=c["durable_id"], author=c["author"], initials=c["initials"],
                          author_user_id=user.id if user else None,
                          reviewer_department=(user.department.name if user and user.department else None),
                          commented_at=c["date"], text=c["text"], referenced_text=c["referenced_text"],
                          paragraph_ids=c["paragraph_ids"], paragraph_text=c["paragraph_text"],
                          clause_ref=clause.clause_ref if clause else None, clause_id=clause.id if clause else None,
                          in_table=c["in_table"], word_done=c["done"], anchor_status=c["anchor_status"],
                          unknown_fields=c["unknown_fields"], is_new_observation=carried is None and version.version_number > 1,
                          carried_from_id=carried.id if carried else None)
        db.add(row)
        row_by_wid[c["word_comment_id"]] = row
    db.flush()
    for c in parsed.comments:
        row = row_by_wid[c["word_comment_id"]]
        parent = row_by_wid.get(c["parent_word_comment_id"]) if c["parent_word_comment_id"] else None
        if parent:
            row.parent_id = parent.id
    db.flush()
    for c in parsed.comments:
        row = row_by_wid[c["word_comment_id"]]
        if row.parent_id is None:
            th = CommentThread(agreement_id=ag.id, version_id=version.id, root_comment_id=row.id,
                               status="closed" if row.word_done else "open")
            db.add(th)
            db.flush()
            replies = [row_by_wid[x["word_comment_id"]] for x in parsed.comments if x["parent_word_comment_id"] == c["word_comment_id"]]
            for r in replies:
                th.replies.append(CommentReply(source="word", word_comment_row_id=r.id, author_name=r.author, text=r.text,
                                               replied_at=r.commented_at))
            th.reply_count = len(replies)
    db.flush()


SIGNIFICANT_CATEGORIES = {"payment", "liability", "indemnification", "termination", "governing_law", "dispute_resolution",
                          "confidentiality", "data_protection", "term_renewal", "penalties"}


def _store_revisions(db: Session, version: AgreementVersion, parsed, clauses: list[DocumentClause]):
    for r in parsed.revisions:
        clause = _clause_for_paragraphs(clauses, [r["paragraph_id"]] if r["paragraph_id"] else [])
        significant = r["change_type"] in ("insertion", "deletion", "move_to") and (
            (clause and clause.category in SIGNIFICANT_CATEGORIES) or len(r["text"]) > 60 or bool(re.search(r"\d", r["text"])))
        db.add(TrackedChange(version_id=version.id, revision_id=r["revision_id"], change_type=r["change_type"], text=r["text"],
                             author=r["author"], changed_at=r["date"], paragraph_id=r["paragraph_id"],
                             paragraph_original=r["paragraph_original"], paragraph_revised=r["paragraph_revised"],
                             clause_ref=clause.clause_ref if clause else None, clause_id=clause.id if clause else None,
                             in_table=r["in_table"], move_name=r.get("move_name"), format_details=r.get("format_details"),
                             origin="retained_in_file", is_significant=bool(significant), unknown_fields=r["unknown_fields"]))
    db.flush()


def _apply_pharma_tags(db: Session, ag: Agreement, text: str) -> None:
    """Fill the pharma tags the uploader left blank: family and role from the type, brands from the brand master list,
    therapy area and molecule from the first brand found, and the plant from the plant names in the text."""
    ag.document_family = family_of(ag.agreement_type)
    if not ag.counterparty_role and ag.agreement_type in TYPE_ROLE:
        ag.counterparty_role = TYPE_ROLE[ag.agreement_type]
    if not ag.brands:
        found = find_brands(db, text)
        if found:
            ag.brands = [b.name for b in found]
            if not ag.therapy_area:
                ag.therapy_area = next((b.therapy_area for b in found if b.therapy_area), None)
            if not ag.molecule:
                ag.molecule = ", ".join(dict.fromkeys(b.molecule for b in found if b.molecule))[:200]
    if not ag.plant:
        ag.plant = detect_plant(text)


def find_brands(db: Session, text: str) -> list[Brand]:
    """Active brands named in the text (whole word, any case), in the order they first appear."""
    low = text.lower()
    hits = []
    for b in db.scalars(select(Brand).where(Brand.is_active.is_(True))).all():
        m = re.search(rf"(?<![a-z0-9]){re.escape(b.name.lower())}(?![a-z0-9])", low)
        if m:
            hits.append((m.start(), b))
    return [b for _, b in sorted(hits, key=lambda h: h[0])]


def _suggest_obligations(db: Session, ag: Agreement) -> None:
    """After signing: list the deliverables and duties found in the contract for a person to confirm."""
    from app.services.obligations import suggest
    try:
        suggest(db, ag, None)
        db.commit()
    except Exception:  # noqa: BLE001 - can be run again from the contract's Obligations tab
        db.rollback()
        log.exception("obligation suggestions failed for agreement %s", ag.id)


def _notify_signed_check(db: Session, ag: Agreement, link: str) -> None:
    from app.services.signed_check import run_signed_check
    try:
        res = run_signed_check(db, ag)
    except Exception:  # noqa: BLE001 - the check can be re-run from the agreement page
        log.exception("signed copy check failed for agreement %s", ag.id)
        return
    if res.get("state") not in ("match", "differences"):
        return
    ok = res["state"] == "match"
    title = (f"Signed copy matches the approved version: {ag.title}" if ok
             else f"Signed copy differs from the approved version: {ag.title}")
    msg = ("No wording changes found." if ok else
           f"{len(res['differences'])} clause(s) differ, {res['material']} material. Check before filing.")
    for uid in {ag.owner_id, ag.assigned_reviewer_id} - {None}:
        notify(db, uid, "signed_copy_check", title, msg, link + "?tab=signed")
    audit(db, None, "signed_copy.checked", "agreement", ag.id,
          {"state": res["state"], "differences": len(res.get("differences", [])), "signed_version": res["signed_version"]})


def _apply_dates(db: Session, ag: Agreement, meta: list[dict]):
    """Copy extracted dates to the agreement unless a human already verified them; reminders follow verification state."""
    from app.services.lifecycle import open_cycle
    cycle = open_cycle(db, ag)
    if ag.dates_verified and not cycle:
        return
    md = {m["field_name"]: m for m in meta}
    def d(name):
        v = md.get(name, {}).get("value")
        try:
            return date.fromisoformat(v) if v else None
        except ValueError:
            return None
    if cycle:
        # A short amendment often repeats no dates; keep the contract's own unless this version states different ones.
        notice = md.get("notice_period", {}).get("normalized_value")
        if not d("expiry_date") or (d("expiry_date") == ag.expiry_date and (not isinstance(notice, int) or notice == ag.notice_period_days)):
            return
        ag.dates_verified = False
    ag.effective_date = d("effective_date") or ag.effective_date
    ag.expiry_date = d("expiry_date") or ag.expiry_date
    nd = md.get("notice_period", {}).get("normalized_value")
    if isinstance(nd, int):
        ag.notice_period_days = nd
    renewal = md.get("renewal_conditions", {}).get("normalized_value") or {}
    ag.renewal_type = renewal.get("type") if isinstance(renewal, dict) else None
    if ag.expiry_date:
        ag.renewal_date = ag.expiry_date + timedelta(days=1) if ag.renewal_type == "automatic" else None
        ag.termination_notice_deadline = ag.expiry_date - timedelta(days=ag.notice_period_days) if ag.notice_period_days else None
    schedule_reminders(db, ag)


def schedule_reminders(db: Session, ag: Agreement):
    # Keep only reminders already sent for a date that still stands; after a renewal the new date gets its own set.
    targets = {"expiry": ag.expiry_date, "renewal": ag.renewal_date, "notice_deadline": ag.termination_notice_deadline}
    for r in db.scalars(select(ContractReminder).where(ContractReminder.agreement_id == ag.id)).all():
        if r.status != "sent" or r.target_date != targets.get(r.reminder_type):
            db.delete(r)
    db.flush()
    status = "scheduled" if ag.dates_verified else "needs_review"
    days = get_setting(db, "reminders.days_before") or [90, 60, 30, 15, 7]
    sent = {(r.reminder_type, r.days_before) for r in db.scalars(select(ContractReminder).where(ContractReminder.agreement_id == ag.id)).all()}
    for rtype, target in targets.items():
        if not target:
            continue
        for n in days:
            if (rtype, n) in sent:
                continue
            db.add(ContractReminder(agreement_id=ag.id, reminder_type=rtype, target_date=target, days_before=n,
                                    remind_on=target - timedelta(days=n), status=status))
    db.flush()


def department_name(db: Session, dept_id) -> str | None:
    d = db.get(Department, dept_id) if dept_id else None
    return d.name if d else None
