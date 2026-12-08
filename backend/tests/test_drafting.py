"""Phase 3 drafting: templates, intake answers, rules, clause choices, the Word file and the record of how it was made."""
import io
import zipfile

from app.document_processing.clauses import categorize
from app.services.drafting import TEMPLATES, add_months, inr
from app.services.taxonomy import ALL_TYPES
from tests.conftest import auth
from tests.test_api import API

CMO_ANSWERS = {"counterparty_name": "Sunvale Pharma LLP", "counterparty_address": "Plot 4, Industrial Area, Sikkim",
               "site_address": "Plot 4, Industrial Area, Sikkim", "brands": ["Noklot"], "products": "Noklot 75 mg tablets",
               "loan_licence": True, "conversion_charges": "₹2.10 per tablet", "patient_data": False,
               "effective_date": "2027-01-01", "term_months": 48}


def preview(client, key, answers, choices=None, who="reviewer"):
    r = client.post(f"{API}/drafting/preview", headers=auth(client, who),
                    json={"template_key": key, "answers": answers, "choices": choices or {}})
    assert r.status_code == 200, r.text
    return r.json()


def test_templates_are_well_formed(client):
    assert inr(1250000) == "₹12,50,000" and inr(500) == "₹500"
    assert str(add_months(__import__("datetime").date(2027, 1, 31), 1)) == "2027-02-28"
    for t in TEMPLATES.values():
        assert t.agreement_type in ALL_TYPES
        for s in t.sections:
            if s.bank:  # the draft must be read back into the same category, or the clause bank check cannot find it
                assert categorize(s.heading) == s.bank or s.bank == "governing_law", (t.key, s.heading, categorize(s.heading))
    rows = client.get(f"{API}/drafting/templates", headers=auth(client, "dept_user")).json()
    assert {r["key"] for r in rows} == {"cmo", "cnf", "hcp", "nda"}


def test_rules_and_missing_answers(client):
    d = preview(client, "cmo", {"counterparty_name": "X"})
    assert not d["ready"] and "site_address" in d["errors"] and "effective_date" in d["errors"]
    d = preview(client, "cmo", CMO_ANSWERS)
    assert d["ready"] and d["errors"] == {} and d["approvers"] == []
    keys = [s["key"] for s in d["sections"]]
    assert "loan_licence" in keys and "price_review" in keys  # loan licence = yes, term > 36 months
    assert "data_protection" not in keys  # no personal data
    recall = next(s for s in d["sections"] if s["key"] == "recall")
    assert recall["source"] == "bank" and recall["choice"] == "preferred" and len(recall["options"]) >= 2
    defs = next(s for s in d["sections"] if s["key"] == "definitions")
    assert "Noklot 75 mg tablets" in defs["intro"][0] and "{{" not in defs["intro"][0]
    term = next(s for s in d["sections"] if s["key"] == "term")
    assert "31 December 2030" in term["intro"][0]
    d = preview(client, "cmo", {**CMO_ANSWERS, "patient_data": True, "loan_licence": False, "term_months": 72})
    keys = [s["key"] for s in d["sections"]]
    assert "data_protection" in keys and "loan_licence" not in keys
    assert d["approvers"] == ["Managing Director"]


def test_choices_set_approvers_and_block_red_lines(client):
    choices = {"batch_release": {"option": "fallback:0"},
               "recall": {"option": "custom", "text": "Recall costs shall be shared equally between the parties."},
               "quality": {"option": "omit"}, "audit": {"option": "omit"}}
    d = preview(client, "cmo", CMO_ANSWERS, choices)
    by = {s["key"]: s for s in d["sections"]}
    assert by["batch_release"]["approver"] == "Head of Quality Assurance"
    assert "red line" in by["recall"]["problem"]
    assert by["quality"]["problem"] == "This section is required in this template"
    assert by["audit"]["number"] is None and by["audit"]["approver"] == "Head of Legal"
    assert not d["ready"]
    r = client.post(f"{API}/drafting/generate", headers=auth(client, "reviewer"),
                    json={"template_key": "cmo", "answers": CMO_ANSWERS, "choices": choices})
    assert r.status_code == 400 and "Product Recall" in r.json()["error"]["details"]


def test_generate_cmo_draft_and_check_it(client):
    h = auth(client, "reviewer")
    r = client.post(f"{API}/drafting/generate", headers=h,
                    json={"template_key": "cmo", "answers": CMO_ANSWERS, "choices": {"batch_release": {"option": "fallback:0"}}})
    assert r.status_code == 201, r.text
    out = r.json()
    ag, vid = out["agreement"], out["version"]["id"]
    assert ag["agreement_type"] == "Contract Manufacturing Agreement" and ag["counterparty"] == "Sunvale Pharma LLP"
    assert out["approvers"] == ["Head of Quality Assurance"]
    full = client.get(f"{API}/agreements/{ag['id']}", headers=h).json()
    assert full["effective_date"] == "2027-01-01" and full["expiry_date"] == "2030-12-31"
    # the Word file carries the bank clause IDs in hidden bookmarks
    data = client.get(f"{API}/documents/{vid}/file", headers=h).content
    xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode()
    assert 'w:name="_LX_' in xml and "Noklot 75 mg tablets" in xml
    # the clause bank check of our own draft: nothing missing, no red lines, the fallback is recognised
    chk = client.get(f"{API}/agreements/{ag['id']}/clause-bank-check", headers=h).json()
    assert chk["state"] == "done"
    statuses = {i["bank_clause"]["category"]: i["status"] for i in chk["items"] if i["bank_clause"]["targeted"]}
    assert "missing" not in statuses.values() and "red_line" not in statuses.values(), statuses
    assert statuses.pop("batch_release") == "fallback"
    assert set(statuses.values()) == {"preferred"}, statuses
    assert chk["approvals_needed"] == ["Head of Quality Assurance"]
    rec = client.get(f"{API}/agreements/{ag['id']}/draft", headers=h).json()
    assert rec["template_key"] == "cmo" and rec["approvers"] == ["Head of Quality Assurance"]
    assert any(s["choice"] == "fallback:0" and s["key"] == "batch_release" for s in rec["sections"])


def test_hcp_fee_rule_and_nda_one_way(client):
    hcp = {"counterparty_name": "Dr. A. Shah", "qualification": "MD, Reg. G-12345", "counterparty_address": "Ahmedabad",
           "services": "Speak at two CME meetings", "legitimate_need": "doctors asked for training on anaemia in pregnancy",
           "hours": 10, "fee_amount": 600000, "effective_date": "2027-01-01", "term_months": 12}
    d = preview(client, "hcp", hcp)
    assert d["ready"] and d["approvers"] == ["Compliance Officer"] and len(d["approvals"]) == 2
    text = " ".join(s["text"] + " ".join(s["intro"]) for s in d["sections"])
    assert "Service Provider" not in text and "₹6,00,000" in text
    nda = {"counterparty_name": "Medlance Ltd", "counterparty_address": "Mumbai", "direction": "The Company shares information",
           "purpose": "To evaluate an in-licensing deal", "survival_years": 5, "effective_date": "2027-01-01", "term_months": 24}
    d = preview(client, "nda", nda)
    keys = [s["key"] for s in d["sections"]]
    assert "confidentiality_one_way" in keys and "confidentiality" not in keys
    one_way = next(s for s in d["sections"] if s["key"] == "confidentiality_one_way")
    assert one_way["intro"][0].startswith("The Counterparty shall keep")
    r = client.post(f"{API}/drafting/generate", headers=auth(client, "reviewer"), json={"template_key": "nda", "answers": nda})
    assert r.status_code == 201 and r.json()["agreement"]["agreement_type"] == "NDA"


def test_cnf_draft_renames_bank_terms_and_still_matches(client):
    h = auth(client, "reviewer")
    cnf = {"counterparty_name": "Shree Logistics", "counterparty_address": "Ahmedabad", "territory": "Gujarat",
           "depot_address": "Changodar, Ahmedabad", "commission_percent": 2.5, "cold_chain": True, "security_deposit": 200000,
           "effective_date": "2027-04-01", "term_months": 24}
    d = preview(client, "cnf", cnf)
    keys = [s["key"] for s in d["sections"]]
    assert "cold_chain" in keys and "security_deposit" in keys and d["ready"]
    text = " ".join(s["text"] for s in d["sections"])
    assert "Manufacturer" not in text and "₹2,00,000" in " ".join(" ".join(s["intro"]) for s in d["sections"])
    r = client.post(f"{API}/drafting/generate", headers=h, json={"template_key": "cnf", "answers": cnf})
    assert r.status_code == 201, r.text
    chk = client.get(f"{API}/agreements/{r.json()['agreement']['id']}/clause-bank-check", headers=h).json()
    statuses = {i["bank_clause"]["category"]: i["status"] for i in chk["items"] if i["bank_clause"]["targeted"]}
    assert set(statuses.values()) == {"preferred"}, statuses
