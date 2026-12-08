"""DOCX comments and Track Changes extraction via direct OOXML parsing."""
import io
import zipfile

import pytest

from app.document_processing.ooxml import parse_docx
from app.document_processing.safe_zip import UnsafeDocumentError
from app.utils import sample_docs
from app.utils.docx_builder import DocxBuilder

D = "2026-01-10T09:00:00Z"


def build(**kw):
    b = DocxBuilder(**kw)
    b.heading("1. Payment Terms")
    b.para(("cs", "0", "1"), "The Company shall pay within ", ("del", "60", "Vendor", D), ("ins", "30", "Vendor", D), " days.", ("ce", "0", "1"))
    b.para(("cs", "2"), ("runs", ["Text ", "split ", "across "]), ("runs", ["many ", "runs"]))
    b.para("and a second paragraph", ("ce", "2"))
    b.table([[["Item"], [("cs", "3"), "Rate per unit", ("ce", "3")]], [["A"], ["INR 10"]]])
    b.para(("cref", "4"), "Point comment")
    b.comment("0", "Priya Sharma", "PS", D, "Change payment from 60 days to 30 days.")
    b.comment("1", "Arjun Mehta", "AM", "2026-01-11T10:00:00Z", "Agreed.", parent="0", done=True)
    b.comment("2", None, None, None, "No metadata comment")
    b.comment("3", "Rahul Verma", "RV", D, "Inside a table")
    b.comment("4", "Rahul Verma", "RV", D, "Point anchored")
    b.comment("5", "Ghost", "G", D, "Deleted anchor — comment remains in comments.xml only")
    return b.build()


def by_id(parsed):
    return {c["word_comment_id"]: c for c in parsed.comments}


def test_comment_basic_fields_and_anchor():
    p = parse_docx(build())
    c = by_id(p)["0"]
    assert c["author"] == "Priya Sharma" and c["initials"] == "PS"
    assert c["date"].isoformat().startswith("2026-01-10T09:00")
    assert c["text"] == "Change payment from 60 days to 30 days."
    assert c["referenced_text"] == "The Company shall pay within 30 days."
    assert c["referenced_deleted_text"] == "60"
    assert c["paragraph_ids"] == ["p-2"]
    assert c["anchor_status"] == "anchored"
    assert c["done"] is False


def test_comment_spanning_multiple_runs_and_paragraphs():
    c = by_id(parse_docx(build()))["2"]
    assert c["referenced_text"] == "Text split across many runs\nand a second paragraph"
    assert c["paragraph_ids"] == ["p-3", "p-4"]


def test_missing_metadata_is_marked_unknown():
    c = by_id(parse_docx(build()))["2"]
    assert c["author"] == "Unknown"
    assert {"author", "initials", "date"} <= set(c["unknown_fields"])


def test_reply_threads_and_word_resolved_status():
    c = by_id(parse_docx(build()))
    assert c["1"]["parent_word_comment_id"] == "0"
    assert c["1"]["done"] is True
    assert c["0"]["parent_word_comment_id"] is None


def test_comment_inside_table():
    c = by_id(parse_docx(build()))["3"]
    assert c["in_table"] is True and c["referenced_text"] == "Rate per unit"


def test_point_and_orphaned_comments():
    c = by_id(parse_docx(build()))
    assert c["4"]["anchor_status"] == "point"
    assert c["5"]["anchor_status"] == "orphaned" and "referenced_text" in c["5"]["unknown_fields"]


def test_without_comments_extended_resolved_status_unknown():
    p = parse_docx(build(include_extended=False))
    assert all(c["done"] is None for c in p.comments)
    assert any("commentsExtended" in w for w in p.warnings)
    assert by_id(p)["1"]["parent_word_comment_id"] is None  # thread link not recoverable


def test_tracked_changes_and_text_representations():
    p = parse_docx(sample_docs.apex_v2())
    kinds = {r["change_type"] for r in p.revisions}
    assert {"insertion", "deletion", "move_from", "move_to", "run_format"} <= kinds
    pay = next(x for x in p.paragraphs if "undisputed invoices" in x.revised_text)
    assert "thirty (30)" in pay.revised_text and "sixty (60)" not in pay.revised_text
    assert "sixty (60)" in pay.original_text and "thirty (30)" not in pay.original_text
    d = next(r for r in p.revisions if r["change_type"] == "deletion" and r["text"] == "sixty (60)")
    assert d["author"] == "Apex Legal Team" and d["date"] is not None and d["paragraph_id"] == pay.id
    term = [x for x in p.paragraphs if "terminate this Agreement for convenience" in x.revised_text]
    assert term and term[0].original_text == ""  # inserted clause absent from the original


def test_accepted_revisions_no_longer_present():
    """v3 was saved with all changes accepted: there is nothing to recover, and the parser must not invent revisions."""
    p = parse_docx(sample_docs.apex_v3())
    assert p.revisions == []
    assert all(x.original_text == x.revised_text for x in p.paragraphs)


def test_strict_ooxml_namespace_supported():
    raw = build()
    zin = zipfile.ZipFile(io.BytesIO(raw))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for n in zin.namelist():
            data = zin.read(n)
            if n in ("word/document.xml", "word/comments.xml"):
                data = data.replace(b"http://schemas.openxmlformats.org/wordprocessingml/2006/main", b"http://purl.oclc.org/ooxml/wordprocessingml/main")
            z.writestr(n, data)
    p = parse_docx(out.getvalue())
    assert by_id(p)["0"]["referenced_text"] == "The Company shall pay within 30 days."


def _zip(files: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in files.items():
            z.writestr(n, d)
    return out.getvalue()


def test_rejects_xml_entity_expansion():
    evil = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>'
    with pytest.raises(UnsafeDocumentError):
        parse_docx(_zip({"[Content_Types].xml": "<Types/>", "word/document.xml": evil}))


def test_rejects_path_traversal_and_zip_bomb(monkeypatch):
    with pytest.raises(UnsafeDocumentError):
        parse_docx(_zip({"../evil.xml": "x", "word/document.xml": "<a/>"}))
    from app.core.config import settings
    monkeypatch.setattr(settings, "MAX_ZIP_UNCOMPRESSED_MB", 1)
    with pytest.raises(UnsafeDocumentError):
        parse_docx(_zip({"word/document.xml": "<a/>", "big.bin": b"0" * (3 * 1024 * 1024)}))
