"""Comparison across contracts: side by side, and one clause type across the repository (SOW, document comparison)."""
import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BadRequest
from app.document_processing.clauses import CATEGORY_LABELS
from app.models import Agreement, User
from app.security.auth import agreement_access_filter, get_agreement_for, get_current_user, require
from app.services import cross_compare
from app.services.common import audit
from app.services.reports import render_pdf, render_xlsx

router = APIRouter(tags=["comparison"])


def _chosen(db: Session, user: User, ids: list[uuid.UUID]) -> list[Agreement]:
    ids = list(dict.fromkeys(ids))
    if not cross_compare.MIN_SIDE <= len(ids) <= cross_compare.MAX_SIDE:
        raise BadRequest(f"Choose between {cross_compare.MIN_SIDE} and {cross_compare.MAX_SIDE} different contracts to compare")
    return [get_agreement_for(db, user, i) for i in ids]


def _run(db: Session, ags: list[Agreement]) -> dict:
    try:
        return cross_compare.side_by_side(db, ags)
    except ValueError as e:
        raise BadRequest(str(e))


@router.get("/cross-comparison")
def compare_contracts(ids: list[uuid.UUID] = Query(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ags = _chosen(db, user, ids)
    out = _run(db, ags)
    audit(db, user, "comparison.cross", "agreement", ags[0].id, {"agreements": [a.agreement_code for a in ags]})
    db.commit()
    return out


@router.get("/cross-comparison/export")
def export_comparison(ids: list[uuid.UUID] = Query(...), format: str = "xlsx", db: Session = Depends(get_db),
                      user: User = Depends(require("reports.read"))):
    if format not in ("xlsx", "pdf"):
        raise BadRequest("format must be xlsx or pdf")
    ags = _chosen(db, user, ids)
    report = cross_compare.side_by_side_report(_run(db, ags))
    audit(db, user, "report.exported", "agreement", ags[0].id, {"format": format, "report": "cross_comparison",
                                                                 "agreements": [a.agreement_code for a in ags]})
    db.commit()
    name = "contract-comparison-" + "-".join(a.agreement_code for a in ags)
    if format == "xlsx":
        return Response(render_xlsx(report), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
    # A full clause can be taller than a PDF page, so the wording stays in the Excel version only.
    report["sections"] = [s for s in report["sections"] if s["heading"] != "Clause wording"]
    report["sections"][-1]["paragraphs"] = ["The full clause wording is in the Excel version of this comparison."]
    return Response(render_pdf(report), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})


def _visible(db: Session, user: User, agreement_type: str) -> list[Agreement]:
    stmt = select(Agreement).where(Agreement.is_archived.is_(False), Agreement.current_version_id.is_not(None))
    acc = agreement_access_filter(user)
    if acc is not None:
        stmt = stmt.where(acc)
    if agreement_type:
        stmt = stmt.where(Agreement.agreement_type == agreement_type)
    return db.scalars(stmt.order_by(Agreement.agreement_code)).unique().all()


@router.get("/clause-comparison/types")
def clause_types(agreement_type: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ags = _visible(db, user, agreement_type)
    return {"contracts": len(ags), "agreement_types": sorted({a.agreement_type for a in _visible(db, user, "")}),
            "types": cross_compare.clause_types(db, ags)}


@router.get("/clause-comparison")
def clause_across(category: str, agreement_type: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if category not in CATEGORY_LABELS:
        raise BadRequest("Unknown clause type")
    return cross_compare.clause_across(db, _visible(db, user, agreement_type), category)
