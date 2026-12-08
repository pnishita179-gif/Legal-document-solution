"""Risk rules + weighted scoring, missing-clause checklists, and template deviation analysis."""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import services as ai
from app.comparison.engine import ClauseIn, align_clauses, text_ratio
from app.comparison.signals import extract_signals
from app.document_processing.clauses import CATEGORY_KEYWORDS, CATEGORY_LABELS, clause_has_category
from app.models import (AgreementTemplate, ChecklistResult, ClauseLibrary, DocumentClause, ReviewChecklist,
                        RiskFinding, RiskRule, TemplateDeviation, TemplateVersion)
from app.services.common import get_setting

OPS = {">": lambda a, b: a > b, ">=": lambda a, b: a >= b, "<": lambda a, b: a < b, "<=": lambda a, b: a <= b,
       "==": lambda a, b: a == b, "!=": lambda a, b: a != b}


def _approved_clause(db: Session, category: str | None, agreement_type: str | None = None) -> ClauseLibrary | None:
    if not category:
        return None
    rows = db.scalars(select(ClauseLibrary).where(ClauseLibrary.category == category, ClauseLibrary.approval_status == "approved",
                                                  ClauseLibrary.is_latest.is_(True))).all()
    for r in rows:
        if not r.agreement_types or (agreement_type and agreement_type in r.agreement_types):
            return r
    return rows[0] if rows else None


def _sentence(text: str, match: str) -> str:
    for s in re.split(r"(?<=[.;])\s+", text):
        if match.lower() in s.lower():
            return s.strip()
    return text[:300]


def evaluate_rules(db: Session, *, clauses: list[DocumentClause], full_text: str, agreement_type: str | None) -> list[dict]:
    findings = []
    rules = db.scalars(select(RiskRule).where(RiskRule.is_active.is_(True))).all()
    for rule in rules:
        if rule.applies_to and agreement_type not in rule.applies_to:
            continue
        cfg = rule.config or {}
        cats = cfg.get("categories") or []
        scope = [c for c in clauses if not cats or any(clause_has_category(c.category, c.title, k) for k in cats)]
        hits: list[tuple[DocumentClause | None, str, str]] = []  # clause, quote, reason detail
        if rule.condition_type == "pattern_present":
            for c in scope:
                for pat in cfg.get("patterns", []):
                    m = re.search(pat, c.text, re.I)
                    if m:
                        hits.append((c, _sentence(c.text, m.group(0)), f"Matched '{m.group(0)}'"))
                        break
        elif rule.condition_type == "clause_missing":
            cat = cfg.get("category")
            present = any(clause_has_category(c.category, c.title, cat) for c in clauses)
            kw_hit = any(k in full_text.lower() for k in cfg.get("keywords", CATEGORY_KEYWORDS.get(cat, [])))
            if not present and not kw_hit:
                hits.append((None, None, f"No {CATEGORY_LABELS.get(cat, cat)} clause or related language found"))
            elif not present and kw_hit and cfg.get("flag_if_only_mentioned", True):
                hits.append((None, None, f"No dedicated {CATEGORY_LABELS.get(cat, cat)} clause; related wording appears elsewhere and requires verification"))
        elif rule.condition_type == "numeric_threshold":
            sig = cfg.get("signal")
            for c in scope:
                v = extract_signals(c.text).get(sig)
                if v is not None and OPS[cfg.get("op", ">")](v, cfg.get("value", 0)):
                    hits.append((c, _sentence(c.text, str(v)), f"{sig.replace('_', ' ')} = {v} (threshold {cfg.get('op')} {cfg.get('value')})"))
        elif rule.condition_type == "clause_lacks_terms":
            for c in scope:
                pats = cfg.get("required_patterns", [])
                if pats and not any(re.search(p, c.text, re.I) for p in pats):
                    hits.append((c, c.text[:300], cfg.get("reason", "Required protective wording is absent")))
        for clause, quote, detail in hits[:3]:
            lib = _approved_clause(db, rule.suggested_clause_category or rule.category, agreement_type)
            findings.append({
                "rule_id": rule.id, "rule_code": rule.code, "title": rule.title, "category": rule.category,
                "severity": rule.severity, "clause_text": quote, "reason": f"{rule.description} {detail}.".strip(),
                "business_impact": rule.business_impact, "policy_reference": rule.policy_reference,
                "recommended_action": rule.recommended_action,
                "suggested_clause": lib.clause_text if lib else None,
                "source_ref": {"clause_ref": clause.clause_ref, "clause_title": clause.title, "paragraph_ids": clause.paragraph_ids,
                               "page": clause.page_number} if clause else {},
                "clause_id": clause.id if clause else None, "origin": "rule", "weight": rule.weight,
            })
    return findings


def compute_score(db: Session, findings: list[RiskFinding]) -> tuple[float, str, list[dict]]:
    mult = get_setting(db, "risk.severity_multipliers")
    thr = get_setting(db, "risk.thresholds")
    breakdown, total = [], 0.0
    for f in findings:
        if f.review_status == "dismissed":
            contrib = 0.0
        else:
            contrib = round(f.weight * float(mult.get(f.severity, 0.5)), 1)
        total += contrib
        breakdown.append({"finding_id": str(f.id), "title": f.title, "severity": f.severity, "rule_code": f.rule_code,
                          "weight": f.weight, "multiplier": mult.get(f.severity), "contribution": contrib,
                          "status": f.review_status})
    score = round(min(100.0, total), 1)
    level = "High" if score >= thr["high"] else "Medium" if score >= thr["medium"] else "Low"
    if any(f.severity == "High" and f.review_status not in ("dismissed",) for f in findings) and level == "Low":
        level = "Medium"
    return score, level, breakdown


def evaluate_checklist(db: Session, *, version_id, clauses: list[DocumentClause], full_text: str, agreement_type: str | None,
                       template_clauses: list[dict] | None) -> list[ChecklistResult]:
    cl = db.scalar(select(ReviewChecklist).where(ReviewChecklist.agreement_type == agreement_type, ReviewChecklist.is_active.is_(True))) \
        or db.scalar(select(ReviewChecklist).where(ReviewChecklist.agreement_type == "Default", ReviewChecklist.is_active.is_(True)))
    if not cl:
        return []
    out = []
    tmpl_by_cat = {t["category"]: t for t in (template_clauses or [])}
    for item in cl.items:
        matches = [c for c in clauses if clause_has_category(c.category, c.title, item.clause_category)]
        lib = _approved_clause(db, item.clause_category, agreement_type)
        res = ChecklistResult(version_id=version_id, item_id=item.id)
        if not matches:
            kws = [k for k in CATEGORY_KEYWORDS.get(item.clause_category, []) if k != "term"]
            mention = next((k for k in kws if re.search(rf"\b{re.escape(k)}", full_text, re.I)), None)
            if mention:
                res.status = "requires_verification"
                res.evidence = _sentence(full_text, mention)
                res.explanation = f"No dedicated {item.title} clause, but related wording ('{mention}') appears elsewhere."
            else:
                res.status = "missing"
                res.explanation = f"No {item.title} clause was found in the agreement."
            if lib:
                res.recommendation = f"Insert the approved clause '{lib.title}'."
                res.recommended_clause_id = lib.id
            else:
                res.recommendation = f"Add a {item.title} clause (no approved library clause available)."
        else:
            c = matches[0]
            res.clause_id = c.id
            res.evidence = c.text[:400]
            missing_terms = [t for t in (item.required_terms or []) if not re.search(t, c.text, re.I)]
            tmpl = tmpl_by_cat.get(item.clause_category)
            if missing_terms:
                res.status = "incomplete"
                res.explanation = f"Clause {c.clause_ref} lacks expected elements: {', '.join(missing_terms)}."
                res.recommendation = f"Expand clause {c.clause_ref} using the approved library wording." if lib else None
                res.recommended_clause_id = lib.id if lib else None
            elif tmpl and text_ratio(tmpl["text"], c.text) < 0.6:
                res.status = "deviated"
                res.explanation = f"Clause {c.clause_ref} differs materially from the approved template."
            else:
                res.status = "present"
                res.explanation = f"Found in clause {c.clause_ref} ({c.title})."
        out.append(res)
    return out


def approved_template_version(db: Session, agreement_type: str | None, template_id=None) -> TemplateVersion | None:
    if template_id:
        t = db.get(AgreementTemplate, template_id)
    else:
        t = db.scalar(select(AgreementTemplate).where(AgreementTemplate.agreement_type == agreement_type,
                                                      AgreementTemplate.status == "approved"))
    if not t or not t.current_version_id:
        return None
    return db.get(TemplateVersion, t.current_version_id)


def compare_to_template(db: Session, *, version_id, clauses: list[DocumentClause], tv: TemplateVersion,
                        mandatory_categories: set[str]) -> list[TemplateDeviation]:
    tin = [ClauseIn(t["clause_ref"], t["title"], t["category"], t["text"], i) for i, t in enumerate(tv.clauses)
           if t["category"] != "preamble"]
    ain = [ClauseIn(c.clause_ref, c.title, c.category, c.text, c.order_index) for c in clauses if c.category != "preamble"]
    out = []
    for t, a, score, _ in align_clauses(tin, ain, semantic_threshold=0.6):
        if t and a:
            ratio = text_ratio(t.text, a.text)
            ts, as_ = extract_signals(t.text), extract_signals(a.text)
            if ts["payment_days"] and as_["payment_days"] and ts["payment_days"] != as_["payment_days"]:
                dtype = "non_standard_financial"
            elif ratio < 0.9:
                dtype = "modified"
            else:
                continue
            exp = ai.explain_deviation(db, t.text, a.text, t.category, version_id)
            out.append(TemplateDeviation(version_id=version_id, template_version_id=tv.id, deviation_type=dtype,
                                         clause_category=t.category, template_clause_ref=t.clause_ref, actual_clause_ref=a.clause_ref,
                                         template_text=t.text, actual_text=a.text, similarity=round(ratio, 3),
                                         explanation=exp.data.explanation, recommended_action=exp.data.recommended_action,
                                         requires_legal_approval=exp.data.requires_legal_approval or dtype == "non_standard_financial",
                                         mode=exp.mode))
        elif t:
            exp = ai.explain_deviation(db, t.text, None, t.category, version_id)
            out.append(TemplateDeviation(version_id=version_id, template_version_id=tv.id,
                                         deviation_type="missing_mandatory" if t.category in mandatory_categories else "removed",
                                         clause_category=t.category, template_clause_ref=t.clause_ref, template_text=t.text,
                                         explanation=exp.data.explanation, recommended_action=exp.data.recommended_action,
                                         requires_legal_approval=True, mode=exp.mode))
        elif a:
            exp = ai.explain_deviation(db, None, a.text, a.category, version_id)
            out.append(TemplateDeviation(version_id=version_id, template_version_id=tv.id, deviation_type="additional",
                                         clause_category=a.category, actual_clause_ref=a.clause_ref, actual_text=a.text,
                                         explanation=exp.data.explanation, recommended_action=exp.data.recommended_action,
                                         requires_legal_approval=a.category in ("liability", "indemnification", "governing_law", "term_renewal"),
                                         mode=exp.mode))
    return out
