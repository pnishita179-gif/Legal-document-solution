"""Version comparisons, comment resolutions and conflicting feedback."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BadRequest, NotFound
from app.models import AgreementVersion, CommentResolution, FeedbackConflict, ResolutionHistory, User, VersionComparison
from app.schemas.requests import CompareIn, ConflictUpdateIn, OverrideIn
from app.schemas.serializers import iso, resolution_out
from app.security.auth import get_agreement_for, get_current_user, require
from app.services.common import audit, notify
from app.services.comparisons import get_or_create_comparison
from app.services.reports import render_pdf, render_xlsx
from app.services.open_points import build_open_points
from app.services.resolutions import override, run_resolution

router = APIRouter(tags=["review"])


def comparison_out(c: VersionComparison, vn: dict) -> dict:
    return {"id": str(c.id), "agreement_id": str(c.agreement_id), "base_version_id": str(c.base_version_id),
            "target_version_id": str(c.target_version_id), "base_version": vn.get(c.base_version_id), "target_version": vn.get(c.target_version_id),
            "stats": c.stats, "risk_changes": c.risk_changes, "mode": c.mode, "created_at": iso(c.created_at),
            "items": [{"id": str(i.id), "order": i.order_index, "change_type": i.change_type, "category": i.category,
                       "base_clause_ref": i.base_clause_ref, "target_clause_ref": i.target_clause_ref, "base_title": i.base_title,
                       "target_title": i.target_title, "base_text": i.base_text, "target_text": i.target_text, "similarity": i.similarity,
                       "diff_ops": i.diff_ops, "semantic_change": i.semantic_change, "is_material": i.is_material} for i in c.items]}


@router.post("/comparisons")
def compare(body: CompareIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    b, t = db.get(AgreementVersion, body.base_version_id), db.get(AgreementVersion, body.target_version_id)
    if not b or not t:
        raise NotFound("Version")
    ag = get_agreement_for(db, user, b.agreement_id)
    if b.processing_status != "completed" or t.processing_status != "completed":
        raise BadRequest("Both versions must finish processing before comparison")
    c = get_or_create_comparison(db, b, t, user.id, refresh=body.refresh)
    audit(db, user, "comparison.run", "agreement", ag.id, {"base": b.version_number, "target": t.version_number})
    db.commit()
    return comparison_out(c, {v.id: v.version_number for v in ag.versions})


@router.get("/comparisons/{comparison_id}/report")
def comparison_report(comparison_id: uuid.UUID, format: str = "pdf", db: Session = Depends(get_db), user: User = Depends(require("reports.read"))):
    c = db.get(VersionComparison, comparison_id)
    if not c:
        raise NotFound("Comparison")
    ag = get_agreement_for(db, user, c.agreement_id)
    vn = {v.id: v.version_number for v in ag.versions}
    s = c.stats
    rc = c.risk_changes or {}
    report = {"title": "Version Comparison Report", "subtitle": f"{ag.title}: v{vn[c.base_version_id]} → v{vn[c.target_version_id]}",
              "disclaimer": "Semantic explanations are AI or deterministic proposals for legal review.",
              "sections": [
                  {"heading": "Summary", "paragraphs": [f"{k.replace('_', ' ').title()}: {v}" for k, v in s.items()], "table": None},
                  {"heading": "Risk changes", "paragraphs": [], "table": {"columns": ["Type", "Risk", "Severity"], "rows":
                      [["New", r["title"], r["severity"]] for r in rc.get("new_risks", [])] +
                      [["Resolved", r["title"], r["severity"]] for r in rc.get("resolved_risks", [])] +
                      [["Changed", r["title"], f"{r['from']} → {r['to']}"] for r in rc.get("changed_risks", [])]}},
                  {"heading": "Clause changes", "paragraphs": [], "table": {"columns": ["Change", "Original", "Revised", "Original text", "Revised text", "Impact"], "rows":
                      [[i.change_type, f"{i.base_clause_ref or '—'} {i.base_title or ''}", f"{i.target_clause_ref or '—'} {i.target_title or ''}",
                        (i.base_text or "")[:300], (i.target_text or "")[:300],
                        (i.semantic_change or {}).get("ai_explanation") or (i.semantic_change or {}).get("explanation") or ""]
                       for i in c.items if i.change_type != "unchanged"]}}]}
    audit(db, user, "report.exported", "version_comparison", c.id, {"format": format})
    db.commit()
    if format == "xlsx":
        return Response(render_xlsx(report), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="comparison-{ag.agreement_code}.xlsx"'})
    return Response(render_pdf(report), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="comparison-{ag.agreement_code}.pdf"'})


@router.get("/comment-resolutions")
def resolutions(agreement_id: uuid.UUID, version_id: uuid.UUID | None = None, status: str = "", reviewer: str = "",
                db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    vid = version_id or ag.current_version_id
    rows = db.scalars(select(CommentResolution).where(CommentResolution.agreement_id == ag.id, CommentResolution.evaluated_version_id == vid)).all()
    vn = {v.id: v.version_number for v in ag.versions}
    items = [resolution_out(r, vn) for r in rows]
    if status:
        items = [i for i in items if i["effective_status"] in status.split(",")]
    if reviewer:
        items = [i for i in items if i["reviewer"] == reviewer]
    items.sort(key=lambda i: (i["origin_version"] or 0, i["comment_date"] or ""))
    summary = {}
    for i in items:
        summary[i["effective_status"]] = summary.get(i["effective_status"], 0) + 1
    conflicts = db.scalars(select(FeedbackConflict).where(FeedbackConflict.agreement_id == ag.id)).all()
    return {"items": items, "summary": summary, "evaluated_version": vn.get(vid),
            "reviewers": sorted({i["reviewer"] for i in items}),
            "conflicts": [conflict_out(c) for c in conflicts],
            "notes": ["Word resolved status, AI-proposed status and human-verified status are tracked separately.",
                      "A comment is never marked Addressed merely because its clause changed or its Word comment was removed."]}


@router.get("/agreements/{agreement_id}/open-points")
def open_points(agreement_id: uuid.UUID, version_id: uuid.UUID | None = None, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    """Every open point for one version, grouped by clause: open comments, pending tracked changes, and whether the
    previous version's tracked changes were accepted or rejected."""
    ag = get_agreement_for(db, user, agreement_id)
    v = db.get(AgreementVersion, version_id or ag.current_version_id)
    if v is None or v.agreement_id != ag.id:
        raise NotFound("Document version")
    return build_open_points(db, ag, v)


def conflict_out(c: FeedbackConflict) -> dict:
    return {"id": str(c.id), "topic": c.topic, "description": c.description, "positions": c.positions, "status": c.status,
            "owner_id": str(c.owner_id) if c.owner_id else None, "agreed_requirement": c.agreed_requirement, "discussion": c.discussion,
            "created_at": iso(c.created_at), "updated_at": iso(c.updated_at)}


@router.get("/comment-resolutions/{resolution_id}/history")
def resolution_history(resolution_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = db.get(CommentResolution, resolution_id)
    if not r:
        raise NotFound("Resolution")
    ag = get_agreement_for(db, user, r.agreement_id)
    vn = {v.id: v.version_number for v in ag.versions}
    hist = db.scalars(select(ResolutionHistory).where(ResolutionHistory.comment_id == r.comment_id).order_by(ResolutionHistory.created_at)).all()
    users = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_([h.actor_id for h in hist if h.actor_id]))).all()} if hist else {}
    return [{"at": iso(h.created_at), "version": vn.get(h.version_id), "status": h.status, "source": h.status_source, "reason": h.reason,
             "actor": users.get(h.actor_id)} for h in hist]


@router.post("/comment-resolutions/{resolution_id}/override")
def override_status(resolution_id: uuid.UUID, body: OverrideIn, db: Session = Depends(get_db), user: User = Depends(require("resolutions.override"))):
    r = db.get(CommentResolution, resolution_id)
    if not r:
        raise NotFound("Resolution")
    ag = get_agreement_for(db, user, r.agreement_id)
    override(db, r, user, body.status, body.reason)
    db.commit()
    return resolution_out(r, {v.id: v.version_number for v in ag.versions})


@router.post("/comment-resolutions/run")
def rerun(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("ai.run"))):
    ag = get_agreement_for(db, user, agreement_id)
    rows = run_resolution(db, ag)
    audit(db, user, "comment_resolution.rerun", "agreement", ag.id, {"evaluations": len(rows)})
    db.commit()
    return {"ok": True, "evaluations": len(rows)}


@router.patch("/feedback-conflicts/{conflict_id}")
def update_conflict(conflict_id: uuid.UUID, body: ConflictUpdateIn, db: Session = Depends(get_db), user: User = Depends(require("reviews.comment"))):
    c = db.get(FeedbackConflict, conflict_id)
    if not c:
        raise NotFound("Conflict")
    ag = get_agreement_for(db, user, c.agreement_id)
    if body.owner_id:
        c.owner_id = body.owner_id
        notify(db, body.owner_id, "new_comment", f"You own a feedback conflict on {ag.title}", c.description[:200], f"/agreements/{ag.id}?tab=resolution")
    if body.message:
        c.discussion = list(c.discussion or []) + [{"author": user.full_name, "text": body.message, "at": datetime.now(timezone.utc).isoformat()}]
    if body.agreed_requirement is not None:
        c.agreed_requirement = body.agreed_requirement
    if body.resolve:
        if not (c.agreed_requirement or "").strip():
            raise BadRequest("Record the final agreed requirement before resolving the conflict")
        c.status, c.resolved_by = "resolved", user.id
    audit(db, user, "feedback_conflict.updated", "feedback_conflict", c.id, {"resolved": body.resolve})
    db.commit()
    return conflict_out(c)
