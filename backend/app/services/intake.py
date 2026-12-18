"""Contract request intake. SOW: "A business owner raises a contract request with the contract type, parties, value, purpose,
jurisdiction and required date. The system validates the request and lists any missing information before it reaches Legal."
Plain rules, no AI: the same request always gets the same list."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Agreement, ContractRequest
from app.services.common import get_setting

FIELD_LABELS = {
    "title": "Short title", "contract_type": "Contract type", "counterparty": "Other party", "contract_value": "Contract value",
    "purpose": "Purpose", "jurisdiction": "Jurisdiction / governing law", "required_by": "Required by",
}
MIN_PURPOSE_WORDS = 8
CLOSED = ("approved", "rejected", "archived")


def check_request(db: Session, r: dict) -> dict:
    """Return {"ready": bool, "missing": [...], "warnings": [...]}; `missing` blocks submission, `warnings` do not."""
    missing, warnings = [], []

    def need(field: str, message: str) -> None:
        missing.append({"field": field, "label": FIELD_LABELS[field], "message": message})

    if not (r.get("title") or "").strip():
        need("title", "Give the request a short title, for example “Cold-chain logistics for the West region”.")
    ctype = (r.get("contract_type") or "").strip()
    if not ctype or ctype == "Other":
        need("contract_type", "Choose the type of contract (NDA, supply, service, distribution…).")
    if not (r.get("counterparty") or "").strip():
        need("counterparty", "Name the other party (the company we are contracting with).")
    value = r.get("contract_value")
    if not r.get("value_not_applicable"):
        if value in (None, ""):
            need("contract_value", "Enter the estimated contract value, or tick “No contract value” (for example an NDA).")
        elif float(value) <= 0:
            need("contract_value", "The contract value must be more than zero.")
    purpose = (r.get("purpose") or "").strip()
    if not purpose:
        need("purpose", "Explain what the contract is for: what is bought, sold or shared, and why.")
    elif len(purpose.split()) < MIN_PURPOSE_WORDS:
        need("purpose", f"Describe the purpose in at least {MIN_PURPOSE_WORDS} words so Legal can pick the right template.")
    if not (r.get("jurisdiction") or "").strip():
        need("jurisdiction", "Say which country's law applies, or where disputes would be heard (for example “India, courts of Mumbai”).")
    req = r.get("required_by")
    if isinstance(req, str):
        req = date.fromisoformat(req) if req else None
    if not req:
        need("required_by", "Enter the date you need the signed contract by.")
    elif req <= date.today():
        need("required_by", "The required date must be in the future.")
    else:
        sla = int(get_setting(db, "review.default_sla_days") or 5)
        days = (req - date.today()).days
        if days < sla:
            warnings.append({"field": "required_by", "message": f"Only {days} day(s) left. Legal's usual review time is {sla} days, so mention why it is urgent."})

    # Possible duplicate: an open agreement or request with the same other party and type.
    cp = (r.get("counterparty") or "").strip()
    if cp and ctype:
        ag = db.scalar(select(Agreement).where(func.lower(Agreement.counterparty) == cp.lower(), Agreement.agreement_type == ctype,
                                               Agreement.is_archived.is_(False)).limit(1))
        if ag:
            state = "is in force" if ag.status == "approved" else "is already in review"
            warnings.append({"field": "counterparty", "agreement_id": str(ag.id),
                             "message": f"{ag.agreement_code} “{ag.title}” with the same party and type {state}. Check whether you need a new contract or an amendment."})
        stmt = select(ContractRequest).where(func.lower(ContractRequest.counterparty) == cp.lower(), ContractRequest.contract_type == ctype,
                                             ContractRequest.status.in_(["submitted", "more_info_needed", "accepted"]))
        if r.get("id"):
            stmt = stmt.where(ContractRequest.id != r["id"])
        other = db.scalar(stmt.limit(1))
        if other:
            warnings.append({"field": "counterparty", "message": f"Request {other.request_code} for the same party and type is already open."})
    return {"ready": not missing, "missing": missing, "warnings": warnings}


def next_request_code(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    n = db.scalar(select(func.count()).select_from(ContractRequest).where(ContractRequest.request_code.like(f"REQ-{year}-%"))) or 0
    while True:
        n += 1
        code = f"REQ-{year}-{n:04d}"
        if not db.scalar(select(ContractRequest.id).where(ContractRequest.request_code == code)):
            return code


def request_dict(r: ContractRequest) -> dict:
    return {"id": r.id, "title": r.title, "contract_type": r.contract_type, "counterparty": r.counterparty, "contract_value": r.contract_value,
            "value_not_applicable": r.value_not_applicable, "purpose": r.purpose, "jurisdiction": r.jurisdiction, "required_by": r.required_by}
