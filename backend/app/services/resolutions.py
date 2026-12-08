"""Cross-version comment resolution: evaluates every historical reviewer comment against every later version."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import services as ai
from app.comparison import resolution as R
from app.comparison.engine import align_clauses
from app.core.errors import BadRequest
from app.models import (Agreement, AgreementVersion, CommentResolution, DocumentClause, FeedbackConflict, ResolutionHistory,
                        User, WordComment)
from app.services.common import audit
from app.services.comparisons import to_in, version_clauses


def _word_status_in(db: Session, comment: WordComment, version: AgreementVersion) -> str:
    """Word-native status of this comment inside the evaluated version's file (kept separate from AI/human status)."""
    if comment.version_id == version.id:
        return {True: "resolved", False: "open", None: "unknown"}[comment.word_done]
    copy = db.scalar(select(WordComment).where(WordComment.version_id == version.id, WordComment.carried_from_id == comment.id))
    if copy:
        return {True: "resolved", False: "open", None: "unknown"}[copy.word_done]
    # A DOCX that no longer contains the comment: Word history is gone, which says nothing about fulfilment.
    if version.file and version.file.file_kind == "docx":
        return "comment_removed"
    return "unknown"


def run_resolution(db: Session, agreement: Agreement) -> list[CommentResolution]:
    versions = [v for v in sorted(agreement.versions, key=lambda v: v.version_number) if v.processing_status == "completed"]
    if not versions:
        return []
    latest = versions[-1]
    clause_cache = {v.id: version_clauses(db, v.id) for v in versions}
    cats = {v.id: {c.category for c in clause_cache[v.id]} for v in versions}
    align_cache: dict[tuple, dict] = {}

    def mapped(origin_v, target_v, clause: DocumentClause | None) -> DocumentClause | None:
        if clause is None:
            return None
        if origin_v.id == target_v.id:
            return clause
        key = (origin_v.id, target_v.id)
        if key not in align_cache:
            src, dst = clause_cache[origin_v.id], clause_cache[target_v.id]
            sin, din = to_in(src), to_in(dst)
            m = {}
            for b, t, *_ in align_clauses(sin, din):
                if b and t:
                    m[b.clause_ref] = next(c for c in dst if c.clause_ref == t.clause_ref)
            align_cache[key] = m
        return align_cache[key].get(clause.clause_ref)

    roots = db.scalars(select(WordComment).where(WordComment.agreement_id == agreement.id, WordComment.parent_id.is_(None),
                                                 WordComment.carried_from_id.is_(None))).all()
    vindex = {v.id: i for i, v in enumerate(versions)}
    results: list[CommentResolution] = []
    for c in roots:
        if c.version_id not in vindex:
            continue
        origin = versions[vindex[c.version_id]]
        oclause = db.get(DocumentClause, c.clause_id) if c.clause_id else None
        intent = R.extract_intent(c.text, oclause.category if oclause else None)
        targets = versions[vindex[c.version_id] + 1:] or [origin]
        prior = None
        for tv in targets:
            if intent["intent_type"] == "add_clause":
                tclause = next((x for x in clause_cache[tv.id] if x.category == intent["topic"]), None)
            else:
                tclause = mapped(origin, tv, oclause)
            if oclause is None and intent["intent_type"] != "add_clause":
                ev = {"status": R.VERIFY, "confidence": 0.3, "decisive": False, "evidence": [],
                      "explanation": "The comment is not anchored to identifiable clause text; verify manually."}
            else:
                ev = R.evaluate(intent, oclause.text if oclause else None, tclause.text if tclause else None,
                                revised_doc_categories=cats[tv.id], original_doc_categories=cats[origin.id],
                                revised_clause_ref=tclause.clause_ref if tclause else None, version_label=f"v{tv.version_number}")
            mode = "deterministic"
            if tv.id == origin.id:
                ev["explanation"] = ("No revised version has been uploaded since this comment was made. " + ev["explanation"]) \
                    if ev["status"] != R.ADDRESSED else ev["explanation"]
            elif not ev.get("decisive"):
                refined = ai.refine_resolution(db, comment=c.text, requested=intent["requested_change"],
                                               original=oclause.text if oclause else None, revised=tclause.text if tclause else None,
                                               version_id=tv.id)
                if refined:
                    ev.update(status=refined.data.status, explanation=refined.data.explanation, confidence=refined.data.confidence,
                              evidence=[{"version": f"v{tv.version_number}", "clause_ref": tclause.clause_ref if tclause else None, "quote": q}
                                        for q in refined.data.evidence])
                    mode = "watsonx"
            status, explanation = R.apply_history(ev["status"], ev["explanation"], prior)
            row = db.scalar(select(CommentResolution).where(CommentResolution.comment_id == c.id,
                                                            CommentResolution.evaluated_version_id == tv.id))
            changed = row is None or (row.ai_status != status and row.ai_status != R.CONFLICT)
            if row is None:
                row = CommentResolution(agreement_id=agreement.id, comment_id=c.id, origin_version_id=origin.id, evaluated_version_id=tv.id)
                db.add(row)
            row.intent = intent
            row.requested_modification = intent["requested_change"]
            row.original_clause_ref = oclause.clause_ref if oclause else None
            row.original_clause_text = oclause.text if oclause else None
            row.revised_clause_ref = tclause.clause_ref if tclause else None
            row.revised_clause_text = tclause.text if tclause else None
            row.ai_status, row.ai_explanation, row.evidence = status, explanation, ev["evidence"]
            row.confidence, row.mode = ev["confidence"], mode
            row.word_status = _word_status_in(db, c, tv)
            db.flush()
            if changed:
                db.add(ResolutionHistory(resolution_id=row.id, comment_id=c.id, version_id=tv.id, status=status, status_source="ai",
                                         reason=explanation[:500]))
            prior = row.effective_status
            results.append(row)
    db.flush()
    _detect_conflicts(db, agreement, latest, roots)
    return results


def _department_of(db: Session, c: WordComment) -> str | None:
    if c.reviewer_department:
        return c.reviewer_department
    u = db.get(User, c.author_user_id) if c.author_user_id else None
    return u.department.name if u and u.department else None


def _detect_conflicts(db: Session, agreement: Agreement, latest: AgreementVersion, roots: list[WordComment]) -> None:
    active = []
    for c in roots:
        r = db.scalar(select(CommentResolution).where(CommentResolution.comment_id == c.id, CommentResolution.evaluated_version_id == latest.id))
        if r is None:
            continue
        # Open historical requests, plus every comment raised on the latest version (it may agree with the
        # current text but still contradict another stakeholder's instruction).
        if r.effective_status == R.ADDRESSED and c.version_id != latest.id:
            continue
        clause = db.get(DocumentClause, c.clause_id) if c.clause_id else None
        active.append({"id": c.id, "author": c.author, "department": _department_of(db, c), "text": c.text,
                       "intent": R.extract_intent(c.text, clause.category if clause else None), "resolution": r})
    groups = R.detect_conflicts(active)
    open_topics = set()
    for g in groups:
        open_topics.add(g["topic"])
        fc = db.scalar(select(FeedbackConflict).where(FeedbackConflict.agreement_id == agreement.id, FeedbackConflict.topic == g["topic"],
                                                      FeedbackConflict.status == "open"))
        if fc is None:
            fc = FeedbackConflict(agreement_id=agreement.id, version_id=latest.id, topic=g["topic"])
            db.add(fc)
        fc.version_id, fc.description, fc.comment_ids, fc.positions = latest.id, g["description"], g["comment_ids"], g["positions"]
        db.flush()
        for a in active:
            if str(a["id"]) in g["comment_ids"]:
                r = a["resolution"]
                r.conflict_id = fc.id
                same_version = r.origin_version_id == r.evaluated_version_id
                if r.ai_status in (R.UNRESOLVED, R.VERIFY) or (same_version and r.ai_status == R.ADDRESSED):
                    r.ai_status = R.CONFLICT
                    r.ai_explanation = g["description"]
                    last = db.scalar(select(ResolutionHistory).where(ResolutionHistory.resolution_id == r.id)
                                     .order_by(ResolutionHistory.created_at.desc()).limit(1))
                    if last and last.status == R.CONFLICT:
                        continue
                    db.add(ResolutionHistory(resolution_id=r.id, comment_id=r.comment_id, version_id=latest.id, status=R.CONFLICT,
                                             status_source="ai", reason="Conflicting reviewer instructions detected"))


def override(db: Session, res: CommentResolution, user: User, status: str, reason: str) -> CommentResolution:
    if status not in R.STATUSES:
        raise BadRequest(f"Status must be one of {', '.join(R.STATUSES)}")
    if not reason or len(reason.strip()) < 5:
        raise BadRequest("A reason of at least 5 characters is required to override the AI status")
    prev = res.effective_status
    res.human_status, res.human_reason = status, reason.strip()
    res.verified_by, res.verified_at = user.id, datetime.now(timezone.utc)
    db.add(ResolutionHistory(resolution_id=res.id, comment_id=res.comment_id, version_id=res.evaluated_version_id, status=status,
                             status_source="human", reason=reason.strip(), actor_id=user.id))
    audit(db, user, "comment_resolution.override", "comment_resolution", res.id, {"from": prev, "to": status})
    return res
