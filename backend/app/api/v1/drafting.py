"""Drafting: create a contract from a template, an intake form and the clause bank."""
import re
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BadRequest, NotFound
from app.models import AgreementDraft, User
from app.schemas.serializers import agreement_out, iso, job_out, version_out
from app.security.auth import get_agreement_for, get_current_user, require
from app.services import drafting as d
from app.services.common import audit, get_setting
from app.services.jobs import enqueue_job
from app.services.processing import create_upload, schedule_reminders
from app.services.taxonomy import TYPE_ROLE
from app.workflows.engine import assign_reviewer

router = APIRouter(tags=["drafting"])


class ChoiceIn(BaseModel):
    option: str = Field(default="", max_length=40)  # preferred | fallback:N | standard | custom | omit
    text: str = Field(default="", max_length=8000)


class DraftIn(BaseModel):
    template_key: str = Field(max_length=40)
    answers: dict = Field(default_factory=dict)
    choices: dict[str, ChoiceIn] = Field(default_factory=dict)


class GenerateIn(DraftIn):
    title: str = Field(default="", max_length=255)
    assigned_reviewer_id: uuid.UUID | None = None
    review_deadline: date | None = None


def _template(key: str) -> d.Template:
    tpl = d.TEMPLATES.get(key)
    if not tpl:
        raise NotFound("Template")
    return tpl


def _assemble(db: Session, body: DraftIn) -> tuple[d.Template, dict]:
    tpl = _template(body.template_key)
    choices = {k: c.model_dump() for k, c in body.choices.items()}
    return tpl, d.assemble(db, tpl, body.answers, choices, company=get_setting(db, "company.name") or "the Company")


@router.get("/drafting/templates")
def templates(user: User = Depends(get_current_user)):
    return [d.template_out(t) for t in d.TEMPLATES.values()]


@router.post("/drafting/preview")
def preview(body: DraftIn, db: Session = Depends(get_db), user: User = Depends(require("agreements.create"))):
    _, draft = _assemble(db, body)
    draft.pop("variables", None)
    return draft


@router.post("/drafting/generate", status_code=201)
def generate(body: GenerateIn, db: Session = Depends(get_db), user: User = Depends(require("agreements.create"))):
    tpl, draft = _assemble(db, body)
    if draft["errors"]:
        raise BadRequest("Some answers are missing or not valid", draft["errors"])
    problems = {s["heading"]: s["problem"] for s in draft["sections"] if s["problem"]}
    if problems:
        raise BadRequest("Some clauses need attention before the draft can be created", problems)
    reviewer = db.get(User, body.assigned_reviewer_id) if body.assigned_reviewer_id else None
    if body.assigned_reviewer_id and not reviewer:
        raise BadRequest("Assigned reviewer not found")
    a = draft["answers"]
    title = body.title.strip() or draft["title_suggestion"]
    data = d.build_docx(tpl, draft, title)
    approvers = draft["approvers"]
    note = (f"Created in the system from the {tpl.title} template. "
            + (f"Needs approval from: {', '.join(approvers)}." if approvers else "Uses only preferred and standard wording."))
    meta = {"title": title, "agreement_type": tpl.agreement_type, "counterparty": a.get("counterparty_name") or "",
            "assigned_reviewer_id": reviewer.id if reviewer else None, "review_deadline": body.review_deadline,
            "description": note, "tags": ["created-in-lexora"], "brands": a.get("brands") or [],
            "counterparty_role": TYPE_ROLE.get(tpl.agreement_type, ""),
            "plant": "Third-party site" if tpl.key == "cmo" else "", "change_note": "First draft created in the system",
            "version_label": "First draft"}
    filename = re.sub(r"[^A-Za-z0-9]+", "_", f"{tpl.key}_draft_{a.get('counterparty_name') or ''}").strip("_")[:80] + ".docx"
    ag, v, job = create_upload(db, user, data=data, filename=filename, meta=meta)
    eff = date.fromisoformat(a["effective_date"]) if a.get("effective_date") else None
    if eff and a.get("term_months"):
        ag.effective_date = eff
        ag.expiry_date = d.add_months(eff, int(a["term_months"])) - timedelta(days=1)
        schedule_reminders(db, ag)
    if reviewer:
        assign_reviewer(db, ag, user, reviewer, "Legal Reviewer", body.review_deadline)
    sections = [{"number": s["number"], "key": s["key"], "heading": s["heading"], "source": s["source"],
                 "bank_clause_id": s["bank_clause"]["id"] if s["bank_clause"] else None,
                 "bank_clause_title": s["bank_clause"]["title"] if s["bank_clause"] else None,
                 "choice": s["choice"], "approver": s["approver"], "reason": s["reason"]} for s in draft["sections"]]
    db.add(AgreementDraft(agreement_id=ag.id, version_id=v.id, template_key=tpl.key, template_title=tpl.title,
                          answers=a, sections=sections, approvals_needed=draft["approvals"], created_by=user.id))
    # identifiers and counts only: never clause wording or answers
    audit(db, user, "agreement.drafted", "agreement", ag.id,
          {"template": tpl.key, "sections": sum(1 for s in sections if s["number"]),
           "fallbacks": sum(1 for s in sections if s["choice"].startswith("fallback")),
           "own_wording": sum(1 for s in sections if s["choice"] == "custom"), "approvers": approvers})
    db.commit()
    enqueue_job(db, job)
    return {"agreement": agreement_out(ag), "version": version_out(v), "job": job_out(job), "approvers": approvers}


@router.get("/agreements/{agreement_id}/draft")
def draft_record(agreement_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ag = get_agreement_for(db, user, agreement_id)
    r = db.scalar(select(AgreementDraft).where(AgreementDraft.agreement_id == ag.id))
    if not r:
        return None
    by = db.get(User, r.created_by) if r.created_by else None
    return {"template_key": r.template_key, "template_title": r.template_title, "version_id": str(r.version_id) if r.version_id else None,
            "answers": r.answers, "sections": r.sections, "approvals_needed": r.approvals_needed,
            "approvers": sorted({x["approver"] for x in r.approvals_needed or []}),
            "created_by": by.full_name if by else None, "created_at": iso(r.created_at)}
