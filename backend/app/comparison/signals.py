"""Deterministic legal-meaning signals extracted from clause text (used by comparison, risk and resolution)."""
from __future__ import annotations

import re

from app.document_processing.clauses import extract_money, extract_percents, extract_periods

CAP_PATTERNS = [
    r"\bcap(?:ped)?\b", r"shall not exceed", r"not exceed(?:ing)?\b", r"limited to (?:an amount|the (?:total |aggregate )?(?:fees|amount|value|charges)|\d|inr|rs|usd)",
    r"maximum (?:aggregate )?liability", r"aggregate liability[^.]{0,80}(?:shall not|limited|exceed)", r"in no event shall[^.]{0,120}exceed",
]
UNLIMITED_PATTERNS = [r"\bunlimited\b", r"without (?:any )?limit(?:ation)?", r"all (?:losses|damages)[^.]{0,60}(?:whatsoever|of any kind)",
                      r"no limitation (?:on|of) liability"]
AUTO_RENEW = [r"automatic(?:ally)? renew", r"auto[- ]renew", r"shall renew automatically", r"deemed (?:to be )?renewed"]
JURISDICTIONS = ["mumbai", "ahmedabad", "delhi", "new delhi", "bengaluru", "bangalore", "chennai", "kolkata", "hyderabad",
                 "pune", "singapore", "london", "new york", "dubai", "hong kong", "india", "england", "delaware"]


def has_any(patterns: list[str], text: str) -> str | None:
    for p in patterns:
        m = re.search(p, text or "", re.I)
        if m:
            return m.group(0)
    return None


def payment_days(text: str) -> int | None:
    """Payment period in days if the text states one (first period near payment language)."""
    t = text or ""
    if not re.search(r"\b(pay|payment|invoice|paid|remit)", t, re.I):
        return None
    for p in extract_periods(t):
        window = t[max(0, p["start"] - 120): p["end"] + 60].lower()
        if any(k in window for k in ("pay", "invoice", "remit", "paid")):
            if p["unit"] == "days":
                return p["value"]
            if p["unit"] == "months":
                return p["value"] * 30
    return None


def notice_days(text: str) -> int | None:
    t = text or ""
    for p in extract_periods(t):
        if p["unit"] not in ("days", "months"):
            continue
        window = t[max(0, p["start"] - 80): p["end"] + 80].lower()
        if "notice" in window:
            return p["value"] * (30 if p["unit"] == "months" else 1)
    return None


def jurisdiction(text: str) -> list[str]:
    t = (text or "").lower()
    if not re.search(r"court|jurisdiction|arbitration|seat|venue|governed", t):
        return []
    return [j for j in JURISDICTIONS if re.search(rf"\b{re.escape(j)}\b", t)]


def indemnitor(text: str) -> str | None:
    t = (text or "").lower()
    if not re.search(r"indemnif", t):
        return None
    if re.search(r"each party (?:shall|agrees to) indemnif|mutual(?:ly)? indemn", t):
        return "mutual"
    if re.search(r"(?:the )?company (?:shall|agrees to|will) indemnif", t):
        return "company"
    if re.search(r"(?:the )?(?:vendor|supplier|service provider|contractor) (?:shall|agrees to|will) indemnif", t):
        return "counterparty"
    return "unclear"


def extract_signals(text: str) -> dict:
    return {
        "payment_days": payment_days(text),
        "notice_days": notice_days(text),
        "periods": [(p["value"], p["unit"]) for p in extract_periods(text)],
        "money": extract_money(text),
        "percents": extract_percents(text),
        "cap": has_any(CAP_PATTERNS, text),
        "unlimited": has_any(UNLIMITED_PATTERNS, text),
        "auto_renewal": has_any(AUTO_RENEW, text),
        "jurisdiction": jurisdiction(text),
        "indemnitor": indemnitor(text),
    }


def describe_semantic_change(category: str | None, before: str | None, after: str | None) -> dict | None:
    """Explain legally meaningful differences between two clause texts deterministically."""
    a, b = extract_signals(before or ""), extract_signals(after or "")
    notes, kinds = [], []
    # A period near "paid" inside a liability cap ("fees paid in the preceding 12 months") is not a payment term.
    payment_relevant = category not in ("liability", "indemnification", "confidentiality", "term_renewal", "termination")
    if payment_relevant and a["payment_days"] != b["payment_days"] and (a["payment_days"] or b["payment_days"]):
        kinds.append("financial")
        notes.append(f"Payment period changes from {a['payment_days'] or 'unspecified'} to {b['payment_days'] or 'unspecified'} days.")
    if a["money"] != b["money"] and (a["money"] or b["money"]):
        kinds.append("financial")
        notes.append(f"Monetary amounts change ({', '.join(a['money']) or 'none'} → {', '.join(b['money']) or 'none'}).")
    if a["percents"] != b["percents"] and (a["percents"] or b["percents"]):
        kinds.append("financial")
        notes.append(f"Percentages change ({a['percents'] or 'none'} → {b['percents'] or 'none'}).")
    if bool(a["unlimited"]) != bool(b["unlimited"]):
        kinds.append("liability")
        notes.append("Unlimited liability language is " + ("removed." if a["unlimited"] else "introduced."))
    if bool(a["cap"]) != bool(b["cap"]):
        kinds.append("liability")
        notes.append("A liability cap is " + ("removed." if a["cap"] else "introduced."))
    if a["indemnitor"] != b["indemnitor"] and (a["indemnitor"] or b["indemnitor"]):
        kinds.append("liability")
        notes.append(f"Indemnity obligation shifts from '{a['indemnitor'] or 'none'}' to '{b['indemnitor'] or 'none'}'.")
    if a["notice_days"] != b["notice_days"] and (a["notice_days"] or b["notice_days"]):
        kinds.append("termination" if category in ("termination", "term_renewal") else "notice")
        notes.append(f"Notice period changes from {a['notice_days'] or 'unspecified'} to {b['notice_days'] or 'unspecified'} days.")
    if bool(a["auto_renewal"]) != bool(b["auto_renewal"]):
        kinds.append("renewal")
        notes.append("Automatic renewal is " + ("removed." if a["auto_renewal"] else "introduced."))
    if set(a["jurisdiction"]) != set(b["jurisdiction"]) and (a["jurisdiction"] or b["jurisdiction"]):
        kinds.append("jurisdiction")
        notes.append(f"Jurisdiction changes ({', '.join(a['jurisdiction']) or 'unspecified'} → {', '.join(b['jurisdiction']) or 'unspecified'}).")
    if before is None and after:
        kinds.append(category or "other")
        notes.append(f"New {category or 'other'} clause introduced.")
    if after is None and before:
        kinds.append(category or "other")
        notes.append(f"{(category or 'other').replace('_', ' ').capitalize()} clause removed.")
    if not notes:
        return None
    if category in ("termination",) and "termination" not in kinds:
        kinds.append("termination")
    if category in ("liability", "indemnification") and "liability" not in kinds:
        kinds.append("liability")
    if category in ("payment",) and "financial" not in kinds:
        kinds.append("financial")
    return {"kinds": sorted(set(kinds)), "explanation": " ".join(notes), "before": a, "after": b, "mode": "deterministic"}
