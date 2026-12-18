"""AI services. Each has a validated schema, a watsonx.ai path and an explicitly labelled deterministic demo path."""
from __future__ import annotations

import re
from datetime import date

from dateutil import parser as dtparser
from dateutil.relativedelta import relativedelta
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.prompts import sanitize_untrusted
from app.ai.runner import AIResult, grounded, run_structured
from app.comparison.signals import describe_semantic_change, extract_signals, notice_days, payment_days
from app.document_processing.clauses import CATEGORY_LABELS, extract_periods
from app.services.taxonomy import keyword_type


# ------------------------------------------------------------------ schemas
class Classification(BaseModel):
    agreement_type: str
    confidence: float = Field(ge=0, le=1)
    source_text: str | None = None


class MetaField(BaseModel):
    field_name: str
    value: str | None = None
    source_text: str | None = None
    clause_ref: str | None = None
    confidence: float = Field(default=0.5, ge=0, le=1)


class MetaOut(BaseModel):
    fields: list[MetaField]


class SummaryOut(BaseModel):
    purpose: str | None = None
    parties: list[str] = []
    term: str | None = None
    contract_value: str | None = None
    governing_law: str | None = None
    key_deliverables: list[str] = []
    key_commercial_terms: list[str] = []
    financial_commitments: list[str] = []
    important_dates: list[str] = []
    responsibilities: dict[str, list[str]] = {}
    major_risks: list[str] = []
    missing_clauses: list[str] = []
    legal_observations: list[str] = []
    next_actions: list[str] = []


class AIRisk(BaseModel):
    title: str
    category: str
    severity: str = Field(pattern="^(High|Medium|Low)$")
    clause_ref: str | None = None
    source_text: str
    reason: str
    business_impact: str = ""
    recommended_action: str = ""


class AIRisksOut(BaseModel):
    risks: list[AIRisk] = []


class AIObligation(BaseModel):
    title: str
    kind: str = "obligation"
    party: str = "counterparty"
    clause_ref: str | None = None
    source_text: str = ""
    due_date: str | None = None
    recurrence: str | None = "none"


class ObligationsOut(BaseModel):
    obligations: list[AIObligation] = []


class ImpactOut(BaseModel):
    explanation: str
    impact: str = "unclear"
    is_material: bool = False


class ResolutionOut(BaseModel):
    status: str = Field(pattern="^(Addressed|Partially Addressed|Unresolved|Requires Verification)$")
    explanation: str
    evidence: list[str] = []
    confidence: float = Field(default=0.5, ge=0, le=1)


class DeviationOut(BaseModel):
    explanation: str
    recommended_action: str
    requires_legal_approval: bool = False


def doc_with_refs(clauses: list[dict], limit: int = 20000) -> str:
    return sanitize_untrusted("\n\n".join(f"[{c['clause_ref']}] {c['title']}\n{c['text']}" for c in clauses), limit)


# ------------------------------------------------------------------ classification
def classify(db: Session, clauses: list[dict], full_text: str, allowed: list[str], version_id=None) -> AIResult:
    def demo():
        hit = keyword_type(full_text)
        if hit:
            t, kw = hit
            src = next((ln for ln in full_text.splitlines() if kw in ln.lower()), None)
            return Classification(agreement_type=t if t in allowed else "Other", confidence=0.7, source_text=src)
        return Classification(agreement_type="Other", confidence=0.3)

    res = run_structured(db, service="document_classification", template="classification",
                         variables={"allowed": ", ".join(allowed), "document": sanitize_untrusted(full_text, 6000)},
                         schema=Classification, demo=demo, version_id=version_id)
    if res.data.agreement_type not in allowed:
        res.data.agreement_type = "Other"
    return res


# ------------------------------------------------------------------ metadata
META_FIELDS = ["agreement_title", "agreement_type", "parties", "purpose", "effective_date", "expiry_date",
               "renewal_conditions", "notice_period", "payment_terms", "financial_obligations", "responsibilities",
               "termination_conditions", "liability_limitations", "penalties", "indemnification", "confidentiality",
               "data_protection", "dispute_resolution", "jurisdiction", "restrictions"]
FIELD_CATEGORY = {"payment_terms": "payment", "termination_conditions": "termination", "liability_limitations": "liability",
                  "penalties": "penalties", "indemnification": "indemnification", "confidentiality": "confidentiality",
                  "data_protection": "data_protection", "dispute_resolution": "dispute_resolution",
                  "jurisdiction": "governing_law", "responsibilities": "scope", "renewal_conditions": "term_renewal",
                  "financial_obligations": "payment", "restrictions": "general"}
DATE_RE = re.compile(r"(\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December),?\s+\d{4}"
                     r"|(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}"
                     r"|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})", re.I)


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.;])\s+|\n", text or "") if s.strip()]


def _first_sentence_with(text: str, pattern: str) -> str | None:
    for s in _sentences(text):
        if len(s) < 40 and re.match(r"^\s*(?:\d+\.?\s+)?[A-Z][\w&,\- ]+$", s):
            continue  # headings are not statements
        if re.search(pattern, s, re.I):
            return s
    return None


def _parse_date(s: str) -> date | None:
    try:
        return dtparser.parse(re.sub(r"(st|nd|rd|th)\b", "", s), dayfirst=True).date()
    except (ValueError, OverflowError):
        return None


def deterministic_metadata(clauses: list[dict], full_text: str, title_hint: str | None, agreement_type: str | None) -> list[dict]:
    by_cat: dict[str, dict] = {}
    for c in clauses:
        by_cat.setdefault(c["category"], c)
    out: list[dict] = []

    def add(name, value, source=None, ref=None, conf=0.0, normalized=None, status=None):
        out.append({"field_name": name, "value": value, "source_text": source, "section_ref": ref, "confidence": conf if value else None,
                    "normalized_value": normalized, "verification_status": status or ("unverified" if value else "not_found")})

    title_src = (full_text.strip().splitlines() or [""])[0].strip()
    add("agreement_title", title_hint or title_src or None, title_src or None, "preamble", 0.8 if title_src else 0)
    add("agreement_type", agreement_type, None, None, 0.6 if agreement_type else 0)
    pre = by_cat.get("preamble", {"text": full_text[:1500], "clause_ref": "preamble"})
    m = re.search(r"between\s+(.+?)\s*(?:\(|,).*?\band\s+(.+?)\s*(?:\(|,|\.)", pre["text"], re.I | re.S)
    if m:
        parties = [re.sub(r"\s+", " ", m.group(1)).strip(" ,"), re.sub(r"\s+", " ", m.group(2)).strip(" ,")]
        src = _first_sentence_with(pre["text"], r"between") or pre["text"][:300]
        add("parties", "; ".join(parties), src, pre["clause_ref"], 0.75, parties)
    else:
        add("parties", None)
    purpose_src = _first_sentence_with(full_text, r"\b(purpose|whereas|desires to|engage[sd]? .* to provide)\b")
    add("purpose", purpose_src, purpose_src, None, 0.5)
    eff_src = _first_sentence_with(full_text, r"effective (date|from|as of|on)|commenc")
    eff_date = None
    if eff_src and (dm := DATE_RE.search(eff_src)):
        eff_date = _parse_date(dm.group(0))
    add("effective_date", eff_date.isoformat() if eff_date else None, eff_src if eff_date else None, None, 0.8,
        eff_date.isoformat() if eff_date else None)
    exp_src = _first_sentence_with(full_text, r"expir|valid until|remain in (full )?force|term of|period of")
    exp_date, exp_status = None, None
    if exp_src:
        dm = re.search(r"(?:expire[sd]?|expiry date|valid until|until|up to|till)\s+(?:on\s+)?(?:the\s+)?" + DATE_RE.pattern, exp_src, re.I)
        if dm:
            exp_date = _parse_date(DATE_RE.search(dm.group(0)).group(0))
        elif eff_date:
            per = [p for p in extract_periods(exp_src) if p["unit"] in ("years", "months")]
            if per:
                p = per[0]
                exp_date = eff_date + (relativedelta(years=p["value"]) if p["unit"] == "years" else relativedelta(months=p["value"])) - relativedelta(days=1)
                exp_status = "derived_requires_review"
    add("expiry_date", exp_date.isoformat() if exp_date else None, exp_src if exp_date else None, None,
        0.55 if exp_status else 0.8, exp_date.isoformat() if exp_date else None, exp_status)
    term_text = (by_cat.get("term_renewal") or by_cat.get("termination") or {}).get("text", "")
    nd = notice_days(by_cat.get("termination", {}).get("text", "") or term_text)
    nsrc = _first_sentence_with(by_cat.get("termination", {}).get("text", "") or term_text, r"notice")
    add("notice_period", f"{nd} days" if nd else None, nsrc if nd else None,
        (by_cat.get("termination") or by_cat.get("term_renewal") or {}).get("clause_ref"), 0.8, nd)
    renew_src = _first_sentence_with(full_text, r"renew")
    add("renewal_conditions", renew_src, renew_src, None, 0.6,
        {"type": "automatic" if renew_src and re.search(r"automatic", renew_src, re.I) else ("manual" if renew_src else None)})
    pay = by_cat.get("payment")
    if pay:
        pdays = payment_days(pay["text"])
        add("payment_terms", (_sentences(pay["text"]) or [None])[0], (_sentences(pay["text"]) or [None])[0], pay["clause_ref"], 0.8,
            {"payment_days": pdays})
        money = extract_signals(pay["text"])["money"]
        add("financial_obligations", ", ".join(money) if money else (_sentences(pay["text"])[1] if len(_sentences(pay["text"])) > 1 else None),
            pay["text"][:400], pay["clause_ref"], 0.5)
    else:
        add("payment_terms", None)
        add("financial_obligations", None)
    for f in ["responsibilities", "termination_conditions", "liability_limitations", "penalties", "indemnification",
              "confidentiality", "data_protection", "dispute_resolution", "jurisdiction", "restrictions"]:
        cat = FIELD_CATEGORY[f]
        c = by_cat.get(cat)
        if f == "jurisdiction" and not c:
            c = by_cat.get("dispute_resolution")
        if f == "restrictions":
            src = _first_sentence_with(full_text, r"shall not|must not|prohibited|restrict")
            add(f, src, src, None, 0.5)
            continue
        if c:
            first = " ".join(_sentences(c["text"])[:2])
            add(f, first or None, first or None, c["clause_ref"], 0.7)
        else:
            add(f, None)
    return out


def extract_metadata(db: Session, clauses: list[dict], full_text: str, title_hint, agreement_type, version_id=None) -> tuple[list[dict], str, object]:
    det = deterministic_metadata(clauses, full_text, title_hint, agreement_type)
    det_by = {d["field_name"]: d for d in det}

    def demo():
        return MetaOut(fields=[MetaField(field_name=d["field_name"], value=d["value"], source_text=d["source_text"],
                                         clause_ref=d["section_ref"], confidence=d["confidence"] or 0) for d in det])

    res = run_structured(db, service="metadata_extraction", template="metadata_extraction",
                         variables={"fields": ", ".join(META_FIELDS), "document": doc_with_refs(clauses)},
                         schema=MetaOut, demo=demo, version_id=version_id, max_tokens=3000)
    if res.mode != "watsonx":
        return det, res.mode, res.run_id
    merged = []
    for f in res.data.fields:
        if f.field_name not in det_by:
            continue
        base = dict(det_by[f.field_name])
        # Anti-fabrication: AI values are accepted only with source text found verbatim in the document.
        if f.value and grounded(f.source_text, full_text):
            base.update(value=f.value, source_text=f.source_text, section_ref=f.clause_ref or base["section_ref"],
                        confidence=f.confidence, verification_status="unverified")
        elif f.value and not base["value"]:
            base.update(verification_status="ungrounded_ai_value_discarded")
        merged.append(base)
    for name in META_FIELDS:
        if name not in {m["field_name"] for m in merged}:
            merged.append(det_by[name])
    for m in merged:
        m["extraction_mode"] = "watsonx" if m.get("verification_status") == "unverified" and m.get("value") else "deterministic"
    return merged, "watsonx", res.run_id


# ------------------------------------------------------------------ summary
def summarize(db: Session, *, clauses, full_text, metadata: list[dict], risks: list[dict], checklist: list[dict],
              length: str, version_id=None) -> AIResult:
    md = {m["field_name"]: m for m in metadata}

    def val(name):
        return md.get(name, {}).get("value")

    def demo():
        missing = [r["title"] for r in checklist if r["status"] == "missing"]
        high = [r for r in risks if r["severity"] == "High"]
        terms = [v for v in [val("payment_terms"), val("notice_period") and f"Notice period: {val('notice_period')}",
                             val("renewal_conditions")] if v]
        dates = [f"{k.replace('_', ' ').title()}: {val(k)}" for k in ("effective_date", "expiry_date") if val(k)]
        risk_lines = [f"{r['severity']}: {r['title']}" for r in sorted(risks, key=lambda r: {"High": 0, "Medium": 1, "Low": 2}[r["severity"]])]
        if length == "concise":
            risk_lines = risk_lines[:3]
        actions = []
        if high:
            actions.append(f"Resolve {len(high)} high-risk finding(s) before approval: " + ", ".join(r["title"] for r in high[:3]))
        if missing:
            actions.append("Request the missing clauses: " + ", ".join(missing))
        actions.append("Have a legal reviewer verify extracted dates and obligations against the source text.")
        resp = {"company": [], "counterparty": []}
        sc = next((c for c in clauses if c["category"] in ("scope", "delivery")), None)
        if sc:
            for s in _sentences(sc["text"])[:4]:
                (resp["company"] if re.search(r"\bcompany\b", s, re.I) and not re.search(r"\b(vendor|supplier|service provider)\b", s, re.I) else resp["counterparty"]).append(s)
        deliverables = []
        for c in clauses:
            if c["category"] in ("scope", "delivery", "quality_gmp"):
                deliverables += [s for s in _sentences(c["text"]) if re.search(r"\b(shall|will|must)\b", s, re.I)][:3]
        money = []
        for c in clauses:
            if c["category"] == "payment":
                money += [m for m in extract_signals(c["text"])["money"] if m not in money]
        eff, exp = val("effective_date"), val("expiry_date")
        term = (f"{eff or 'start date not stated'} to {exp or 'end date not stated'}" if eff or exp else None)
        renew = md.get("renewal_conditions", {}).get("normalized_value")
        if term and isinstance(renew, dict) and renew.get("type"):
            term += " · renews automatically" if renew["type"] == "automatic" else " · renewal by agreement"
        return SummaryOut(
            purpose=val("purpose") or (f"{val('agreement_type') or 'Agreement'} — purpose not explicitly stated in the document."),
            parties=(val("parties") or "Not found").split("; "),
            term=term or "Not stated in the document",
            contract_value=", ".join(money[:4]) if money else "No amount stated in the document",
            governing_law=val("jurisdiction") or "Not stated in the document",
            key_deliverables=deliverables[: (3 if length == "concise" else 8)],
            key_commercial_terms=terms or ["No commercial terms identified"],
            financial_commitments=[val("financial_obligations")] if val("financial_obligations") else [],
            important_dates=dates or ["No dates identified"],
            responsibilities=resp,
            major_risks=risk_lines or ["No rule-based risks identified"],
            missing_clauses=missing,
            legal_observations=[f"{r['title']} ({r['status'].replace('_', ' ')})" for r in checklist if r["status"] in ("incomplete", "deviated", "requires_verification")][: (3 if length == "concise" else 10)],
            next_actions=actions,
        )

    facts = {"metadata": {k: v.get("value") for k, v in md.items()}, "rule_risks": [r["title"] for r in risks],
             "checklist": [(r["title"], r["status"]) for r in checklist]}
    return run_structured(db, service="summary_generation", template="summary",
                          variables={"length": "3-6 bullet points per section" if length == "detailed" else "very brief, 1-2 items per section",
                                     "facts": sanitize_untrusted(str(facts), 4000), "document": doc_with_refs(clauses)},
                          schema=SummaryOut, demo=demo, version_id=version_id, max_tokens=2500)


# ------------------------------------------------------------------ AI risk identification (beyond rules)
def ai_risks(db: Session, *, clauses, full_text, rule_titles: list[str], categories: list[str], company: str, version_id=None) -> AIResult:
    res = run_structured(db, service="risk_identification", template="risk_identification",
                         variables={"company": company, "categories": ", ".join(categories),
                                    "facts": sanitize_untrusted("\n".join(rule_titles), 3000), "document": doc_with_refs(clauses)},
                         schema=AIRisksOut, demo=lambda: AIRisksOut(risks=[]), version_id=version_id, max_tokens=2500)
    # Only keep AI risks whose quoted source text exists in the document.
    res.data.risks = [r for r in res.data.risks if grounded(r.source_text, full_text)]
    return res


# ------------------------------------------------------------------ obligations after signing
_DUTY = re.compile(r"\b(?:shall|must|will|agrees? to|undertakes? to)\s+(?:also\s+|promptly\s+|at all times\s+)?"
                   r"((?:deliver|supply|submit|provide|furnish|pay|invoice|maintain|notify|inform|report|conduct|perform|obtain|renew|keep|retain|"
                   r"review|return|share|send|issue|carry out|make)\b.*)", re.I | re.S)
_REPEATS = [("half_yearly", r"half[- ]yearly|semi-?annual|every six months"), ("quarterly", r"quarter"), ("monthly", r"monthly|every month|each month|per month"),
            ("yearly", r"annual|yearly|every year|each year|per year|once a year")]
_OUR_SIDE = re.compile(r"\b(company|corona|buyer|purchaser|client|customer|each party|either party|both parties|the parties)\b", re.I)  # a shared duty is ours too
_NO_DUTIES = {"preamble", "definitions", "governing_law", "dispute_resolution", "liability", "indemnification", "force_majeure"}


def _stated_date(source: str, value: str | None = None) -> str | None:
    """A calendar date written in the sentence. A date the model gives is kept only if the sentence really states it."""
    found = [d.isoformat() for d in (_parse_date(m.group(0)) for m in DATE_RE.finditer(source)) if d]
    if value:
        return value if value in found else None
    return found[0] if found else None


def deterministic_obligations(clauses: list[dict], limit: int = 15) -> list[AIObligation]:
    out = []
    for c in clauses:
        if c["category"] in _NO_DUTIES:
            continue
        for s in _sentences(c["text"]):
            m = _DUTY.search(s)
            if not m or len(s) < 30:
                continue
            action = re.sub(r"\s+", " ", m.group(1)).strip(" .;")
            verb = action.split()[0].lower()
            kind = ("payment" if verb in ("pay", "invoice") else "notice" if verb in ("notify", "inform") else
                    "report" if re.search(r"\breports?\b|\bstatements?\b(?! of work)|\bcertificates?\b", action, re.I) else
                    "deliverable" if verb in ("deliver", "supply", "provide", "furnish", "submit", "send", "issue") else "obligation")
            title = action[0].upper() + action[1:]
            out.append(AIObligation(title=title if len(title) <= 120 else title[:117].rsplit(" ", 1)[0] + "…", kind=kind,
                                    party="us" if _OUR_SIDE.search(s[:m.start()]) else "counterparty", clause_ref=c["clause_ref"], source_text=s,
                                    due_date=_stated_date(s), recurrence=next((k for k, rx in _REPEATS if re.search(rx, s, re.I)), "none")))
    return out[:limit]


def find_obligations(db: Session, *, clauses: list[dict], full_text: str, company: str, version_id=None) -> list[dict]:
    """Suggested obligations, each quoting a sentence that exists in the contract."""
    res = run_structured(db, service="obligation_extraction", template="obligations", variables={"company": company, "document": doc_with_refs(clauses)},
                         schema=ObligationsOut, demo=lambda: ObligationsOut(obligations=deterministic_obligations(clauses)),
                         version_id=version_id, max_tokens=3000)
    items = res.data.obligations
    if res.mode == "watsonx":
        items = [o for o in items if grounded(o.source_text, full_text)] or deterministic_obligations(clauses)

    def squash(s: str) -> str:
        return re.sub(r"\s+", " ", s).strip().lower()

    refs = {c["clause_ref"] for c in clauses}
    out = []
    for o in items[:20]:
        ref = o.clause_ref if o.clause_ref in refs else next((c["clause_ref"] for c in clauses if squash(o.source_text) in squash(c["text"])), None)
        due = _stated_date(o.source_text, o.due_date) if o.due_date else None
        out.append({"title": (o.title.strip() or o.source_text)[:255], "source_text": o.source_text.strip(), "clause_ref": ref,
                    "kind": o.kind if o.kind in ("deliverable", "payment", "report", "notice", "obligation") else "obligation",
                    "party": o.party if o.party in ("us", "counterparty") else "counterparty",
                    "recurrence": o.recurrence if o.recurrence in ("monthly", "quarterly", "half_yearly", "yearly") else "none",
                    "due_date": date.fromisoformat(due) if due else None})
    return out


# ------------------------------------------------------------------ change impact
def change_impact(db: Session, category, before, after, version_id=None) -> AIResult:
    def demo():
        sem = describe_semantic_change(category, before, after)
        if sem:
            return ImpactOut(explanation=sem["explanation"] + " (Deterministic signal analysis — verify with counsel.)",
                             impact="unclear", is_material=True)
        return ImpactOut(explanation=f"Wording of the {CATEGORY_LABELS.get(category or 'other', 'clause').lower()} changed; no measurable "
                                     "change to periods, amounts, caps, indemnity direction or jurisdiction was detected.",
                         impact="neutral", is_material=False)
    return run_structured(db, service="semantic_version_comparison", template="change_impact",
                          variables={"before": sanitize_untrusted(before or "(none)", 3000), "after": sanitize_untrusted(after or "(none)", 3000)},
                          schema=ImpactOut, demo=demo, version_id=version_id, max_tokens=400)


def refine_resolution(db: Session, *, comment, requested, original, revised, version_id=None) -> AIResult | None:
    """LLM judgement for qualitative requests; returns None in demo mode (deterministic result stands)."""
    from app.core.config import settings
    if not settings.watsonx_configured:
        return None
    res = run_structured(db, service="comment_resolution", template="comment_resolution",
                         variables={"comment": sanitize_untrusted(comment, 1500), "requested": sanitize_untrusted(requested, 800),
                                    "original": sanitize_untrusted(original or "(none)", 3000), "revised": sanitize_untrusted(revised or "(none)", 3000)},
                         schema=ResolutionOut, demo=lambda: ResolutionOut(status="Requires Verification", explanation="", confidence=0),
                         version_id=version_id, max_tokens=600)
    if res.mode != "watsonx":
        return None
    res.data.evidence = [e for e in res.data.evidence if grounded(e, revised or "")]
    if res.data.status == "Addressed" and not res.data.evidence:
        res.data.status = "Requires Verification"
        res.data.explanation += " (Model claimed the request was addressed but provided no verifiable evidence.)"
    return res


def explain_deviation(db: Session, template_text, actual_text, category, version_id=None) -> AIResult:
    def demo():
        sem = describe_semantic_change(category, template_text, actual_text)
        if actual_text is None:
            return DeviationOut(explanation=f"The approved template includes a {CATEGORY_LABELS.get(category, category)} clause that is absent from this agreement.",
                                recommended_action="Insert the approved template clause or obtain legal approval for its omission.",
                                requires_legal_approval=True)
        if template_text is None:
            return DeviationOut(explanation="Additional clause not present in the approved template.",
                                recommended_action="Review the additional clause for acceptability.", requires_legal_approval=False)
        return DeviationOut(explanation=(sem["explanation"] if sem else "Wording differs from the approved template.") ,
                            recommended_action="Align with the approved template wording or document the business justification.",
                            requires_legal_approval=bool(sem) or category in ("liability", "indemnification", "governing_law", "payment"))
    return run_structured(db, service="template_comparison", template="template_deviation",
                          variables={"template": sanitize_untrusted(template_text or "(absent)", 3000),
                                     "actual": sanitize_untrusted(actual_text or "(absent)", 3000)},
                          schema=DeviationOut, demo=demo, version_id=version_id, max_tokens=400)
