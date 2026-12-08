"""Phase 1 pharma repository: taxonomy, brand tagging, document links, signed copy check."""
from app.services.taxonomy import ALL_TYPES, TYPE_FAMILY, detect_plant, family_of, keyword_type
from app.utils import sample_docs
from tests.conftest import auth
from tests.test_api import API, upload


def test_taxonomy_keywords():
    assert keyword_type("QUALITY AGREEMENT between ... for supply of tablets")[0] == "Quality Agreement"
    assert keyword_type("This Carrying and Forwarding Agent Agreement")[0] == "C&F Agent Agreement"
    assert keyword_type("This Contract Manufacturing Agreement is made")[0] == "Contract Manufacturing Agreement"
    assert keyword_type("Acme Corp services agreement")[0] == "Service Agreement"  # "cme" inside "Acme" must not match
    assert detect_plant("site at Solan, Himachal Pradesh") == "Solan (Himachal Pradesh)"
    assert family_of("NDA") == "Corporate & general" and "Other" in ALL_TYPES
    assert len(set(ALL_TYPES)) == len(ALL_TYPES) and all(t in ALL_TYPES for t in TYPE_FAMILY)


def test_taxonomy_endpoint(client):
    r = client.get(f"{API}/taxonomy", headers=auth(client, "dept_user")).json()
    assert {f["name"] for f in r["families"]} >= {"Manufacturing & quality", "Brand & IP", "Medical & marketing"}
    assert any(x["key"] == "amendment" for x in r["relations"])


def test_brand_master_crud_and_permissions(client):
    assert client.post(f"{API}/brands", headers=auth(client, "dept_user"), json={"name": "Testbrand"}).status_code == 403
    names = {b["name"] for b in client.get(f"{API}/brands", headers=auth(client, "dept_user")).json()}
    assert "Noklot" in names  # start list from seed_config
    csv = "name,molecule,therapy_area,source\nZentrix,Zentroxine 10 mg,Pain management,Own brand\nNoklot,Test molecule,,\n"
    r = client.post(f"{API}/brands/import", headers=auth(client, "admin"), files=[("file", ("brands.csv", csv.encode(), "text/csv"))])
    assert r.status_code == 200 and r.json()["created"] == 1 and r.json()["updated"] == 1
    assert client.post(f"{API}/brands", headers=auth(client, "admin"), json={"name": "zentrix"}).status_code == 409


def test_upload_is_tagged_and_signed_copy_checked(client):
    item = upload(client, "reviewer", sample_docs.cmo_agreement(), "cmo.docx", title="CMO Noklot", agreement_type="Other")
    aid = item["agreement"]["id"]
    ag = client.get(f"{API}/agreements/{aid}", headers=auth(client, "reviewer")).json()
    assert ag["agreement_type"] == "Contract Manufacturing Agreement" and ag["document_family"] == "Manufacturing & quality"
    assert ag["brands"] == ["Noklot"] and ag["therapy_area"] == "Cardio-diabetes" and ag["counterparty_role"] == "Contract manufacturer"
    status_before = ag["status"]
    found = client.get(f"{API}/agreements?brand=Noklot&document_family=Manufacturing%20%26%20quality", headers=auth(client, "reviewer")).json()
    assert any(a["id"] == aid for a in found["items"])
    assert client.get(f"{API}/agreements/{aid}/signed-check", headers=auth(client, "reviewer")).json()["state"] == "no_signed_copy"
    # identical signed copy: match, and the workflow status does not move
    upload(client, "reviewer", sample_docs.cmo_agreement(), "signed.docx", agreement_id=aid, is_signed_copy="true")
    ag = client.get(f"{API}/agreements/{aid}", headers=auth(client, "reviewer")).json()
    assert ag["status"] == status_before and ag["versions"][-1]["is_signed_copy"]
    r = client.get(f"{API}/agreements/{aid}/signed-check", headers=auth(client, "reviewer")).json()
    assert r["state"] == "match" and r["base_version"] == 1 and r["signed_version"] == 2
    # signed copy with a changed recall clause: flagged against the same base, never against the earlier signed copy
    upload(client, "reviewer", sample_docs.cmo_agreement(signed_edit=True), "signed2.docx", agreement_id=aid, is_signed_copy="true")
    r = client.get(f"{API}/agreements/{aid}/signed-check", headers=auth(client, "reviewer")).json()
    assert r["state"] == "differences" and r["base_version"] == 1
    assert any("recall" in (d["target_text"] or "").lower() for d in r["differences"])
    notes = client.get(f"{API}/notifications", headers=auth(client, "reviewer")).json()
    assert any(n["type"] == "signed_copy_check" for n in notes["items"])


def test_links_between_documents(client):
    a = upload(client, "reviewer", sample_docs.cmo_agreement(), "master.docx", title="Master CMO")["agreement"]["id"]
    b = upload(client, "reviewer", sample_docs.distribution(), "qa.docx", title="Quality agreement")["agreement"]["id"]
    r = client.post(f"{API}/agreements/{b}/links", headers=auth(client, "reviewer"), json={"target_id": a, "relation": "quality_agreement"})
    assert r.status_code == 201
    assert client.post(f"{API}/agreements/{b}/links", headers=auth(client, "reviewer"),
                       json={"target_id": a, "relation": "quality_agreement"}).status_code == 409
    seen_from_master = client.get(f"{API}/agreements/{a}/links", headers=auth(client, "reviewer")).json()["items"]
    assert seen_from_master[0]["label"] == "Has quality agreement" and seen_from_master[0]["other"]["id"] == b
    # someone without access to the documents cannot read or change links
    assert client.get(f"{API}/agreements/{a}/links", headers=auth(client, "other_dept")).status_code == 403
    assert client.delete(f"{API}/agreement-links/{r.json()['id']}", headers=auth(client, "reviewer")).status_code == 200
