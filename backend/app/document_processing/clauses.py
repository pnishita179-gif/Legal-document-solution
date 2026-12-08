"""Clause segmentation and deterministic clause categorisation."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

HEADING_RE = re.compile(
    r"^\s*(?:(?:clause|section|article)\s+)?(?P<num>(?:\d{1,3})(?:\.\d{1,3})*|[IVXLC]{1,6})[.)]?\s+(?P<title>[A-Z][^\n]{1,90})$",
    re.I)
SUB_RE = re.compile(r"^\s*(\d{1,3}\.\d{1,3}(?:\.\d{1,3})*)[.)]?\s+")

# category -> keywords (matched against heading first, then body)
CATEGORY_KEYWORDS: dict[str, list[str]] = {
    # pharma-specific categories come first so their headings win over the generic ones
    "pharmacovigilance": ["pharmacovigilance", "adverse event", "adverse drug reaction", "adverse reaction"],
    "recall": ["recall"],
    "change_control": ["change control", "changes to the process", "change in manufacturing"],
    "batch_release": ["batch release", "certificate of analysis", "release of batches"],
    "quality_gmp": ["quality", "gmp", "good manufacturing practice", "schedule m"],
    "regulatory": ["regulatory", "licences and approvals", "regulatory inspection", "cdsco", "drug controller"],
    "anti_bribery": ["anti-bribery", "bribery", "corruption", "ucpmp", "uniform code for pharmaceutical marketing"],
    "payment": ["payment", "invoice", "fees", "consideration", "price", "pricing", "remuneration", "charges"],
    "termination": ["termination", "terminate", "term and termination"],
    "term_renewal": ["term of agreement", "duration", "renewal", "commencement", "validity", "term"],
    "confidentiality": ["confidential", "non-disclosure", "confidentiality"],
    "liability": ["liability", "limitation of liability", "liable"],
    "indemnification": ["indemn", "hold harmless"],
    "dispute_resolution": ["dispute", "arbitration", "mediation"],
    "governing_law": ["governing law", "jurisdiction", "applicable law"],
    "force_majeure": ["force majeure"],
    "data_protection": ["data protection", "personal data", "privacy", "dpdp", "gdpr"],
    "delivery": ["delivery", "deliveries", "logistics", "shipment", "dispatch"],
    "scope": ["scope", "services", "obligations of the vendor", "responsibilities"],
    "warranties": ["warrant", "representation"],
    "intellectual_property": ["intellectual property", "ip rights", "ownership"],
    "insurance": ["insurance"],
    "penalties": ["penalt", "liquidated damages", "service credit"],
    "audit": ["audit", "inspection", "reporting"],
    "notices": ["notices"],
    "definitions": ["definition", "interpretation"],
    "general": ["general", "miscellaneous", "entire agreement", "assignment", "severability", "counterparts"],
}

CATEGORY_LABELS = {
    "quality_gmp": "Quality & GMP", "recall": "Product Recall", "pharmacovigilance": "Pharmacovigilance",
    "batch_release": "Batch Release", "change_control": "Change Control", "regulatory": "Regulatory & Licences",
    "anti_bribery": "Anti-bribery & UCPMP",
    "payment": "Payment Terms", "termination": "Termination", "term_renewal": "Term & Renewal",
    "confidentiality": "Confidentiality", "liability": "Limitation of Liability", "indemnification": "Indemnification",
    "dispute_resolution": "Dispute Resolution", "governing_law": "Governing Law & Jurisdiction",
    "force_majeure": "Force Majeure", "data_protection": "Data Protection", "delivery": "Delivery Responsibilities",
    "scope": "Scope / Responsibilities", "warranties": "Warranties", "intellectual_property": "Intellectual Property",
    "insurance": "Insurance", "penalties": "Penalties", "audit": "Audit & Reporting", "notices": "Notices",
    "definitions": "Definitions", "general": "General", "preamble": "Preamble / Parties", "schedule": "Schedule",
    "other": "Other",
}


def categorize(title: str, body: str = "") -> str:
    t = title.lower()
    # heading match wins; order matters (termination before term)
    for cat in ["pharmacovigilance", "recall", "change_control", "batch_release", "quality_gmp", "regulatory", "anti_bribery",
                "force_majeure", "data_protection", "dispute_resolution", "governing_law", "limitation", "termination",
                "confidentiality", "indemnification", "liability", "payment", "delivery", "penalties", "term_renewal",
                "warranties", "intellectual_property", "insurance", "audit", "notices", "definitions", "scope", "general"]:
        if cat == "limitation":
            if "limitation of liability" in t:
                return "liability"
            continue
        for kw in CATEGORY_KEYWORDS[cat]:
            if kw == "term":
                if re.search(r"\bterm\b", t):
                    return cat
            elif kw in t:
                return cat
    if t.startswith("schedule") or t.startswith("annex"):
        return "schedule"
    b = body.lower()[:600]
    scores = {c: sum(b.count(k) for k in kws if k != "term") for c, kws in CATEGORY_KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] >= 2 else "other"


def clause_has_category(category: str | None, title: str | None, cat: str) -> bool:
    """Primary category, or a combined heading such as 'Governing Law and Dispute Resolution'."""
    if category == cat:
        return True
    t = (title or "").lower()
    return any(kw in t for kw in CATEGORY_KEYWORDS.get(cat, []) if kw != "term")


def normalize(text: str) -> str:
    text = text.replace("’", "'").replace("“", '"').replace("”", '"').replace(" ", " ")
    return re.sub(r"\s+", " ", text).strip()


def is_heading(text: str, style: str | None) -> tuple[bool, str | None, str]:
    t = text.strip()
    if not t:
        return False, None, ""
    style_l = (style or "").lower()
    m = HEADING_RE.match(t)
    styled = style_l.startswith("heading") or style_l in ("title1", "clauseheading")
    if m and not SUB_RE.match(t):
        title = m.group("title").strip()
        if len(t) <= 100 and not title.endswith((".", ";", ",")) and (styled or len(title.split()) <= 9):
            return True, m.group("num"), title
    if styled and len(t) <= 120 and not style_l.startswith("title"):
        return True, None, t
    if re.match(r"^(schedule|annex(ure)?|exhibit)\b", t, re.I) and len(t) <= 80:
        return True, None, t
    return False, None, ""


@dataclass
class ClauseDraft:
    clause_ref: str
    title: str
    category: str
    paragraph_ids: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    original_texts: list[str] = field(default_factory=list)
    page_number: int | None = None

    @property
    def text(self) -> str:
        return "\n".join(t for t in self.texts if t.strip())

    @property
    def original_text(self) -> str:
        return "\n".join(t for t in self.original_texts if t.strip())


def segment_clauses(blocks: list[dict]) -> list[ClauseDraft]:
    """blocks: [{id, text, original_text?, style?, page?}] in reading order -> clauses keyed by stable refs."""
    clauses: list[ClauseDraft] = []
    current = ClauseDraft(clause_ref="preamble", title="Preamble / Parties", category="preamble")
    unnamed = 0
    for b in blocks:
        text = b.get("text") or ""
        orig = b.get("original_text", text) or ""
        probe = text if text.strip() else orig
        head, num, title = is_heading(probe, b.get("style"))
        if head:
            if current.texts or current.original_texts or current.clause_ref != "preamble":
                clauses.append(current)
            if num:
                ref = num
            else:
                unnamed += 1
                ref = f"S{unnamed}"
            current = ClauseDraft(clause_ref=ref, title=title or probe.strip(), category=categorize(title or probe),
                                  page_number=b.get("page"))
            current.paragraph_ids.append(b["id"])
            # heading text isn't body, but keep revision-aware heading insertions visible to comparisons
            continue
        current.paragraph_ids.append(b["id"])
        current.texts.append(text)
        current.original_texts.append(orig)
        if current.page_number is None:
            current.page_number = b.get("page")
    clauses.append(current)
    # refine 'other' categories using body text, de-duplicate refs
    seen: dict[str, int] = {}
    for c in clauses:
        if c.category == "other":
            c.category = categorize(c.title, c.text)
        if c.clause_ref in seen:
            seen[c.clause_ref] += 1
            c.clause_ref = f"{c.clause_ref}#{seen[c.clause_ref]}"
        else:
            seen[c.clause_ref] = 1
    return [c for c in clauses if c.text.strip() or c.original_text.strip() or c.clause_ref != "preamble"]


# --------------------------------------------------------------------------------------- value extraction
WORD_NUMBERS = {
    "seven": 7, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty-five": 45, "forty five": 45, "forty": 40,
    "sixty": 60, "seventy-five": 75, "ninety": 90, "one hundred twenty": 120, "one hundred and twenty": 120,
    "one hundred eighty": 180, "one": 1, "two": 2, "three": 3, "six": 6, "twelve": 12,
}
PERIOD_RE = re.compile(
    r"(?P<num>\d{1,4})\s*(?:\((?:[a-z\- ]+)\)\s*)?(?P<unit>business days|working days|calendar days|days|day|months|month|years|year|weeks|week)\b"
    r"|(?P<word>" + "|".join(sorted(map(re.escape, WORD_NUMBERS), key=len, reverse=True)) +
    r")\s*(?:\(\s*(?P<num2>\d{1,4})\s*\)\s*)?(?P<unit2>business days|working days|calendar days|days|day|months|month|years|year|weeks|week)\b",
    re.I)


def extract_periods(text: str) -> list[dict]:
    """Return [{value, unit, span, raw}] — e.g. 'sixty (60) days' -> 60 days."""
    out = []
    for m in PERIOD_RE.finditer(text or ""):
        if m.group("num"):
            val, unit = int(m.group("num")), m.group("unit")
        else:
            val = int(m.group("num2")) if m.group("num2") else WORD_NUMBERS[m.group("word").lower()]
            unit = m.group("unit2")
        unit = unit.lower()
        base = "days" if "day" in unit else "months" if "month" in unit else "years" if "year" in unit else "weeks"
        out.append({"value": val, "unit": base, "qualifier": unit, "raw": m.group(0), "start": m.start(), "end": m.end()})
    return out


MONEY_RE = re.compile(r"(?:INR|Rs\.?|₹|USD|\$|EUR|€)\s?([\d,]+(?:\.\d+)?)\s*(lakh|crore|million|thousand)?", re.I)
PERCENT_RE = re.compile(r"(\d{1,3}(?:\.\d+)?)\s?(?:%|per\s?cent|percent)", re.I)


def extract_money(text: str) -> list[str]:
    return [m.group(0) for m in MONEY_RE.finditer(text or "")]


def extract_percents(text: str) -> list[float]:
    return [float(m.group(1)) for m in PERCENT_RE.finditer(text or "")]
