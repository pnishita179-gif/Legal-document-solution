"""Clause bank: pharma starter clauses, and the check of a contract against the bank.

Each bank clause has three tiers:
  preferred  - the Company's standard wording (clause_text)
  fallbacks  - acceptable alternatives, each with the person who must approve using it
  red lines  - positions never to accept, each with phrases that show a contract has taken it

The check is deterministic: it does not need watsonx, so results are the same every time.
"""
from __future__ import annotations

import re
import uuid
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.document_processing.clauses import CATEGORY_KEYWORDS, CATEGORY_LABELS, clause_has_category
from app.models import Agreement, AgreementVersion, ClauseLibrary, DocumentClause

APPROVERS = ["Head of Legal", "Head of Quality Assurance", "Head of Regulatory Affairs", "Compliance Officer",
             "Head of Finance", "Managing Director"]

MATCH = 0.85  # word-level similarity at which wording counts as the same

MFG = ["Contract Manufacturing Agreement", "Loan Licence Agreement", "Quality Agreement", "Supply Agreement",
       "Testing Laboratory Agreement", "Transitional Supply Agreement"]
DIST = ["C&F Agent Agreement", "Distribution Agreement", "Institutional Supply Agreement", "Tender Contract",
        "Export Distribution Agreement"]
HCP = ["HCP Consultancy Agreement", "Speaker / Advisory Board Agreement", "CME Sponsorship Agreement",
       "Market Research Agreement", "Agency Agreement"]
BRAND = ["Brand Acquisition Agreement", "Trademark Assignment"]
LICENSING = ["In-licensing Agreement", "Out-licensing Agreement", "Co-marketing Agreement"]

HoL, QA, RA, CO = "Head of Legal", "Head of Quality Assurance", "Head of Regulatory Affairs", "Compliance Officer"


def _fb(text: str, approver: str, note: str = "") -> dict:
    return {"text": text, "approver": approver, "note": note}


def _rl(position: str, *signals: str) -> dict:
    return {"position": position, "signals": list(signals)}


STARTER_CLAUSES: list[dict] = [
    {"title": "Quality and GMP compliance", "category": "quality_gmp", "agreement_types": MFG,
     "clause_text": "The Manufacturer shall manufacture, test, store and release the Products in compliance with Good Manufacturing "
                    "Practices under Schedule M of the Drugs and Cosmetics Rules, 1945, the Quality Agreement, the approved specifications "
                    "and all applicable laws. If this Agreement and the Quality Agreement conflict on a quality matter, the Quality "
                    "Agreement prevails.",
     "fallbacks": [_fb("The Manufacturer shall manufacture, test, store and release the Products in compliance with Good Manufacturing "
                       "Practices under Schedule M of the Drugs and Cosmetics Rules, 1945 and the approved specifications. The parties "
                       "shall sign a Quality Agreement within sixty (60) days of the date of this Agreement.", QA,
                       "Only when the Quality Agreement is not ready at signing.")],
     "red_lines": [_rl("GMP compliance reduced to an 'efforts' obligation, or the Manufacturer not bound by the Quality Agreement",
                       "reasonable efforts to comply with gmp", "endeavour to comply with gmp", "not bound by the quality agreement")],
     "guidance": "The Company's name is on the pack, so a quality failure at the manufacturer becomes the Company's regulatory and "
                 "reputational problem. GMP compliance must be absolute, never 'reasonable efforts', and the Quality Agreement should "
                 "win on quality matters."},

    {"title": "Product recall", "category": "recall", "agreement_types": MFG + ["C&F Agent Agreement", "Distribution Agreement"],
     "clause_text": "The Company alone shall decide whether to recall any Product. The Manufacturer shall bear all costs of any recall "
                    "caused by its failure to comply with the specifications, GMP or this Agreement, including replacement stock, "
                    "logistics, destruction and regulatory notices.",
     "fallbacks": [_fb("The Company shall decide whether to recall any Product. Recall costs shall be borne by the parties in proportion "
                       "to their responsibility for the cause of the recall, as determined by the joint investigation report.", HoL,
                       "Use when the manufacturer refuses full cost; keep the Company's right to decide.")],
     "red_lines": [_rl("Recall costs split regardless of who caused the recall",
                       "shared equally", "borne equally", "irrespective of the cause"),
                   _rl("The counterparty decides whether to recall", "manufacturer shall decide whether to recall",
                       "at the sole discretion of the manufacturer")],
     "guidance": "Recalls are expensive and public. The company that markets the product must control the decision, and the party at "
                 "fault must pay. Watch for 'shared equally' wording, which shifts the cost of the manufacturer's failures to the Company."},

    {"title": "Pharmacovigilance and adverse event reporting", "category": "pharmacovigilance",
     "agreement_types": MFG + DIST + HCP + LICENSING,
     "clause_text": "Each party shall notify the other party's pharmacovigilance contact of any adverse event, product complaint or other "
                    "safety information relating to the Products within one (1) business day of becoming aware of it for serious "
                    "adverse events, and within five (5) business days for all others. The Company, as holder of the marketing "
                    "permission, is responsible for safety reporting to the regulator.",
     "fallbacks": [_fb("Each party shall notify the other party of any serious adverse event relating to the Products within two (2) "
                       "business days of becoming aware of it, and of any other adverse event or complaint within ten (10) days.", RA)],
     "red_lines": [_rl("No duty to pass safety information to the Company",
                       "no obligation to report adverse", "shall not be required to report adverse")],
     "guidance": "Regulatory safety deadlines run from when anyone in the chain first hears of the event. Manufacturers, distributors, "
                 "agencies and HCP consultants all hear about adverse events, so every one of these contracts needs a short internal "
                 "reporting deadline."},

    {"title": "Batch release and records", "category": "batch_release", "agreement_types": MFG,
     "clause_text": "No batch shall be dispatched until the Company's quality assurance team has approved the batch manufacturing record "
                    "and the certificate of analysis for that batch. The Manufacturer shall keep batch records and control samples for at "
                    "least one (1) year after the expiry date of the batch.",
     "fallbacks": [_fb("The Manufacturer's quality head may release batches against the approved specifications, and shall send the "
                       "batch manufacturing record and certificate of analysis to the Company within two (2) business days of release.",
                       QA, "Only for products with a stable release history.")],
     "red_lines": [_rl("Batches released without a certificate of analysis",
                       "certificate of analysis shall not be required", "without a certificate of analysis")],
     "guidance": "The Company should see and approve the batch record before its product reaches the market. Release by the "
                 "manufacturer alone is acceptable only for mature products, and records must still reach the Company quickly."},

    {"title": "Change control", "category": "change_control", "agreement_types": MFG,
     "clause_text": "The Manufacturer shall not change the manufacturing site, process, equipment, source of active ingredient or "
                    "excipients, specifications or testing methods for the Products without the Company's prior written approval under "
                    "the change control procedure in the Quality Agreement.",
     "fallbacks": [_fb("The Manufacturer shall notify the Company at least thirty (30) days before any minor change, and shall obtain the "
                       "Company's prior written approval for any change to the site, process, source of active ingredient or "
                       "specifications.", QA)],
     "red_lines": [_rl("The Manufacturer may change site, process or source of materials on its own",
                       "may change the manufacturing site", "may change the source", "notify the company after the change")],
     "guidance": "Unapproved changes can make the product differ from what the regulator approved and can trigger a new approval. "
                 "Any change to the site, process or active ingredient source must be approved first."},

    {"title": "Licences and regulatory inspections", "category": "regulatory", "agreement_types": MFG + ["C&F Agent Agreement"],
     "clause_text": "The Manufacturer shall hold and maintain every licence needed to manufacture the Products, including its manufacturing "
                    "and loan licences under the Drugs and Cosmetics Act, 1940. It shall inform the Company within two (2) business "
                    "days of any regulatory inspection, notice, warning or suspension relating to the Products or the site, and shall "
                    "allow the Company to attend inspections that relate to the Products.",
     "fallbacks": [_fb("The Manufacturer shall maintain all licences needed to manufacture the Products and shall inform the Company "
                       "within five (5) business days of any regulatory notice, warning or suspension relating to the Products.", RA)],
     "red_lines": [_rl("No duty to tell the Company about regulatory action",
                       "no obligation to inform the company", "shall not be required to disclose")],
     "guidance": "A suspended licence or a failed inspection at the manufacturer stops supply. The Company needs to hear about it "
                 "within days, not at the next quarterly review."},

    {"title": "Audit rights", "category": "audit", "agreement_types": MFG + DIST,
     "clause_text": "The Company and its auditors may audit the site, batch records and quality systems on ten (10) business days' "
                    "written notice, and on forty-eight (48) hours' notice where there is a quality complaint, recall or safety concern.",
     "fallbacks": [_fb("The Company may audit the site and batch records once a year on thirty (30) days' notice, and at any time on "
                       "five (5) business days' notice where there is a quality complaint, recall or safety concern.", QA)],
     "red_lines": [_rl("No audit rights, or remote audits only", "no right to audit", "shall not be entitled to audit",
                       "remote audits only")],
     "guidance": "Audit rights are how the Company proves to the regulator that it supervises its third-party manufacturers. "
                 "Keep a short-notice right for quality and safety problems."},

    {"title": "Limitation of liability (manufacturing)", "category": "liability", "agreement_types": MFG,
     "clause_text": "The aggregate liability of the Manufacturer shall not exceed the charges paid in the twelve (12) months preceding the "
                    "claim. This limit does not apply to recall costs, breach of GMP or the Quality Agreement, product liability claims, "
                    "breach of confidentiality, infringement of intellectual property, fraud or wilful misconduct.",
     "fallbacks": [_fb("The aggregate liability of the Manufacturer shall not exceed the charges paid in the twelve (12) months preceding "
                       "the claim, except that liability for recall costs and product liability claims is capped at three (3) times "
                       "that amount, and liability for fraud or wilful misconduct is not limited.", HoL)],
     "red_lines": [_rl("Recall or product liability falls inside the ordinary cap",
                       "including recall costs", "including product liability"),
                   _rl("The Company's own liability is unlimited", "liability of the company shall be unlimited",
                       "unlimited liability of the company")],
     "guidance": "Conversion charges are small compared with the cost of a recall or a product liability claim. If those sit inside "
                 "the ordinary cap, the Company carries the manufacturer's quality risk."},

    {"title": "Indemnity for manufacturing defects", "category": "indemnification", "agreement_types": MFG,
     "clause_text": "The Manufacturer shall indemnify the Company against all losses, claims and regulatory penalties arising from any "
                    "manufacturing defect, any breach of GMP or the Quality Agreement, or any breach of this Agreement by the Manufacturer.",
     "fallbacks": [_fb("Each party shall indemnify the other against third-party claims arising from its breach of this Agreement, "
                       "negligence or wilful misconduct.", HoL, "Mutual indemnity: acceptable where the Company also supplies "
                       "materials or specifications.")],
     "red_lines": [_rl("The Company indemnifies the Manufacturer for manufacturing defects",
                       "the company shall indemnify the manufacturer")],
     "guidance": "The party that makes the product controls its quality, so it should stand behind defects. A one-way indemnity from "
                 "the Company to the manufacturer is never acceptable."},

    {"title": "Confidentiality of formulations and dossiers", "category": "confidentiality", "agreement_types": MFG + LICENSING + BRAND,
     "clause_text": "Each party shall keep confidential all formulations, technical know-how, specifications, dossiers, regulatory filings "
                    "and commercial terms received from the other party, use them only for this Agreement, and protect them during the "
                    "term and for seven (7) years after it. Formulations and manufacturing processes remain confidential for as long as "
                    "they remain trade secrets.",
     "fallbacks": [_fb("Each party shall keep confidential all formulations, specifications and commercial terms received from the "
                       "other party, use them only for this Agreement, and protect them during the term and for five (5) years after it.",
                       HoL)],
     "red_lines": [_rl("The counterparty may reuse the Company's formulations or know-how",
                       "may use the formulation", "free to use any know-how", "residuals")],
     "guidance": "Formulations and dossiers are among the Company's most valuable assets. Watch for 'residuals' clauses, which let "
                 "the other side reuse anything its staff remember."},

    {"title": "Personal data (DPDP Act)", "category": "data_protection",
     "agreement_types": HCP + ["IT / Software Agreement", "Service Agreement"],
     "clause_text": "The Service Provider shall process personal data, including data about healthcare professionals and patients, only on "
                    "the Company's written instructions and in compliance with the Digital Personal Data Protection Act, 2023. It shall "
                    "protect the data with reasonable security safeguards, keep it in India unless the Company agrees otherwise in "
                    "writing, and notify the Company of any personal data breach within twenty-four (24) hours.",
     "fallbacks": [_fb("The Service Provider shall process personal data only on the Company's written instructions and in compliance "
                       "with the Digital Personal Data Protection Act, 2023, and shall notify the Company of any personal data breach "
                       "within seventy-two (72) hours. Data may be stored outside India with the Company's prior written consent.",
                       HoL)],
     "red_lines": [_rl("The provider may use or sell the data for itself", "sell the personal data",
                       "use the data for its own purposes")],
     "guidance": "HCP and patient data collected for marketing or research is personal data under the DPDP Act, and the Company remains "
                 "responsible for it. The breach notice must be short enough for the Company to meet its own reporting duty."},

    {"title": "Anti-bribery and UCPMP compliance", "category": "anti_bribery", "agreement_types": HCP + DIST,
     "clause_text": "The Service Provider shall comply with the Prevention of Corruption Act, 1988 and the Uniform Code for Pharmaceutical "
                    "Marketing Practices, 2024. No payment, gift, travel or hospitality under this Agreement shall be offered to any "
                    "healthcare professional or their family as an inducement to prescribe or recommend any product. The Company may "
                    "terminate this Agreement immediately for breach of this clause.",
     "fallbacks": [_fb("The Service Provider shall comply with the Company's anti-bribery and marketing practices policy, as updated "
                       "from time to time. The Company may terminate this Agreement for a breach of this clause that is not remedied "
                       "within fifteen (15) days.", CO, "Remedy period only for minor, non-HCP breaches.")],
     "red_lines": [_rl("Payments or benefits linked to prescriptions", "linked to prescriptions",
                       "based on the number of prescriptions", "prescription volume")],
     "guidance": "Marketing and distribution contracts are where UCPMP risk sits. Any benefit to a healthcare professional must be "
                 "clearly unrelated to prescribing, and the Company must be able to exit at once on a breach."},

    {"title": "HCP fees at fair market value", "category": "payment", "agreement_types": HCP,
     "clause_text": "The Company shall pay the Consultant the fees in Schedule 1, which reflect fair market value for the services actually "
                    "performed, against a written report or other evidence of the services. Fees shall not depend on the volume or "
                    "value of any prescriptions or purchases.",
     "fallbacks": [],
     "red_lines": [_rl("Fees tied to prescriptions, or paid in full before any service", "volume of prescriptions",
                       "prescriptions generated", "entire fee in advance")],
     "guidance": "Payments to healthcare professionals must be for real services at fair market value, with evidence that the work was "
                 "done. There is no fallback: anything else goes to the Compliance Officer."},

    {"title": "Assignment of brand and trademarks", "category": "intellectual_property", "agreement_types": BRAND,
     "clause_text": "The Seller assigns to the Company, with effect from Closing, all rights, title and interest in the Trademarks, together "
                    "with the goodwill, product dossiers, artwork and marketing materials for the Products. The Seller shall sign every "
                    "document needed to record the assignment with the Trade Marks Registry and to transfer, or support new, licences "
                    "and product permissions in the Company's name.",
     "fallbacks": [_fb("The Seller may continue to sell existing stock under the Trademarks for up to six (6) months after Closing, under "
                       "a limited, non-transferable licence from the Company.", HoL, "Transition period only; time-limited.")],
     "red_lines": [_rl("The Seller keeps the right to use the brand", "seller retains the right to use",
                       "seller may continue to use the trademarks")],
     "guidance": "In a brand acquisition the value is the brand plus everything needed to keep selling it: dossiers, artwork, and "
                 "help moving licences and permissions to the Company. Any open-ended right for the seller to keep using the brand "
                 "undermines the deal."},

    {"title": "Termination (manufacturing and supply)", "category": "termination", "agreement_types": MFG + DIST,
     "clause_text": "The Company may terminate this Agreement on ninety (90) days' written notice, and immediately by written notice if the "
                    "other party loses any licence needed to perform this Agreement, a batch is declared not of standard quality, or "
                    "the other party commits a material breach that is not remedied within thirty (30) days.",
     "fallbacks": [_fb("Either party may terminate this Agreement on one hundred and eighty (180) days' written notice. The Company may "
                       "terminate immediately if the other party loses any licence needed to perform this Agreement.", HoL)],
     "red_lines": [_rl("The Company cannot leave a failing supplier", "company shall have no right to terminate",
                       "may not terminate this agreement for convenience")],
     "guidance": "The Company must be able to exit quickly if the other party loses its licence or supplies substandard product, "
                 "because continuing would put patients and the Company's licences at risk."},

    {"title": "Governing law and arbitration", "category": "governing_law", "agreement_types": [],
     "clause_text": "This Agreement shall be governed by the laws of India. Any dispute shall be resolved by arbitration by a sole "
                    "arbitrator under the Arbitration and Conciliation Act, 1996, seated in Ahmedabad and conducted in English.",
     "fallbacks": [_fb("This Agreement shall be governed by the laws of India. Any dispute shall be resolved by arbitration under the "
                       "Arbitration and Conciliation Act, 1996, seated in Mumbai.", HoL),
                   _fb("This Agreement shall be governed by the laws of India. Any dispute shall be resolved by arbitration "
                       "administered by the Singapore International Arbitration Centre, seated in Singapore.", HoL,
                       "Export agreements with foreign parties only.")],
     "red_lines": [_rl("Foreign law governs the agreement", "laws of england", "laws of the state of new york",
                       "governed by the laws of singapore")],
     "guidance": "Indian law with an Ahmedabad seat keeps disputes close to the Company's head office. A foreign seat is acceptable "
                 "only for export agreements; foreign governing law is not."},
]


def seed_starter_clauses(db: Session) -> int:
    """Add the pharma starter clauses once. They are approved so they work at once, and marked 'starter' so Legal knows to review them."""
    if db.scalar(select(ClauseLibrary.id).where(ClauseLibrary.source == "starter").limit(1)):
        return 0
    for c in STARTER_CLAUSES:
        db.add(ClauseLibrary(**c, alternative_wording=[f["text"] for f in c["fallbacks"]], risk_category=c["category"],
                             approval_status="approved", source="starter"))
    return len(STARTER_CLAUSES)


# ---------------------------------------------------------------- check a contract against the bank
def _words(t: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (t or "").lower())


def similarity(bank_text: str, contract_text: str) -> tuple[float, bool]:
    """How closely the contract follows the bank wording (0..1), and whether the contract adds a lot of extra wording.
    Counts both the overall match and how much of the bank wording appears in the contract in runs of 3+ words,
    so a contract clause that contains our wording plus a sub-clause of its own still matches."""
    a, b = _words(bank_text), _words(contract_text)
    if not a or not b:
        return 0.0, False
    sm = SequenceMatcher(None, a, b, autojunk=False)
    covered = sum(m.size for m in sm.get_matching_blocks() if m.size >= 3) / len(a)
    score = max(sm.ratio(), covered)
    return round(score, 3), len(b) > 1.4 * len(a) and covered >= MATCH


def _red_line_hit(rows: list[dict], text: str) -> tuple[dict, str] | None:
    low = " ".join(_words(text))
    for r in rows or []:
        for s in r.get("signals") or []:
            sig = " ".join(_words(s))
            if sig and re.search(rf"\b{re.escape(sig)}\b", low):
                return r, s
    return None


def applicable_clauses(db: Session, agreement_type: str | None) -> list[ClauseLibrary]:
    """Approved bank clauses that apply to this document type. Where a category has clauses written for this type,
    the general-purpose clauses in the same category are left out."""
    rows = db.scalars(select(ClauseLibrary).where(ClauseLibrary.approval_status == "approved", ClauseLibrary.is_latest.is_(True))
                      .order_by(ClauseLibrary.category, ClauseLibrary.title)).all()
    targeted = [r for r in rows if agreement_type and agreement_type in (r.agreement_types or [])]
    cats = {r.category for r in targeted}
    general = [r for r in rows if not r.agreement_types and r.category not in cats]
    return targeted + general


def _candidates(clauses: list[DocumentClause], category: str) -> tuple[list[DocumentClause], bool]:
    """Contract clauses that deal with this category: by category first, else by keywords inside another clause."""
    direct = [c for c in clauses if clause_has_category(c.category, c.title, category)]
    if direct:
        return direct, False
    # only specific phrases count here; a broad word such as "regulatory" or "quality" inside another clause is not enough
    kws = [k for k in CATEGORY_KEYWORDS.get(category, []) if " " in k or k in SPECIFIC_WORDS]
    if not kws:
        return [], True
    inside = [c for c in clauses if c.category not in ("preamble", "definitions")
              and any(re.search(rf"\b{re.escape(k)}", f"{c.title} {c.text}".lower()) for k in kws)]
    return inside, True


SPECIFIC_WORDS = {"pharmacovigilance", "cdsco", "gmp", "ucpmp", "recall", "bribery"}

ORDER = {"red_line": 0, "missing": 1, "different": 2, "fallback": 3, "preferred": 4}


def _judge(bank: ClauseLibrary, cl: DocumentClause) -> dict:
    hit = _red_line_hit(bank.red_lines, cl.text)
    pref, extra = similarity(bank.clause_text, cl.text)
    out = {"contract_clause": {"id": str(cl.id), "clause_ref": cl.clause_ref, "title": cl.title, "text": cl.text,
                               "paragraph_ids": cl.paragraph_ids or []},
           "similarity": pref, "extra_wording": extra, "fallback": None, "red_line": None}
    if hit:
        return {**out, "status": "red_line", "red_line": {"position": hit[0]["position"], "signal": hit[1]}}
    if pref >= MATCH:
        return {**out, "status": "preferred"}
    best = max(((similarity(f["text"], cl.text), f) for f in bank.fallbacks or []), key=lambda x: x[0][0], default=None)
    if best and best[0][0] >= MATCH:
        return {**out, "status": "fallback", "similarity": best[0][0], "extra_wording": best[0][1], "fallback": best[1]}
    return {**out, "status": "different"}


def check_bank_clause(b: ClauseLibrary, clauses: list[DocumentClause]) -> dict | None:
    """How the contract's clauses compare with one playbook clause; None when the contract has no such clause and none is expected."""
    cands, inside = _candidates(clauses, b.category)
    head = {"bank_clause": {"id": str(b.id), "title": b.title, "category": b.category,
                            "category_label": CATEGORY_LABELS.get(b.category, b.category), "preferred": b.clause_text,
                            "fallbacks": b.fallbacks or [], "red_lines": b.red_lines or [], "guidance": b.guidance or "",
                            "source": b.source or "", "targeted": bool(b.agreement_types)}}
    if not cands:
        if b.agreement_types:  # only clauses written for this type are expected to be there
            return {**head, "status": "missing", "contract_clause": None, "similarity": 0.0, "extra_wording": False,
                    "fallback": None, "red_line": None, "found_inside": False}
        return None
    res = sorted((_judge(b, c) for c in cands), key=lambda r: (ORDER[r["status"]], -r["similarity"]))
    # a red line anywhere wins; otherwise the clause that follows our wording most closely
    pick = res[0] if res[0]["status"] == "red_line" else max(res, key=lambda r: (ORDER[r["status"]], r["similarity"]))
    return {**head, **pick, "found_inside": inside}


def check_version(db: Session, ag: Agreement, version: AgreementVersion) -> dict:
    base = {"agreement_id": str(ag.id), "version_id": str(version.id), "version_number": version.version_number,
            "agreement_type": ag.agreement_type, "items": [], "summary": {k: 0 for k in ORDER}}
    if version.processing_status != "completed":
        return {**base, "state": "processing"}
    clauses = db.scalars(select(DocumentClause).where(DocumentClause.version_id == version.id).order_by(DocumentClause.order_index)).all()
    bank = applicable_clauses(db, ag.agreement_type)
    if not bank:
        return {**base, "state": "no_bank_clauses"}
    items = [i for i in (check_bank_clause(b, clauses) for b in bank) if i]
    items.sort(key=lambda i: (ORDER[i["status"]], i["bank_clause"]["category_label"]))
    summary = {k: sum(1 for i in items if i["status"] == k) for k in ORDER}
    approvers = sorted({i["fallback"]["approver"] for i in items if i["status"] == "fallback" and i["fallback"].get("approver")})
    return {**base, "state": "done", "items": items, "summary": summary, "approvals_needed": approvers}


def check_agreement(db: Session, ag: Agreement, version_id: uuid.UUID | None = None) -> dict:
    vid = version_id or ag.current_version_id
    version = db.get(AgreementVersion, vid) if vid else None
    if not version or version.agreement_id != ag.id:
        return {"agreement_id": str(ag.id), "state": "no_version", "items": [], "summary": {k: 0 for k in ORDER}}
    return check_version(db, ag, version)
