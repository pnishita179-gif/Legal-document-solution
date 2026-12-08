"""Pharma repository: taxonomy, brand master list, links between documents, and the signed copy check."""
import csv
import io
import uuid

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BadRequest, Conflict, Forbidden, NotFound
from app.models import Agreement, AgreementLink, Brand, User
from app.schemas.serializers import iso
from app.security.auth import can_access_agreement, get_agreement_for, get_current_user, require
from app.services.common import audit
from app.services.clause_bank import APPROVERS, check_agreement
from app.services.signed_check import run_signed_check
from app.services.taxonomy import COUNTERPARTY_ROLES, FAMILIES, OTHER, PLANTS, RELATIONS, THERAPY_AREAS

router = APIRouter(tags=["pharma"])


@router.get("/taxonomy")
def taxonomy(user: User = Depends(get_current_user)):
    return {"families": [{"name": f, "types": ts} for f, ts in FAMILIES.items()], "other": OTHER,
            "counterparty_roles": COUNTERPARTY_ROLES, "therapy_areas": THERAPY_AREAS, "plants": PLANTS,
            "relations": [{"key": k, "label": a, "inverse": b} for k, (a, b) in RELATIONS.items()]}


# ---------------------------------------------------------------- brand master list
class BrandIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    molecule: str = Field(default="", max_length=200)
    therapy_area: str | None = Field(default=None, max_length=80)
    source: str = Field(default="", max_length=160)
    is_active: bool = True


def brand_out(b: Brand, used: int = 0) -> dict:
    return {"id": str(b.id), "name": b.name, "molecule": b.molecule, "therapy_area": b.therapy_area, "source": b.source,
            "is_active": b.is_active, "is_demo": b.is_demo, "documents": used, "updated_at": iso(b.updated_at)}


def _usage(db: Session) -> dict[str, int]:
    counts: dict[str, int] = {}
    for names in db.scalars(select(Agreement.brands).where(Agreement.is_archived.is_(False))).all():
        for n in names or []:
            counts[n.lower()] = counts.get(n.lower(), 0) + 1
    return counts


@router.get("/brands")
def list_brands(q: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Brand).order_by(Brand.name)
    if q:
        stmt = stmt.where(or_(Brand.name.ilike(f"%{q}%"), Brand.molecule.ilike(f"%{q}%"), Brand.therapy_area.ilike(f"%{q}%")))
    used = _usage(db)
    return [brand_out(b, used.get(b.name.lower(), 0)) for b in db.scalars(stmt).all()]


def _unique(db: Session, name: str, exclude: uuid.UUID | None = None):
    clash = db.scalar(select(Brand).where(Brand.name.ilike(name.strip())))
    if clash and clash.id != exclude:
        raise Conflict(f"A brand named {clash.name} already exists")


@router.post("/brands", status_code=201)
def create_brand(body: BrandIn, db: Session = Depends(get_db), user: User = Depends(require("clauses.manage"))):
    _unique(db, body.name)
    b = Brand(**{**body.model_dump(), "name": body.name.strip()})
    db.add(b)
    db.flush()
    audit(db, user, "brand.created", "brand", b.id, {"name": b.name})
    db.commit()
    return brand_out(b)


@router.put("/brands/{brand_id}")
def update_brand(brand_id: uuid.UUID, body: BrandIn, db: Session = Depends(get_db), user: User = Depends(require("clauses.manage"))):
    b = db.get(Brand, brand_id)
    if not b:
        raise NotFound("Brand")
    _unique(db, body.name, b.id)
    for k, v in body.model_dump().items():
        setattr(b, k, v.strip() if isinstance(v, str) else v)
    audit(db, user, "brand.updated", "brand", b.id, {"name": b.name})
    db.commit()
    return brand_out(b)


@router.delete("/brands/{brand_id}")
def delete_brand(brand_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require("clauses.manage"))):
    b = db.get(Brand, brand_id)
    if not b:
        raise NotFound("Brand")
    audit(db, user, "brand.deleted", "brand", b.id, {"name": b.name})
    db.delete(b)
    db.commit()
    return {"ok": True}


@router.post("/brands/import")
async def import_brands(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require("clauses.manage"))):
    """CSV with a header row: name, molecule, therapy_area, source. Existing brands (same name) are updated."""
    raw = await file.read(1_000_001)
    if len(raw) > 1_000_000:
        raise BadRequest("The file is larger than 1 MB")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or "name" not in {(k or "").strip().lower() for k in rows[0]}:
        raise BadRequest("The CSV needs a header row with at least a 'name' column")
    existing = {b.name.lower(): b for b in db.scalars(select(Brand)).all()}
    created = updated = skipped = 0
    for r in rows[:5000]:
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
        name = r.get("name", "")[:120]
        if len(name) < 2:
            skipped += 1
            continue
        vals = {"molecule": r.get("molecule", "")[:200], "therapy_area": r.get("therapy_area") or r.get("therapy area") or None,
                "source": r.get("source", "")[:160]}
        if name.lower() in existing:
            b = existing[name.lower()]
            for k, v in vals.items():
                if v:
                    setattr(b, k, v)
            updated += 1
        else:
            b = Brand(name=name, **vals)
            db.add(b)
            existing[name.lower()] = b
            created += 1
    audit(db, user, "brand.imported", "brand", None, {"created": created, "updated": updated, "skipped": skipped})
    db.commit()
    return {"created": created, "updated": updated, "skipped": skipped}


# ---------------------------------------------------------------- links between documents
class LinkIn(BaseModel):
    target_id: uuid.UUID
    relation: str
    note: str = Field(default="", max_length=500)


def _can_edit(user: User, ag: Agreement) -> bool:
    return "agreements.update" in user.permission_codes or ag.owner_id == user.id


@router.get("/agreements/{agreement_id}/links")
def links(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    rows = db.scalars(select(AgreementLink).where(or_(AgreementLink.source_id == ag.id, AgreementLink.target_id == ag.id))
                      .order_by(AgreementLink.created_at)).all()
    out = []
    for link in rows:
        outgoing = link.source_id == ag.id
        other = db.get(Agreement, link.target_id if outgoing else link.source_id)
        if not other:
            continue
        label, inverse = RELATIONS.get(link.relation, (link.relation, link.relation))
        visible = can_access_agreement(db, user, other)
        out.append({"id": str(link.id), "relation": link.relation, "label": label if outgoing else inverse, "note": link.note,
                    "other": {"id": str(other.id), "title": other.title if visible else "Restricted document",
                              "agreement_code": other.agreement_code, "agreement_type": other.agreement_type if visible else None,
                              "status": other.status if visible else None, "expiry_date": iso(other.expiry_date) if visible else None,
                              "visible": visible},
                    "created_at": iso(link.created_at)})
    return {"items": out, "can_edit": _can_edit(user, ag)}


@router.post("/agreements/{agreement_id}/links", status_code=201)
def add_link(agreement_id: uuid.UUID, body: LinkIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    if not _can_edit(user, ag):
        raise Forbidden()
    if body.relation not in RELATIONS:
        raise BadRequest("Unknown relation")
    if body.target_id == ag.id:
        raise BadRequest("A document cannot be linked to itself")
    other = get_agreement_for(db, user, body.target_id)
    dup = db.scalar(select(AgreementLink).where(AgreementLink.source_id == ag.id, AgreementLink.target_id == other.id,
                                                AgreementLink.relation == body.relation))
    if dup:
        raise Conflict("These documents are already linked this way")
    link = AgreementLink(source_id=ag.id, target_id=other.id, relation=body.relation, note=body.note, created_by=user.id)
    db.add(link)
    db.flush()
    audit(db, user, "agreement.linked", "agreement", ag.id, {"target": str(other.id), "relation": body.relation})
    db.commit()
    return {"id": str(link.id)}


@router.delete("/agreement-links/{link_id}")
def remove_link(link_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    link = db.get(AgreementLink, link_id)
    if not link:
        raise NotFound("Link")
    ag = get_agreement_for(db, user, link.source_id)
    if not _can_edit(user, ag):
        raise Forbidden()
    audit(db, user, "agreement.unlinked", "agreement", ag.id, {"target": str(link.target_id), "relation": link.relation})
    db.delete(link)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- signed copy check
@router.get("/agreements/{agreement_id}/signed-check")
def signed_check(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    res = run_signed_check(db, ag, user.id)
    db.commit()
    return res


# ---------------------------------------------------------------- clause bank
@router.get("/clause-bank/approvers")
def clause_bank_approvers(user: User = Depends(get_current_user)):
    return APPROVERS


@router.get("/agreements/{agreement_id}/clause-bank-check")
def clause_bank_check(agreement_id: uuid.UUID, version_id: uuid.UUID | None = None, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    """Compare each clause of the contract with the clause bank: preferred wording, an approved fallback, a red line, or missing."""
    ag = get_agreement_for(db, user, agreement_id)
    return check_agreement(db, ag, version_id)
