"""Drafting: create a contract from a built-in template, an intake form and the clause bank.

How a draft is put together:
  1. The user picks a template (a contract type) and answers its intake form.
  2. Each template section is either standard wording with {{variables}}, or a clause bank category.
     Rules on the answers switch sections on or off (for example, a data protection clause only when the
     counterparty handles personal data).
  3. Any other clause the bank holds for this contract type is added automatically, so new bank clauses
     reach every new draft without changing the template.
  4. For each bank section the user picks Preferred, an approved Fallback, their own wording, or leaves it out.
     Fallbacks, own wording and leaving out an expected clause each name who must approve the draft.
  5. The system writes a Word file, with the bank clause ID stored in a hidden bookmark on each heading, and files it
     as a new agreement so the normal review workflow takes over.

Everything here is deterministic: no AI is used.
"""
from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.document_processing.clauses import CATEGORY_LABELS, categorize
from app.models import ClauseLibrary
from app.services.clause_bank import _red_line_hit, applicable_clauses
from app.utils.docx_builder import DocxBuilder

LEGAL = "Head of Legal"
TAIL = ("notices", "governing_law", "general")  # auto-added bank clauses go before these


# ---------------------------------------------------------------- template definitions
@dataclass
class Field:
    key: str
    label: str
    kind: str = "text"  # text | textarea | date | number | money | bool | select | brands
    required: bool = False
    help: str = ""
    options: list[str] | None = None
    default: object = None
    placeholder: str = ""


@dataclass
class Section:
    key: str
    heading: str
    bank: str | None = None  # clause bank category; None = standard wording only
    intro: list[str] = field(default_factory=list)  # standard paragraphs placed before the bank clause (or the whole body)
    default: str = ""  # used when the bank has no clause for this category
    when: Callable[[dict], str | None] | None = None  # returns why the section is included, or None to leave it out
    required: bool = False  # cannot be left out


@dataclass
class Template:
    key: str
    title: str
    agreement_type: str
    description: str
    party_term: str  # how the counterparty is defined, e.g. "Manufacturer"
    fields: list[Field]
    sections: list[Section]
    recitals: list[str]
    schedule: list[str]  # answer keys listed in Schedule 1
    aliases: dict[str, str] = field(default_factory=dict)  # bank wording -> this template's defined term
    rules: Callable[[dict], list[tuple[str, str]]] = lambda a: []  # extra approvals: (approver, reason)


def _yes(key: str, reason: str):
    return lambda a: reason if a.get(key) else None


def _no(key: str):
    return lambda a: None if a.get(key) else "Always in this template"


COMMON_START = [
    Field("counterparty_name", "Counterparty's legal name", required=True, placeholder="Sunvale Pharma LLP"),
    Field("counterparty_address", "Counterparty's registered address", "textarea", required=True),
]
COMMON_END = [
    Field("effective_date", "Start date", "date", required=True),
    Field("company_signatory", "Signing for the Company (name and title)", placeholder="Name, Director"),
    Field("counterparty_signatory", "Signing for the counterparty (name and title)"),
]


def _term(default: int) -> Field:
    return Field("term_months", "Term (months)", "number", required=True, default=default)


NOTICES = Section("notices", "Notices", intro=[
    "Notices under this Agreement shall be in writing and delivered by hand, registered post or email to the addresses given "
    "above, or to any other address a party gives by notice. A notice by email is received on the next business day."])
GOVERNING_LAW = Section("governing_law", "Governing Law", bank="governing_law", required=True, default=(
    "This Agreement shall be governed by the laws of India. Any dispute shall be resolved by arbitration under the Arbitration "
    "and Conciliation Act, 1996, seated in Ahmedabad."))
GENERAL = Section("general", "General", intro=[
    "This Agreement is the entire agreement between the parties on its subject and replaces all earlier discussions.",
    "Neither party may assign this Agreement without the other party's prior written consent. Any change to this Agreement "
    "must be in writing and signed by both parties.",
    "This Agreement may be signed in counterparts, including by electronic signature, which together form one agreement."])
FORCE_MAJEURE = Section("force_majeure", "Force Majeure", bank="force_majeure", default=(
    "Neither party shall be liable for delay caused by events beyond its reasonable control, provided it notifies the other "
    "party promptly and uses reasonable efforts to reduce the effect."))


def _term_section(extra: str = "") -> Section:
    return Section("term", "Term of Agreement", bank="term_renewal", required=True,
                   intro=["This Agreement starts on {{effective_date}} and continues for {{term_months}} months, until "
                          "{{expiry_date}}, unless terminated earlier under its terms." + extra],
                   default="Any renewal must be agreed by both parties in writing before expiry.")


def _long_term(months: int, approver: str):
    def rule(a: dict) -> list[tuple[str, str]]:
        return [(approver, f"The term is longer than {months} months")] if (a.get("term_months") or 0) > months else []
    return rule


CMO = Template(
    key="cmo", title="Contract Manufacturing Agreement", agreement_type="Contract Manufacturing Agreement",
    description="A third party makes Company products at its own site. Brings in the quality, batch release, recall, "
                "audit and pharmacovigilance clauses from the clause bank.",
    party_term="Manufacturer",
    fields=COMMON_START + [
        Field("site_address", "Manufacturing site address", "textarea", required=True),
        Field("brands", "Brands to be made", "brands", required=True),
        Field("products", "Products and strengths", required=True, placeholder="Noklot 75 mg tablets"),
        Field("loan_licence", "Made under a loan licence held by the Company?", "bool", default=False,
              help="Adds a loan licence clause."),
        Field("conversion_charges", "Conversion charges", required=True, placeholder="₹2.10 per tablet"),
        Field("patient_data", "Will the manufacturer handle personal data (for example complaint records)?", "bool", default=False,
              help="Adds the data protection clause."),
        _term(36),
    ] + COMMON_END,
    recitals=["The Company markets the Products in India and holds the marketing rights to the brand(s) {{brands}}.",
              "The Manufacturer holds the licences needed to manufacture the Products at the Site and has agreed to "
              "manufacture them for the Company on the terms of this Agreement."],
    sections=[
        Section("definitions", "Definitions", required=True, intro=[
            "In this Agreement, “Products” means {{products}} sold under the brand(s) {{brands}}; “Site” means the "
            "Manufacturer's site at {{site_address}}; and “Quality Agreement” means the quality agreement agreed in writing "
            "between the quality assurance teams of the parties, which forms part of this Agreement."]),
        Section("scope", "Scope of Work", required=True, intro=[
            "The Manufacturer shall manufacture, pack, test and supply the Products at the Site only, against purchase "
            "orders issued by the Company, using materials and artwork approved by the Company."]),
        Section("loan_licence", "Loan Licence", when=_yes("loan_licence", "Added because the Products are made under a loan licence"),
                intro=["The Products shall be manufactured under the loan licence held by the Company for the Site. The "
                       "Manufacturer shall make its facilities, equipment and technical staff available for this purpose and "
                       "shall not use the Company's loan licence for any other product."]),
        Section("quality", "Quality and GMP", bank="quality_gmp", required=True),
        Section("batch_release", "Batch Release", bank="batch_release", required=True),
        Section("change_control", "Change Control", bank="change_control"),
        Section("regulatory", "Licences and Regulatory Inspections", bank="regulatory"),
        Section("audit", "Audit Rights", bank="audit"),
        Section("recall", "Product Recall", bank="recall", required=True),
        Section("pharmacovigilance", "Pharmacovigilance", bank="pharmacovigilance"),
        Section("payment", "Price and Payment", bank="payment",
                intro=["The Company shall pay the conversion charges of {{conversion_charges}}, which are fixed for the first "
                       "twelve (12) months."],
                default="The Company shall pay all undisputed invoices within thirty (30) days of receipt of a valid invoice."),
        Section("price_review", "Review of Conversion Charges",
                when=lambda a: "Added because the term is longer than 36 months" if (a.get("term_months") or 0) > 36 else None,
                intro=["After the first twelve (12) months, either party may ask once a year to review the conversion charges. "
                       "Any change must be agreed in writing, and shall not exceed the change in the wholesale price index "
                       "over the previous year unless the Company agrees otherwise."]),
        Section("data_protection", "Data Protection", bank="data_protection",
                when=_yes("patient_data", "Added because the Manufacturer will handle personal data")),
        Section("liability", "Limitation of Liability", bank="liability"),
        Section("indemnity", "Indemnity", bank="indemnification"),
        Section("confidentiality", "Confidentiality", bank="confidentiality", required=True),
        FORCE_MAJEURE,
        _term_section(),
        Section("termination", "Termination", bank="termination"),
        NOTICES, GOVERNING_LAW, GENERAL,
    ],
    schedule=["products", "brands", "site_address", "conversion_charges", "loan_licence", "effective_date", "term_months", "expiry_date"],
    rules=_long_term(60, "Managing Director"),
)

CNF = Template(
    key="cnf", title="C&F Agent Agreement", agreement_type="C&F Agent Agreement",
    description="A carrying and forwarding agent stores and dispatches Company stock in a territory. Adds cold chain and "
                "security deposit clauses when needed.",
    party_term="C&F Agent", aliases={"Manufacturer": "C&F Agent", "Service Provider": "C&F Agent", "Vendor": "C&F Agent"},
    fields=COMMON_START + [
        Field("territory", "Territory", required=True, placeholder="Gujarat"),
        Field("depot_address", "Depot address", "textarea", required=True),
        Field("brands", "Brands handled (leave empty for all Company products)", "brands"),
        Field("commission_percent", "Commission (% of net sales value)", "number", required=True, default=2),
        Field("cold_chain", "Will the agent store cold chain products?", "bool", default=False, help="Adds a cold chain clause."),
        Field("security_deposit", "Security deposit (₹)", "money", help="Adds a security deposit clause when more than zero."),
        _term(24),
    ] + COMMON_END,
    recitals=["The Company sells pharmaceutical products in India.",
              "The C&F Agent runs a licensed depot in {{territory}} and has agreed to receive, store and dispatch the Company's "
              "products on the terms of this Agreement."],
    sections=[
        Section("definitions", "Definitions", required=True, intro=[
            "In this Agreement, “Products” means {{brands_or_all}}; “Territory” means {{territory}}; and “Depot” means the "
            "C&F Agent's premises at {{depot_address}}."]),
        Section("scope", "Scope of Appointment", required=True, intro=[
            "The Company appoints the C&F Agent, on a non-exclusive basis, to receive, store and dispatch the Products in the "
            "Territory from the Depot, only against orders and instructions from the Company. The C&F Agent shall not sell "
            "the Products on its own account."]),
        Section("storage", "Storage and Dispatch", required=True, intro=[
            "The C&F Agent shall store the Products as stated on their labels, dispatch them first-expiry-first-out, keep "
            "expired, damaged and returned stock apart, and send the Company a stock statement by the fifth day of each month."]),
        Section("cold_chain", "Cold Chain", when=_yes("cold_chain", "Added because the agent will store cold chain products"),
                intro=["The C&F Agent shall keep cold chain Products at 2°C to 8°C in validated equipment with continuous "
                       "temperature records, and shall tell the Company within twenty-four (24) hours of any temperature "
                       "excursion. Products exposed to an excursion shall not be dispatched until the Company releases them."]),
        Section("recall", "Product Recall", bank="recall"),
        Section("pharmacovigilance", "Pharmacovigilance", bank="pharmacovigilance"),
        Section("payment", "Commission and Payment", bank="payment",
                intro=["The Company shall pay the C&F Agent a commission of {{commission_percent}}% of the net sales value of "
                       "Products dispatched each month, against a monthly invoice."],
                default="The Company shall pay all undisputed invoices within thirty (30) days of receipt of a valid invoice."),
        Section("security_deposit", "Security Deposit",
                when=lambda a: "Added because a security deposit was entered" if (a.get("security_deposit") or 0) > 0 else None,
                intro=["The C&F Agent shall keep an interest-free security deposit of {{security_deposit}} with the Company. "
                       "The Company may use it to recover any amount the C&F Agent owes, and shall return the balance within "
                       "sixty (60) days after this Agreement ends and all stock is reconciled."]),
        Section("audit", "Audit Rights", bank="audit"),
        Section("anti_bribery", "Anti-bribery and UCPMP", bank="anti_bribery"),
        Section("liability", "Limitation of Liability", bank="liability"),
        Section("indemnity", "Indemnity", bank="indemnification"),
        Section("confidentiality", "Confidentiality", bank="confidentiality"),
        FORCE_MAJEURE,
        _term_section(),
        Section("termination", "Termination", bank="termination"),
        NOTICES, GOVERNING_LAW, GENERAL,
    ],
    schedule=["territory", "depot_address", "brands_or_all", "commission_percent", "security_deposit", "effective_date",
              "term_months", "expiry_date"],
    rules=_long_term(60, "Managing Director"),
)

HCP_FEE_LIMIT = 500_000
HCP_HOURLY_LIMIT = 10_000


def _hcp_rules(a: dict) -> list[tuple[str, str]]:
    out = []
    fee, hours = a.get("fee_amount") or 0, a.get("hours") or 0
    if fee > HCP_FEE_LIMIT:
        out.append(("Compliance Officer", f"The fee is above {inr(HCP_FEE_LIMIT)}"))
    if hours and fee / hours > HCP_HOURLY_LIMIT:
        out.append(("Compliance Officer", f"The hourly rate is above {inr(HCP_HOURLY_LIMIT)} (fair market value check)"))
    return out


HCP = Template(
    key="hcp", title="HCP Consultancy Agreement", agreement_type="HCP Consultancy Agreement",
    description="Engages a doctor or other healthcare professional for a genuine service. Brings in the UCPMP, fair market "
                "value and data protection clauses, and flags high fees for the Compliance Officer.",
    party_term="Consultant", aliases={"Service Provider": "Consultant", "Manufacturer": "Consultant", "Vendor": "Consultant"},
    fields=[
        Field("counterparty_name", "Healthcare professional's full name", required=True, placeholder="Dr. A. Shah"),
        Field("qualification", "Qualification and medical registration number", required=True, placeholder="MD (OBGYN), Reg. no. G-12345"),
        Field("counterparty_address", "Address", "textarea", required=True),
        Field("services", "Services the professional will provide", "textarea", required=True,
              placeholder="Speak at two CME meetings on anaemia in pregnancy"),
        Field("legitimate_need", "Why the Company needs these services", "textarea", required=True,
              help="UCPMP expects a real, documented need."),
        Field("hours", "Expected hours of work", "number", required=True, default=8),
        Field("fee_amount", "Total fee for the term (₹)", "money", required=True,
              help=f"Fees above {'₹5,00,000'} or above ₹10,000 an hour need the Compliance Officer's approval."),
        Field("travel", "Will the Company pay for travel and stay?", "bool", default=False, help="Adds a travel clause."),
        _term(12),
    ] + COMMON_END,
    recitals=["The Company needs the services described in this Agreement because {{legitimate_need}}.",
              "The Consultant is a registered healthcare professional ({{qualification}}) with the expertise to provide them."],
    sections=[
        Section("services", "Scope of Services", required=True, intro=[
            "The Consultant shall provide the following services: {{services}}. The parties expect the services to take about "
            "{{hours}} hours."]),
        Section("payment", "Fees", bank="payment", required=True, intro=["The total fee for the term is {{fee_amount}}."],
                default="The Company shall pay the fee within thirty (30) days of receiving the Consultant's invoice, by bank transfer only."),
        Section("travel", "Travel and Accommodation", when=_yes("travel", "Added because the Company will pay for travel and stay"),
                intro=["The Company shall book or reimburse economy travel and reasonable accommodation needed for the services, "
                       "on actual cost. It shall not pay for family members, leisure travel or any stay beyond the dates of the services."]),
        Section("no_inducement", "No Link to Prescribing", required=True, intro=[
            "Nothing in this Agreement is given or intended as an inducement to prescribe, recommend, buy or supply any product "
            "of the Company. The Consultant remains free to prescribe any product in the best interest of patients."]),
        Section("anti_bribery", "Anti-bribery and UCPMP", bank="anti_bribery", required=True),
        Section("pharmacovigilance", "Pharmacovigilance", bank="pharmacovigilance"),
        Section("data_protection", "Data Protection", bank="data_protection"),
        Section("confidentiality", "Confidentiality", bank="confidentiality"),
        _term_section(),
        Section("termination", "Termination", bank="termination"),
        NOTICES, GOVERNING_LAW, GENERAL,
    ],
    schedule=["qualification", "services", "hours", "fee_amount", "travel", "effective_date", "term_months", "expiry_date"],
    rules=_hcp_rules,
)

NDA_DIRECTIONS = ["Mutual", "The Company shares information", "The counterparty shares information"]


def _mutual(a):
    return "Mutual NDA: the clause bank's mutual clause is used" if a.get("direction", "Mutual") == "Mutual" else None


def _one_way(a):
    return "One-way NDA: one-way wording is used" if a.get("direction", "Mutual") != "Mutual" else None


NDA = Template(
    key="nda", title="Non-Disclosure Agreement", agreement_type="NDA",
    description="Protects information shared before or during a deal. Mutual or one-way, with the purpose and how long "
                "the duty lasts.",
    party_term="Counterparty",
    fields=COMMON_START + [
        Field("direction", "Who shares confidential information?", "select", required=True, options=NDA_DIRECTIONS, default="Mutual"),
        Field("purpose", "Purpose (why information is shared)", "textarea", required=True,
              placeholder="To evaluate a possible in-licensing of a cardiology brand"),
        Field("survival_years", "Years the duty lasts after the agreement ends", "number", required=True, default=5),
        _term(24),
    ] + COMMON_END,
    recitals=["The parties wish to share information for the following purpose: {{purpose}} (the “Purpose”)."],
    sections=[
        Section("definitions", "Definitions", required=True, intro=[
            "“Confidential Information” means all information disclosed by {{discloser}} for the Purpose, in any form, "
            "including formulations, dossiers, prices, business plans and the existence and terms of these discussions."]),
        Section("confidentiality", "Confidentiality", bank="confidentiality", when=_mutual),
        Section("confidentiality_one_way", "Confidentiality", when=_one_way, intro=[
            "{{recipient}} shall keep the Confidential Information confidential, use it only for the Purpose, and share it "
            "only with its employees and advisers who need it for the Purpose and are bound by duties of confidence at least "
            "as strict as this Agreement."]),
        Section("exceptions", "Exceptions", required=True, intro=[
            "These duties do not apply to information that is or becomes public other than through a breach of this Agreement, "
            "was lawfully known to the recipient before disclosure, is independently developed, or must be disclosed by law or "
            "a regulator, in which case the recipient shall give prompt notice where the law allows."]),
        Section("return", "Return or Destruction", required=True, intro=[
            "On request, or when the Purpose ends, the recipient shall return or destroy the Confidential Information and "
            "confirm this in writing, except copies it must keep by law."]),
        Section("no_licence", "No Licence or Residual Rights", required=True, intro=[
            "No licence or other right is granted in the Confidential Information. The recipient may not use any information "
            "retained in the memory of its staff for any purpose other than the Purpose."]),
        _term_section(" The duties in this Agreement continue for {{survival_years}} years after it ends."),
        NOTICES, GOVERNING_LAW, GENERAL,
    ],
    schedule=["direction", "purpose", "effective_date", "term_months", "expiry_date", "survival_years"],
)

TEMPLATES: dict[str, Template] = {t.key: t for t in (CMO, CNF, HCP, NDA)}


# ---------------------------------------------------------------- formatting answers
def inr(n: float | int) -> str:
    """Indian digit grouping: 1250000 -> ₹12,50,000."""
    s = f"{int(round(n or 0)):d}"
    last3, rest = s[-3:], s[:-3]
    groups = []
    while rest:
        groups.insert(0, rest[-2:])
        rest = rest[:-2]
    return "₹" + ",".join(groups + [last3])


def long_date(d: date) -> str:
    return f"{d.day} {d.strftime('%B')} {d.year}"


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(d.day, monthrange(y, m)[1]))


def _join(items: list[str]) -> str:
    items = [i for i in items if i]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def clean_answers(tpl: Template, raw: dict) -> tuple[dict, dict[str, str]]:
    """Typed answers and an error message per field that is missing or wrong."""
    out, errors = {}, {}
    for f in tpl.fields:
        v = raw.get(f.key, f.default)
        if isinstance(v, str):
            v = v.strip()
        empty = v in (None, "", []) or (f.kind == "bool" and v is None)
        if empty:
            if f.required:
                errors[f.key] = f"{f.label} is required"
            out[f.key] = False if f.kind == "bool" else ([] if f.kind == "brands" else None)
            continue
        try:
            if f.kind in ("number", "money"):
                n = float(v)
                if n < 0 or (f.required and n == 0 and f.key in ("term_months", "hours")):
                    raise ValueError
                out[f.key] = int(n) if n == int(n) else n
            elif f.kind == "date":
                out[f.key] = v if isinstance(v, date) else date.fromisoformat(str(v)[:10])
            elif f.kind == "bool":
                out[f.key] = v if isinstance(v, bool) else str(v).lower() in ("true", "1", "yes")
            elif f.kind == "brands":
                items = v if isinstance(v, list) else str(v).split(",")
                out[f.key] = list(dict.fromkeys(str(b).strip() for b in items if str(b).strip()))[:30]
            elif f.kind == "select":
                if v not in (f.options or []):
                    raise ValueError
                out[f.key] = v
            else:
                out[f.key] = str(v)[:2000]
        except (TypeError, ValueError):
            errors[f.key] = f"{f.label} is not valid"
            out[f.key] = None
    if out.get("term_months") and out["term_months"] > 240:
        errors["term_months"] = "Term (months) must be 240 or less"
    return out, errors


def variables(tpl: Template, a: dict, company: str) -> dict[str, str]:
    v: dict[str, str] = {"company": company, "party_term": tpl.party_term}
    for f in tpl.fields:
        x = a.get(f.key)
        if x in (None, "", []):
            v[f.key] = ""
        elif f.kind == "date":
            v[f.key] = long_date(x)
        elif f.kind == "money":
            v[f.key] = inr(x)
        elif f.kind == "bool":
            v[f.key] = "Yes" if x else "No"
        elif f.kind == "brands":
            v[f.key] = _join(x)
        else:
            v[f.key] = str(x)
    eff, months = a.get("effective_date"), a.get("term_months")
    if eff and months:
        v["expiry_date"] = long_date(add_months(eff, int(months)) - timedelta(days=1))
    v["brands_or_all"] = v.get("brands") or "all pharmaceutical products of the Company"
    direction = a.get("direction", "Mutual")
    v["discloser"] = {"Mutual": "either party", "The Company shares information": "the Company"}.get(direction, f"the {tpl.party_term}")
    v["recipient"] = {"The Company shares information": f"The {tpl.party_term}"}.get(direction, "The Company")
    return v


def render(text: str, v: dict[str, str]) -> str:
    return re.sub(r"\{\{(\w+)\}\}", lambda m: v.get(m.group(1)) or "[" + m.group(1).replace("_", " ") + "]", text)


def alias(text: str, aliases: dict[str, str]) -> str:
    for old, new in aliases.items():
        text = re.sub(rf"\b{re.escape(old)}\b", new, text)
    return text


# ---------------------------------------------------------------- clause bank lookup
def bank_clause_for(db: Session, category: str, agreement_type: str) -> ClauseLibrary | None:
    """The approved bank clause to use: one written for this type, else a general one, else one written for another type."""
    rows = db.scalars(select(ClauseLibrary).where(ClauseLibrary.category == category, ClauseLibrary.approval_status == "approved",
                                                  ClauseLibrary.is_latest.is_(True))).all()
    def rank(r: ClauseLibrary):
        types = r.agreement_types or []
        return (0 if agreement_type in types else 1 if not types else 2, 0 if r.source == "starter" else 1, r.title)
    return min(rows, key=rank, default=None)


def heading_for(c: ClauseLibrary) -> str:
    """A heading the system will sort back into the same category when the draft is read."""
    if categorize(c.title) == c.category:
        return c.title
    return CATEGORY_LABELS.get(c.category, c.title)


# ---------------------------------------------------------------- assemble a draft
def _bank_info(c: ClauseLibrary, agreement_type: str) -> dict:
    return {"id": str(c.id), "title": c.title, "category": c.category, "guidance": c.guidance or "", "source": c.source or "",
            "red_lines": c.red_lines or [], "targeted": agreement_type in (c.agreement_types or [])}


def assemble(db: Session, tpl: Template, raw_answers: dict, choices: dict | None = None, company: str = "the Company") -> dict:
    choices = choices or {}
    answers, errors = clean_answers(tpl, raw_answers or {})
    v = variables(tpl, answers, company)
    plan: list[tuple[Section, str, ClauseLibrary | None]] = []
    covered: set[str] = set()
    for s in tpl.sections:
        if s.bank:
            covered.add(s.bank)  # a rule that leaves a bank section out also stops it being added below
        reason = s.when(answers) if s.when else "Always in this template"
        if reason is None:
            continue
        plan.append((s, reason, bank_clause_for(db, s.bank, tpl.agreement_type) if s.bank else None))
    # clauses the bank holds for this contract type that the template does not mention
    extra = [b for b in applicable_clauses(db, tpl.agreement_type)
             if tpl.agreement_type in (b.agreement_types or []) and b.category not in covered]
    tail = next((i for i, (s, _, _) in enumerate(plan) if s.key in TAIL), len(plan))
    for b in reversed(extra):
        plan.insert(tail, (Section(f"bank_{b.category}", heading_for(b), bank=b.category),
                           f"In the clause bank for {tpl.agreement_type}", b))
        covered.add(b.category)

    sections, approvals, n = [], [], 0
    for s, reason, b in plan:
        intro = [render(alias(p, tpl.aliases), v) for p in s.intro]
        if b:
            opts = [{"key": "preferred", "label": "Preferred", "text": render(alias(b.clause_text, tpl.aliases), v),
                     "approver": None, "note": ""}]
            for i, f in enumerate(b.fallbacks or []):
                opts.append({"key": f"fallback:{i}", "label": f"Fallback {i + 1}", "text": render(alias(f["text"], tpl.aliases), v),
                             "approver": f.get("approver") or LEGAL, "note": f.get("note") or ""})
            source = "bank"
        elif s.bank or s.default:
            opts = [{"key": "standard", "label": "Standard wording", "text": render(alias(s.default, tpl.aliases), v),
                     "approver": None, "note": "The clause bank has no approved clause for this yet"}] if s.default else []
            source = "standard"
        else:
            opts, source = [], "standard"
        ch = choices.get(s.key) or {}
        pick = ch.get("option") or (opts[0]["key"] if opts else "standard")
        custom = (ch.get("text") or "").strip()
        problem, approver, text = None, None, ""
        expected = bool(b and tpl.agreement_type in (b.agreement_types or []))
        if pick == "omit":
            if s.required:
                problem = "This section is required in this template"
            elif expected:
                approver = LEGAL
                approvals.append({"approver": LEGAL, "reason": f"{s.heading}: left out, but the clause bank expects it"})
        elif pick == "custom":
            text = render(custom, v)
            if not text:
                problem = "Write the wording, or choose another option"
            else:
                hit = _red_line_hit(b.red_lines, text) if b else None
                if hit:
                    problem = f"This wording crosses a red line: {hit[0]['position']} (“{hit[1]}”)"
                approver = LEGAL
                approvals.append({"approver": LEGAL, "reason": f"{s.heading}: own wording, not from the clause bank"})
        else:
            opt = next((o for o in opts if o["key"] == pick), opts[0] if opts else None)
            pick = opt["key"] if opt else "standard"
            text = opt["text"] if opt else ""
            if opt and opt["approver"]:
                approver = opt["approver"]
                approvals.append({"approver": approver, "reason": f"{s.heading}: {opt['label'].lower()} wording"})
        number = None
        if pick != "omit":
            n += 1
            number = n
        sections.append({"key": s.key, "number": number, "heading": s.heading, "reason": reason, "source": source,
                         "required": s.required, "expected": expected,
                         "bank_clause": _bank_info(b, tpl.agreement_type) if b else None,
                         "options": opts, "choice": pick, "custom_text": custom if pick == "custom" else "",
                         "intro": intro, "text": text, "approver": approver, "problem": problem})
    for approver, why in tpl.rules(answers):
        approvals.append({"approver": approver, "reason": why})
    return {"template": template_out(tpl), "answers": _jsonable(answers), "errors": errors, "sections": sections,
            "approvals": approvals, "approvers": sorted({a["approver"] for a in approvals}),
            "variables": v, "ready": not errors and not any(s["problem"] for s in sections),
            "title_suggestion": f"{tpl.title} – {answers.get('counterparty_name') or 'new'}"}


def _jsonable(a: dict) -> dict:
    return {k: (x.isoformat() if isinstance(x, date) else x) for k, x in a.items()}


def template_out(t: Template) -> dict:
    return {"key": t.key, "title": t.title, "agreement_type": t.agreement_type, "description": t.description,
            "party_term": t.party_term,
            "fields": [{"key": f.key, "label": f.label, "kind": f.kind, "required": f.required, "help": f.help,
                        "options": f.options, "default": f.default, "placeholder": f.placeholder} for f in t.fields],
            "sections": [{"key": s.key, "heading": s.heading, "bank": s.bank, "conditional": s.when is not None} for s in t.sections]}


# ---------------------------------------------------------------- Word file
def bookmark_name(bank_clause_id: str) -> str:
    """Hidden bookmark ("_" prefix) holding the bank clause ID, so later comparisons can match clauses exactly."""
    return "_LX_" + bank_clause_id.replace("-", "")[:32]


def build_docx(tpl: Template, draft: dict, title: str) -> bytes:
    v = draft["variables"]
    b = DocxBuilder(title=title, author="Legal Document Intelligence Solution")
    b.title_para(tpl.title.upper())
    b.para(f"Draft prepared in Legal Document Intelligence Solution on {long_date(date.today())}. Not for signature until approved.")
    b.para(f"This {tpl.title} (the “Agreement”) is made on {v.get('effective_date') or '[date]'} between {v['company']} "
           f"(the “Company”) and {v.get('counterparty_name')}, {v.get('counterparty_address')} (the “{tpl.party_term}”).")
    for r in tpl.recitals:
        b.para(render(r, v))
    b.para("The parties agree as follows.")
    for s in draft["sections"]:
        if s["number"] is None:
            continue
        mark = bookmark_name(s["bank_clause"]["id"]) if s["bank_clause"] and s["choice"] != "custom" else None
        b.heading(f"{s['number']}. {s['heading']}", bookmark=mark)
        paras = s["intro"] + [p for p in s["text"].split("\n") if p.strip()]
        for i, p in enumerate(paras, 1):
            b.para(f"{s['number']}.{i} {p}")
    labels = {f.key: f.label for f in tpl.fields} | {"expiry_date": "End date", "brands_or_all": "Products"}
    b.heading("Schedule 1: Commercial details")
    rows = [[[labels.get(k, k)], [v.get(k) or "—"]] for k in tpl.schedule if k in v]
    b.table([[["Item"], ["Detail"]]] + rows)
    b.para("Signed by the parties on the dates below.")
    b.table([[[f"For {v['company']}"], [f"For {v.get('counterparty_name')}"]],
             [[f"Name and title: {v.get('company_signatory') or '________________'}"],
              [f"Name and title: {v.get('counterparty_signatory') or '________________'}"]],
             [["Signature: ________________"], ["Signature: ________________"]],
             [["Date: ________________"], ["Date: ________________"]]])
    return b.build()
