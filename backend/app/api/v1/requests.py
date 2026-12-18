"""Contract requests: a business owner asks Legal for a contract; missing information is listed before it reaches Legal."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BadRequest, Conflict, Forbidden, NotFound
from app.models import ContractRequest, User
from app.schemas.requests import ContractRequestIn, RequestDecisionIn
from app.schemas.serializers import iso, user_out
from app.security.auth import get_current_user, require
from app.services.common import audit, notify, users_with_role
from app.services.intake import check_request, next_request_code, request_dict

router = APIRouter(tags=["contract-requests"])
EDITABLE = ("draft", "more_info_needed")
STATUS_LABELS = {"draft": "Draft", "submitted": "With Legal", "more_info_needed": "More information needed", "accepted": "Accepted",
                 "declined": "Declined", "contract_uploaded": "Contract in review"}


def _sees_all(user: User) -> bool:
    return bool({"workflow.assign", "agreements.read_all"} & user.permission_codes)


def _visible(user: User):
    if _sees_all(user):
        return None
    conds = [ContractRequest.requester_id == user.id]
    if user.department_id:
        conds.append(ContractRequest.department_id == user.department_id)
    return or_(*conds)


def _get(db: Session, user: User, request_id: uuid.UUID) -> ContractRequest:
    r = db.get(ContractRequest, request_id)
    if not r:
        raise NotFound("Contract request")
    if not (_sees_all(user) or r.requester_id == user.id or (user.department_id and r.department_id == user.department_id)):
        raise Forbidden("You do not have access to this request")
    return r


def request_out(db: Session, r: ContractRequest, user: User) -> dict:
    mine = r.requester_id == user.id
    return {"id": str(r.id), "request_code": r.request_code, "title": r.title, "contract_type": r.contract_type,
            "counterparty": r.counterparty, "our_entity": r.our_entity, "contract_value": r.contract_value, "currency": r.currency,
            "value_not_applicable": r.value_not_applicable, "purpose": r.purpose, "jurisdiction": r.jurisdiction,
            "required_by": iso(r.required_by), "notes": r.notes, "status": r.status, "status_label": STATUS_LABELS.get(r.status, r.status),
            "requester": user_out(r.requester), "department": r.department.name if r.department else None,
            "department_id": str(r.department_id) if r.department_id else None,
            "submitted_at": iso(r.submitted_at), "created_at": iso(r.created_at), "legal_note": r.legal_note,
            "handled_by": r.handler.full_name if r.handler else None, "handled_at": iso(r.handled_at),
            "agreement": {"id": str(r.agreement.id), "agreement_code": r.agreement.agreement_code, "status": r.agreement.status}
            if r.agreement else None,
            "check": check_request(db, request_dict(r)),
            "can_edit": mine and r.status in EDITABLE,
            "can_decide": "workflow.assign" in user.permission_codes and r.status == "submitted",
            "can_upload": r.status == "accepted" and "agreements.create" in user.permission_codes and (mine or _sees_all(user))}


@router.get("/contract-requests")
def list_requests(status: str = "", mine: bool = False, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(ContractRequest)
    vis = _visible(user)
    if vis is not None:
        stmt = stmt.where(vis)
    if mine:
        stmt = stmt.where(ContractRequest.requester_id == user.id)
    if status:
        stmt = stmt.where(ContractRequest.status.in_(status.split(",")))
    if "workflow.assign" in user.permission_codes and not mine:
        stmt = stmt.where(or_(ContractRequest.status != "draft", ContractRequest.requester_id == user.id))  # Legal sees drafts only once sent
    rows = db.scalars(stmt.order_by(ContractRequest.created_at.desc())).unique().all()
    return [request_out(db, r, user) for r in rows]


@router.get("/contract-requests/{request_id}")
def get_request(request_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return request_out(db, _get(db, user, request_id), user)


@router.post("/contract-requests/check")
def check(body: ContractRequestIn, request_id: uuid.UUID | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return check_request(db, {**body.model_dump(), "id": request_id})  # so an edited request is not its own duplicate


def _apply(r: ContractRequest, body: ContractRequestIn, user: User) -> None:
    data = body.model_dump(exclude={"submit"})
    for k, v in data.items():
        if k == "department_id":
            v = v or user.department_id
        if isinstance(v, str):
            v = v.strip()
        setattr(r, k, v)
    if r.value_not_applicable:
        r.contract_value = None


def _submit(db: Session, r: ContractRequest, user: User) -> None:
    result = check_request(db, request_dict(r))
    if not result["ready"]:
        raise BadRequest("Some information is missing", {"missing": result["missing"], "warnings": result["warnings"]})
    resubmitted = r.status == "more_info_needed"
    r.status, r.submitted_at = "submitted", datetime.now(timezone.utc)
    audit(db, user, "request.submitted", "contract_request", r.id, {"code": r.request_code, "resubmitted": resubmitted})
    for u in users_with_role(db, "Legal Admin"):
        notify(db, u.id, "contract_request", f"{'Updated' if resubmitted else 'New'} contract request: {r.title}",
               f"{r.request_code} from {user.full_name} · {r.contract_type} with {r.counterparty}", f"/requests?open={r.id}")


@router.post("/contract-requests", status_code=201)
def create_request(body: ContractRequestIn, db: Session = Depends(get_db), user: User = Depends(require("agreements.create"))):
    r = ContractRequest(request_code=next_request_code(db), requester_id=user.id)
    _apply(r, body, user)
    db.add(r)
    db.flush()
    audit(db, user, "request.created", "contract_request", r.id, {"code": r.request_code})
    if body.submit:
        _submit(db, r, user)
    db.commit()
    return request_out(db, r, user)


@router.patch("/contract-requests/{request_id}")
def update_request(request_id: uuid.UUID, body: ContractRequestIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = _get(db, user, request_id)
    if r.requester_id != user.id:
        raise Forbidden("Only the person who raised the request can change it")
    if r.status not in EDITABLE:
        raise Conflict("This request is with Legal and can no longer be changed")
    _apply(r, body, user)
    if body.submit:
        _submit(db, r, user)
    db.commit()
    return request_out(db, r, user)


@router.post("/contract-requests/{request_id}/decision")
def decide(request_id: uuid.UUID, body: RequestDecisionIn, db: Session = Depends(get_db), user: User = Depends(require("workflow.assign"))):
    r = _get(db, user, request_id)
    if r.status != "submitted":
        raise Conflict("Only a request that is with Legal can be accepted, sent back or declined")
    if body.action != "accept" and not body.note.strip():
        raise BadRequest("Tell the requester what is needed or why the request is declined")
    r.status = {"accept": "accepted", "more_info": "more_info_needed", "decline": "declined"}[body.action]
    r.legal_note, r.handled_by, r.handled_at = body.note.strip(), user.id, datetime.now(timezone.utc)
    audit(db, user, f"request.{r.status}", "contract_request", r.id, {"code": r.request_code})
    title = {"accepted": "Request accepted", "more_info_needed": "More information needed", "declined": "Request declined"}[r.status]
    msg = body.note.strip() or ("Upload the contract draft (or the other party's paper) to start the review." if r.status == "accepted" else "")
    notify(db, r.requester_id, "contract_request", f"{title}: {r.title}", msg, f"/requests?open={r.id}")
    db.commit()
    return request_out(db, r, user)


def linkable_request(db: Session, user: User, request_id: str) -> ContractRequest:
    try:
        rid = uuid.UUID(request_id)
    except ValueError:
        raise BadRequest("Invalid contract request id")
    r = _get(db, user, rid)
    if r.status != "accepted":
        raise Conflict("Only a request Legal has accepted can be linked to an uploaded contract")
    return r


def link_upload(db: Session, user: User, request_id: str, agreement) -> None:
    """Called by the upload endpoint: the uploaded contract fulfils an accepted request."""
    r = linkable_request(db, user, request_id)
    r.status, r.agreement_id = "contract_uploaded", agreement.id
    if not agreement.description:
        agreement.description = r.purpose
    audit(db, user, "request.contract_uploaded", "contract_request", r.id, {"agreement": agreement.agreement_code})
    if r.requester_id != user.id:
        notify(db, r.requester_id, "contract_request", f"Contract uploaded for {r.request_code}",
               f"{agreement.agreement_code} is now in review.", f"/agreements/{agreement.id}")
