"""Comparison, comment resolution and PDF extraction engines."""
import pytest

from app.comparison import resolution as R
from app.comparison.engine import ClauseIn, compare_clauses, comparison_stats
from app.document_processing.pdf import ocr_available, parse_pdf
from app.utils import sample_docs

PAY60 = "The Company shall pay all undisputed invoices within sixty (60) days of receipt."
C1 = {"payment", "liability", "delivery"}


def ev(comment, original, revised, cat="payment", c_orig=C1, c_rev=C1):
    return R.evaluate(R.extract_intent(comment, cat), original, revised, revised_doc_categories=c_rev, original_doc_categories=c_orig)


@pytest.mark.parametrize("revised,status", [
    ("The Company shall pay all undisputed invoices within thirty (30) days of receipt.", R.ADDRESSED),
    ("The Company shall pay all undisputed invoices within forty-five (45) days of receipt.", R.PARTIAL),
    (PAY60, R.UNRESOLVED),
])
def test_payment_resolution_examples(revised, status):
    r = ev("Revise the payment period from 60 days to 30 days.", PAY60, revised)
    assert r["status"] == status
    if status == R.PARTIAL:
        assert "30" in r["explanation"] and "45" in r["explanation"]


def test_reopened_when_regressed():
    s, e = R.apply_history(R.UNRESOLVED, "still 60 days", R.ADDRESSED)
    assert s == R.REOPENED and "Previously addressed" in e


def test_clause_modified_is_not_enough():
    r = ev("Introduce a reasonable liability cap.", "Each party shall be liable for all losses without limitation.",
           "Each party shall be liable for direct losses.", "liability")
    assert r["status"] == R.PARTIAL and "no monetary" in r["explanation"]
    r = ev("Clarify vendor delivery responsibilities.", "Deliver as agreed.", "Deliver as agreed by the parties.", "delivery")
    assert r["status"] == R.VERIFY  # modified but not verifiably fulfilled


def test_add_clause_and_unchanged():
    assert ev("Add a termination clause.", None, "Either party may terminate...", None, C1, C1 | {"termination"})["status"] == R.ADDRESSED
    assert ev("Add a termination clause.", None, None, None)["status"] == R.UNRESOLVED
    assert ev("Clarify vendor delivery responsibilities.", "x", "x", "delivery")["status"] == R.UNRESOLVED


def test_conflict_detection_does_not_pick_a_winner():
    groups = R.detect_conflicts([
        {"id": 1, "author": "Priya", "department": "Finance", "intent": R.extract_intent("Payment must be within 30 days.")},
        {"id": 2, "author": "Rahul", "department": "Procurement", "intent": R.extract_intent("Please accept payment within 60 days.")}])
    assert len(groups) == 1 and groups[0]["topic"] == "payment"
    assert "does not decide" in groups[0]["description"]


def C(ref, title, cat, text, i):
    return ClauseIn(ref, title, cat, text, i)


def test_comparison_added_deleted_modified_moved_renumbered():
    base = [C("1", "Definitions", "definitions", "Definitions text here.", 0), C("2", "Payment Terms", "payment", PAY60, 1),
            C("3", "Liability", "liability", "Unlimited liability applies.", 2), C("4", "Audit", "audit", "Vendor shall allow audits annually.", 3),
            C("5", "Notices", "notices", "Notices must be in writing.", 4)]
    target = [C("1", "Notices", "notices", "Notices must be in writing.", 0), C("2", "Definitions", "definitions", "Definitions text here.", 1),
              C("3", "Payment Terms", "payment", PAY60.replace("sixty (60)", "thirty (30)"), 2),
              C("4", "Liability", "liability", "Unlimited liability applies.", 3), C("5", "Termination", "termination", "Either party may terminate on 30 days notice.", 4)]
    items = compare_clauses(base, target)
    types = {(i.change_type, (i.target or i.base).title) for i in items}
    assert ("modified", "Payment Terms") in types and ("added", "Termination") in types and ("deleted", "Audit") in types
    assert ("moved", "Notices") in types
    assert ("renumbered", "Liability") in types
    pay = next(i for i in items if i.change_type == "modified")
    assert "60 to 30" in pay.semantic["explanation"]
    s = comparison_stats(items)
    assert s["added"] == 1 and s["deleted"] == 1 and s["financial_changes"] == 1


def test_pdf_text_extraction():
    p = parse_pdf(sample_docs.nda_pdf())
    assert "MUTUAL NON-DISCLOSURE AGREEMENT" in p.text and p.page_count >= 1
    assert all(b["page"] >= 1 for b in p.blocks)


def test_scanned_pdf_ocr_or_explicit_unavailability():
    p = parse_pdf(sample_docs.scanned_pdf())
    if ocr_available():
        assert p.ocr_pages == [1] and "COURIER" in p.text.upper()
    else:
        assert p.ocr_unavailable_pages == [1] and not p.text.strip()
        assert any("OCR" in w for w in p.warnings)
