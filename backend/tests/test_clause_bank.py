"""Phase 2 clause bank: preferred / fallback / red-line tiers, starter pharma clauses, and the check of a contract against the bank."""
from app.services.clause_bank import STARTER_CLAUSES, similarity
from app.services.taxonomy import ALL_TYPES
from app.utils import sample_docs
from tests.conftest import auth
from tests.test_api import API, upload


def test_starter_clauses_are_well_formed():
    assert len(STARTER_CLAUSES) >= 15
    for c in STARTER_CLAUSES:
        assert all(t in ALL_TYPES for t in c["agreement_types"]), c["title"]
        assert c["guidance"] and len(c["clause_text"]) > 80
        assert all(f["approver"] for f in c["fallbacks"]) and all(r["signals"] for r in c["red_lines"])
    s, extra = similarity("The Manufacturer shall bear all recall costs.", "5.1 The Manufacturer shall bear all recall costs.")
    assert s >= 0.85 and not extra


def test_starter_clauses_seeded_and_listed(client):
    rows = client.get(f"{API}/clause-library?category=recall", headers=auth(client, "dept_user")).json()
    recall = next(r for r in rows if r["source"] == "starter")
    assert recall["approval_status"] == "approved" and recall["fallbacks"][0]["approver"] == "Head of Legal"
    assert any("shared equally" in r["signals"] for r in recall["red_lines"])
    assert "Head of Quality Assurance" in client.get(f"{API}/clause-bank/approvers", headers=auth(client, "dept_user")).json()


def test_clause_tiers_saved_as_new_version(client):
    h = auth(client, "admin")
    body = {"title": "Test supply clause", "category": "delivery", "clause_text": "The Supplier shall deliver within 30 days of order.",
            "fallbacks": [{"text": "The Supplier shall deliver within 45 days of order.", "approver": "Head of Finance", "note": "Peak season"}],
            "red_lines": [{"position": "No delivery deadline", "signals": ["as soon as practicable", "  "]}],
            "guidance": "Stock-outs cost sales.", "agreement_types": ["Supply Agreement"]}
    c = client.post(f"{API}/clause-library", headers=h, json=body).json()
    assert c["approval_status"] == "draft" and c["alternative_wording"] == [body["fallbacks"][0]["text"]]
    assert c["red_lines"] == [{"position": "No delivery deadline", "signals": ["as soon as practicable"]}]
    v2 = client.put(f"{API}/clause-library/{c['id']}", headers=h, json={**body, "guidance": "Updated"}).json()
    assert v2["version"] == 2 and v2["guidance"] == "Updated" and v2["fallbacks"][0]["approver"] == "Head of Finance"
    # older clients that only send alternative wording still work
    old = client.post(f"{API}/clause-library", headers=h, json={"title": "Old style", "category": "notices", "clause_text": "Notices in writing.",
                                                              "alternative_wording": ["Notices by email."]}).json()
    assert old["fallbacks"] == [{"text": "Notices by email.", "approver": "Head of Legal", "note": ""}]
    assert client.post(f"{API}/clause-library", headers=auth(client, "dept_user"), json=body).status_code == 403


def test_contract_checked_against_clause_bank(client):
    item = upload(client, "reviewer", sample_docs.cmo_counterparty_draft(), "cmo_draft.docx", title="CMO draft from Sunvale",
                  agreement_type="Contract Manufacturing Agreement")
    aid = item["agreement"]["id"]
    r = client.get(f"{API}/agreements/{aid}/clause-bank-check", headers=auth(client, "reviewer")).json()
    assert r["state"] == "done"
    by_cat = {i["bank_clause"]["category"]: i for i in r["items"]}
    expect = {"quality_gmp": "preferred", "confidentiality": "preferred", "termination": "preferred",
              "batch_release": "fallback", "recall": "fallback",
              "change_control": "different", "audit": "different",
              "liability": "red_line", "governing_law": "red_line",
              "pharmacovigilance": "missing", "regulatory": "missing", "indemnification": "missing"}
    got = {k: by_cat[k]["status"] for k in expect}
    assert got == expect
    assert by_cat["batch_release"]["fallback"]["approver"] == "Head of Quality Assurance"
    assert by_cat["liability"]["red_line"]["signal"] == "including recall costs"
    assert r["items"][0]["status"] == "red_line"  # worst first
    assert set(r["approvals_needed"]) == {"Head of Quality Assurance", "Head of Legal"}
    # HCP clauses are not expected in a manufacturing contract
    assert "anti_bribery" not in by_cat


def test_signed_copy_with_equal_recall_costs_hits_red_line(client):
    item = upload(client, "reviewer", sample_docs.cmo_agreement(signed_edit=True), "cmo_signed.docx", title="CMO",
                  agreement_type="Contract Manufacturing Agreement")
    r = client.get(f"{API}/agreements/{item['agreement']['id']}/clause-bank-check", headers=auth(client, "reviewer")).json()
    recall = next(i for i in r["items"] if i["bank_clause"]["category"] == "recall")
    assert recall["status"] == "red_line" and recall["contract_clause"]["clause_ref"].startswith("5")


def test_new_fallback_changes_the_result(client):
    item = upload(client, "reviewer", sample_docs.cmo_counterparty_draft(), "cmo_draft2.docx", title="CMO draft 2",
                  agreement_type="Contract Manufacturing Agreement")
    aid, h = item["agreement"]["id"], auth(client, "admin")
    audit = next(c for c in client.get(f"{API}/clause-library?category=audit", headers=h).json() if c["source"] == "starter")
    body = {k: audit[k] for k in ("title", "category", "clause_text", "red_lines", "guidance", "agreement_types")}
    body["fallbacks"] = audit["fallbacks"] + [{"text": "The Company may audit the site once every two (2) years on sixty (60) days' written notice.",
                                               "approver": "Head of Quality Assurance", "note": ""}]
    v2 = client.put(f"{API}/clause-library/{audit['id']}", headers=h, json=body).json()
    assert client.post(f"{API}/clause-library/{v2['id']}/approve", headers=h).status_code == 200
    r = client.get(f"{API}/agreements/{aid}/clause-bank-check", headers=auth(client, "reviewer")).json()
    assert next(i for i in r["items"] if i["bank_clause"]["category"] == "audit")["status"] == "fallback"
