"""Open points per clause (SOW: "all reviewer comments and tracked changes consolidated into one list per clause").

For one version of an agreement this brings together, clause by clause:
  * reviewer comments that are still open (any version, judged against this version),
  * tracked changes still pending in this version's file,
  * what happened to the previous version's tracked changes (accepted, rejected, still pending, or rewritten),
  * comments whose clause moved (the point was raised on one clause and now sits in another).

Tracked-change outcomes are inferred by comparing the previous version's paragraph (as it would read with the change
accepted, and with it rejected) with the matching paragraph of this version. Nothing here is stored; it is worked out
on each request from data already extracted during processing.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.comparison.resolution import ADDRESSED
from app.models import Agreement, AgreementVersion, CommentResolution, DocumentClause, TrackedChange, WordComment

TEXT_CHANGES = {"insertion": "insertion", "deletion": "deletion", "move_to": "insertion", "move_from": "deletion"}
LABELS = {"insertion": "Insertion", "deletion": "Deletion", "move_to": "Moved text (new place)", "move_from": "Moved text (old place)",
          "run_format": "Formatting", "paragraph_format": "Paragraph formatting"}


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def _ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    m = SequenceMatcher(None, a, b, autojunk=False)
    return m.ratio() if m.real_quick_ratio() > 0.4 and m.quick_ratio() > 0.4 else 0.0


def _paragraphs(v: AgreementVersion) -> list[str]:
    """This version's text with its own pending tracked changes rejected: what the parties had settled on."""
    return [p for p in (_norm(x) for x in (v.original_text or v.plain_text or "").splitlines()) if p]


def change_outcome(tc: TrackedChange, paragraphs: list[str], pending_next: set[tuple[str, str]]) -> tuple[str, str]:
    """Return (outcome, explanation) for one tracked change of the previous version."""
    kind = TEXT_CHANGES.get(tc.change_type)
    text = _norm(tc.text)
    if kind is None:
        return "not_tracked", "Formatting changes are not followed between versions."
    if (tc.change_type, text) in pending_next:
        return "pending", "The same change is still shown as a tracked change in this version; nobody has accepted or rejected it yet."
    accepted_p, rejected_p = _norm(tc.paragraph_revised), _norm(tc.paragraph_original)
    best, score = None, 0.0
    for p in paragraphs:
        s = max(_ratio(p, accepted_p), _ratio(p, rejected_p))
        if s > score:
            best, score = p, s
    if best is None or score < 0.55:
        return "rewritten", "The paragraph was rewritten or removed in this version, so the change cannot be followed."
    if text and len(text) >= 3:
        # Count occurrences so a common word that also appears elsewhere in the paragraph is not mistaken for the change.
        now, with_change, without_change = best.count(text), (accepted_p.count(text)), (rejected_p.count(text))
        if with_change != without_change:
            if now == with_change:
                return "accepted", "The change appears in this version as proposed."
            if now == without_change:
                return "rejected", "This version reads as it did before the change was proposed."
    # Short or ambiguous change: decide on the whole paragraph.
    sa, sr = _ratio(best, accepted_p), _ratio(best, rejected_p)
    if sa >= 0.98 or (sa - sr) > 0.01:
        return "accepted", "This version's paragraph matches the text with the change accepted."
    if sr >= 0.98 or (sr - sa) > 0.01:
        return "rejected", "This version's paragraph matches the text before the change."
    return "rewritten", "The paragraph was changed again, so whether this change was accepted cannot be told."


def _clause_title(c: DocumentClause | None, ref: str | None) -> str:
    if c is None:
        return "Not linked to a clause" if not ref else f"Clause {ref}"
    return c.title or f"Clause {c.clause_ref}"


def build_open_points(db: Session, ag: Agreement, version: AgreementVersion) -> dict:
    versions = sorted((v for v in ag.versions if v.processing_status == "completed"), key=lambda v: v.version_number)
    prev = next((v for v in reversed(versions) if v.version_number < version.version_number), None)
    clauses = db.scalars(select(DocumentClause).where(DocumentClause.version_id == version.id).order_by(DocumentClause.order_index)).all()
    by_ref = {c.clause_ref: c for c in clauses}
    vn = {v.id: v.version_number for v in versions}
    groups: dict[str | None, dict] = {}

    def group(ref: str | None) -> dict:
        key = ref or None
        if key not in groups:
            c = by_ref.get(key) if key else None
            groups[key] = {"clause_ref": key, "title": _clause_title(c, key), "category": c.category if c else None,
                           "order": c.order_index if c else 10_000, "in_this_version": c is not None,
                           "open_comments": [], "pending_changes": [], "previous_changes": [], "moved_comments": []}
        return groups[key]

    # 1. Open reviewer comments, judged against this version (all rounds, so nothing is lost between versions).
    rows = db.scalars(select(CommentResolution).where(CommentResolution.agreement_id == ag.id,
                                                      CommentResolution.evaluated_version_id == version.id)).all()
    for r in rows:
        c = r.comment
        item = {"resolution_id": str(r.id), "comment_id": str(c.id), "reviewer": c.author, "department": c.reviewer_department,
                "text": c.text, "raised_in_version": vn.get(r.origin_version_id), "status": r.effective_status,
                "verified": r.human_status is not None, "explanation": r.ai_explanation, "conflict": r.conflict_id is not None,
                "replies": len(c.replies or [])}
        moved = (r.original_clause_ref and r.revised_clause_ref and r.original_clause_ref != r.revised_clause_ref
                 and r.origin_version_id != version.id)
        if moved:
            group(r.revised_clause_ref)["moved_comments"].append(
                {**item, "from_clause": r.original_clause_ref, "to_clause": r.revised_clause_ref,
                 "from_version": vn.get(r.origin_version_id)})
        if r.effective_status != ADDRESSED:
            group(r.revised_clause_ref or r.original_clause_ref or c.clause_ref)["open_comments"].append(item)

    # Word comments carried into this file whose anchor now sits in a different clause than where they were first made.
    for c in db.scalars(select(WordComment).where(WordComment.version_id == version.id, WordComment.carried_from_id.is_not(None))).all():
        first = db.get(WordComment, c.carried_from_id)
        if first and first.clause_ref and c.clause_ref and first.clause_ref != c.clause_ref:
            g = group(c.clause_ref)
            if not any(m["comment_id"] == str(first.id) for m in g["moved_comments"]):
                g["moved_comments"].append({"comment_id": str(first.id), "reviewer": first.author, "department": first.reviewer_department,
                                            "text": first.text, "from_clause": first.clause_ref, "to_clause": c.clause_ref,
                                            "from_version": vn.get(first.version_id), "status": None})

    # 2. Tracked changes still pending in this version's file.
    current_changes = db.scalars(select(TrackedChange).where(TrackedChange.version_id == version.id)).all()
    for t in current_changes:
        if t.change_type not in TEXT_CHANGES:
            continue
        group(t.clause_ref)["pending_changes"].append({"id": str(t.id), "type": t.change_type, "label": LABELS.get(t.change_type, t.change_type),
                                                       "text": t.text, "author": t.author, "significant": t.is_significant})

    # 3. What happened, in this version, to each tracked change of the previous version.
    outcomes = {"accepted": 0, "rejected": 0, "pending": 0, "rewritten": 0}
    if prev is not None:
        paragraphs = _paragraphs(version)
        pending_next = {(t.change_type, _norm(t.text)) for t in current_changes}
        prev_clauses = {c.clause_ref: c for c in db.scalars(select(DocumentClause).where(DocumentClause.version_id == prev.id)).all()}
        for t in db.scalars(select(TrackedChange).where(TrackedChange.version_id == prev.id)).all():
            if t.change_type not in TEXT_CHANGES:
                continue
            outcome, why = change_outcome(t, paragraphs, pending_next)
            outcomes[outcome] += 1
            # Shown under the same clause number; if that clause no longer exists, the old clause title is kept.
            g = group(t.clause_ref)
            if not g["in_this_version"] and t.clause_ref in prev_clauses:
                g["title"] = f"{prev_clauses[t.clause_ref].title or 'Clause ' + t.clause_ref} (v{prev.version_number})"
            g["previous_changes"].append({"id": str(t.id), "type": t.change_type, "label": LABELS.get(t.change_type, t.change_type),
                                          "text": t.text, "author": t.author, "outcome": outcome, "explanation": why})

    items = sorted(groups.values(), key=lambda g: (g["order"], g["clause_ref"] or "~"))
    for g in items:
        g["open_count"] = len(g["open_comments"]) + len(g["pending_changes"]) + sum(1 for p in g["previous_changes"] if p["outcome"] == "pending")
    return {
        "agreement_id": str(ag.id), "version_id": str(version.id), "version": version.version_number,
        "previous_version": prev.version_number if prev else None,
        "clauses": items,
        "totals": {"clauses_with_open_points": sum(1 for g in items if g["open_count"]),
                   "open_comments": sum(len(g["open_comments"]) for g in items),
                   "pending_changes": sum(len(g["pending_changes"]) for g in items),
                   "moved_comments": sum(len(g["moved_comments"]) for g in items),
                   "previous_changes": outcomes},
        "notes": ["Accepted or rejected is worked out by comparing the text of the two versions; check anything marked 'rewritten' by hand.",
                  "Comments count as open until they are judged Addressed against this version."],
    }
