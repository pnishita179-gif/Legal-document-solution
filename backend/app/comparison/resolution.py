"""Comment intent extraction, resolution evaluation and conflicting-feedback detection.

The deterministic evaluator is authoritative for measurable requests (numeric terms, presence of a clause,
presence of a liability cap). An LLM may refine qualitative requests (clarify / other) but can never mark a comment
Addressed without verbatim evidence from the revised clause. A clause merely being modified, or its Word comment
being deleted/resolved, is never treated as fulfilment.
"""
from __future__ import annotations

import re

from app.comparison.signals import CAP_PATTERNS, UNLIMITED_PATTERNS, describe_semantic_change, has_any, payment_days
from app.document_processing.clauses import CATEGORY_KEYWORDS, extract_periods, normalize

ADDRESSED, PARTIAL, UNRESOLVED, REOPENED, CONFLICT, VERIFY = (
    "Addressed", "Partially Addressed", "Unresolved", "Reopened", "Conflicting Feedback", "Requires Verification")
STATUSES = [ADDRESSED, PARTIAL, UNRESOLVED, REOPENED, CONFLICT, VERIFY]

TOPIC_ORDER = ["payment", "termination", "liability", "indemnification", "delivery", "confidentiality",
               "data_protection", "governing_law", "dispute_resolution", "force_majeure", "term_renewal", "penalties",
               "warranties", "insurance", "intellectual_property", "scope", "audit"]


def detect_topic(text: str, fallback: str | None = None) -> str | None:
    t = (text or "").lower()
    if re.search(r"\bcap\b|liability", t):
        return "liability"
    for cat in TOPIC_ORDER:
        for kw in CATEGORY_KEYWORDS.get(cat, []):
            if kw == "term":
                continue
            if kw in t:
                return cat
    if re.search(r"\bpay\b|\bpaid\b", t):
        return "payment"
    return fallback


def extract_intent(comment: str, clause_category: str | None = None) -> dict:
    t = (comment or "").strip()
    tl = t.lower()
    topic = detect_topic(tl, clause_category)
    periods = extract_periods(t)
    intent = {"intent_type": "other", "topic": topic, "from_value": None, "to_value": None, "unit": None,
              "requested_change": t, "mode": "deterministic"}
    fm = re.search(r"\bfrom\b(.+?)\bto\b(.+)", tl)
    if fm and len(periods) >= 2:
        intent.update(intent_type="change_value", from_value=periods[0]["value"], to_value=periods[1]["value"],
                      unit=periods[1]["unit"],
                      requested_change=f"Change {topic or 'term'} from {periods[0]['raw']} to {periods[1]['raw']}")
        return intent
    if len(periods) >= 1 and re.search(r"\b(change|revise|reduce|increase|extend|shorten|must|should|within|accept|require|set|make|amend)\b", tl):
        p = periods[-1] if re.search(r"\bto\b", tl) else periods[0]
        intent.update(intent_type="set_value", to_value=p["value"], unit=p["unit"],
                      requested_change=f"Set {topic or 'term'} to {p['raw']}")
        return intent
    if re.search(r"\b(introduce|add|include|insert|provide|incorporate|need|require)\b[^.]{0,60}\b(cap|ceiling|limit(?:ation)? on liability|limit liability|maximum liability)\b", tl) \
            or re.search(r"\bcap\b[^.]{0,30}\bliabilit", tl):
        intent.update(intent_type="introduce_term", topic="liability", term="liability_cap",
                      requested_change="Introduce a cap on liability")
        return intent
    am = re.search(r"\b(add|include|insert|incorporate|introduce|provide for)\b[^.]{0,40}?\b([a-z \-]+?)\s+(clause|provision|section)\b", tl)
    if am:
        target_topic = detect_topic(am.group(2), topic) or topic
        subject = re.sub(r"^(?:a|an|the)\s+", "", am.group(2).strip())
        intent.update(intent_type="add_clause", topic=target_topic, requested_change=f"Add a {subject} clause")
        return intent
    if re.search(r"\b(remove|delete|strike|omit|drop)\b", tl):
        q = re.search(r"[\"“']([^\"”']{3,120})[\"”']", t)
        intent.update(intent_type="remove", phrase=q.group(1) if q else None, requested_change=t)
        return intent
    if re.search(r"\b(clarify|specify|define|elaborate|detail|explain|spell out|make clear)\b", tl):
        intent.update(intent_type="clarify", requested_change=t)
    return intent


def _sentence_with(text: str, needle: str) -> str:
    for s in re.split(r"(?<=[.;])\s+", text or ""):
        if needle.lower() in s.lower():
            return s.strip()
    return (text or "")[:240]


def _values(text: str, topic: str | None, unit: str | None) -> list[int]:
    if topic == "payment":
        pd = payment_days(text)
        vals = [pd] if pd else []
        vals += [p["value"] for p in extract_periods(text) if p["unit"] == (unit or "days") and p["value"] not in vals]
        return vals
    return [p["value"] for p in extract_periods(text) if not unit or p["unit"] == unit]


def evaluate(intent: dict, original_text: str | None, revised_text: str | None, *, revised_doc_categories: set[str],
             original_doc_categories: set[str], revised_clause_ref: str | None = None, version_label: str = "") -> dict:
    """Return {status, explanation, evidence[], confidence, decisive} for one comment against one revised version."""
    kind = intent.get("intent_type")
    topic = intent.get("topic")
    ev = []
    if kind == "add_clause":
        present = topic in revised_doc_categories
        existed = topic in original_doc_categories
        if present and not existed:
            quote = (revised_text or "")[:300]
            if quote:
                ev.append({"version": version_label, "clause_ref": revised_clause_ref, "quote": quote})
            return {"status": ADDRESSED, "confidence": 0.75, "decisive": False, "evidence": ev,
                    "explanation": f"A {topic.replace('_', ' ')} clause{f' (clause {revised_clause_ref})' if revised_clause_ref else ''} "
                                   "now exists in the revised version where none existed before. The reviewer should confirm its terms match the request."}
        if present and existed:
            return {"status": VERIFY, "confidence": 0.5, "decisive": False, "evidence": ev,
                    "explanation": f"A {topic.replace('_', ' ')} clause already existed in the original version; verify whether it was changed as requested."}
        return {"status": UNRESOLVED, "confidence": 0.85, "decisive": True, "evidence": ev,
                "explanation": f"No {(topic or 'requested').replace('_', ' ')} clause was found in the revised version."}

    if revised_text is None:
        return {"status": VERIFY, "confidence": 0.4, "decisive": False, "evidence": ev,
                "explanation": "The clause the comment refers to could not be located in the revised version (it may have been deleted or restructured)."}

    unchanged = normalize(original_text or "") == normalize(revised_text)

    if kind in ("change_value", "set_value"):
        target, source, unit = intent.get("to_value"), intent.get("from_value"), intent.get("unit")
        u = unit or ""
        vals = _values(revised_text, topic, unit)
        orig_vals = _values(original_text or "", topic, unit)
        if source is None and orig_vals:
            source = orig_vals[0]
        if target in vals and (source is None or source == target or source not in vals):
            quote = _sentence_with(revised_text, str(target)) if str(target) in revised_text else _sentence_with(revised_text, "")
            ev.append({"version": version_label, "clause_ref": revised_clause_ref, "quote": quote})
            return {"status": ADDRESSED, "confidence": 0.92, "decisive": True, "evidence": ev,
                    "explanation": f"The revised clause states {target} {u} as requested"
                                   f"{f' (previously {source})' if source and source != target else ''}."}
        if unchanged:
            return {"status": UNRESOLVED, "confidence": 0.95, "decisive": True, "evidence":
                    [{"version": version_label, "clause_ref": revised_clause_ref, "quote": _sentence_with(revised_text, str(source)) if source else revised_text[:240]}],
                    "explanation": f"The clause is unchanged{f' and still states {source} {u}' if source else ''}; the requested {target} {u} has not been applied."}
        if source is not None and source in vals:
            return {"status": UNRESOLVED, "confidence": 0.85, "decisive": True,
                    "evidence": [{"version": version_label, "clause_ref": revised_clause_ref, "quote": _sentence_with(revised_text, str(source))}],
                    "explanation": f"The clause was edited but still states {source} {u}; the requested {target} {u} is not present."}
        if vals:
            got = vals[0]
            return {"status": PARTIAL, "confidence": 0.85, "decisive": True,
                    "evidence": [{"version": version_label, "clause_ref": revised_clause_ref, "quote": _sentence_with(revised_text, str(got))}],
                    "explanation": f"The term was changed to {got} {u}, but the reviewer requested {target} {u}. The requested term has not been fulfilled."}
        return {"status": VERIFY, "confidence": 0.4, "decisive": False, "evidence": [],
                "explanation": "The revised clause no longer states a comparable period; human verification is required."}

    if kind == "introduce_term":
        cap_new = has_any(CAP_PATTERNS, revised_text)
        cap_old = has_any(CAP_PATTERNS, original_text or "")
        if cap_new and not cap_old:
            ev.append({"version": version_label, "clause_ref": revised_clause_ref, "quote": _sentence_with(revised_text, cap_new)})
            return {"status": ADDRESSED, "confidence": 0.8, "decisive": False, "evidence": ev,
                    "explanation": "The revised clause introduces a limitation on liability. Confirm the cap amount is reasonable."}
        if unchanged:
            return {"status": UNRESOLVED, "confidence": 0.95, "decisive": True, "evidence": [],
                    "explanation": "The liability clause is unchanged and contains no cap."}
        sem = describe_semantic_change("liability", original_text, revised_text)
        still_unlimited = has_any(UNLIMITED_PATTERNS, revised_text)
        detail = sem["explanation"] if sem else "The liability wording was modified."
        ev.append({"version": version_label, "clause_ref": revised_clause_ref, "quote": revised_text[:300]})
        return {"status": PARTIAL, "confidence": 0.7, "decisive": True, "evidence": ev,
                "explanation": f"{detail} However, no monetary or fee-based liability cap has been introduced"
                               f"{' and the clause still contains unlimited liability language' if still_unlimited else ''}. "
                               "The requested cap is not fulfilled."}

    if kind == "remove":
        phrase = intent.get("phrase")
        if phrase:
            if phrase.lower() in revised_text.lower():
                return {"status": UNRESOLVED, "confidence": 0.9, "decisive": True,
                        "evidence": [{"version": version_label, "clause_ref": revised_clause_ref, "quote": _sentence_with(revised_text, phrase)}],
                        "explanation": f"The text “{phrase}” is still present."}
            return {"status": ADDRESSED, "confidence": 0.8, "decisive": True, "evidence": [],
                    "explanation": f"The text “{phrase}” no longer appears in the revised clause."}

    # clarify / other / remove-without-phrase
    if unchanged:
        return {"status": UNRESOLVED, "confidence": 0.9, "decisive": True, "evidence": [],
                "explanation": "The referenced clause is unchanged in the revised version, so the requested change has not been made."}
    sem = describe_semantic_change(topic, original_text, revised_text)
    ev.append({"version": version_label, "clause_ref": revised_clause_ref, "quote": revised_text[:300]})
    return {"status": VERIFY, "confidence": 0.5, "decisive": False, "evidence": ev,
            "explanation": "The referenced clause was modified" + (f" ({sem['explanation']})" if sem else "")
                           + ". Whether the change satisfies the request requires human verification."}


def apply_history(status: str, explanation: str, prior_effective: str | None) -> tuple[str, str]:
    """Turn a regression after an addressed state into Reopened."""
    if prior_effective == ADDRESSED and status in (UNRESOLVED, PARTIAL):
        return REOPENED, f"Previously addressed in an earlier version, but the issue has returned: {explanation}"
    return status, explanation


def detect_conflicts(comments: list[dict]) -> list[dict]:
    """comments: [{id, author, department, intent}] -> conflict groups with differing requested values on one topic."""
    by_topic: dict[str, list[dict]] = {}
    for c in comments:
        it = c["intent"]
        if it.get("intent_type") in ("change_value", "set_value") and it.get("topic") and it.get("to_value") is not None:
            by_topic.setdefault(it["topic"], []).append(c)
    conflicts = []
    for topic, group in by_topic.items():
        values = {(c["intent"]["to_value"], c["intent"].get("unit")) for c in group}
        authors = {c["author"] for c in group}
        if len(values) > 1 and len(authors) > 1:
            positions = [{"comment_id": str(c["id"]), "author": c["author"], "department": c.get("department"),
                          "requested": f"{c['intent']['to_value']} {c['intent'].get('unit') or ''}".strip(),
                          "text": c.get("text")} for c in group]
            uniq = list({(p["author"], p["requested"]): p for p in positions}.values())
            desc = "; ".join(f"{p['author']}{' (' + p['department'] + ')' if p['department'] else ''} requests {p['requested']}" for p in uniq)
            conflicts.append({"topic": topic, "comment_ids": [str(c["id"]) for c in group], "positions": positions,
                              "description": f"Conflicting {topic.replace('_', ' ')} instructions: {desc}. "
                                             "The system does not decide which stakeholder takes priority; assign an owner and record the agreed requirement."})
    return conflicts
