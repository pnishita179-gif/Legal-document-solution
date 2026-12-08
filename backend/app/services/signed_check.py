"""Signed copy check: did the counterparty sign exactly what legal approved?

The signed copy (often a scanned PDF, read with OCR) is compared clause by clause with the version that was approved.
Differences in spacing, punctuation, case or line breaks are ignored, so OCR noise does not raise false alarms.
"""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Agreement, AgreementVersion, ApprovalRecord
from app.services.comparisons import get_or_create_comparison


def _norm(t: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "", (t or "").lower())


def latest_signed(ag: Agreement) -> AgreementVersion | None:
    signed = [v for v in ag.versions if v.is_signed_copy]
    return max(signed, key=lambda v: v.version_number) if signed else None


def approved_base(db: Session, ag: Agreement, signed: AgreementVersion) -> tuple[AgreementVersion | None, str]:
    """The version to compare against: the last approved one before the signed copy, else the last draft before it."""
    by_id = {v.id: v for v in ag.versions}
    recs = db.scalars(select(ApprovalRecord).where(ApprovalRecord.agreement_id == ag.id, ApprovalRecord.to_status == "approved",
                                                   ApprovalRecord.version_id.is_not(None))
                      .order_by(ApprovalRecord.created_at.desc())).all()
    for r in recs:
        v = by_id.get(r.version_id)
        if v and v.version_number < signed.version_number and not v.is_signed_copy:
            return v, "approved"
    earlier = [v for v in ag.versions if v.version_number < signed.version_number and not v.is_signed_copy]
    if earlier:
        return max(earlier, key=lambda v: v.version_number), "previous"
    return None, "none"


def run_signed_check(db: Session, ag: Agreement, user_id=None) -> dict:
    signed = latest_signed(ag)
    if not signed:
        return {"state": "no_signed_copy"}
    base, basis = approved_base(db, ag, signed)
    out = {"signed_version": signed.version_number, "signed_version_id": str(signed.id), "basis": basis,
           "base_version": base.version_number if base else None, "base_version_id": str(base.id) if base else None}
    if not base:
        return {**out, "state": "no_base"}
    if signed.processing_status != "completed" or base.processing_status != "completed":
        return {**out, "state": "processing"}
    comp = get_or_create_comparison(db, base, signed, user_id)
    diffs = []
    for i in comp.items:
        if i.change_type == "unchanged" or (i.change_type in ("modified", "moved") and _norm(i.base_text) == _norm(i.target_text)):
            continue
        diffs.append({"change_type": i.change_type, "category": i.category, "base_clause_ref": i.base_clause_ref,
                      "target_clause_ref": i.target_clause_ref, "title": i.target_title or i.base_title,
                      "base_text": i.base_text, "target_text": i.target_text, "is_material": i.is_material,
                      "similarity": i.similarity})
    return {**out, "state": "match" if not diffs else "differences", "comparison_id": str(comp.id),
            "differences": diffs, "material": sum(1 for d in diffs if d["is_material"])}
