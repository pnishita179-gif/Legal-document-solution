"""Seed configuration + clearly labelled fictional demo data. Run: python -m app.seed  (idempotent)."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import (Agreement, AgreementTemplate, Brand, ChecklistItem, ClauseLibrary, Department, KnowledgeDocument, Permission,
                        ReviewAssignment, ReviewChecklist, RiskFinding, RiskRule, Role, TemplateVersion, User, UserRole, Workflow,
                        WorkflowStep)
from app.security.auth import hash_password
from app.security.permissions import LEGAL_ONLY, OTHER_REVIEWERS, PERMISSIONS, ROLE_DESCRIPTIONS, ROLE_PERMISSIONS
from app.utils import sample_docs

log = logging.getLogger(__name__)
DEMO_PASSWORD = "Lexora@Demo2026"

DEPARTMENTS = [("Legal", "LEG"), ("Finance", "FIN"), ("Procurement", "PRO"), ("Supply Chain", "SCM"), ("Management", "MGT"),
               ("Information Technology", "IT"), ("Research & Development", "RND"), ("Compliance", "CMP")]
USERS = [
    ("admin@lexora.demo", "Neha Kapoor", "Super Admin", "Information Technology", "System Administrator"),
    ("legal.admin@lexora.demo", "Kavita Rao", "Legal Admin", "Legal", "Head of Legal Operations"),
    ("arjun.mehta@lexora.demo", "Arjun Mehta", "Legal Reviewer", "Legal", "Senior Legal Counsel"),
    ("priya.sharma@lexora.demo", "Priya Sharma", "Finance Reviewer", "Finance", "Finance Controller"),
    ("rahul.verma@lexora.demo", "Rahul Verma", "Procurement Reviewer", "Procurement", "Procurement Manager"),
    ("sanjay.iyer@lexora.demo", "Sanjay Iyer", "Management Approver", "Management", "Chief Operating Officer"),
    ("meera.joshi@lexora.demo", "Meera Joshi", "Department User", "Supply Chain", "Supply Chain Executive"),
]

# Brands publicly reported as Corona Remedies' (BioSpectrum, 17 Jul 2025; ICICI Direct IPO review, Dec 2025).
# Molecules are left blank on purpose: legal fills them in or imports the full brand master list as CSV.
BRANDS_START = [
    ("Noklot", "Cardio-diabetes", "Acquired from Bayer, Jul 2025"),
    ("Fostine", "Women's healthcare", "Acquired from Bayer, Jul 2025"),
    ("Luprofact", "Women's healthcare", "Acquired from Bayer, Jul 2025"),
    ("Menodac", "Women's healthcare", "Acquired from Bayer, Jul 2025"),
    ("Ovidac", "Women's healthcare", "Acquired from Bayer, Jul 2025"),
    ("Spye", "Women's healthcare", "Acquired from Bayer, Jul 2025"),
    ("Vageston", "Women's healthcare", "Acquired from Bayer, Jul 2025"),
    ("Myoril", None, "Acquired from Sanofi"),
    ("Obimet", None, "Acquired from Abbott, 2018"),
    ("Thyrocab", None, "Acquired from Abbott, 2018"),
    ("Dilo-BM", None, "Acquired from GSK"),
    ("Dilo-DX", None, "Acquired from GSK"),
    ("Stelbid", None, "Acquired from GSK"),
    ("Vitneurin", None, "Acquired from GSK"),
]

RISK_RULES = [
    dict(code="LIAB_UNLIMITED", title="Unlimited liability", category="liability", severity="High", weight=30,
         condition_type="pattern_present",
         config={"categories": ["liability", "indemnification", "other", "general"],
                 "patterns": [r"\bunlimited\b", r"without (?:any )?limit(?:ation)?", r"of any kind whatsoever", r"no limitation (?:on|of) liability"]},
         description="The clause exposes the company to liability without a monetary cap.",
         business_impact="Uncapped financial exposure for losses that may far exceed the contract value.",
         policy_reference="Contract Review Policy §4.1 — liability must be capped at 12 months' fees",
         recommended_action="Introduce an aggregate liability cap linked to fees paid in the preceding 12 months.",
         suggested_clause_category="liability"),
    dict(code="LIAB_NO_CAP", title="Liability clause without a cap", category="liability", severity="Medium", weight=15,
         condition_type="clause_lacks_terms",
         config={"categories": ["liability"], "required_patterns": [r"shall not exceed", r"\bcap", r"limited to", r"maximum aggregate"],
                 "reason": "No cap or ceiling wording was found in the liability clause"},
         description="A liability clause exists but does not limit the amount recoverable.",
         business_impact="Exposure is not bounded even if liability is restricted to certain loss types.",
         policy_reference="Contract Review Policy §4.1", recommended_action="Add a monetary or fee-based cap.",
         suggested_clause_category="liability"),
    dict(code="LIAB_MISSING", title="Missing limitation of liability", category="liability", severity="High", weight=25,
         condition_type="clause_missing", config={"category": "liability", "keywords": ["liable", "liability"]},
         applies_to=["Vendor Agreement", "Service Agreement", "Logistics Agreement", "Procurement Agreement"],
         description="The agreement does not limit liability.", business_impact="Default legal position may expose the company to uncapped claims.",
         policy_reference="Contract Review Policy §4.1", recommended_action="Insert the approved limitation of liability clause.",
         suggested_clause_category="liability"),
    dict(code="INDEMNITY_ONE_SIDED", title="One-sided indemnity by the company", category="indemnification", severity="High", weight=20,
         condition_type="pattern_present",
         config={"categories": ["indemnification"], "patterns": [r"(?:the )?company shall indemnif(?:y|ies)(?![^.]*each party)"]},
         description="The company indemnifies the counterparty without a reciprocal obligation.",
         business_impact="The company bears third-party claims caused by the counterparty.",
         policy_reference="Contract Review Policy §4.3 — indemnities must be mutual or vendor-given",
         recommended_action="Make the indemnity mutual and limit it to third-party claims arising from breach.",
         suggested_clause_category="indemnification"),
    dict(code="PENALTY_EXCESSIVE", title="Excessive penalty", category="penalties", severity="High", weight=20,
         condition_type="pattern_present",
         config={"patterns": [r"penalty of \d{1,3}(?:\.\d+)?\s?%\s?per (?:week|day)", r"penalty[^.]{0,60}\b(?:[2-9]\d|\d{3})\s?%"]},
         description="The penalty rate is disproportionate.", business_impact="Late payment could rapidly multiply the amount payable.",
         policy_reference="Finance Policy FP-07 — late payment interest capped at 1.5% per month",
         recommended_action="Replace the penalty with interest not exceeding 1.5% per month on undisputed overdue amounts.",
         suggested_clause_category="payment"),
    dict(code="PAYMENT_NON_STANDARD", title="Payment period deviates from the 30-day standard", category="payment", severity="Medium", weight=12,
         condition_type="numeric_threshold", config={"categories": ["payment"], "signal": "payment_days", "op": "!=", "value": 30},
         applies_to=["Vendor Agreement", "Service Agreement", "Logistics Agreement", "Procurement Agreement"],
         description="Payment terms differ from the approved template.", business_impact="Non-standard working-capital commitment requiring finance approval.",
         policy_reference="Treasury Policy TP-02 — standard vendor payment period is 30 days",
         recommended_action="Align payment to 30 days or obtain Finance approval for the deviation.", suggested_clause_category="payment"),
    dict(code="TERMINATION_MISSING", title="Missing termination provisions", category="termination", severity="High", weight=20,
         condition_type="clause_missing", config={"category": "termination", "keywords": ["terminate", "termination"], "flag_if_only_mentioned": False},
         description="No right to terminate was found.", business_impact="The company may be locked into the agreement for its full term.",
         policy_reference="Contract Review Policy §5.2", recommended_action="Add termination for convenience and for material breach.",
         suggested_clause_category="termination"),
    dict(code="TERMINATION_ONE_SIDED", title="One-sided termination right", category="termination", severity="Medium", weight=10,
         condition_type="pattern_present",
         config={"categories": ["termination"], "patterns": [r"company may terminate only", r"only the (?:supplier|vendor) may terminate"]},
         description="Termination rights favour the counterparty.", business_impact="The company cannot exit on equal terms.",
         policy_reference="Contract Review Policy §5.2", recommended_action="Provide mutual termination rights.",
         suggested_clause_category="termination"),
    dict(code="CONFIDENTIALITY_MISSING", title="Missing confidentiality provisions", category="confidentiality", severity="High", weight=18,
         condition_type="clause_missing", config={"category": "confidentiality", "keywords": ["confidential"], "flag_if_only_mentioned": False},
         description="No confidentiality obligation was found.", business_impact="Formulation, pricing and patient data could be disclosed without remedy.",
         policy_reference="Information Security Policy IS-03", recommended_action="Insert the approved mutual confidentiality clause.",
         suggested_clause_category="confidentiality"),
    dict(code="DATA_PROTECTION_MISSING", title="Inadequate data protection", category="data_protection", severity="Medium", weight=12,
         condition_type="clause_missing", config={"category": "data_protection", "keywords": ["personal data", "data protection", "privacy"],
                                                  "flag_if_only_mentioned": False},
         applies_to=["Vendor Agreement", "Service Agreement", "Logistics Agreement"],
         description="No data protection clause was found.", business_impact="Non-compliance with the DPDP Act, 2023 if personal data is processed.",
         policy_reference="Data Protection Policy DP-01", recommended_action="Add the approved DPDP-compliant data protection clause.",
         suggested_clause_category="data_protection"),
    dict(code="JURISDICTION_FOREIGN", title="Unfavourable jurisdiction", category="governing_law", severity="Medium", weight=12,
         condition_type="pattern_present",
         config={"categories": ["governing_law", "dispute_resolution"], "patterns": [r"\b(?:singapore|london|new york|dubai|hong kong|england|delaware)\b"]},
         description="Disputes are subject to a foreign forum.", business_impact="Higher cost and complexity of enforcement for the company.",
         policy_reference="Contract Review Policy §6.1 — Indian law, arbitration seated in Ahmedabad or Mumbai",
         recommended_action="Change governing law to India with arbitration seated in Ahmedabad.", suggested_clause_category="governing_law"),
    dict(code="AUTO_RENEWAL", title="Automatic renewal", category="term_renewal", severity="Medium", weight=10,
         condition_type="pattern_present",
         config={"patterns": [r"automatic(?:ally)? renew", r"auto[- ]renew", r"deemed (?:to be )?renewed"]},
         description="The agreement renews automatically.", business_impact="The company may be bound for another term if the notice window is missed.",
         policy_reference="Contract Review Policy §5.4", recommended_action="Require mutual written agreement to renew, or calendar the non-renewal notice deadline.",
         suggested_clause_category="term_renewal"),
    dict(code="RESPONSIBILITIES_UNCLEAR", title="Unclear responsibilities", category="delivery", severity="Low", weight=6,
         condition_type="pattern_present",
         config={"categories": ["delivery", "scope"], "patterns": [r"as agreed between the parties from time to time", r"as may be mutually agreed", r"reasonable efforts"]},
         description="Obligations are left to future agreement.", business_impact="Service failures may be hard to enforce.",
         policy_reference="Procurement Policy PR-04 — delivery obligations must state location, lead time and risk transfer",
         recommended_action="Specify delivery location, lead times, service levels and risk transfer.", suggested_clause_category="delivery"),
    dict(code="FORCE_MAJEURE_MISSING", title="Missing force majeure", category="force_majeure", severity="Low", weight=5,
         condition_type="clause_missing", config={"category": "force_majeure", "keywords": ["force majeure"]},
         applies_to=["Vendor Agreement", "Service Agreement", "Logistics Agreement", "Procurement Agreement", "Distribution Agreement"],
         description="No force majeure clause.", business_impact="Unclear allocation of risk for events beyond control.",
         policy_reference="Contract Review Policy §7", recommended_action="Insert the approved force majeure clause.",
         suggested_clause_category="force_majeure"),
]

CHECKLIST_VENDOR = [("payment", "Payment terms", True, []), ("termination", "Termination clause", True, [r"notice"]),
                    ("confidentiality", "Confidentiality clause", True, []),
                    ("liability", "Liability limitation", True, [r"shall not exceed|cap|limited to"]),
                    ("indemnification", "Indemnification", True, []), ("dispute_resolution", "Dispute resolution", True, []),
                    ("governing_law", "Governing law", True, []), ("force_majeure", "Force majeure", False, []),
                    ("data_protection", "Data protection", True, [r"personal data"]),
                    ("delivery", "Delivery responsibilities", False, [r"within|lead time|location"])]
CHECKLIST_NDA = [("confidentiality", "Confidentiality obligations", True, []), ("term_renewal", "Term of confidentiality", True, []),
                 ("termination", "Termination", False, []), ("governing_law", "Governing law", True, []),
                 ("data_protection", "Data protection", False, [])]

CLAUSES = [
    ("Mutual limitation of liability", "liability", "The aggregate liability of each party under this Agreement shall not exceed the total fees paid or "
     "payable in the twelve (12) months preceding the claim, except for breach of confidentiality, fraud or wilful misconduct.",
     ["Neither party shall be liable for indirect or consequential losses."]),
    ("Standard payment terms (30 days)", "payment", "The Company shall pay all undisputed invoices within thirty (30) days of receipt of a valid "
     "invoice. Interest on undisputed overdue amounts shall not exceed 1.5% per month.", []),
    ("Mutual confidentiality", "confidentiality", "Each party shall keep confidential all information received from the other party, use it only for the "
     "purposes of this Agreement and not disclose it to any third party without prior written consent, during the term and for five (5) years thereafter.", []),
    ("Termination for convenience and breach", "termination", "Either party may terminate this Agreement by giving sixty (60) days' written notice, or "
     "immediately by written notice if the other party commits a material breach that is not remedied within thirty (30) days.", []),
    ("Mutual indemnity", "indemnification", "Each party shall indemnify the other party against third-party claims arising from its breach of this "
     "Agreement, negligence or wilful misconduct.", []),
    ("DPDP Act data protection", "data_protection", "Each party shall process personal data in accordance with the Digital Personal Data Protection Act, "
     "2023, implement reasonable security safeguards and notify the other party of any personal data breach within 72 hours.", []),
    ("Indian governing law and Ahmedabad arbitration", "governing_law", "This Agreement shall be governed by the laws of India. Disputes shall be resolved "
     "by arbitration under the Arbitration and Conciliation Act, 1996, seated in Ahmedabad.", []),
    ("Force majeure", "force_majeure", "Neither party shall be liable for delay caused by events beyond its reasonable control, provided it notifies the "
     "other party promptly and uses reasonable efforts to mitigate.", []),
    ("Delivery obligations", "delivery", "The Vendor shall deliver to the location specified in each purchase order within the agreed lead time and shall "
     "bear risk until delivery is accepted in writing by the Company.", []),
    ("Mutual renewal", "term_renewal", "This Agreement may be renewed for a further term only by mutual written agreement of the parties executed before expiry.", []),
]

KNOWLEDGE = [
    ("Contract Review Policy", "policy", "legal",
     "1. Purpose\nThis policy governs review of commercial agreements at the Company.\n"
     "4. Liability and Indemnity\n4.1 Liability must be capped at the fees paid in the preceding twelve (12) months, except for fraud, wilful misconduct "
     "and breach of confidentiality. Unlimited liability requires General Counsel approval.\n4.3 Indemnities must be mutual or given by the vendor.\n"
     "5. Term and Termination\n5.2 Every agreement must allow the Company to terminate for convenience on no more than ninety (90) days' notice and for "
     "material breach.\n5.4 Automatic renewal is discouraged; where accepted, the non-renewal notice deadline must be calendared.\n"
     "6. Governing Law\n6.1 Agreements must be governed by Indian law with arbitration seated in Ahmedabad or Mumbai."),
    ("Treasury Policy — Vendor Payments", "policy", "all",
     "1. Payment Period\nThe standard payment period for vendor invoices is thirty (30) days from receipt of a valid invoice. Any longer or shorter period "
     "requires Finance Controller approval.\n2. Late Payment\nLate payment interest must not exceed 1.5% per month on undisputed amounts. Penalties "
     "expressed per week or per day are not acceptable."),
    ("Data Protection Policy", "policy", "all",
     "1. Scope\nApplies to all agreements under which personal data of patients, employees or healthcare professionals is processed.\n"
     "2. Requirements\nVendors must comply with the Digital Personal Data Protection Act, 2023, notify breaches within 72 hours and process personal data "
     "only on documented instructions."),
    ("Procurement Guideline — Delivery Obligations", "guideline", "all",
     "1. Delivery\nDelivery clauses must specify the delivery location, lead time, service levels, acceptance procedure and point of risk transfer. "
     "Wording such as 'as agreed between the parties from time to time' is not acceptable."),
]


def _get_or_create(db, model, defaults=None, **kw):
    obj = db.scalar(select(model).filter_by(**kw))
    if obj:
        return obj, False
    obj = model(**kw, **(defaults or {}))
    db.add(obj)
    db.flush()
    return obj, True


DEFAULT_WORKFLOW_DESCRIPTION = ("Legal review with parallel finance and procurement review; Finance and the business owner sign off, "
                                "then the Legal Head gives the final approval")
DEFAULT_WORKFLOW_RULES = {"block_on_open_high_risks": True, "block_on_unresolved_mandatory_comments": True}


def _default_workflow_steps() -> list[WorkflowStep]:
    return [WorkflowStep(order_index=1, name="Legal review", step_type="review", role_required="Legal Reviewer", sla_days=5),
            WorkflowStep(order_index=2, name="Finance review", step_type="review", role_required="Finance Reviewer", parallel_group=1, sla_days=3),
            WorkflowStep(order_index=2, name="Procurement review", step_type="review", role_required="Procurement Reviewer", parallel_group=1, sla_days=3),
            WorkflowStep(order_index=3, name="Finance sign-off", step_type="approval", role_required="Finance Reviewer", parallel_group=2, sla_days=2),
            WorkflowStep(order_index=3, name="Business owner sign-off", step_type="approval", role_required="Department User", parallel_group=2, sla_days=2),
            WorkflowStep(order_index=4, name="Legal Head final approval", step_type="approval", role_required="Legal Admin", sla_days=2)]


def _upgrade_default_workflow(db: Session) -> None:
    """Replace the old "management approval" step with the SOW's chain (once; later admin edits are kept)."""
    for w in db.scalars(select(Workflow)).all():
        if "require_management_approval_above_score" in (w.rules or {}):
            w.rules = {k: v for k, v in w.rules.items() if k != "require_management_approval_above_score"}
        if w.is_default and any(st.step_type == "approval" and st.role_required == "Management Approver" for st in w.steps):
            w.steps = _default_workflow_steps()
            w.description = DEFAULT_WORKFLOW_DESCRIPTION


def _remove_legal_only_permissions(db: Session) -> None:
    """SOW: only the Legal team moves the review stage and decides on AI findings. Bring older databases in line."""
    for role in db.scalars(select(Role).where(Role.name.in_(OTHER_REVIEWERS))).all():
        role.permissions = [p for p in role.permissions if p.code not in LEGAL_ONLY]


def seed_config(db: Session) -> None:
    perms = {}
    for code, desc in PERMISSIONS.items():
        perms[code], _ = _get_or_create(db, Permission, {"description": desc}, code=code)
    for name, codes in ROLE_PERMISSIONS.items():
        role, created = _get_or_create(db, Role, {"description": ROLE_DESCRIPTIONS[name]}, name=name)
        if created or name == "Super Admin":
            role.permissions = [perms[c] for c in sorted(codes)]
        role.description = ROLE_DESCRIPTIONS[name]
    depts = {}
    for name, code in DEPARTMENTS:
        depts[name], _ = _get_or_create(db, Department, name=name, code=code)
    for r in RISK_RULES:
        if not db.scalar(select(RiskRule).where(RiskRule.code == r["code"])):
            db.add(RiskRule(**r))
    for atype, items in (("Vendor Agreement", CHECKLIST_VENDOR), ("Service Agreement", CHECKLIST_VENDOR),
                         ("Logistics Agreement", CHECKLIST_VENDOR), ("Distribution Agreement", CHECKLIST_VENDOR),
                         ("Procurement Agreement", CHECKLIST_VENDOR), ("NDA", CHECKLIST_NDA), ("Default", CHECKLIST_VENDOR[:7])):
        if not db.scalar(select(ReviewChecklist).where(ReviewChecklist.agreement_type == atype)):
            db.add(ReviewChecklist(name=f"{atype} checklist", agreement_type=atype,
                                   items=[ChecklistItem(clause_category=c, title=t, is_mandatory=m, required_terms=terms, order_index=i)
                                          for i, (c, t, m, terms) in enumerate(items)]))
    if not db.scalar(select(Brand.id).limit(1)):  # start list only; legal adds the rest (or imports a CSV) in Library → Brands
        for name, area, source in BRANDS_START:
            db.add(Brand(name=name, therapy_area=area, source=source))
    from app.services.clause_bank import seed_starter_clauses
    seed_starter_clauses(db)  # pharma starter clauses for the clause bank, added once
    if not db.scalar(select(Workflow).where(Workflow.is_default.is_(True))):
        db.add(Workflow(name="Standard legal review", is_default=True, description=DEFAULT_WORKFLOW_DESCRIPTION,
                        rules=dict(DEFAULT_WORKFLOW_RULES), steps=_default_workflow_steps()))
    else:
        _upgrade_default_workflow(db)
    # SOW: management monitors; it no longer approves. Bring older databases in line.
    mgmt = db.scalar(select(Role).where(Role.name == "Management Approver"))
    if mgmt:
        mgmt.permissions = [perms[c] for c in sorted(ROLE_PERMISSIONS["Management Approver"])]
    _remove_legal_only_permissions(db)
    db.commit()


def seed_demo(db: Session) -> None:
    from app.services.knowledge import index_knowledge_document, sync_clause_library
    from app.services.processing import create_upload, process_version, store_file
    from app.services.resolutions import override
    from app.workflows.engine import assign_reviewer, transition
    from app.document_processing.ooxml import parse_docx
    from app.document_processing.clauses import segment_clauses

    if db.scalar(select(User).where(User.email == "admin@lexora.demo")):
        log.info("Demo data already present")
        return
    depts = {d.name: d for d in db.scalars(select(Department)).all()}
    roles = {r.name: r for r in db.scalars(select(Role)).all()}
    users = {}
    pw = hash_password(DEMO_PASSWORD)
    for email, name, role, dept, title in USERS:
        u = User(email=email, full_name=name, hashed_password=pw, department_id=depts[dept].id, job_title=title, is_demo=True)
        u.user_roles = [UserRole(role_id=roles[role].id, role=roles[role])]
        db.add(u)
        users[name] = u
    db.flush()
    admin, kavita, arjun, priya, rahul, sanjay, meera = (users[n] for n in ["Neha Kapoor", "Kavita Rao", "Arjun Mehta", "Priya Sharma",
                                                                             "Rahul Verma", "Sanjay Iyer", "Meera Joshi"])
    for i, (title, cat, text, alts) in enumerate(CLAUSES):
        db.add(ClauseLibrary(title=title, category=cat, clause_text=text, alternative_wording=alts, approval_status="approved",
                             fallbacks=[{"text": a, "approver": "Head of Legal", "note": ""} for a in alts], red_lines=[],
                             approved_by=kavita.id, approved_at=datetime.now(timezone.utc), effective_date=date(2026, 1, 1),
                             risk_category=cat, created_by=kavita.id, is_demo=True))
    # approved template
    data = sample_docs.vendor_template()
    t = AgreementTemplate(name="Standard Vendor Agreement", agreement_type="Vendor Agreement", status="approved", created_by=kavita.id,
                          description="Approved company template for vendor and logistics agreements (demo)", is_demo=True)
    db.add(t)
    db.flush()
    f = store_file(db, data, "Standard_Vendor_Agreement.docx", "docx", kavita, f"templates/{t.id}")
    p = parse_docx(data)
    blocks = [{"id": x.id, "text": x.revised_text, "style": x.style} for x in p.paragraphs]
    cl = [{"clause_ref": c.clause_ref, "title": c.title, "category": c.category, "text": c.text} for c in segment_clauses(blocks)]
    tv = TemplateVersion(template_id=t.id, version_number=1, file_id=f.id, plain_text="\n".join(b["text"] for b in blocks), clauses=cl,
                         status="approved", approved_by=kavita.id, approved_at=datetime.now(timezone.utc), change_note="Initial approved template")
    db.add(tv)
    db.flush()
    t.current_version_id = tv.id
    for title, dtype, access, text in KNOWLEDGE:
        db.add(KnowledgeDocument(title=title, doc_type=dtype, access_level=access, approval_status="approved", plain_text=text,
                                 description="Fictional demo policy", uploaded_by=kavita.id, is_demo=True))
    db.commit()
    for d in db.scalars(select(KnowledgeDocument)).all():
        index_knowledge_document(db, d.id)
    sync_clause_library(db)

    def upload(user, data, name, meta, agreement=None):
        ag, v, job = create_upload(db, user, data=data, filename=name, meta=meta, agreement=agreement, is_demo=True)
        db.commit()
        process_version(db, job.id)
        db.refresh(ag)
        return ag

    # Scenario 1 — risk review (single version)
    s1 = upload(meera, sample_docs.novapack(), "Packaging_Materials_Supply_Agreement.docx",
                {"title": "Packaging Materials Supply Agreement", "agreement_type": "Vendor Agreement", "counterparty": "NovaPack Industries Pvt. Ltd.",
                 "department_id": depts["Supply Chain"].id, "description": "DEMO Scenario 1 — AI risk review", "tags": ["demo", "scenario-1", "packaging"]})
    assign_reviewer(db, s1, kavita, arjun, "Legal Reviewer", date.today() + timedelta(days=4), "Priority — unlimited liability flagged")
    db.commit()

    # Scenarios 2–4 — versions, comments, resolution, reopened & conflicts
    meta = {"title": "Logistics & Warehousing Services Agreement", "agreement_type": "Vendor Agreement",
            "counterparty": "Apex Pharma Logistics Pvt. Ltd.", "department_id": depts["Procurement"].id,
            "description": "DEMO Scenarios 2–4 — version comparison, Word comments, comment resolution, reopened issues and conflicts",
            "tags": ["demo", "scenario-2", "scenario-3", "scenario-4", "logistics"], "change_note": "Initial draft with reviewer comments"}
    apex = upload(rahul, sample_docs.apex_v1(), "Logistics_Agreement_v1.docx", meta)
    assign_reviewer(db, apex, kavita, arjun, "Legal Reviewer", date.today() + timedelta(days=6))
    assign_reviewer(db, apex, kavita, priya, "Finance Reviewer", date.today() + timedelta(days=3))
    assign_reviewer(db, apex, kavita, rahul, "Procurement Reviewer", date.today() - timedelta(days=1), "Delivery obligations")
    transition(db, apex, arjun, "under_review", "Review started")
    transition(db, apex, arjun, "changes_requested", "Sent v1 comments to Apex: payment, termination, liability cap and delivery.")
    db.commit()
    apex = upload(arjun, sample_docs.apex_v2(), "Logistics_Agreement_v2_vendor_markup.docx",
                  {"change_note": "Vendor mark-up received with tracked changes", "version_label": "Vendor mark-up"}, agreement=apex)
    transition(db, apex, arjun, "changes_requested", "Liability cap still missing; delivery responsibilities not clarified.")
    db.commit()
    apex = upload(arjun, sample_docs.apex_v3(), "Logistics_Agreement_v3.docx",
                  {"change_note": "Clean v3 from vendor", "version_label": "Clean revision"}, agreement=apex)

    # Mutual NDA (PDF) — approved with full workflow history
    nda = upload(arjun, sample_docs.nda_pdf(), "Mutual_NDA_BioSynth.pdf",
                 {"title": "Mutual Non-Disclosure Agreement — BioSynth", "agreement_type": "NDA", "counterparty": "BioSynth Research Labs Pvt. Ltd.",
                  "department_id": depts["Research & Development"].id, "description": "DEMO — text PDF extraction", "tags": ["demo", "pdf"]})
    assign_reviewer(db, nda, kavita, arjun, "Legal Reviewer", date.today() + timedelta(days=2))
    _approve(db, nda, arjun, kavita)

    # Distribution — approved, expiring soon
    dist = upload(meera, sample_docs.distribution(), "Distribution_Agreement_MedReach.docx",
                  {"title": "Product Distribution Agreement — MedReach", "agreement_type": "Distribution Agreement", "counterparty": "MedReach Distributors LLP",
                   "department_id": depts["Supply Chain"].id, "description": "DEMO — expiring soon", "tags": ["demo", "distribution"]})
    assign_reviewer(db, dist, kavita, arjun, "Legal Reviewer", date.today() + timedelta(days=5))
    _approve(db, dist, arjun, kavita)

    # IT services — awaiting approval, auto-renewal
    it = upload(admin, sample_docs.it_services(), "IT_Support_Services_CloudNova.docx",
                {"title": "IT Support Services Agreement — CloudNova", "agreement_type": "Service Agreement", "counterparty": "CloudNova Systems Pvt. Ltd.",
                 "department_id": depts["Information Technology"].id, "description": "DEMO — awaiting approval", "tags": ["demo", "it"]})
    assign_reviewer(db, it, kavita, arjun, "Legal Reviewer", date.today() + timedelta(days=1))
    transition(db, it, arjun, "under_review", "Review started")
    for fnd in db.scalars(select(RiskFinding).where(RiskFinding.version_id == it.current_version_id)).all():
        fnd.review_status, fnd.reviewer_note, fnd.reviewer_id = "accepted", "Acknowledged; non-renewal deadline calendared.", arjun.id
    transition(db, it, arjun, "awaiting_approval", "Legal review complete; auto-renewal accepted with calendar reminder.")
    db.commit()

    # Scanned PDF — OCR (fails with a clear message if Tesseract is not installed; can be retried)
    upload(meera, sample_docs.scanned_pdf(), "Clinical_Courier_Agreement_scanned.pdf",
           {"title": "Clinical Courier Services Agreement (scanned)", "agreement_type": "Service Agreement", "counterparty": "SwiftMed Couriers Pvt. Ltd.",
            "department_id": depts["Research & Development"].id, "description": "DEMO — scanned PDF requiring OCR", "tags": ["demo", "ocr"]})
    db.commit()
    log.info("Demo data seeded")


def _approve(db, ag, reviewer, approver):
    """Demo: the reviewer sends the agreement for approval, every sign-off is given, then the Legal Head approves."""
    from app.workflows.engine import can_sign, pending_signoffs, sign_off, transition
    transition(db, ag, reviewer, "under_review", "Review started")
    for f in db.scalars(select(RiskFinding).where(RiskFinding.version_id == ag.current_version_id, RiskFinding.severity == "High")).all():
        f.review_status, f.reviewer_note, f.reviewer_id = "dismissed", "Reviewed: not applicable to this agreement (demo).", reviewer.id
    transition(db, ag, reviewer, "awaiting_approval", "Legal review complete.", override_warnings=True)
    from app.services.review_engines import compute_score
    fs = db.scalars(select(RiskFinding).where(RiskFinding.version_id == ag.current_version_id)).all()
    ag.risk_score, ag.risk_level, _ = compute_score(db, fs)
    db.flush()
    for t in pending_signoffs(db, ag):
        signer = next(u for u in db.scalars(select(User)).all() if "Super Admin" not in u.role_names and can_sign(u, t, ag))
        sign_off(db, ag, t, signer, "approve", "")
    transition(db, ag, approver, "approved", "Approved.", override_warnings=True)
    for a in db.scalars(select(ReviewAssignment).where(ReviewAssignment.agreement_id == ag.id)).all():
        a.status = "completed"
    db.commit()


EXTRA_DEMO_USERS = [("anita.desai@lexora.demo", "Anita Desai", "Compliance Reviewer", "Compliance", "Compliance Manager")]


def seed_extra_demo_users(db: Session) -> None:
    """Demo users added after the first release; created once on databases that already have demo data."""
    if not db.scalar(select(User).where(User.email == "admin@lexora.demo")):
        return
    roles = {r.name: r for r in db.scalars(select(Role)).all()}
    depts = {d.name: d for d in db.scalars(select(Department)).all()}
    for email, name, role, dept, title in EXTRA_DEMO_USERS:
        if db.scalar(select(User).where(User.email == email)):
            continue
        u = User(email=email, full_name=name, hashed_password=hash_password(DEMO_PASSWORD), department_id=depts[dept].id,
                 job_title=title, is_demo=True)
        u.user_roles = [UserRole(role_id=roles[role].id, role=roles[role])]
        db.add(u)
    db.commit()


def run(demo: bool | None = None) -> None:
    from app.core.database import Base, engine
    import app.models  # noqa: F401
    with SessionLocal() as db:
        seed_config(db)
        if settings.SEED_DEMO_DATA if demo is None else demo:
            seed_demo(db)
            seed_extra_demo_users(db)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
