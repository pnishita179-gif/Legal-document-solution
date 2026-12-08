"""Document repository: folders and files, filtered by what the user may see."""
from tests.conftest import auth
from tests.test_api import API
from tests.test_drafting import CMO_ANSWERS


def test_repository_folders_and_files(client):
    h = auth(client, "reviewer")
    r = client.post(f"{API}/drafting/generate", headers=h, json={"template_key": "cmo", "answers": CMO_ANSWERS})
    assert r.status_code == 201, r.text
    vid = r.json()["version"]["id"]

    for group in ("type", "counterparty", "brand", "year"):
        d = client.get(f"{API}/repository/folders?group={group}", headers=h).json()
        assert d["total"] >= 1 and d["folders"], group
    tree = client.get(f"{API}/repository/folders?group=type", headers=h).json()["folders"]
    mfg = next(f for f in tree for c in f["children"] if c["name"] == "Contract Manufacturing Agreement")
    assert mfg["count"] >= 1

    files = client.get(f"{API}/repository/files?group=brand&folder=Noklot", headers=h).json()
    row = next(i for i in files["items"] if i["version_id"] == vid)
    assert row["source"] == "created" and row["is_current"] and row["file_name"].endswith(".docx")

    created = client.get(f"{API}/repository/files?source=created&q=sunvale", headers=h).json()
    assert any(i["version_id"] == vid for i in created["items"])
    uploaded = client.get(f"{API}/repository/files?source=uploaded&q=sunvale", headers=h).json()
    assert all(i["version_id"] != vid for i in uploaded["items"])

    assert client.get(f"{API}/repository/folders?group=nope", headers=h).status_code == 400
