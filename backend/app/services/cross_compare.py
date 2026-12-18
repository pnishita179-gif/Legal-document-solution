"""Clause and summary comparison across contracts (SOW: "Clause and summary comparison across the repository, not only between
versions of a single agreement").

Two views:
- side by side: 2-4 chosen contracts, their summaries and every clause type next to each other, measured against the first one;
- one clause type across the repository: the same clause (e.g. limitation of liability) in every contract the user may see.

Everything here is worked out from stored clauses, summaries and the playbook; nothing calls the AI model and nothing is saved.
"""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.comparison.engine import text_ratio, word_diff
from app.comparison.signals import extract_signals
from app.document_processing.clauses import CATEGORY_LABELS, clause_has_category
from app.models import AISummary, Agreement, AgreementVersion, DocumentClause, RiskFinding
from app.services.clause_bank import ORDER, applicable_clauses, check_bank_clause

MIN_SIDE, MAX_SIDE = 2, 4
SKIP = {"preamble", "definitions", "general", "other", "schedule"}
SAME = 0.9  # wording at least this close to the first contract counts as the same
PLAYBOOK_LABELS = {"preferred": "Matches preferred wording", "fallback": "Uses an approved fallback", "different": "Differs from playbook",
                   "red_line": "Crosses a red line", "missing": "Missing (playbook expects it)"}
SUMMARY_FIELDS = [("purpose", "Purpose"), ("term", "Term"), ("contract_value", "Contract value"), ("governing_law", "Governing law"),
                  ("key_deliverables", "Key deliverables"), ("key_commercial_terms", "Key commercial terms"),
                  ("financial_commitments", "Financial commitments"), ("missing_clauses", "Missing clauses")]


# ---------------------------------------------------------------- small helpers
def _clauses(db: Session, version_id) -> list[DocumentClause]:
    return db.scalars(select(DocumentClause).where(DocumentClause.version_id == version_id).order_by(DocumentClause.order_index)).all()


def _summary(db: Session, version_id) -> dict:
    s = db.scalar(select(AISummary).where(AISummary.version_id == version_id, AISummary.summary_type == "concise")
                  .order_by(AISummary.is_current.desc(), AISummary.created_at.desc()).limit(1))
    return (s.content or {}) if s else {}


def _in_category(clauses: list[DocumentClause], cat: str) -> list[DocumentClause]:
    return [c for c in clauses if clause_has_category(c.category, c.title, cat)]


def _days(n: int | None, what: str) -> str | None:
    return f"{n} days{what}" if n is not None else None


def key_value(category: str, text: str) -> str | None:
    """The one fact people compare first for this clause type, read from the wording (e.g. "60 days", "Unlimited")."""
    if not text:
        return None
    s = extract_signals(text)
    pct = f"{s['percents'][0]:g}%" if s["percents"] else None
    period = next((f"{v} {u[:-1] if v == 1 else u}" for v, u in s["periods"]), None)
    if category == "payment":
        return _days(s["payment_days"], "") or period
    if category == "termination":
        return _days(s["notice_days"], "' notice") or period
    if category == "term_renewal":
        renew = "Renews automatically" if s["auto_renewal"] else "No automatic renewal"
        return f"{period}; {renew}" if period else renew
    if category == "liability":
        if s["unlimited"]:
            return "Unlimited"
        if s["cap"]:
            amount = (s["money"] or [None])[0] or pct
            return f"Capped{f' at {amount}' if amount else ''}"
        return "No cap stated"
    if category in ("governing_law", "dispute_resolution"):
        places = [p.title() for p in s["jurisdiction"]]
        return ", ".join(dict.fromkeys(places)) or None
    if category == "indemnification":
        return {"counterparty": "Counterparty indemnifies", "company": "We indemnify", "mutual": "Mutual"}.get(s["indemnitor"] or "", None)
    if category in ("confidentiality", "warranties", "audit"):
        return period
    if category in ("penalties", "insurance"):
        return (s["money"] or [None])[0] or pct
    return None


def _playbook(db: Session, ag: Agreement, clauses: list[DocumentClause], categories: set[str] | None = None) -> dict[str, dict]:
    """Worst playbook result per clause type for this contract."""
    out: dict[str, dict] = {}
    for b in applicable_clauses(db, ag.agreement_type):
        if categories is not None and b.category not in categories:
            continue
        item = check_bank_clause(b, clauses)
        if not item:
            continue
        prev = out.get(b.category)
        if prev is None or ORDER[item["status"]] < ORDER[prev["status"]]:
            out[b.category] = item
    return out


def _playbook_out(item: dict | None) -> dict | None:
    if not item:
        return None
    return {"status": item["status"], "label": PLAYBOOK_LABELS[item["status"]], "bank_title": item["bank_clause"]["title"],
            "similarity": item.get("similarity"), "red_line": (item.get("red_line") or {}).get("position"),
            "fallback_approver": (item.get("fallback") or {}).get("approver")}


def _found(clauses: list[DocumentClause], cat: str, pb: dict | None) -> tuple[list[DocumentClause], bool]:
    """Clauses of this type; failing that, the clause the playbook check found the topic inside (e.g. liability within indemnity)."""
    direct = _in_category(clauses, cat)
    if direct or not pb or not pb.get("contract_clause"):
        return direct, False
    cid = pb["contract_clause"]["id"]
    return [c for c in clauses if str(c.id) == cid], True


def _clause_out(c: DocumentClause) -> dict:
    return {"id": str(c.id), "clause_ref": c.clause_ref, "title": c.title, "text": c.text, "paragraph_ids": c.paragraph_ids or []}


def _head(ag: Agreement, v: AgreementVersion, open_risks: int) -> dict:
    return {"id": str(ag.id), "agreement_code": ag.agreement_code, "title": ag.title, "agreement_type": ag.agreement_type,
            "counterparty": ag.counterparty, "status": ag.status, "version_number": v.version_number, "version_id": str(v.id),
            "risk_level": ag.risk_level, "risk_score": ag.risk_score, "open_risks": open_risks,
            "effective_date": ag.effective_date.isoformat() if ag.effective_date else None,
            "expiry_date": ag.expiry_date.isoformat() if ag.expiry_date else None, "renewal_type": ag.renewal_type,
            "notice_period_days": ag.notice_period_days}


def _open_risks(db: Session, version_id) -> list[RiskFinding]:
    return db.scalars(select(RiskFinding).where(RiskFinding.version_id == version_id, RiskFinding.review_status == "open")).all()


def _as_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, list):
        return "; ".join(str(x) for x in v)
    if isinstance(v, dict):
        return "; ".join(f"{k}: {', '.join(map(str, x)) if isinstance(x, list) else x}" for k, x in v.items())
    return str(v)


def _norm(v: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (v or "").lower()).strip()


# ---------------------------------------------------------------- side by side
def side_by_side(db: Session, agreements: list[Agreement]) -> dict:
    """Compare 2-4 contracts. The first one is the reference: every other cell says whether it matches it."""
    cols = []
    for ag in agreements:
        v = db.get(AgreementVersion, ag.current_version_id) if ag.current_version_id else None
        if not v or v.processing_status != "completed":
            raise ValueError(f"{ag.agreement_code} is still being processed; compare it once it is ready")
        clauses = _clauses(db, v.id)
        risks = _open_risks(db, v.id)
        cols.append({"ag": ag, "v": v, "clauses": clauses, "summary": _summary(db, v.id), "risks": risks,
                     "playbook": _playbook(db, ag, clauses)})

    # Summary rows: the AI summary fields, then the facts stored on each contract.
    summary_rows = []
    for key, label in SUMMARY_FIELDS:
        vals = [_as_text(c["summary"].get(key)) for c in cols]
        if not any(vals):
            continue
        summary_rows.append({"key": key, "label": label, "values": vals, "differs": len({_norm(x) for x in vals}) > 1})

    # Key terms: one fact per clause type, read from the wording so the cells are directly comparable.
    cats = []
    for c in cols:
        for cl in c["clauses"]:
            if cl.category and cl.category not in SKIP and cl.category not in cats:
                cats.append(cl.category)
    for c in cols:
        for cat in c["playbook"]:
            if cat not in cats:
                cats.append(cat)

    clause_rows = []
    for cat in cats:
        ref_text = None
        cells = []
        for i, c in enumerate(cols):
            found, inside = _found(c["clauses"], cat, c["playbook"].get(cat))
            text = "\n\n".join(x.text for x in found)
            cell = {"clauses": [_clause_out(x) for x in found], "found_inside": inside, "key_value": key_value(cat, text),
                    "playbook": _playbook_out(c["playbook"].get(cat)),
                    "open_risks": [{"id": str(r.id), "title": r.title, "severity": r.severity} for r in c["risks"] if r.category == cat],
                    "similarity": None, "diff_ops": None}
            if i == 0:
                ref_text = text
            elif text and ref_text:
                cell["similarity"] = round(text_ratio(ref_text, text), 3)
                if cell["similarity"] < 0.999:
                    cell["diff_ops"] = word_diff(ref_text, text)
            cells.append(cell)
        present = [bool(x["clauses"]) for x in cells]
        keys = {_norm(x["key_value"] or "") for x in cells if x["clauses"]}
        differs = (not all(present)) or any(x["similarity"] is not None and x["similarity"] < SAME for x in cells) or len(keys) > 1
        clause_rows.append({"category": cat, "label": CATEGORY_LABELS.get(cat, cat.replace("_", " ").title()), "cells": cells,
                            "differs": differs, "missing_in": [cols[i]["ag"].agreement_code for i, p in enumerate(present) if not p]})
    # Rows that differ first, then the playbook's own order of seriousness.
    worst = lambda r: min((ORDER[x["playbook"]["status"]] for x in r["cells"] if x["playbook"]), default=9)
    clause_rows.sort(key=lambda r: (not r["differs"], worst(r), r["label"]))

    playbook_totals = [{k: sum(1 for p in c["playbook"].values() if p["status"] == k) for k in ORDER} for c in cols]
    return {"agreements": [_head(c["ag"], c["v"], len(c["risks"])) for c in cols], "playbook_totals": playbook_totals,
            "summary_rows": summary_rows, "clause_rows": clause_rows,
            "stats": {"clause_types": len(clause_rows), "differ": sum(1 for r in clause_rows if r["differs"]),
                      "missing_somewhere": sum(1 for r in clause_rows if r["missing_in"])}}


def side_by_side_report(result: dict) -> dict:
    """The side-by-side result in the report format used by the PDF/Excel renderers."""
    heads = result["agreements"]
    cols = ["Item"] + [f"{h['agreement_code']} {h['title']}" for h in heads]
    facts = [["Counterparty"] + [h["counterparty"] for h in heads], ["Type"] + [h["agreement_type"] for h in heads],
             ["Version"] + [f"v{h['version_number']}" for h in heads],
             ["Effective date"] + [h["effective_date"] or "—" for h in heads], ["Expiry date"] + [h["expiry_date"] or "—" for h in heads],
             ["Risk"] + [f"{h['risk_level'] or '—'} ({round(h['risk_score'] or 0)})" for h in heads],
             ["Open risks"] + [h["open_risks"] for h in heads]]
    summary = [[r["label"] + (" (differs)" if r["differs"] else "")] + r["values"] for r in result["summary_rows"]]
    key_terms = [[r["label"] + (" (differs)" if r["differs"] else "")]
                 + [(" / ".join(filter(None, [x["key_value"], x["playbook"]["label"] if x["playbook"] else None])) or "Present")
                    if x["clauses"] else "Not in contract" for x in r["cells"]] for r in result["clause_rows"]]
    wording = [[r["label"]] + ["\n\n".join(f"{c['clause_ref']} {c['title']}\n{c['text']}" for c in x["clauses"]) or "Not in contract"
                               for x in r["cells"]] for r in result["clause_rows"]]
    sec = lambda h, rows: {"heading": h, "paragraphs": [], "table": {"columns": cols, "rows": rows}}
    return {"title": "Contract comparison", "subtitle": " vs ".join(h["agreement_code"] for h in heads),
            "disclaimer": "Worked out from the stored clauses, summaries and the Legal team's playbook. "
                          "It shows differences for the Legal team to judge; it is not legal advice.",
            "sections": [sec("Contracts", facts), sec("Summary", summary), sec("Key terms", key_terms), sec("Clause wording", wording)]}


# ---------------------------------------------------------------- one clause type across the repository
def clause_across(db: Session, agreements: list[Agreement], category: str) -> dict:
    """The same clause type in every given contract, with its key fact and playbook result, plus totals."""
    rows = []
    for ag in agreements:
        v = db.get(AgreementVersion, ag.current_version_id) if ag.current_version_id else None
        if not v or v.processing_status != "completed":
            continue
        clauses = _clauses(db, v.id)
        pb = _playbook(db, ag, clauses, {category}).get(category)
        found, inside = _found(clauses, category, pb)
        if not found and not pb:
            continue
        text = "\n\n".join(x.text for x in found)
        rows.append({"agreement": _head(ag, v, 0), "clauses": [_clause_out(x) for x in found], "found_inside": inside,
                     "key_value": key_value(category, text), "playbook": _playbook_out(pb)})
    rows.sort(key=lambda r: (ORDER[r["playbook"]["status"]] if r["playbook"] else 9, r["agreement"]["agreement_code"]))
    counts = {k: sum(1 for r in rows if r["playbook"] and r["playbook"]["status"] == k) for k in ORDER}
    counts["no_playbook"] = sum(1 for r in rows if not r["playbook"])
    values: dict[str, int] = {}
    for r in rows:
        if r["clauses"]:
            k = r["key_value"] or "Not stated"
            values[k] = values.get(k, 0) + 1
    return {"category": category, "label": CATEGORY_LABELS.get(category, category), "rows": rows, "playbook_counts": counts,
            "key_values": sorted(({"value": k, "count": n} for k, n in values.items()), key=lambda x: -x["count"])}


def clause_types(db: Session, agreements: list[Agreement]) -> list[dict]:
    """Clause types found in the given contracts, with how many contracts contain each."""
    ids = [a.current_version_id for a in agreements if a.current_version_id]
    if not ids:
        return []
    seen: dict[str, set] = {}
    for vid, cat in db.execute(select(DocumentClause.version_id, DocumentClause.category).where(DocumentClause.version_id.in_(ids))).all():
        if cat and cat not in SKIP:
            seen.setdefault(cat, set()).add(vid)
    return sorted(({"category": c, "label": CATEGORY_LABELS.get(c, c), "contracts": len(v)} for c, v in seen.items()),
                  key=lambda x: (-x["contracts"], x["label"]))
