"""Clause-aware version comparison: structural alignment, deterministic diffs, semantic similarity."""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from app.ai.embeddings import cosine, embed_texts
from app.comparison.signals import describe_semantic_change
from app.document_processing.clauses import normalize


@dataclass
class ClauseIn:
    clause_ref: str
    title: str
    category: str | None
    text: str
    order_index: int = 0


@dataclass
class ComparedItem:
    change_type: str
    base: ClauseIn | None
    target: ClauseIn | None
    similarity: float | None
    diff_ops: list = field(default_factory=list)
    semantic: dict | None = None
    is_material: bool = False
    match_method: str = ""

    @property
    def category(self):
        return (self.target or self.base).category


def _title_key(title: str) -> str:
    t = re.sub(r"^\s*(?:clause|section|article)?\s*[\dIVX.]+\s*", "", title or "", flags=re.I)
    return re.sub(r"[^a-z ]", "", t.lower()).strip()


def text_ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, normalize(a).lower(), normalize(b).lower(), autojunk=False).ratio()


def word_diff(a: str, b: str) -> list[dict]:
    """Word-level diff ops: [{op: equal|insert|delete, text}] suitable for rendering both sides."""
    ta, tb = re.findall(r"\s+|[^\s]+", a or ""), re.findall(r"\s+|[^\s]+", b or "")
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    ops = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            ops.append({"op": "equal", "text": "".join(ta[i1:i2])})
        else:
            if i2 > i1:
                ops.append({"op": "delete", "text": "".join(ta[i1:i2])})
            if j2 > j1:
                ops.append({"op": "insert", "text": "".join(tb[j1:j2])})
    return ops


def align_clauses(base: list[ClauseIn], target: list[ClauseIn], semantic_threshold: float = 0.55) -> list[tuple[ClauseIn | None, ClauseIn | None, float, str]]:
    """Return aligned pairs (base, target, score, method). Unmatched sides are None."""
    pairs: list[tuple[ClauseIn | None, ClauseIn | None, float, str]] = []
    used_b: set[int] = set()
    used_t: set[int] = set()
    # 1. same normalised heading
    for i, bc in enumerate(base):
        key = _title_key(bc.title)
        if not key:
            continue
        for j, tc in enumerate(target):
            if j not in used_t and _title_key(tc.title) == key:
                pairs.append((bc, tc, 1.0, "heading"))
                used_b.add(i)
                used_t.add(j)
                break
    # 2. semantic similarity (embeddings) blended with lexical ratio and category agreement
    rb = [i for i in range(len(base)) if i not in used_b]
    rt = [j for j in range(len(target)) if j not in used_t]
    if rb and rt:
        vecs, _ = embed_texts([base[i].text or base[i].title for i in rb] + [target[j].text or target[j].title for j in rt])
        vb, vt = vecs[:len(rb)], vecs[len(rb):]
        cands = []
        for a, i in enumerate(rb):
            for b, j in enumerate(rt):
                sem = cosine(vb[a], vt[b])
                lex = text_ratio(base[i].text, target[j].text)
                cat = 0.15 if base[i].category and base[i].category == target[j].category else 0.0
                cands.append((0.55 * sem + 0.3 * lex + cat, i, j))
        for score, i, j in sorted(cands, reverse=True):
            if score < semantic_threshold or i in used_b or j in used_t:
                continue
            pairs.append((base[i], target[j], round(score, 3), "semantic"))
            used_b.add(i)
            used_t.add(j)
    for i, bc in enumerate(base):
        if i not in used_b:
            pairs.append((bc, None, 0.0, "unmatched"))
    for j, tc in enumerate(target):
        if j not in used_t:
            pairs.append((None, tc, 0.0, "unmatched"))
    # order by target position, deletions placed after their predecessor in base order
    def sort_key(p):
        b, t, *_ = p
        return (t.order_index if t else (b.order_index + 0.5), 0 if t else 1)
    return sorted(pairs, key=sort_key)


def compare_clauses(base: list[ClauseIn], target: list[ClauseIn]) -> list[ComparedItem]:
    items: list[ComparedItem] = []
    base_rank = {id(c): k for k, c in enumerate(base)}
    target_rank = {id(c): k for k, c in enumerate(target)}
    aligned = align_clauses(base, target)
    matched = [(b, t) for b, t, *_ in aligned if b and t]
    # move heuristic: a clause is moved when its relative order changes against more than one matched neighbour
    for b, t, score, method in aligned:
        if b and t:
            same = normalize(b.text) == normalize(t.text)
            ratio = text_ratio(b.text, t.text)
            moved = False
            br, tr = base_rank[id(b)], target_rank[id(t)]
            earlier_in_base = sum(1 for x, y in matched if base_rank[id(x)] < br and target_rank[id(y)] > tr)
            later_in_base = sum(1 for x, y in matched if base_rank[id(x)] > br and target_rank[id(y)] < tr)
            if earlier_in_base + later_in_base > 1:
                moved = True
            renumbered = b.clause_ref != t.clause_ref
            if same:
                ctype = "moved" if moved else ("renumbered" if renumbered else "unchanged")
                items.append(ComparedItem(ctype, b, t, 1.0, [{"op": "equal", "text": t.text}], None, False, method))
            else:
                sem = describe_semantic_change(t.category or b.category, b.text, t.text)
                items.append(ComparedItem("modified", b, t, round(ratio, 3), word_diff(b.text, t.text), sem,
                                          bool(sem) or ratio < 0.85, method + ("+moved" if moved else "")))
        elif b:
            sem = describe_semantic_change(b.category, b.text, None)
            items.append(ComparedItem("deleted", b, None, None, [{"op": "delete", "text": b.text}], sem, True, "unmatched"))
        else:
            sem = describe_semantic_change(t.category, None, t.text)
            items.append(ComparedItem("added", None, t, None, [{"op": "insert", "text": t.text}], sem, True, "unmatched"))
    return items


def comparison_stats(items: list[ComparedItem]) -> dict:
    s = {"total_changes": 0, "added": 0, "deleted": 0, "modified": 0, "moved": 0, "renumbered": 0, "unchanged": 0,
         "financial_changes": 0, "liability_changes": 0, "termination_changes": 0}
    for it in items:
        s[it.change_type] = s.get(it.change_type, 0) + 1
        if it.change_type not in ("unchanged", "renumbered"):
            s["total_changes"] += 1
        kinds = set((it.semantic or {}).get("kinds", []))
        cat = it.category
        if it.change_type in ("unchanged", "renumbered", "moved"):
            continue
        if "financial" in kinds or cat in ("payment", "penalties"):
            s["financial_changes"] += 1
        if "liability" in kinds or cat in ("liability", "indemnification"):
            s["liability_changes"] += 1
        if "termination" in kinds or cat == "termination":
            s["termination_changes"] += 1
    return s
