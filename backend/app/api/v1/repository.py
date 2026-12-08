"""Document repository: every contract file in folders (by type, counterparty, brand or year)."""
from collections import Counter

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BadRequest
from app.models import Agreement, AgreementVersion, User
from app.schemas.serializers import iso, page
from app.workflows.engine import LABELS
from app.security.auth import agreement_access_filter, get_current_user
from app.services.taxonomy import FAMILIES, family_of

router = APIRouter(tags=["repository"])

GROUPS = ("type", "counterparty", "brand", "year")
CREATED_TAG = "created-in-lexora"
NONE = "(none)"


def _agreements(db: Session, user: User, source: str, archived: bool) -> list[Agreement]:
    stmt = select(Agreement).where(Agreement.is_archived.is_(archived))
    acc = agreement_access_filter(user)
    if acc is not None:
        stmt = stmt.where(acc)
    rows = db.scalars(stmt).unique().all()
    if source == "created":
        rows = [a for a in rows if CREATED_TAG in (a.tags or [])]
    elif source == "uploaded":
        rows = [a for a in rows if CREATED_TAG not in (a.tags or [])]
    return rows


def _year(a: Agreement) -> str:
    d = a.effective_date or (a.created_at.date() if a.created_at else None)
    return str(d.year) if d else NONE


def _folders_of(a: Agreement, group: str) -> list[tuple[str, str]]:
    """(folder, subfolder) pairs this agreement sits in. Subfolder is "" when the group has one level."""
    if group == "type":
        return [(a.document_family or family_of(a.agreement_type) or "Other", a.agreement_type or NONE)]
    if group == "counterparty":
        return [((a.counterparty or "").strip() or NONE, "")]
    if group == "brand":
        return [(b, "") for b in (a.brands or [])] or [(NONE, "")]
    return [(_year(a), "")]


def _check_group(group: str) -> None:
    if group not in GROUPS:
        raise BadRequest("Unknown grouping")


@router.get("/repository/folders")
def folders(group: str = "type", source: str = "", archived: bool = False,
            db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _check_group(group)
    rows = _agreements(db, user, source, archived)
    top, sub = Counter(), Counter()
    for a in rows:
        for f, s in set(_folders_of(a, group)):
            top[f] += 1
            if s:
                sub[(f, s)] += 1
    if group == "type":  # keep the taxonomy order, then anything else
        order = list(FAMILIES) + sorted(k for k in top if k not in FAMILIES)
    elif group == "year":
        order = sorted(top, reverse=True)
    else:
        order = sorted(top, key=lambda k: (k == NONE, k.lower()))
    out = []
    for f in order:
        if not top[f]:
            continue
        children = sorted(({"name": s, "count": n} for (ff, s), n in sub.items() if ff == f), key=lambda c: c["name"].lower())
        out.append({"name": f, "count": top[f], "children": children})
    return {"group": group, "total": len(rows), "folders": out}


@router.get("/repository/files")
def files(group: str = "type", folder: str = "", sub: str = "", q: str = "", source: str = "", archived: bool = False,
          versions: str = "current", signed_only: bool = False, page_no: int = Query(1, alias="page", ge=1),
          page_size: int = Query(25, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _check_group(group)
    ags = _agreements(db, user, source, archived)
    if folder:
        ags = [a for a in ags if any(f == folder and (not sub or s == sub) for f, s in _folders_of(a, group))]
    by_id = {a.id: a for a in ags}
    if not by_id:
        return page([], 0, page_no, page_size)
    stmt = select(AgreementVersion).where(AgreementVersion.agreement_id.in_(list(by_id)))
    if versions != "all":
        stmt = stmt.where(AgreementVersion.id.in_([a.current_version_id for a in ags if a.current_version_id]))
    if signed_only:
        stmt = stmt.where(AgreementVersion.is_signed_copy.is_(True))
    vs = db.scalars(stmt).unique().all()
    needle = q.strip().lower()
    if needle:
        def hit(v: AgreementVersion) -> bool:
            a = by_id[v.agreement_id]
            hay = " ".join([v.file.original_filename, a.title, a.agreement_code, a.counterparty or "", " ".join(a.brands or [])])
            return needle in hay.lower()
        vs = [v for v in vs if hit(v)]
    vs.sort(key=lambda v: v.created_at, reverse=True)
    total = len(vs)
    chunk = vs[(page_no - 1) * page_size: page_no * page_size]
    names = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_({v.uploaded_by for v in chunk if v.uploaded_by})))}
    items = []
    for v in chunk:
        a = by_id[v.agreement_id]
        items.append({
            "version_id": str(v.id), "version_number": v.version_number, "label": v.label, "is_current": v.id == a.current_version_id,
            "is_signed_copy": bool(v.is_signed_copy), "file_name": v.file.original_filename, "file_kind": v.file.file_kind,
            "size_bytes": v.file.size_bytes, "uploaded_by": names.get(v.uploaded_by), "uploaded_at": iso(v.created_at),
            "agreement_id": str(a.id), "agreement_code": a.agreement_code, "title": a.title, "agreement_type": a.agreement_type,
            "counterparty": a.counterparty, "brands": a.brands or [], "status": a.status, "status_label": LABELS.get(a.status, a.status),
            "expiry_date": iso(a.expiry_date), "source": "created" if CREATED_TAG in (a.tags or []) else "uploaded",
        })
    return page(items, total, page_no, page_size)
