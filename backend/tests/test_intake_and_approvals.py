"""SOW step 3: contract request intake, then routing to the finance and business approvers before the Legal Head's final approval."""
from datetime import date, timedelta

from app.utils import sample_docs
from tests.conftest import auth
from tests.test_api import API, dept_id, upload, user_id

state: dict = {}


def test_request_lists_missing_information_before_it_reaches_legal(client):
    h = auth(client, "dept_user")
    chk = client.post(f"{API}/contract-requests/check", headers=h, json={}).json()
    assert not chk["ready"]
    assert {m["field"] for m in chk["missing"]} == {"title", "contract_type", "counterparty", "contract_value", "purpose",
                                                     "jurisdiction", "required_by"}
    # Saved as a draft; submitting with gaps is refused and names each gap.
    r = client.post(f"{API}/contract-requests", headers=h, json={"title": "Cold-chain logistics", "contract_type": "Logistics Agreement",
                                                                  "purpose": "Trucks"})
    assert r.status_code == 201 and r.json()["status"] == "draft"
    rid = r.json()["id"]
    r = client.patch(f"{API}/contract-requests/{rid}", headers=h, json={"title": "Cold-chain logistics", "contract_type": "Logistics Agreement",
                                                                         "purpose": "Trucks", "submit": True})
    assert r.status_code == 400
    assert {m["field"] for m in r.json()["error"]["details"]["missing"]} == {"counterparty", "contract_value", "purpose", "jurisdiction",
                                                                             "required_by"}
    # Legal does not see drafts.
    assert all(x["id"] != rid for x in client.get(f"{API}/contract-requests", headers=auth(client, "legal_admin")).json())

    full = {"title": "Cold-chain logistics", "contract_type": "Logistics Agreement", "counterparty": "FrostLine Logistics Pvt. Ltd.",
            "contract_value": 2500000, "purpose": "Temperature-controlled transport of vaccines from the Baddi plant to West region depots.",
            "jurisdiction": "India, courts of Mumbai", "required_by": (date.today() + timedelta(days=2)).isoformat(), "submit": True}
    r = client.patch(f"{API}/contract-requests/{rid}", headers=h, json=full)
    assert r.status_code == 200 and r.json()["status"] == "submitted"
    assert any("usual review time" in w["message"] for w in r.json()["check"]["warnings"])  # only two days left
    state["rid"] = rid

    # Visibility: Legal and the requester's department see it; another department does not.
    assert client.get(f"{API}/contract-requests/{rid}", headers=auth(client, "other_dept")).status_code == 403
    assert client.get(f"{API}/contract-requests/{rid}", headers=auth(client, "legal_admin")).json()["can_decide"]
    # Once with Legal it can't be edited, and only Legal decides.
    assert client.patch(f"{API}/contract-requests/{rid}", headers=h, json=full).status_code == 409
    assert client.post(f"{API}/contract-requests/{rid}/decision", headers=h, json={"action": "accept"}).status_code == 403


def test_legal_sends_back_then_accepts_and_the_upload_fulfils_the_request(client):
    rid, la, h = state["rid"], auth(client, "legal_admin"), auth(client, "dept_user")
    assert client.post(f"{API}/contract-requests/{rid}/decision", headers=la, json={"action": "more_info"}).status_code == 400
    r = client.post(f"{API}/contract-requests/{rid}/decision", headers=la, json={"action": "more_info", "note": "Which depots and volumes?"})
    assert r.json()["status"] == "more_info_needed"
    req = client.get(f"{API}/contract-requests/{rid}", headers=h).json()
    assert req["can_edit"] and req["legal_note"] == "Which depots and volumes?"
    # Uploading against a request Legal has not accepted is refused.
    r = client.post(f"{API}/documents/upload", headers=h, data={"request_id": rid},
                    files=[("files", ("c.docx", sample_docs.distribution(), "application/octet-stream"))])
    assert r.status_code == 409
    body = {k: req[k] for k in ("title", "contract_type", "counterparty", "contract_value", "purpose", "jurisdiction", "required_by")}
    # Re-checking the request being edited does not report it as its own duplicate; a new one like it is still flagged.
    def dup(params):
        chk = client.post(f"{API}/contract-requests/check", headers=h, json=body, params=params).json()
        return any("is already open" in w["message"] for w in chk["warnings"])
    assert not dup({"request_id": rid}) and dup({})
    body["notes"] = "Pune and Ahmedabad depots, about 40 shipments a month."
    assert client.patch(f"{API}/contract-requests/{rid}", headers=h, json=body | {"submit": True}).json()["status"] == "submitted"
    assert client.post(f"{API}/contract-requests/{rid}/decision", headers=la, json={"action": "accept"}).json()["status"] == "accepted"

    item = upload(client, "dept_user", sample_docs.distribution(), "FrostLine_Logistics.docx", request_id=rid, title="Cold-chain Logistics — FrostLine",
                  agreement_type="Logistics Agreement", counterparty="FrostLine Logistics Pvt. Ltd.", department_id=dept_id(client, "Supply Chain"),
                  assigned_reviewer_id=user_id(client, "reviewer"))
    aid = item["agreement"]["id"]
    req = client.get(f"{API}/contract-requests/{rid}", headers=h).json()
    assert req["status"] == "contract_uploaded" and req["agreement"]["id"] == aid
    ag = client.get(f"{API}/agreements/{aid}", headers=auth(client, "reviewer")).json()
    assert ag["request"]["request_code"] == req["request_code"]
    state["aid"] = aid


def test_finance_and_business_owner_sign_off_before_the_legal_head_approves(client):
    aid, la, rev = state["aid"], auth(client, "legal_admin"), auth(client, "reviewer")
    assert client.post(f"{API}/review-assignments", headers=la, json={"agreement_id": aid, "reviewer_id": user_id(client, "finance"),
                                                                       "role": "Finance Reviewer"}).status_code == 201
    assert client.post(f"{API}/agreements/{aid}/transition", headers=rev, json={"to_status": "under_review"}).status_code == 200
    assert client.post(f"{API}/agreements/{aid}/transition", headers=rev,
                       json={"to_status": "awaiting_approval", "override_warnings": True}).status_code == 200

    chain = client.get(f"{API}/agreements/{aid}/approval-chain", headers=la).json()
    steps = {t["step_name"]: t for t in chain["tasks"]}
    assert list(steps) == ["Finance sign-off", "Business owner sign-off", "Legal Head final approval"]
    assert steps["Finance sign-off"]["approver"]["full_name"] == "Priya Sharma"  # the assigned finance reviewer
    assert steps["Business owner sign-off"]["approver"]["full_name"] == "Meera Joshi"  # raised the request and owns the agreement
    assert steps["Legal Head final approval"]["is_final"] and not chain["ready_for_final"]
    fin, biz = steps["Finance sign-off"]["id"], steps["Business owner sign-off"]["id"]

    # Each sign-off belongs to its approver; management only monitors.
    assert client.post(f"{API}/agreements/{aid}/approval-tasks/{biz}", headers=auth(client, "finance"), json={"decision": "approve"}).status_code == 403
    assert client.post(f"{API}/agreements/{aid}/approval-tasks/{fin}", headers=auth(client, "approver"), json={"decision": "approve"}).status_code == 403
    assert client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, "approver"),
                       json={"to_status": "approved", "override_warnings": True}).status_code == 403
    # Finance sees it in its approvals list because it is waiting for them.
    mine = [a for a in client.get(f"{API}/approvals/pending", headers=auth(client, "finance")).json() if a["id"] == aid]
    assert mine and mine[0]["my_signoff"]

    # The Legal Head cannot give final approval while sign-offs are outstanding.
    r = client.post(f"{API}/agreements/{aid}/transition", headers=la, json={"to_status": "approved", "override_warnings": True})
    assert r.status_code == 409 and len(r.json()["error"]["details"]["pending_signoffs"]) == 2

    # The business owner signs off; Finance asks for changes, which sends the agreement back.
    assert client.post(f"{API}/agreements/{aid}/approval-tasks/{biz}", headers=auth(client, "dept_user"), json={"decision": "approve"}).status_code == 200
    assert client.post(f"{API}/agreements/{aid}/approval-tasks/{fin}", headers=auth(client, "finance"),
                       json={"decision": "changes_requested"}).status_code == 400
    r = client.post(f"{API}/agreements/{aid}/approval-tasks/{fin}", headers=auth(client, "finance"),
                    json={"decision": "changes_requested", "comment": "Rates exceed the approved budget; cap the fuel surcharge."})
    assert r.status_code == 200 and r.json()["agreement"]["status"] == "changes_requested"

    # Next round: a new chain. The Legal Head may skip Finance with a reason (within delegated authority).
    assert client.post(f"{API}/agreements/{aid}/transition", headers=rev, json={"to_status": "under_review"}).status_code == 200
    assert client.post(f"{API}/agreements/{aid}/transition", headers=rev,
                       json={"to_status": "awaiting_approval", "override_warnings": True}).status_code == 200
    steps = {t["step_name"]: t for t in client.get(f"{API}/agreements/{aid}/approval-chain", headers=la).json()["tasks"]}
    assert {t["status"] for t in steps.values()} == {"pending"}
    assert client.post(f"{API}/agreements/{aid}/approval-tasks/{steps['Finance sign-off']['id']}", headers=rev,
                       json={"decision": "skip", "comment": "x"}).status_code == 403
    assert client.post(f"{API}/agreements/{aid}/approval-tasks/{steps['Finance sign-off']['id']}", headers=la,
                       json={"decision": "skip", "comment": "Fuel surcharge capped; within Legal's delegated limit."}).status_code == 200
    assert client.post(f"{API}/agreements/{aid}/approval-tasks/{steps['Business owner sign-off']['id']}", headers=auth(client, "dept_user"),
                       json={"decision": "approve"}).status_code == 200
    assert client.get(f"{API}/agreements/{aid}/approval-chain", headers=la).json()["ready_for_final"]
    r = client.post(f"{API}/agreements/{aid}/transition", headers=la, json={"to_status": "approved", "comment": "Approved.", "override_warnings": True})
    assert r.status_code == 200 and r.json()["agreement"]["status"] == "approved"
    final = {t["step_name"]: t for t in client.get(f"{API}/agreements/{aid}/approval-chain", headers=la).json()["tasks"]}
    assert final["Legal Head final approval"]["status"] == "approved" and final["Legal Head final approval"]["decided_by"] == "Kavita Rao"
    hist = client.get(f"{API}/agreements/{aid}/approvals", headers=la).json()
    assert sum(x["action"] == "signoff" for x in hist) == 4


def test_only_legal_moves_the_review_stage(client):
    """SOW: finance, procurement and compliance comment and sign off; the Legal team runs the review."""
    la, fin, rev = auth(client, "legal_admin"), auth(client, "finance"), auth(client, "reviewer")
    aid = upload(client, "reviewer", sample_docs.distribution(), "Stage_Check.docx", title="Stage check", agreement_type="Distribution Agreement",
                 counterparty="Stage Check Ltd.")["agreement"]["id"]
    r = client.post(f"{API}/review-assignments", headers=la, json={"agreement_id": aid, "reviewer_id": user_id(client, "finance"),
                                                                    "role": "Finance Reviewer"})
    before = client.get(f"{API}/agreements/{aid}", headers=fin).json()
    assert not before["capabilities"]["transition"] and before["capabilities"]["comment"]
    # Finance starts its own task; the agreement stays where it is until Legal starts the review.
    assert client.patch(f"{API}/review-assignments/{r.json()['id']}", headers=fin, json={"status": "in_progress"}).json()["status"] == "in_progress"
    assert client.get(f"{API}/agreements/{aid}", headers=fin).json()["status"] == before["status"] != "under_review"
    assert client.post(f"{API}/agreements/{aid}/transition", headers=fin, json={"to_status": "under_review"}).status_code == 403
    assert client.post(f"{API}/agreements/{aid}/transition", headers=rev, json={"to_status": "under_review"}).status_code == 200
    # AI findings: Finance objects by commenting; only Legal accepts or dismisses them, since dismissing clears an approval blocker.
    vid = before["current_version_id"]
    finding = {"title": "Long payment term", "category": "Payment", "severity": "High", "reason": "90 days is too long"}
    assert client.post(f"{API}/documents/{vid}/risks", headers=fin, json=finding).status_code == 403
    assert client.post(f"{API}/documents/{vid}/risks", headers=rev, json=finding).status_code == 201
    risk = client.get(f"{API}/documents/{vid}/risks", headers=fin).json()["findings"][0]["id"]
    assert client.patch(f"{API}/risks/{risk}", headers=fin, json={"action": "dismiss", "note": "Fine by us"}).status_code == 403
    assert client.post(f"{API}/documents/{vid}/comments", headers=fin, json={"text": "Finance objects to this payment term."}).status_code in (200, 201)
    assert client.patch(f"{API}/risks/{risk}", headers=rev, json={"action": "dismiss", "note": "Not relevant"}).status_code == 200
