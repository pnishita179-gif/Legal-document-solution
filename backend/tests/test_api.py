"""End-to-end API tests: auth, RBAC, upload → processing, comments, resolution, workflow, reports, notifications, RAG."""
import json

import pytest

from app.utils import sample_docs
from tests.conftest import TEST_USERS, auth

API = "/api/v1"
DOCX_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
state: dict = {}


def dept_id(client, name):
    return next(d["id"] for d in client.get(f"{API}/departments", headers=auth(client, "admin")).json() if d["name"] == name)


def user_id(client, who):
    users = client.get(f"{API}/users?page_size=100", headers=auth(client, "admin")).json()["items"]
    return next(u["id"] for u in users if u["email"] == TEST_USERS[who][0])


# ---------------------------------------------------------------- auth
def test_login_refresh_logout(client):
    r = client.post(f"{API}/auth/login", json={"email": "reviewer@test.local", "password": "wrong-password"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"
    r = client.post(f"{API}/auth/login", json={"email": "reviewer@test.local", "password": "Test-Password-123"})
    body = r.json()
    assert r.status_code == 200 and "Legal Reviewer" in body["user"]["roles"]
    r2 = client.post(f"{API}/auth/refresh", json={"refresh_token": body["refresh_token"]})
    assert r2.status_code == 200
    # refresh tokens rotate: the old one is revoked
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": body["refresh_token"]}).status_code == 401
    assert client.get(f"{API}/auth/me").status_code == 401


def test_password_reset_flow(client):
    r = client.post(f"{API}/auth/forgot-password", json={"email": "nobody@test.local"})
    assert r.status_code == 200 and "dev_reset_link" not in r.json()


def test_backend_enforces_permissions(client):
    assert client.post(f"{API}/users", headers=auth(client, "reviewer"),
                       json={"email": "x@test.local", "full_name": "X Y", "password": "Abcdefghij1", "roles": ["Department User"]}).status_code == 403
    assert client.put(f"{API}/settings/risk.thresholds", headers=auth(client, "dept_user"), json={"value": {"high": 50, "medium": 20}}).status_code == 403
    assert client.get(f"{API}/audit-logs", headers=auth(client, "dept_user")).status_code == 403


# ---------------------------------------------------------------- upload & processing
def upload(client, who, data, name, **form):
    files = [("files", (name, data, DOCX_CT if name.endswith(".docx") else "application/pdf"))]
    r = client.post(f"{API}/documents/upload", headers=auth(client, who), files=files, data=form)
    assert r.status_code == 201, r.text
    return r.json()["items"][0]


def test_upload_validation(client):
    r = client.post(f"{API}/documents/upload", headers=auth(client, "dept_user"), files=[("files", ("evil.exe", b"MZ...", "application/octet-stream"))])
    assert r.status_code == 400
    r = client.post(f"{API}/documents/upload", headers=auth(client, "dept_user"), files=[("files", ("fake.docx", b"not a zip", DOCX_CT))])
    assert r.status_code == 400 and "DOCX" in r.json()["error"]["message"]


def test_upload_and_process_v1(client):
    item = upload(client, "procurement", sample_docs.apex_v1(), "apex_v1.docx", title="Apex Logistics", agreement_type="Vendor Agreement",
                  department_id=dept_id(client, "Procurement"), counterparty="Apex", assigned_reviewer_id=user_id(client, "reviewer"))
    aid = item["agreement"]["id"]
    state["aid"] = aid
    ag = client.get(f"{API}/agreements/{aid}", headers=auth(client, "reviewer")).json()
    assert ag["latest_job"]["status"] == "completed" and ag["latest_job"]["progress"] == 100
    assert ag["status"] == "assigned_for_legal_review"
    assert ag["counts"]["comments"] == 6
    state["v1"] = ag["current_version_id"]


def test_metadata_never_fabricated(client):
    md = {m["field_name"]: m for m in client.get(f"{API}/documents/{state['v1']}/metadata", headers=auth(client, "reviewer")).json()}
    assert md["effective_date"]["value"] == "2026-02-01"
    assert "Corona Remedies Limited" in md["parties"]["value"]
    assert md["data_protection"]["value"] is None and md["data_protection"]["verification_status"] == "not_found"
    assert md["expiry_date"]["verification_status"] == "derived_requires_review"


def test_document_level_access(client):
    aid = state["aid"]
    assert client.get(f"{API}/agreements/{aid}", headers=auth(client, "other_dept")).status_code == 403
    items = client.get(f"{API}/agreements", headers=auth(client, "other_dept")).json()["items"]
    assert all(i["id"] != aid for i in items)
    assert client.get(f"{API}/agreements/{aid}", headers=auth(client, "procurement")).status_code == 200
    assert client.delete(f"{API}/agreements/{aid}", headers=auth(client, "procurement")).status_code == 403


def test_comments_api_and_replies(client):
    r = client.get(f"{API}/documents/{state['v1']}/comments", headers=auth(client, "reviewer")).json()
    fin = next(c for c in r["items"] if c["text"].startswith("Change payment"))
    assert fin["replies"][0]["author"] == "Arjun Mehta" and fin["clause_ref"] == "5"
    assert any(c["in_table"] for c in r["items"])
    # finance is neither in the owning department nor assigned → no access to this agreement
    assert client.post(f"{API}/comments/{fin['id']}/replies", headers=auth(client, "finance"), json={"text": "Thanks"}).status_code == 403
    rep = client.post(f"{API}/comments/{fin['id']}/replies", headers=auth(client, "procurement"), json={"text": "Thanks"})
    assert rep.status_code == 201
    new = client.post(f"{API}/documents/{state['v1']}/comments", headers=auth(client, "reviewer"), json={"text": "Review GST clause", "clause_ref": "5"})
    assert new.status_code == 201 and new.json()["source"] == "app"


def test_risk_review_actions(client):
    r = client.get(f"{API}/documents/{state['v1']}/risks", headers=auth(client, "reviewer")).json()
    titles = {f["title"] for f in r["findings"]}
    assert "Unlimited liability" in titles and "Missing termination provisions" in titles and 0 <= r["score"] <= 100
    f = next(x for x in r["findings"] if x["title"] == "Missing force majeure")
    assert client.patch(f"{API}/risks/{f['id']}", headers=auth(client, "reviewer"), json={"action": "dismiss"}).status_code == 400
    ok = client.patch(f"{API}/risks/{f['id']}", headers=auth(client, "reviewer"), json={"action": "dismiss", "note": "Not relevant"})
    assert ok.json()["review_status"] == "dismissed"
    assert client.patch(f"{API}/risks/{f['id']}", headers=auth(client, "dept_user"), json={"action": "accept"}).status_code == 403


def test_revisions_comparison_and_resolution(client):
    aid = state["aid"]
    upload(client, "reviewer", sample_docs.apex_v2(), "apex_v2.docx", agreement_id=aid, change_note="vendor markup")
    ag = client.get(f"{API}/agreements/{aid}", headers=auth(client, "reviewer")).json()
    assert ag["current_version"] == 2 and ag["status"] == "re_analysis"
    state["v2"] = ag["current_version_id"]
    tc = client.get(f"{API}/documents/{state['v2']}/tracked-changes", headers=auth(client, "reviewer")).json()
    assert {"insertion", "deletion", "move_from", "move_to"} <= set(tc["types"]) and "Apex Legal Team" in tc["authors"]
    res = client.get(f"{API}/comment-resolutions?agreement_id={aid}", headers=auth(client, "reviewer")).json()
    st = {i["original_comment"]: i for i in res["items"]}
    assert st["Change payment from 60 days to 30 days."]["ai_status"] == "Addressed"
    assert st["Change payment from 60 days to 30 days."]["word_status"] == "resolved"
    assert st["Add a termination clause."]["ai_status"] == "Addressed"
    assert st["Introduce a reasonable liability cap."]["ai_status"] == "Partially Addressed"
    assert st["Clarify vendor delivery responsibilities."]["ai_status"] == "Unresolved"
    comp = client.post(f"{API}/comparisons", headers=auth(client, "reviewer"), json={"base_version_id": state["v1"], "target_version_id": state["v2"]}).json()
    assert comp["stats"]["added"] >= 1 and comp["stats"]["modified"] >= 3
    rep = client.get(f"{API}/comparisons/{comp['id']}/report?format=pdf", headers=auth(client, "reviewer"))
    assert rep.status_code == 200 and rep.content[:4] == b"%PDF"
    # human override requires a reason and is kept separate from the AI status
    rid = st["Clarify vendor delivery responsibilities."]["id"]
    assert client.post(f"{API}/comment-resolutions/{rid}/override", headers=auth(client, "reviewer"), json={"status": "Addressed", "reason": ""}).status_code == 422
    o = client.post(f"{API}/comment-resolutions/{rid}/override", headers=auth(client, "reviewer"),
                    json={"status": "Requires Verification", "reason": "Vendor says Schedule A covers it; checking."}).json()
    assert o["human_status"] == "Requires Verification" and o["ai_status"] == "Unresolved"
    assert client.post(f"{API}/comment-resolutions/{rid}/override", headers=auth(client, "dept_user"),
                       json={"status": "Addressed", "reason": "because I say so"}).status_code == 403


def test_reopened_and_conflicting_feedback(client):
    aid = state["aid"]
    upload(client, "reviewer", sample_docs.apex_v3(), "apex_v3.docx", agreement_id=aid)
    res = client.get(f"{API}/comment-resolutions?agreement_id={aid}", headers=auth(client, "reviewer")).json()
    st = {i["original_comment"]: i for i in res["items"]}
    assert st["Change payment from 60 days to 30 days."]["ai_status"] == "Reopened"
    assert st["Payment must be within 30 days as per treasury policy."]["ai_status"] == "Conflicting Feedback"
    assert res["conflicts"] and res["conflicts"][0]["topic"] == "payment"
    cid = res["conflicts"][0]["id"]
    assert client.patch(f"{API}/feedback-conflicts/{cid}", headers=auth(client, "reviewer"), json={"resolve": True}).status_code == 400
    ok = client.patch(f"{API}/feedback-conflicts/{cid}", headers=auth(client, "reviewer"),
                      json={"agreed_requirement": "45 days agreed in steering meeting", "resolve": True})
    assert ok.json()["status"] == "resolved"
    hist = client.get(f"{API}/comment-resolutions/{st['Change payment from 60 days to 30 days.']['id']}/history", headers=auth(client, "reviewer")).json()
    assert [h["status"] for h in hist][-3:] == ["Unresolved", "Addressed", "Reopened"]
    v3 = client.get(f"{API}/agreements/{aid}", headers=auth(client, "reviewer")).json()["current_version_id"]
    new = [f for f in client.get(f"{API}/documents/{v3}/risks", headers=auth(client, "reviewer")).json()["findings"] if f["is_new_in_version"]]
    assert {"Unfavourable jurisdiction", "Automatic renewal"} <= {f["title"] for f in new}


def test_open_points_per_clause(client):
    aid = state["aid"]
    # v2: its own tracked changes are pending; v1 had none in its file.
    v2 = client.get(f"{API}/agreements/{aid}/open-points?version_id={state['v2']}", headers=auth(client, "reviewer")).json()
    assert v2["previous_version"] == 1 and v2["totals"]["pending_changes"] > 0
    assert sum(v2["totals"]["previous_changes"].values()) == 0
    # v3: v2's 60 -> 30 days payment change was rejected, the liability wording was accepted.
    op = client.get(f"{API}/agreements/{aid}/open-points", headers=auth(client, "reviewer")).json()
    assert op["version"] == 3 and op["totals"]["pending_changes"] == 0
    by_ref = {g["clause_ref"]: g for g in op["clauses"]}
    pay = {c["text"].strip(): c["outcome"] for c in by_ref["5"]["previous_changes"]}
    assert pay["thirty (30)"] == "rejected" and pay["sixty (60)"] == "rejected"
    assert {c["outcome"] for c in by_ref["6"]["previous_changes"]} == {"accepted"}
    # Open comments from every round are grouped under their clause.
    assert any(c["text"] == "Change payment from 60 days to 30 days." and c["raised_in_version"] == 1 for c in by_ref["5"]["open_comments"])
    # The request to add a termination clause was made on another clause and is now answered in clause 10.
    assert any(m["from_clause"] != "10" for m in by_ref["10"]["moved_comments"])
    # Access is enforced like the agreement itself.
    assert client.get(f"{API}/agreements/{aid}/open-points", headers=auth(client, "other_dept")).status_code == 403


def test_workflow_requires_human_approver_and_blocks_on_open_risks(client):
    aid = state["aid"]
    h = auth(client, "reviewer")
    r = client.post(f"{API}/agreements/{aid}/transition", headers=h, json={"to_status": "approved"})
    assert r.status_code == 409  # not reachable from re_analysis
    r = client.post(f"{API}/agreements/{aid}/transition", headers=h, json={"to_status": "awaiting_approval"})
    assert r.status_code == 409 and r.json()["error"]["details"]["requires_confirmation"]
    r = client.post(f"{API}/agreements/{aid}/transition", headers=h, json={"to_status": "awaiting_approval", "override_warnings": True})
    assert r.status_code == 200
    assert client.post(f"{API}/agreements/{aid}/transition", headers=h, json={"to_status": "approved"}).status_code == 403
    # SOW: management monitors and does not approve; the Legal Head gives the final approval.
    assert client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, "approver"), json={"to_status": "approved"}).status_code == 403
    r = client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, "legal_admin"), json={"to_status": "approved"})
    assert r.status_code == 409 and "blocked" in r.json()["error"]["message"]
    r = client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, "legal_admin"),
                    json={"to_status": "changes_requested", "comment": "Resolve payment conflict and liability cap."})
    assert r.status_code == 200 and r.json()["agreement"]["status"] == "changes_requested"
    hist = client.get(f"{API}/agreements/{aid}/approvals", headers=h).json()
    assert any(x["action"] == "changes_requested" for x in hist)


def test_notifications_delivered(client):
    n = client.get(f"{API}/notifications", headers=auth(client, "reviewer")).json()
    types = {i["type"] for i in n["items"]}
    assert {"review_assignment", "processing_complete", "revised_upload", "unresolved_comments"} <= types and n["unread_count"] > 0
    nid = n["items"][0]["id"]
    assert client.post(f"{API}/notifications/{nid}/read", headers=auth(client, "reviewer")).status_code == 200


def test_reports(client):
    h = auth(client, "reviewer")
    j = client.get(f"{API}/reports/consolidated?agreement_id={state['aid']}", headers=h).json()
    headings = [s["heading"] for s in j["sections"]]
    assert any("Comment resolution" in x for x in headings) and any("Tracked changes" in x for x in headings)
    assert client.get(f"{API}/reports/consolidated?agreement_id={state['aid']}&format=pdf", headers=h).content[:4] == b"%PDF"
    x = client.get(f"{API}/reports/risk?agreement_id={state['aid']}&format=xlsx", headers=h)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert client.get(f"{API}/reports/contract_expiry?format=pdf", headers=h).status_code == 200


def test_dashboard_from_data(client):
    d = client.get(f"{API}/dashboard", headers=auth(client, "admin")).json()
    assert d["kpis"]["total_agreements"] >= 1 and d["kpis"]["unresolved_comments"] >= 1


def test_knowledge_base_and_assistant(client):
    files = [("file", ("policy.docx", sample_docs.vendor_template(), DOCX_CT))]
    r = client.post(f"{API}/knowledge-base", headers=auth(client, "legal_admin"), files=files,
                    data={"title": "Vendor Standard", "doc_type": "template", "access_level": "legal"})
    assert r.status_code == 201
    kb = client.get(f"{API}/knowledge-base/{r.json()['id']}", headers=auth(client, "legal_admin")).json()
    assert kb["index_status"] == "indexed" and kb["chunk_count"] > 3
    hits = client.get(f"{API}/knowledge-base/search?q=liability cap twelve months", headers=auth(client, "reviewer")).json()
    assert hits and "liability" in hits[0]["text"].lower()
    # legal-only document invisible to department users
    assert client.get(f"{API}/knowledge-base/{r.json()['id']}", headers=auth(client, "dept_user")).status_code == 404
    with client.stream("POST", f"{API}/assistant/chat", headers=auth(client, "reviewer"),
                       json={"message": "Which reviewer comments are pending?", "agreement_id": state["aid"]}) as s:
        events = [json.loads(line[5:]) for line in s.iter_lines() if line.startswith("data:")]
    done = events[-1]
    assert done["type"] == "done" and "Clarify vendor delivery" in done["content"]
    with client.stream("POST", f"{API}/assistant/chat", headers=auth(client, "reviewer"),
                       json={"message": "What are the termination conditions?", "agreement_id": state["aid"]}) as s:
        events = [json.loads(line[5:]) for line in s.iter_lines() if line.startswith("data:")]
    meta = next(e for e in events if e["type"] == "meta")
    assert meta["mode"] in ("demo", "watsonx") and meta["sources"] == [] and 0 < len(events[-1]["content"]) < 600


def test_assistant_respects_permissions(client):
    with client.stream("POST", f"{API}/assistant/chat", headers=auth(client, "other_dept"), json={"message": "Show agreements containing unlimited liability."}) as s:
        events = [json.loads(line[5:]) for line in s.iter_lines() if line.startswith("data:")]
    assert "Apex" not in events[-1]["content"]
    r = client.post(f"{API}/assistant/chat", headers=auth(client, "other_dept"), json={"message": "Summarize", "agreement_id": state["aid"]})
    assert r.status_code == 403
