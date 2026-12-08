"""Persisted version comparisons with risk deltas and AI impact explanations."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import services as ai
from app.comparison.engine import ClauseIn, compare_clauses, comparison_stats
from app.core.errors import BadRequest
from app.models import AgreementVersion, ComparisonItem, DocumentClause, RiskFinding, VersionComparison


def version_clauses(db: Session, version_id) -> list[DocumentClause]:
    return db.scalars(select(DocumentClause).where(DocumentClause.version_id == version_id).order_by(DocumentClause.order_index)).all()


def to_in(clauses: list[DocumentClause]) -> list[ClauseIn]:
    return [ClauseIn(c.clause_ref, c.title, c.category, c.text, c.order_index) for c in clauses]


def risk_changes(db: Session, base_id, target_id) -> dict:
    b = db.scalars(select(RiskFinding).where(RiskFinding.version_id == base_id)).all()
    t = db.scalars(select(RiskFinding).where(RiskFinding.version_id == target_id)).all()
    bk = {(f.rule_code or f.title): f for f in b}
    tk = {(f.rule_code or f.title): f for f in t}
    return {
        "new_risks": [{"title": f.title, "severity": f.severity, "category": f.category, "id": str(f.id)} for k, f in tk.items() if k not in bk],
        "resolved_risks": [{"title": f.title, "severity": f.severity, "category": f.category} for k, f in bk.items() if k not in tk],
        "changed_risks": [{"title": f.title, "from": bk[k].severity, "to": f.severity, "clause_from": bk[k].clause_text, "clause_to": f.clause_text}
                          for k, f in tk.items() if k in bk and (bk[k].severity != f.severity or (bk[k].clause_text or "") != (f.clause_text or ""))],
        "base_score": db.get(AgreementVersion, base_id).risk_score, "target_score": db.get(AgreementVersion, target_id).risk_score,
    }


def get_or_create_comparison(db: Session, base: AgreementVersion, target: AgreementVersion, user_id=None, refresh: bool = False) -> VersionComparison:
    if base.agreement_id != target.agreement_id:
        raise BadRequest("Versions belong to different agreements")
    if base.id == target.id:
        raise BadRequest("Select two different versions")
    existing = db.scalar(select(VersionComparison).where(VersionComparison.base_version_id == base.id,
                                                         VersionComparison.target_version_id == target.id))
    if existing and not refresh:
        existing.risk_changes = risk_changes(db, base.id, target.id)
        return existing
    if existing:
        db.delete(existing)
        db.flush()
    items = compare_clauses(to_in(version_clauses(db, base.id)), to_in(version_clauses(db, target.id)))
    comp = VersionComparison(agreement_id=base.agreement_id, base_version_id=base.id, target_version_id=target.id,
                             stats=comparison_stats(items), risk_changes=risk_changes(db, base.id, target.id), created_by=user_id)
    modes = set()
    for i, it in enumerate(items):
        sem = it.semantic
        if it.change_type in ("modified", "added", "deleted") and it.is_material:
            res = ai.change_impact(db, it.category, it.base.text if it.base else None, it.target.text if it.target else None, target.id)
            modes.add(res.mode)
            sem = dict(sem or {"kinds": [it.category or "other"]})
            sem["ai_explanation"] = res.data.explanation
            sem["impact"] = res.data.impact
            sem["mode"] = res.mode
        comp.items.append(ComparisonItem(
            order_index=i, change_type=it.change_type, category=it.category,
            base_clause_ref=it.base.clause_ref if it.base else None, target_clause_ref=it.target.clause_ref if it.target else None,
            base_title=it.base.title if it.base else None, target_title=it.target.title if it.target else None,
            base_text=it.base.text if it.base else None, target_text=it.target.text if it.target else None,
            similarity=it.similarity, diff_ops=it.diff_ops, semantic_change=sem, is_material=it.is_material))
    comp.mode = "watsonx" if "watsonx" in modes else ("fallback" if "fallback" in modes else "demo" if modes else "deterministic")
    db.add(comp)
    db.flush()
    return comp
