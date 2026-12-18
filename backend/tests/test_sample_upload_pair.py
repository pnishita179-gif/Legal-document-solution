"""The manual upload test pair in sample_documents/test_upload behaves exactly as its testing guide (README.md there) says."""
from app.utils import sample_docs
from tests.conftest import auth
from tests.test_api import API, dept_id, upload, user_id


def test_supply_agreement_pair(client):
    # ---- version 1
    item = upload(client, "procurement", sample_docs.sunrise_v1(), "supply_agreement_v1_upload_first.docx",
                  title="Raw Material Supply Agreement", agreement_type="Vendor Agreement",
                  department_id=dept_id(client, "Procurement"), counterparty="Sunrise Fine Chemicals",
                  assigned_reviewer_id=user_id(client, "reviewer"))
    aid = item["agreement"]["id"]
    ag = client.get(f"{API}/agreements/{aid}", headers=auth(client, "reviewer")).json()
    v1 = ag["current_version_id"]
    assert ag["status"] == "assigned_for_legal_review"
    assert ag["risk_score"] == 97.4 and ag["risk_level"] == "High"
    assert ag["counts"]["comments"] == 6
    titles = {f["title"] for f in client.get(f"{API}/documents/{v1}/risks", headers=auth(client, "reviewer")).json()["findings"]}
    assert titles == {"Excessive penalty", "Missing confidentiality provisions", "Unlimited liability", "Automatic renewal",
                      "Liability clause without a cap", "Payment period deviates from the 30-day standard", "Unfavourable jurisdiction"}
    md = {m["field_name"]: m for m in client.get(f"{API}/documents/{v1}/metadata", headers=auth(client, "reviewer")).json()}
    assert md["effective_date"]["value"] == "2026-12-01" and md["expiry_date"]["value"] == "2029-11-30"
    assert md["notice_period"]["value"] == "60 days"

    # ---- version 2 (vendor revision)
    upload(client, "procurement", sample_docs.sunrise_v2(), "supply_agreement_v2_upload_as_revision.docx", agreement_id=aid,
           change_note="Vendor revision")
    ag = client.get(f"{API}/agreements/{aid}", headers=auth(client, "reviewer")).json()
    v2 = ag["current_version_id"]
    assert ag["current_version"] == 2 and ag["risk_score"] == 26.0 and ag["risk_level"] == "Medium"
    titles2 = {f["title"] for f in client.get(f"{API}/documents/{v2}/risks", headers=auth(client, "reviewer")).json()["findings"]}
    assert titles2 == {"Excessive penalty", "Automatic renewal"}
    tc = client.get(f"{API}/documents/{v2}/tracked-changes", headers=auth(client, "reviewer")).json()
    assert {"insertion", "deletion"} <= set(tc["types"]) and tc["authors"] == ["Sunrise Legal"]

    res = {i["original_comment"]: i for i in client.get(f"{API}/comment-resolutions?agreement_id={aid}",
                                                        headers=auth(client, "reviewer")).json()["items"]}
    expected = {
        "Change payment from 45 days to 30 days.": ("Addressed", "resolved"),
        "Introduce a reasonable liability cap.": ("Addressed", "comment_removed"),
        "Add a confidentiality clause.": ("Addressed", "comment_removed"),
        "Reduce the delivery lead time to 7 days.": ("Partially Addressed", "open"),
        "Remove “penalty of 2% per day” from this clause.": ("Unresolved", "open"),
        "Clarify the quality inspection responsibilities.": ("Requires Verification", "comment_removed"),
    }
    assert {k: (v["ai_status"], v["word_status"]) for k, v in res.items()} == expected

    comp = client.post(f"{API}/comparisons", headers=auth(client, "reviewer"), json={"base_version_id": v1, "target_version_id": v2}).json()
    assert comp["stats"]["modified"] == 5 and comp["stats"]["added"] == 1
    assert len(comp["risk_changes"]["resolved_risks"]) == 5 and comp["risk_changes"]["new_risks"] == []
    notes = " ".join((it.get("semantic_change") or {}).get("explanation") or "" for it in comp["items"])
    assert "Payment period changes from 45 to 30 days." in notes
    assert "A liability cap is introduced." in notes and "360 days" not in notes

    # ---- approval is blocked: the penalty is still a High risk and three comments are not addressed
    assert client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, "reviewer"), json={"to_status": "under_review"}).status_code == 200
    r = client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, "reviewer"), json={"to_status": "awaiting_approval"})
    assert r.status_code == 409
    blockers = r.json()["error"]["details"]["blockers"]
    assert sum(b["type"] == "high_risk" for b in blockers) == 1 and sum(b["type"] == "unresolved_comment" for b in blockers) == 3


def test_supply_agreement_v3_clears_approval(client):
    """Version 3 fixes the open points; after a person verifies the inspection comment, the contract can be approved."""
    item = upload(client, "procurement", sample_docs.sunrise_v1(), "v1.docx", title="Raw Material Supply Agreement",
                  agreement_type="Vendor Agreement", department_id=dept_id(client, "Procurement"),
                  counterparty="Sunrise Fine Chemicals", assigned_reviewer_id=user_id(client, "reviewer"))
    aid = item["agreement"]["id"]
    upload(client, "procurement", sample_docs.sunrise_v2(), "v2.docx", agreement_id=aid, change_note="Vendor revision")
    v2 = client.get(f"{API}/agreements/{aid}", headers=auth(client, "reviewer")).json()["current_version_id"]
    upload(client, "procurement", sample_docs.sunrise_v3(), "v3.docx", agreement_id=aid, change_note="Vendor final revision")
    ag = client.get(f"{API}/agreements/{aid}", headers=auth(client, "reviewer")).json()
    v3 = ag["current_version_id"]
    assert ag["current_version"] == 3 and ag["risk_score"] == 0.0 and ag["risk_level"] == "Low"
    assert client.get(f"{API}/documents/{v3}/risks", headers=auth(client, "reviewer")).json()["findings"] == []

    res = {i["original_comment"]: (i["ai_status"], i["word_status"]) for i in
           client.get(f"{API}/comment-resolutions?agreement_id={aid}", headers=auth(client, "reviewer")).json()["items"]}
    assert res["Reduce the delivery lead time to 7 days."] == ("Addressed", "resolved")
    assert res["Remove “penalty of 2% per day” from this clause."] == ("Addressed", "resolved")
    assert res["Clarify the quality inspection responsibilities."] == ("Requires Verification", "comment_removed")

    comp = client.post(f"{API}/comparisons", headers=auth(client, "reviewer"), json={"base_version_id": v2, "target_version_id": v3}).json()
    assert comp["stats"]["modified"] == 4 and comp["risk_changes"]["new_risks"] == []
    assert {r["title"] for r in comp["risk_changes"]["resolved_risks"]} == {"Excessive penalty", "Automatic renewal"}

    # one blocker left: the inspection comment needs a person's check
    assert client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, "reviewer"), json={"to_status": "under_review"}).status_code == 200
    r = client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, "reviewer"), json={"to_status": "awaiting_approval"})
    assert r.status_code == 409
    blockers = r.json()["error"]["details"]["blockers"]
    assert len(blockers) == 1 and blockers[0]["title"] == "Clarify the quality inspection responsibilities."
    assert client.post(f"{API}/comment-resolutions/{blockers[0]['id']}/override", headers=auth(client, "reviewer"),
                       json={"status": "Addressed", "reason": "Clause 5.1 names the quality team and a 5-day window."}).status_code == 200
    assert client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, "reviewer"), json={"to_status": "awaiting_approval"}).status_code == 200
    # Approval chain: Finance signs off (there is no business owner in Procurement, so that sign-off is skipped), then the Legal Head approves.
    chain = client.get(f"{API}/agreements/{aid}/approval-chain", headers=auth(client, "finance")).json()
    by_step = {t["step_name"]: t for t in chain["tasks"]}
    assert by_step["Business owner sign-off"]["status"] == "skipped" and by_step["Finance sign-off"]["can_sign"]
    r = client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, "legal_admin"), json={"to_status": "approved"})
    assert r.status_code == 409 and "Finance sign-off" in r.json()["error"]["message"]
    assert client.post(f"{API}/agreements/{aid}/approval-tasks/{by_step['Finance sign-off']['id']}", headers=auth(client, "finance"),
                       json={"decision": "approve"}).status_code == 200
    assert client.post(f"{API}/agreements/{aid}/transition", headers=auth(client, "legal_admin"), json={"to_status": "approved"}).status_code == 200
