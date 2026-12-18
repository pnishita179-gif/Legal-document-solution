"""SOW step 5: obligations with owners after signing, renewals and amendments re-entering review, and the objections tracker."""
from datetime import date, timedelta

from sqlalchemy import select

from app.ai.services import deterministic_obligations
from app.core.database import SessionLocal
from app.models import Agreement, ContractReminder, Notification, Objection, Obligation, ReviewCycle
from app.services.jobs import remind_obligations, start_due_renewals
from app.utils import sample_docs
from tests.conftest import auth
from tests.test_api import API, dept_id, upload, user_id

state: dict = {}


def new_contract(client, title, data=None, **form):
    a = upload(client, "dept_user", data or sample_docs.distribution(), f"{title}.docx", title=title, agreement_type="Distribution Agreement",
               counterparty=f"{title} Ltd.", department_id=dept_id(client, "Supply Chain"), assigned_reviewer_id=user_id(client, "reviewer"), **form)
    return a["agreement"]["id"]


def move(client, who, aid, to, **kw):
    return client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, who), json={"to_status": to, "override_warnings": True, "comment": "ok", **kw})


def sign_all(client, aid):
    la = auth(client, "legal_admin")
    for t in client.get(f"{API}/agreements/{aid}/approval-chain", headers=la).json()["tasks"]:
        if not t["is_final"] and t["status"] == "pending":
            r = client.post(f"{API}/agreements/{aid}/approval-tasks/{t['id']}", headers=la, json={"decision": "skip", "comment": "Within Legal's limit"})
            assert r.status_code == 200, r.text


def approve(client, aid):
    if get(client, aid)["status"] != "under_review":
        assert move(client, "reviewer", aid, "under_review").status_code == 200
    r = move(client, "reviewer", aid, "awaiting_approval")
    assert r.status_code == 200, r.text
    sign_all(client, aid)
    r = move(client, "legal_admin", aid, "approved")
    assert r.status_code == 200, r.text


def get(client, aid, who="legal_admin"):
    return client.get(f"{API}/agreements/{aid}", headers=auth(client, who)).json()


def set_dates(aid, **kw):
    import uuid
    with SessionLocal() as db:
        ag = db.get(Agreement, uuid.UUID(aid))
        for k, v in kw.items():
            setattr(ag, k, v)
        db.commit()


# ---------------------------------------------------------------- obligations
def test_rule_based_obligations_quote_the_clause():
    out = deterministic_obligations([
        {"clause_ref": "3", "title": "Reports", "category": "scope", "text": "The Vendor shall submit a quarterly stock report by 31 March 2027. "
                                                                             "The Vendor shall not disclose prices."},
        {"clause_ref": "4", "title": "Payment", "category": "payment", "text": "The Company shall pay each invoice within thirty days."},
        {"clause_ref": "5", "title": "Confidentiality", "category": "confidentiality", "text": "Each party shall return the other party's documents at the end."},
        {"clause_ref": "9", "title": "Law", "category": "governing_law", "text": "The parties shall submit to the courts of Mumbai without limitation."}])
    assert [(o.kind, o.party, o.clause_ref, o.recurrence, o.due_date) for o in out] == [
        ("report", "counterparty", "3", "quarterly", "2027-03-31"), ("payment", "us", "4", "none", None), ("obligation", "us", "5", "none", None)]


def test_signing_suggests_obligations_and_owners_are_reminded(client):
    aid = new_contract(client, "Duties")
    h, rev, owner = auth(client, "dept_user"), auth(client, "reviewer"), auth(client, "other_dept")
    # Nothing is tracked before the contract is approved.
    assert client.post(f"{API}/agreements/{aid}/obligations/suggest", headers=rev).status_code == 409
    approve(client, aid)
    upload(client, "dept_user", sample_docs.distribution(), "Duties_signed.docx", agreement_id=aid, is_signed_copy="true")
    obs = client.get(f"{API}/obligations?agreement_id={aid}", headers=h).json()
    assert obs and {o["status"] for o in obs} == {"suggested"} and all(o["clause_ref"] and o["source_text"] for o in obs)
    assert client.post(f"{API}/agreements/{aid}/obligations/suggest", headers=rev).json()["added"] == 0  # no duplicates

    # Another department can't see them. Procurement can't manage them.
    assert client.get(f"{API}/obligations?agreement_id={aid}", headers=auth(client, "other_dept")).status_code == 403
    pay = next(o for o in obs if o["kind"] == "payment")
    body = {"status": "open", "owner_id": user_id(client, "other_dept"), "due_date": date.today().isoformat()}
    # The business owner can't give contract access to someone new; Legal can, and that person then sees the contract.
    assert client.patch(f"{API}/obligations/{pay['id']}", headers=h, json=body).status_code == 403
    assert client.get(f"{API}/agreements/{aid}", headers=owner).status_code == 403
    due = date.today() + timedelta(days=5)
    r = client.patch(f"{API}/obligations/{pay['id']}", headers=rev,
                     json={"status": "open", "owner_id": user_id(client, "other_dept"), "due_date": due.isoformat(), "recurrence": "monthly"})
    assert r.status_code == 200 and r.json()["owner"]["full_name"] == "Omar Other"
    assert client.get(f"{API}/agreements/{aid}", headers=owner).status_code == 200
    assert client.patch(f"{API}/obligations/{pay['id']}", headers=owner, json={"title": "Changed"}).status_code == 403

    # One alert per step, however often the scheduler runs, and one more when it is overdue.
    def alerts():
        with SessionLocal() as db:
            return [n.title for n in db.scalars(select(Notification).where(Notification.dedupe_key.like(f"obl:{pay['id'][:8]}%"))).all()]
    remind_obligations()
    remind_obligations()
    assert len(alerts()) == 1 and alerts()[0].startswith("Due in 5 day(s)")
    remind_obligations(due + timedelta(days=1))
    assert any(t.startswith("Overdue") for t in alerts())

    # The owner marks it done; being monthly, it moves to the next month. A one-off task closes.
    r = client.post(f"{API}/obligations/{pay['id']}/complete", headers=owner, json={"note": "Paid"}).json()
    assert r["status"] == "open" and r["due_date"] > due.isoformat() and r["last_done_by"] == "Omar Other"
    one = client.post(f"{API}/agreements/{aid}/obligations", headers=h, json={"title": "Send insurance certificate", "owner_id": user_id(client, "dept_user"),
                                                                             "due_date": due.isoformat()}).json()
    cal = client.get(f"{API}/calendar", headers=h, params={"start": date.today().isoformat()}).json()["events"]
    assert any(e["type"] == "obligation" and e["title"] == "Send insurance certificate" for e in cal)
    assert any(d["kind"] == "obligation" for d in client.get(f"{API}/dashboard", headers=h).json()["deadlines"])
    assert client.post(f"{API}/obligations/{one['id']}/complete", headers=h, json={}).json()["status"] == "done"
    assert client.post(f"{API}/obligations/{one['id']}/complete", headers=h, json={}).status_code == 409
    client.post(f"{API}/agreements/{aid}/obligations/dismiss-suggestions", headers=rev)
    assert not client.get(f"{API}/obligations?agreement_id={aid}&status=suggested", headers=rev).json()


# ---------------------------------------------------------------- renewals and amendments
def test_due_renewal_goes_back_into_review_and_gets_new_dates(client):
    aid = new_contract(client, "Renewal")
    approve(client, aid)
    end = date.today() + timedelta(days=40)
    set_dates(aid, expiry_date=end, notice_period_days=10, termination_notice_deadline=end - timedelta(days=10), dates_verified=False)
    row = next(r for r in client.get(f"{API}/renewals", headers=auth(client, "approver")).json()["items"] if r["id"] == aid)
    assert row["state"] == "due" and row["days_left"] == 40  # management can monitor it
    # Unchecked dates only ask Legal to verify them.
    start_due_renewals()
    assert get(client, aid)["status"] == "approved"
    set_dates(aid, dates_verified=True)
    start_due_renewals()
    start_due_renewals()
    ag = get(client, aid)
    assert ag["status"] == "under_review" and ag["cycle"]["reason"] == "renewal" and ag["cycle"]["opened_by"] == "System"
    assert any(a["status"] == "pending" for a in ag["assignments"])  # back on the reviewer's list
    with SessionLocal() as db:  # a reminder already sent for the old end date must not stop the new ones
        r = db.scalars(select(ContractReminder).join(Agreement, Agreement.id == ContractReminder.agreement_id).where(Agreement.title == "Renewal")).first()
        assert r
        r.status = "sent"
        db.commit()

    # A renewal needs a new end date before approval, and only Legal sets it.
    r = move(client, "reviewer", aid, "awaiting_approval")
    assert r.status_code == 409 and r.json()["error"]["details"]["needs_new_end_date"]
    new_end = end + timedelta(days=365)
    url = f"{API}/agreements/{aid}/cycle"
    assert client.patch(url, headers=auth(client, "dept_user"), json={"new_expiry_date": new_end.isoformat()}).status_code == 403
    assert client.patch(url, headers=auth(client, "reviewer"), json={"new_expiry_date": end.isoformat()}).status_code == 400
    assert client.patch(url, headers=auth(client, "reviewer"), json={"new_expiry_date": new_end.isoformat()}).status_code == 200
    assert get(client, aid)["expiry_date"] == end.isoformat()  # unchanged until the final approval
    assert move(client, "reviewer", aid, "awaiting_approval").status_code == 200
    # The same version is being approved again: a fresh round of sign-offs, not the old ones.
    chain = client.get(f"{API}/agreements/{aid}/approval-chain", headers=auth(client, "legal_admin")).json()["tasks"]
    assert len(chain) == 3 and {t["status"] for t in chain} == {"pending"}
    sign_all(client, aid)
    assert move(client, "legal_admin", aid, "approved").status_code == 200
    ag = get(client, aid)
    assert ag["status"] == "approved" and ag["cycle"] is None and ag["expiry_date"] == new_end.isoformat() and ag["dates_verified"]
    assert ag["renewal"]["state"] == "upcoming"
    with SessionLocal() as db:
        rem = db.scalars(select(ContractReminder).join(Agreement, Agreement.id == ContractReminder.agreement_id)
                         .where(Agreement.title == "Renewal", ContractReminder.reminder_type == "expiry")).all()
        assert len(rem) == 5 and {r.target_date for r in rem} == {new_end} and {r.status for r in rem} == {"scheduled"}
    hist = client.get(f"{API}/agreements/{aid}/cycles", headers=auth(client, "reviewer")).json()
    assert [c["status"] for c in hist] == ["approved"] and hist[0]["expiry_before"] == end.isoformat()


def test_do_not_renew_keeps_the_approved_contract_and_creates_the_notice_task(client):
    aid = new_contract(client, "No Renewal")
    approve(client, aid)
    end, notice = date.today() + timedelta(days=80), date.today() + timedelta(days=20)
    set_dates(aid, expiry_date=end, renewal_type="automatic", notice_period_days=60, termination_notice_deadline=notice, dates_verified=True)
    assert get(client, aid)["renewal"]["decide_by"] == notice.isoformat()  # it renews by itself unless notice is sent
    assert client.post(f"{API}/agreements/{aid}/cycle", headers=auth(client, "finance"), json={"reason": "renewal"}).status_code == 403
    assert client.post(f"{API}/agreements/{aid}/cycle", headers=auth(client, "reviewer"), json={"reason": "renewal"}).status_code == 201
    assert client.post(f"{API}/agreements/{aid}/cycle", headers=auth(client, "reviewer"), json={"reason": "renewal"}).status_code == 409
    body = {"outcome": "not_renewed", "note": "Moving to another distributor"}
    assert client.post(f"{API}/agreements/{aid}/cycle/end", headers=auth(client, "reviewer"), json=body).status_code == 403  # Legal Head only
    assert client.post(f"{API}/agreements/{aid}/cycle/end", headers=auth(client, "legal_admin"), json=body).status_code == 200
    ag = get(client, aid)
    assert ag["status"] == "approved" and ag["renewal"]["state"] == "not_renewing"
    ob = client.get(f"{API}/obligations?agreement_id={aid}", headers=auth(client, "dept_user")).json()
    assert [(o["kind"], o["due_date"], o["status"]) for o in ob] == [("notice", notice.isoformat(), "open")]
    start_due_renewals()
    assert get(client, aid)["status"] == "approved"  # the decision stands


def test_uploading_a_new_draft_starts_an_amendment_that_can_be_withdrawn(client):
    aid = new_contract(client, "Amendment")
    approve(client, aid)
    end = date.today() + timedelta(days=700)
    set_dates(aid, expiry_date=end, dates_verified=True)
    before = get(client, aid)
    upload(client, "reviewer", sample_docs.novapack(), "Amendment_v2.docx", agreement_id=aid)
    ag = get(client, aid)
    assert ag["status"] == "re_analysis" and ag["cycle"]["reason"] == "amendment" and ag["cycle"]["base_version"] == 1
    assert ag["expiry_date"] != end.isoformat() and not ag["dates_verified"]  # read from the new version, to be checked
    # Going back to "approved" must never approve the new draft by the side door.
    assert move(client, "legal_admin", aid, "approved").status_code == 409
    body = {"outcome": "withdrawn", "note": "The other party dropped the change"}
    assert client.post(f"{API}/agreements/{aid}/cycle/end", headers=auth(client, "reviewer"), json=body).status_code == 403
    assert client.post(f"{API}/agreements/{aid}/cycle/end", headers=auth(client, "legal_admin"), json=body).status_code == 200
    ag = get(client, aid)
    assert ag["status"] == "approved" and ag["current_version_id"] == before["current_version_id"] and ag["risk_score"] == before["risk_score"]
    assert ag["expiry_date"] == end.isoformat() and ag["dates_verified"] and len(ag["versions"]) == 2


# ---------------------------------------------------------------- objections
def test_objections_block_approval_until_legal_decides(client):
    aid = new_contract(client, "Objections")
    rev, la, h = auth(client, "reviewer"), auth(client, "legal_admin"), auth(client, "dept_user")
    fin = auth(client, "finance")
    client.post(f"{API}/review-assignments", headers=la, json={"agreement_id": aid, "reviewer_id": user_id(client, "finance"), "role": "Finance Reviewer"})
    vid = get(client, aid)["current_version_id"]
    c = client.post(f"{API}/documents/{vid}/comments", headers=fin,
                    json={"text": "Finance cannot accept a 30 day payment term.", "clause_ref": "3", "is_objection": True}).json()
    oid = c["objection"]["id"]
    o = next(x for x in client.get(f"{API}/objections", headers=fin).json() if x["id"] == oid)
    assert o["status"] == "open" and o["clause_ref"] == "3" and o["owner"]["full_name"] == "Arjun Mehta" and not o["can_decide"]
    assert client.get(f"{API}/objections?agreement_id={aid}", headers=auth(client, "other_dept")).status_code == 403
    assert client.post(f"{API}/objections/{oid}/decision", headers=auth(client, "other_dept"), json={"action": "withdraw"}).status_code == 403

    blockers = [b for b in get(client, aid)["blockers"] if "payment term" in b["title"]]
    assert [b["type"] for b in blockers] == ["open_objection"]  # counted once, not also as a comment
    assert client.post(f"{API}/objections/{oid}/decision", headers=fin, json={"action": "accept", "note": "I agree with me"}).status_code == 403
    assert client.post(f"{API}/objections/{oid}/decision", headers=rev, json={"action": "overrule", "note": ""}).status_code == 400
    assert client.post(f"{API}/objections/{oid}/replies", headers=rev, json={"text": "The other side offers 45 days."}).status_code == 201
    r = client.post(f"{API}/objections/{oid}/decision", headers=rev, json={"action": "overrule", "note": "Agreed with the CFO on call"}).json()
    assert r["status"] == "overruled" and r["decided_by"] == "Arjun Mehta" and len(r["discussion"]) == 1
    assert not [b for b in get(client, aid)["blockers"] if "payment term" in b["title"]]
    # The raiser may reopen it, then withdraw it.
    assert client.post(f"{API}/objections/{oid}/decision", headers=h, json={"action": "reopen", "note": "Not mine to reopen"}).status_code == 403
    assert client.post(f"{API}/objections/{oid}/decision", headers=fin, json={"action": "reopen", "note": "The CFO did not agree"}).json()["status"] == "open"
    assert client.post(f"{API}/objections/{oid}/decision", headers=fin, json={"action": "withdraw"}).json()["status"] == "withdrawn"

    # An ordinary comment shows in the tracker until Legal turns it into an objection.
    cid = client.post(f"{API}/documents/{vid}/comments", headers=fin, json={"text": "Please clarify the penalty.", "clause_ref": "3"}).json()["id"]
    assert cid in {x["comment_id"] for x in client.get(f"{API}/tracker/comments", headers=rev).json()}
    assert client.post(f"{API}/comments/{cid}/objection", headers=h).status_code == 403
    r = client.post(f"{API}/comments/{cid}/objection", headers=rev)
    assert r.status_code == 201 and r.json()["raised_by"] == "Priya Sharma"
    assert client.post(f"{API}/comments/{cid}/objection", headers=rev).status_code == 409
    assert cid not in {x["comment_id"] for x in client.get(f"{API}/tracker/comments", headers=rev).json()}
    client.post(f"{API}/objections/{r.json()['id']}/decision", headers=rev, json={"action": "accept", "note": "Clarified in clause 3"})


def test_finance_asking_for_changes_is_tracked_as_an_objection(client):
    aid = new_contract(client, "Signoff Objection")
    fin, la = auth(client, "finance"), auth(client, "legal_admin")
    move(client, "reviewer", aid, "under_review")
    move(client, "reviewer", aid, "awaiting_approval")

    def finance_task():
        return next(t["id"] for t in client.get(f"{API}/agreements/{aid}/approval-chain", headers=la).json()["tasks"] if t["step_name"].startswith("Finance"))
    r = client.post(f"{API}/agreements/{aid}/approval-tasks/{finance_task()}", headers=fin, json={"decision": "changes_requested", "comment": "Cap the surcharge."})
    assert r.status_code == 200
    ob = client.get(f"{API}/objections?agreement_id={aid}", headers=la).json()
    assert [(o["source"], o["status"], o["text"]) for o in ob] == [("signoff", "open", "Cap the surcharge.")]
    move(client, "reviewer", aid, "under_review")
    r = client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, "reviewer"), json={"to_status": "awaiting_approval"})
    assert r.status_code == 409 and any(b["type"] == "open_objection" for b in r.json()["error"]["details"]["blockers"])
    move(client, "reviewer", aid, "awaiting_approval")
    client.post(f"{API}/agreements/{aid}/approval-tasks/{finance_task()}", headers=fin, json={"decision": "approve"})
    assert client.get(f"{API}/objections?agreement_id={aid}", headers=la).json()[0]["status"] == "accepted"  # Finance signed off in the next round


def test_deleting_a_contract_with_tracking_records(client):
    aid = new_contract(client, "Delete Me")
    approve(client, aid)
    client.post(f"{API}/agreements/{aid}/cycle", headers=auth(client, "reviewer"), json={"reason": "amendment"})
    assert client.delete(f"{API}/agreements/{aid}", headers=auth(client, "admin")).status_code == 200
    for path in ("objections", "obligations", "renewals", "tracker/comments"):
        assert client.get(f"{API}/{path}", headers=auth(client, "admin")).status_code == 200
    assert Objection and Obligation and ReviewCycle
