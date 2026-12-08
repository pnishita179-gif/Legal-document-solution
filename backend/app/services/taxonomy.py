"""Pharma document taxonomy: families, types, and the tag lists used on every document.

One fixed list keeps the repository, upload form, AI classifier, filters and reports using the same words.
Older type names (NDA, Distribution Agreement, Vendor Agreement, ...) are kept so existing checklists and
risk rules that refer to them still apply.
"""
from __future__ import annotations

import re

FAMILIES: dict[str, list[str]] = {
    "Manufacturing & quality": [
        "Contract Manufacturing Agreement", "Loan Licence Agreement", "Quality Agreement", "Supply Agreement",
        "Testing Laboratory Agreement", "Procurement Agreement", "Vendor Agreement",
    ],
    "Sales & distribution": [
        "C&F Agent Agreement", "Distribution Agreement", "Institutional Supply Agreement", "Tender Contract",
        "Export Distribution Agreement", "Logistics Agreement",
    ],
    "Brand & IP": [
        "Brand Acquisition Agreement", "In-licensing Agreement", "Out-licensing Agreement", "Trademark Assignment",
        "Co-marketing Agreement", "Transitional Supply Agreement",
    ],
    "Medical & marketing": [
        "HCP Consultancy Agreement", "Speaker / Advisory Board Agreement", "CME Sponsorship Agreement",
        "Market Research Agreement", "Agency Agreement",
    ],
    "Corporate & general": [
        "NDA", "Service Agreement", "IT / Software Agreement", "Lease Agreement", "Employment Agreement",
        "Board / Shareholder Document",
    ],
    "Regulatory & IP records": [
        "Manufacturing Licence", "Product Permission", "Trademark Certificate", "DPCO Price Notification", "Inspection Report",
    ],
}
OTHER = "Other"
ALL_TYPES: list[str] = [t for ts in FAMILIES.values() for t in ts] + [OTHER]
TYPE_FAMILY: dict[str, str] = {t: f for f, ts in FAMILIES.items() for t in ts}

COUNTERPARTY_ROLES = ["Contract manufacturer", "API / material supplier", "C&F agent", "Distributor / stockist", "Hospital / institution",
                      "Licensor / brand seller", "Licensee / brand buyer", "Healthcare professional", "Agency / vendor",
                      "Service provider", "Regulator", "Employee", "Other"]
THERAPY_AREAS = ["Women's healthcare", "Cardio-diabetes", "Pain management", "Urology", "Gastro", "Vitamins & nutrition",
                 "Respiratory", "Dermatology", "Other"]
PLANTS = ["Ahmedabad (Gujarat)", "Solan (Himachal Pradesh)", "Third-party site", "Not plant-specific"]

# Role implied by the type, used when the uploader did not choose one.
TYPE_ROLE: dict[str, str] = {
    "Contract Manufacturing Agreement": "Contract manufacturer", "Loan Licence Agreement": "Contract manufacturer",
    "Quality Agreement": "Contract manufacturer", "Supply Agreement": "API / material supplier",
    "C&F Agent Agreement": "C&F agent", "Distribution Agreement": "Distributor / stockist",
    "Export Distribution Agreement": "Distributor / stockist", "Institutional Supply Agreement": "Hospital / institution",
    "Tender Contract": "Hospital / institution", "Brand Acquisition Agreement": "Licensor / brand seller",
    "In-licensing Agreement": "Licensor / brand seller", "Out-licensing Agreement": "Licensee / brand buyer",
    "Trademark Assignment": "Licensor / brand seller", "Transitional Supply Agreement": "Licensor / brand seller",
    "HCP Consultancy Agreement": "Healthcare professional", "Speaker / Advisory Board Agreement": "Healthcare professional",
    "Agency Agreement": "Agency / vendor", "Market Research Agreement": "Agency / vendor", "Service Agreement": "Service provider",
    "IT / Software Agreement": "Service provider", "Employment Agreement": "Employee", "Manufacturing Licence": "Regulator",
    "Product Permission": "Regulator", "DPCO Price Notification": "Regulator", "Inspection Report": "Regulator",
}

# Keyword fallback for the classifier when watsonx is unavailable. Most specific first: the first match wins.
TYPE_KEYWORDS: list[tuple[str, list[str]]] = [
    ("Quality Agreement", ["quality agreement", "technical agreement", "quality technical agreement"]),
    ("Loan Licence Agreement", ["loan licence", "loan license"]),
    ("Contract Manufacturing Agreement", ["contract manufacturing", "manufacturing agreement", "toll manufacturing", "third party manufacturing"]),
    ("C&F Agent Agreement", ["carrying and forwarding", "c&f agent", "c & f agent", "clearing and forwarding"]),
    ("Brand Acquisition Agreement", ["brand acquisition", "business transfer agreement", "asset purchase agreement", "brand purchase"]),
    ("Trademark Assignment", ["deed of assignment of trademark", "trademark assignment", "assignment of trade mark"]),
    ("In-licensing Agreement", ["licence agreement", "license agreement", "in-licensing"]),
    ("Co-marketing Agreement", ["co-marketing", "co-promotion"]),
    ("Transitional Supply Agreement", ["transitional supply", "transition services"]),
    ("HCP Consultancy Agreement", ["consultancy agreement", "healthcare professional", "consulting physician"]),
    ("Speaker / Advisory Board Agreement", ["speaker agreement", "advisory board"]),
    ("CME Sponsorship Agreement", ["continuing medical education", "cme", "sponsorship"]),
    ("Market Research Agreement", ["market research"]),
    ("Testing Laboratory Agreement", ["testing laboratory", "analytical testing"]),
    ("Institutional Supply Agreement", ["rate contract", "hospital supply", "institutional supply"]),
    ("Tender Contract", ["tender document", "notice inviting tender", "bid document"]),
    ("Export Distribution Agreement", ["export distribution", "overseas distributor"]),
    ("DPCO Price Notification", ["drugs (prices control) order", "dpco", "nppa", "ceiling price"]),
    ("Manufacturing Licence", ["licence to manufacture", "license to manufacture", "form 25", "form 28"]),
    ("Trademark Certificate", ["certificate of registration of trade mark", "trade marks registry"]),
    ("Inspection Report", ["inspection report"]),
    ("NDA", ["non-disclosure", "confidentiality agreement", "nda"]),
    ("Supply Agreement", ["supply agreement", "active pharmaceutical ingredient", "api supply", "packing material"]),
    ("Distribution Agreement", ["distributor", "distribution", "stockist"]),
    ("Logistics Agreement", ["logistics", "transportation", "warehousing", "freight"]),
    ("Lease Agreement", ["lease deed", "leave and licence", "rent agreement"]),
    ("Employment Agreement", ["employment agreement", "appointment letter"]),
    ("IT / Software Agreement", ["software", "saas", "subscription"]),
    ("Procurement Agreement", ["purchase order", "procurement", "supply of goods"]),
    ("Service Agreement", ["services agreement", "service agreement", "service provider", "statement of work"]),
    ("Vendor Agreement", ["vendor", "supplier"]),
]

# Plant names a document may mention.
PLANT_KEYWORDS: list[tuple[str, list[str]]] = [
    ("Ahmedabad (Gujarat)", ["ahmedabad", "bhayla", "bavla"]),
    ("Solan (Himachal Pradesh)", ["solan", "himachal pradesh"]),
]

# Ways one document can relate to another. Each has the wording seen from the other side.
RELATIONS: dict[str, tuple[str, str]] = {
    "amendment": ("Amendment of", "Amended by"),
    "addendum": ("Addendum to", "Has addendum"),
    "quality_agreement": ("Quality agreement for", "Has quality agreement"),
    "schedule": ("Schedule / annexure of", "Has schedule / annexure"),
    "renewal": ("Renewal of", "Renewed by"),
    "supersedes": ("Supersedes", "Superseded by"),
    "purchase_order": ("Purchase order under", "Has purchase order"),
    "related": ("Related to", "Related to"),
}


def family_of(agreement_type: str | None) -> str | None:
    return TYPE_FAMILY.get(agreement_type or "")


def keyword_type(text: str) -> tuple[str, str] | None:
    """Return (type, matched keyword) from the first pages of a document, or None."""
    # The title (first few lines) decides first; a contract that only mentions "the Quality Agreement" in its body
    # is not itself a quality agreement.
    low = text.lower()
    for head in (low[:300], low[:2500]):
        for t, kws in TYPE_KEYWORDS:
            for kw in kws:
                if _has(head, kw):
                    return t, kw
    return None


def _has(text: str, kw: str) -> bool:
    """Whole-word match, so "cme" does not match "acme"."""
    return re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", text) is not None


def detect_plant(text: str) -> str | None:
    low = text.lower()
    for plant, kws in PLANT_KEYWORDS:
        if any(_has(low, k) for k in kws):
            return plant
    return None
