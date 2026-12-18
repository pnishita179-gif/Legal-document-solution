"""SOW step 4: clause and summary comparison across contracts, not only between versions of one contract."""
from app.services.cross_compare import key_value
from app.utils import sample_docs
from tests.conftest import auth
from tests.test_api import API, upload

state: dict = {}


def test_key_values_read_the_wording():
    assert key_value("payment", "The Company shall pay each invoice within sixty (60) days of receipt.") == "60 days"
    assert key_value("liability", "The Supplier's liability shall be unlimited.") == "Unlimited"
    assert key_value("liability", "Aggregate liability shall not exceed INR 50,00,000.").startswith("Capped")
    assert key_value("liability", "Each party is liable for its own acts.") == "No cap stated"
    assert "Mumbai" in key_value("governing_law", "This Agreement is governed by the laws of India; courts at Mumbai have jurisdiction.")


def test_side_by_side_compares_summaries_and_clauses(client):
    a = upload(client, "reviewer", sample_docs.novapack(), "novapack.docx", title="NovaPack packaging", agreement_type="Supply Agreement")
    b = upload(client, "reviewer", sample_docs.distribution(), "distribution.docx", title="Distribution", agreement_type="Distribution Agreement")
    c = upload(client, "reviewer", sample_docs.it_services(), "it.docx", title="IT support", agreement_type="Service Agreement")
    state.update(a=a["agreement"]["id"], b=b["agreement"]["id"], c=c["agreement"]["id"])
    h = auth(client, "reviewer")

    r = client.get(f"{API}/cross-comparison", headers=h, params={"ids": [state["a"], state["b"], state["c"]]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert [x["id"] for x in out["agreements"]] == [state["a"], state["b"], state["c"]]
    assert out["summary_rows"] and all(len(x["values"]) == 3 for x in out["summary_rows"])
    rows = {x["category"]: x for x in out["clause_rows"]}
    assert rows and out["stats"]["clause_types"] == len(rows)
    for row in rows.values():
        assert len(row["cells"]) == 3
        assert row["cells"][0]["similarity"] is None  # the first contract is the reference
        if row["missing_in"]:
            assert row["differs"]
    # Different contracts word their clauses differently, and that shows.
    assert out["stats"]["differ"] > 0
    assert any(cell["diff_ops"] for row in rows.values() for cell in row["cells"][1:])
    # Rows that differ come first.
    flags = [x["differs"] for x in out["clause_rows"]]
    assert flags == sorted(flags, reverse=True)


def test_comparison_needs_two_to_four_contracts_the_user_can_see(client):
    h = auth(client, "reviewer")
    assert client.get(f"{API}/cross-comparison", headers=h, params={"ids": [state["a"]]}).status_code == 400
    assert client.get(f"{API}/cross-comparison", headers=h, params={"ids": [state["a"], state["a"]]}).status_code == 400
    # Another department's business user cannot open Legal's contracts by comparing them.
    r = client.get(f"{API}/cross-comparison", headers=auth(client, "other_dept"), params={"ids": [state["a"], state["b"]]})
    assert r.status_code == 403


def test_comparison_exports_to_excel_and_pdf(client):
    h = auth(client, "reviewer")
    ids = {"ids": [state["a"], state["b"]]}
    x = client.get(f"{API}/cross-comparison/export", headers=h, params={**ids, "format": "xlsx"})
    assert x.status_code == 200 and x.content[:2] == b"PK"
    p = client.get(f"{API}/cross-comparison/export", headers=h, params={**ids, "format": "pdf"})
    assert p.status_code == 200 and p.content[:4] == b"%PDF"


def test_one_clause_type_across_the_repository(client):
    h = auth(client, "reviewer")
    types = client.get(f"{API}/clause-comparison/types", headers=h).json()
    assert types["contracts"] >= 3 and types["types"]
    cat = next(t["category"] for t in types["types"] if t["contracts"] >= 2)
    out = client.get(f"{API}/clause-comparison", headers=h, params={"category": cat}).json()
    assert len(out["rows"]) >= 2
    assert sum(k["count"] for k in out["key_values"]) == sum(1 for r in out["rows"] if r["clauses"])
    assert client.get(f"{API}/clause-comparison", headers=h, params={"category": "nonsense"}).status_code == 400
    # Users only see contracts they have access to.
    mine = client.get(f"{API}/clause-comparison", headers=auth(client, "other_dept"), params={"category": cat}).json()
    assert {r["agreement"]["id"] for r in mine["rows"]}.isdisjoint({state["a"], state["b"], state["c"]})
