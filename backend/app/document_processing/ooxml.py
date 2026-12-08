"""Direct Office Open XML parsing of DOCX packages.

Extracts, without relying on python-docx:
  * body paragraphs (including tables and content controls) in document order, with stable paragraph ids
  * Word comments (comments.xml) joined with commentsExtended (threads + done flag), commentsIds (durable ids)
    and commentsExtensible (UTC dates), anchored to text via commentRangeStart/End/commentReference
  * tracked revisions: w:ins, w:del (w:delText), w:moveFrom, w:moveTo, w:rPrChange, w:pPrChange
  * original (all revisions rejected) and revised (all revisions accepted) text representations

Both transitional and strict OOXML namespaces are accepted. Unknown/missing metadata is reported explicitly.
"""
from __future__ import annotations

import posixpath
from dataclasses import dataclass, field
from datetime import datetime, timezone

from dateutil import parser as dtparser
from lxml import etree

from app.document_processing.safe_zip import UnsafeDocumentError, open_safe_zip, parse_xml, read_part

W_NS = {"http://schemas.openxmlformats.org/wordprocessingml/2006/main", "http://purl.oclc.org/ooxml/wordprocessingml/main"}
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
W15 = "http://schemas.microsoft.com/office/word/2012/wordml"
W16CID = "http://schemas.microsoft.com/office/word/2016/wordml/cid"
W16CEX = "http://schemas.microsoft.com/office/word/2018/wordml/cex"
PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"

REVISION_TAGS = {"ins": "insertion", "del": "deletion", "moveFrom": "move_from", "moveTo": "move_to"}


def _ln(el) -> str | None:
    """Local name of a WordprocessingML element, else None."""
    if not isinstance(el.tag, str):
        return None
    q = etree.QName(el)
    return q.localname if q.namespace in W_NS else None


def _wattr(el, name: str) -> str | None:
    for ns in W_NS:
        v = el.get(f"{{{ns}}}{name}")
        if v is not None:
            return v
    return None


def _parse_date(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        d = dtparser.isoparse(raw)
    except (ValueError, OverflowError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


@dataclass
class Segment:
    text: str
    inserted: bool = False
    deleted: bool = False
    revision_ids: list[str] = field(default_factory=list)
    comment_ids: list[str] = field(default_factory=list)
    move: bool = False

    def to_json(self) -> dict:
        kind = "normal"
        if self.inserted and self.deleted:
            kind = "ins_del"
        elif self.inserted:
            kind = "move_to" if self.move else "ins"
        elif self.deleted:
            kind = "move_from" if self.move else "del"
        return {"t": self.text, "k": kind, "rev": self.revision_ids, "c": self.comment_ids}


@dataclass
class Paragraph:
    index: int
    id: str
    para_id: str | None
    style: str | None
    in_table: bool
    table_pos: dict | None
    numbering: dict | None
    segments: list[Segment] = field(default_factory=list)

    @property
    def revised_text(self) -> str:
        return "".join(s.text for s in self.segments if not s.deleted)

    @property
    def original_text(self) -> str:
        return "".join(s.text for s in self.segments if not s.inserted)

    @property
    def has_revisions(self) -> bool:
        return any(s.inserted or s.deleted for s in self.segments)


@dataclass
class ParsedDocx:
    paragraphs: list[Paragraph]
    comments: list[dict]
    revisions: list[dict]
    parts_found: list[str]
    warnings: list[str]
    core_properties: dict

    def to_content_json(self) -> dict:
        blocks = []
        for p in self.paragraphs:
            blocks.append({
                "id": p.id, "para_id": p.para_id, "style": p.style, "in_table": p.in_table, "table": p.table_pos,
                "text": p.revised_text, "original_text": p.original_text,
                "segments": [s.to_json() for s in p.segments if s.text],
            })
        return {"format": "docx", "blocks": blocks, "parts": self.parts_found, "warnings": self.warnings}


class _Walker:
    def __init__(self):
        self.paragraphs: list[Paragraph] = []
        self.revisions: dict[str, dict] = {}
        self.revision_order: list[str] = []
        self.active_comments: list[str] = []
        self.comment_anchor: dict[str, dict] = {}  # id -> {"paragraphs": [...], "text": [...], "deleted": [...], "start": bool, "end": bool, "ref": bool}
        self.rev_stack: list[tuple[str, str]] = []  # (key, kind)
        self._synthetic_rev = 0
        self.table_stack: list[dict] = []

    # ---- helpers
    def _anchor(self, cid: str) -> dict:
        return self.comment_anchor.setdefault(cid, {"paragraphs": [], "text": [], "deleted": [], "start": False,
                                                    "end": False, "ref": False, "in_table": False})

    def _register_revision(self, el, kind: str, para: Paragraph | None) -> str:
        rid = _wattr(el, "id")
        self._synthetic_rev += 1
        key = f"{kind}:{rid if rid is not None else 'x'}:{self._synthetic_rev}"
        unknown = []
        author = _wattr(el, "author")
        date_raw = _wattr(el, "date")
        if not author:
            unknown.append("author")
        if not date_raw:
            unknown.append("date")
        self.revisions[key] = {
            "key": key, "revision_id": rid, "change_type": kind, "author": author or "Unknown",
            "date": _parse_date(date_raw), "date_raw": date_raw, "text": "",
            "paragraph_index": para.index if para else None, "move_name": None, "unknown_fields": unknown,
            "format_details": None,
        }
        self.revision_order.append(key)
        return key

    # ---- traversal
    def walk_body(self, body):
        for child in body:
            self._block(child)

    def _block(self, el):
        name = _ln(el)
        if name == "p":
            self._paragraph(el)
        elif name == "tbl":
            self._table(el)
        elif name in ("sdt",):
            for c in el:
                if _ln(c) == "sdtContent":
                    for cc in c:
                        self._block(cc)
        elif name in ("customXml", "sdtContent"):
            for c in el:
                self._block(c)
        elif name in ("ins", "del", "moveFrom", "moveTo"):
            # block-level revision wrappers (rare); descend
            for c in el:
                self._block(c)
        elif name == "commentRangeStart":
            self._comment_start(_wattr(el, "id"), None)
        elif name == "commentRangeEnd":
            self._comment_end(_wattr(el, "id"))

    def _table(self, tbl):
        self.table_stack.append({"id": f"t{len(self.table_stack)}-{len(self.paragraphs)}", "row": -1, "col": -1})
        state = self.table_stack[-1]
        for row in tbl:
            if _ln(row) != "tr":
                continue
            state["row"] += 1
            state["col"] = -1
            for cell in row:
                cname = _ln(cell)
                if cname == "sdt":  # content control wrapping a cell
                    cells = [c for sc in cell if _ln(sc) == "sdtContent" for c in sc if _ln(c) == "tc"]
                elif cname == "tc":
                    cells = [cell]
                else:
                    continue
                for tc in cells:
                    state["col"] += 1
                    for inner in tc:
                        self._block(inner)
        self.table_stack.pop()

    def _paragraph(self, p_el):
        idx = len(self.paragraphs)
        style = None
        numbering = None
        ppr = next((c for c in p_el if _ln(c) == "pPr"), None)
        if ppr is not None:
            for c in ppr:
                n = _ln(c)
                if n == "pStyle":
                    style = _wattr(c, "val")
                elif n == "numPr":
                    numbering = {}
                    for nc in c:
                        if _ln(nc) == "ilvl":
                            numbering["level"] = _wattr(nc, "val")
                        elif _ln(nc) == "numId":
                            numbering["num_id"] = _wattr(nc, "val")
        table_pos = None
        if self.table_stack:
            st = self.table_stack[-1]
            table_pos = {"table": st["id"], "row": st["row"], "col": st["col"], "depth": len(self.table_stack)}
        para = Paragraph(index=idx, id=f"p-{idx + 1}", para_id=p_el.get(f"{{{W14}}}paraId"), style=style,
                         in_table=bool(self.table_stack), table_pos=table_pos, numbering=numbering)
        self.paragraphs.append(para)
        # comments already open from previous paragraphs span into this one
        for cid in self.active_comments:
            a = self._anchor(cid)
            if para.id not in a["paragraphs"]:
                a["paragraphs"].append(para.id)
        if ppr is not None:
            for c in ppr:
                if _ln(c) == "pPrChange":
                    key = self._register_revision(c, "paragraph_format", para)
                    self.revisions[key]["format_details"] = {"previous": [(_ln(x) or "") for x in c.iter() if _ln(x)][1:12]}
                elif _ln(c) == "rPr":
                    for rc in c:
                        if _ln(rc) in ("ins", "del"):
                            pass  # paragraph-mark revision; does not carry text
        for child in p_el:
            if _ln(child) == "pPr":
                continue
            self._inline(child, para)

    def _inline(self, el, para: Paragraph):
        name = _ln(el)
        if name is None:
            # foreign markup (e.g. mc:AlternateContent) — descend to find WordprocessingML text
            for c in el:
                self._inline(c, para)
            return
        if name == "r":
            self._run(el, para)
        elif name in REVISION_TAGS:
            kind = REVISION_TAGS[name]
            key = self._register_revision(el, kind, para)
            self.rev_stack.append((key, kind))
            for c in el:
                self._inline(c, para)
            self.rev_stack.pop()
        elif name == "commentRangeStart":
            self._comment_start(_wattr(el, "id"), para)
        elif name == "commentRangeEnd":
            self._comment_end(_wattr(el, "id"))
        elif name in ("hyperlink", "smartTag", "customXml", "fldSimple", "sdtContent", "bdo", "dir"):
            for c in el:
                self._inline(c, para)
        elif name == "sdt":
            for c in el:
                if _ln(c) == "sdtContent":
                    for cc in c:
                        self._inline(cc, para)
        elif name in ("moveFromRangeStart", "moveToRangeStart"):
            pass
        # bookmarks, proofErr, permStart etc. ignored

    def _run(self, r_el, para: Paragraph):
        rpr = next((c for c in r_el if _ln(c) == "rPr"), None)
        fmt_key = None
        if rpr is not None:
            chg = next((c for c in rpr if _ln(c) == "rPrChange"), None)
            if chg is not None:
                fmt_key = self._register_revision(chg, "run_format", para)
                current = sorted({_ln(x) for x in rpr if _ln(x) and _ln(x) != "rPrChange"})
                prev_rpr = next((c for c in chg if _ln(c) == "rPr"), None)
                previous = sorted({_ln(x) for x in prev_rpr if _ln(x)}) if prev_rpr is not None else []
                self.revisions[fmt_key]["format_details"] = {"current": current, "previous": previous}
        for c in r_el:
            n = _ln(c)
            text = None
            if n in ("t", "delText"):
                text = c.text or ""
            elif n == "tab":
                text = "\t"
            elif n in ("br", "cr"):
                text = "\n"
            elif n == "noBreakHyphen":
                text = "-"
            elif n == "commentReference":
                cid = _wattr(c, "id")
                if cid is not None:
                    a = self._anchor(cid)
                    a["ref"] = True
                    if para.id not in a["paragraphs"]:
                        a["paragraphs"].append(para.id)
                    if para.in_table:
                        a["in_table"] = True
                continue
            if text is None or text == "":
                continue
            self._emit(text, para, fmt_key)

    def _emit(self, text: str, para: Paragraph, fmt_key: str | None):
        kinds = [k for _, k in self.rev_stack]
        inserted = any(k in ("insertion", "move_to") for k in kinds)
        deleted = any(k in ("deletion", "move_from") for k in kinds)
        move = any(k in ("move_to", "move_from") for k in kinds)
        rev_keys = [key for key, _ in self.rev_stack]
        if fmt_key:
            rev_keys.append(fmt_key)
        for key in rev_keys:
            self.revisions[key]["text"] += text
        seg = Segment(text=text, inserted=inserted, deleted=deleted, revision_ids=[self.revisions[k]["revision_id"] or k for k in rev_keys],
                      comment_ids=list(self.active_comments), move=move)
        para.segments.append(seg)
        for cid in self.active_comments:
            a = self._anchor(cid)
            name = "deleted" if deleted and not inserted else "text"
            bucket = a[name]
            last = a.get(f"{name}_last_para")
            if bucket and last not in (None, para.id):
                bucket.append("\n")
            a[f"{name}_last_para"] = para.id
            bucket.append(text)
            if para.id not in a["paragraphs"]:
                a["paragraphs"].append(para.id)
            if para.in_table:
                a["in_table"] = True

    def _comment_start(self, cid, para):
        if cid is None:
            return
        a = self._anchor(cid)
        a["start"] = True
        if cid not in self.active_comments:
            self.active_comments.append(cid)
        if para is not None:
            if para.id not in a["paragraphs"]:
                a["paragraphs"].append(para.id)
            if para.in_table:
                a["in_table"] = True

    def _comment_end(self, cid):
        if cid is None:
            return
        self._anchor(cid)["end"] = True
        if cid in self.active_comments:
            self.active_comments.remove(cid)


def _relationships(zf, source_part: str) -> list[dict]:
    d, b = posixpath.split(source_part)
    rels_name = posixpath.join(d, "_rels", b + ".rels")
    data = read_part(zf, rels_name)
    if not data:
        return []
    root = parse_xml(data)
    out = []
    for rel in root:
        if etree.QName(rel).localname != "Relationship":
            continue
        target = rel.get("Target", "")
        if rel.get("TargetMode") == "External":
            continue
        full = posixpath.normpath(posixpath.join(d, target)) if not target.startswith("/") else target.lstrip("/")
        out.append({"type": rel.get("Type", ""), "target": full, "id": rel.get("Id")})
    return out


def _main_part(zf) -> str:
    for rel in _relationships(zf, ""):  # _rels/.rels
        if rel["type"].endswith("/officeDocument"):
            return rel["target"]
    return "word/document.xml"


def _comment_text(c_el) -> tuple[str, list[str]]:
    paras, para_ids = [], []
    for p in c_el.iter():
        if _ln(p) != "p":
            continue
        pid = p.get(f"{{{W14}}}paraId")
        if pid:
            para_ids.append(pid)
        buf = []
        for node in p.iter():
            n = _ln(node)
            if n == "t" and node.text:
                buf.append(node.text)
            elif n == "tab":
                buf.append("\t")
            elif n in ("br", "cr"):
                buf.append("\n")
        paras.append("".join(buf))
    return "\n".join(x for x in paras).strip(), para_ids


def parse_docx(data: bytes) -> ParsedDocx:
    zf = open_safe_zip(data)
    names = set(zf.namelist())
    main = _main_part(zf)
    if main not in names:
        raise UnsafeDocumentError("DOCX package has no main document part")
    warnings: list[str] = []
    parts_found = [main]

    doc_root = parse_xml(read_part(zf, main))
    body = next((c for c in doc_root if _ln(c) == "body"), None)
    if body is None:
        raise UnsafeDocumentError("word/document.xml has no w:body")
    walker = _Walker()
    walker.walk_body(body)

    # ---- locate comment parts through relationships (fall back to conventional names)
    rels = _relationships(zf, main)
    parts_found.append(posixpath.join(posixpath.dirname(main), "_rels", posixpath.basename(main) + ".rels"))

    def rel_part(suffix: str, default: str) -> str | None:
        for r in rels:
            if r["type"].endswith("/" + suffix):
                return r["target"]
        return default if default in names else None

    comments_part = rel_part("comments", "word/comments.xml")
    ext_part = rel_part("commentsExtended", "word/commentsExtended.xml")
    ids_part = rel_part("commentsIds", "word/commentsIds.xml")
    cex_part = rel_part("commentsExtensible", "word/commentsExtensible.xml")

    comments: list[dict] = []
    if comments_part and comments_part in names:
        parts_found.append(comments_part)
        ext_by_para: dict[str, dict] = {}
        if ext_part and ext_part in names:
            parts_found.append(ext_part)
            for ce in parse_xml(read_part(zf, ext_part)).iter(f"{{{W15}}}commentEx"):
                ext_by_para[ce.get(f"{{{W15}}}paraId")] = {
                    "parent_para": ce.get(f"{{{W15}}}paraIdParent"), "done": ce.get(f"{{{W15}}}done")}
        durable_by_para: dict[str, str] = {}
        if ids_part and ids_part in names:
            parts_found.append(ids_part)
            for ci in parse_xml(read_part(zf, ids_part)).iter(f"{{{W16CID}}}commentId"):
                durable_by_para[ci.get(f"{{{W16CID}}}paraId")] = ci.get(f"{{{W16CID}}}durableId")
        utc_by_durable: dict[str, str] = {}
        if cex_part and cex_part in names:
            parts_found.append(cex_part)
            for cx in parse_xml(read_part(zf, cex_part)).iter(f"{{{W16CEX}}}commentExtensible"):
                utc_by_durable[cx.get(f"{{{W16CEX}}}durableId")] = cx.get(f"{{{W16CEX}}}dateUtc")
        if not ext_by_para:
            warnings.append("commentsExtended.xml not present: reply threads and Word resolved status are unknown")

        para_map = {p.id: p for p in walker.paragraphs}
        raw = []
        for c in parse_xml(read_part(zf, comments_part)):
            if _ln(c) != "comment":
                continue
            cid = _wattr(c, "id")
            text, cpara_ids = _comment_text(c)
            last_para = cpara_ids[-1] if cpara_ids else None
            ext = ext_by_para.get(last_para, {}) if last_para else {}
            durable = durable_by_para.get(last_para) if last_para else None
            date_raw = _wattr(c, "date") or (utc_by_durable.get(durable) if durable else None)
            # Prefer true UTC from commentsExtensible when available
            if durable and utc_by_durable.get(durable):
                date_raw = utc_by_durable[durable]
            anchor = walker.comment_anchor.get(cid, {})
            unknown = []
            author = _wattr(c, "author")
            if not author:
                unknown.append("author")
            initials = _wattr(c, "initials")
            if not initials:
                unknown.append("initials")
            if not date_raw:
                unknown.append("date")
            if not ext_by_para:
                unknown.append("resolved_status")
            ref_text = "".join(anchor.get("text", [])).strip()
            deleted_ref = "".join(anchor.get("deleted", [])).strip()
            pids = anchor.get("paragraphs", [])
            if anchor.get("start") and anchor.get("end"):
                anchor_status = "anchored"
            elif anchor.get("ref"):
                anchor_status = "point"
            else:
                anchor_status = "orphaned"
                unknown.append("referenced_text")
            para_text = "\n".join(para_map[p].revised_text for p in pids if p in para_map)
            done = ext.get("done")
            raw.append({
                "word_comment_id": cid, "author": author or "Unknown", "initials": initials,
                "date": _parse_date(date_raw), "date_raw": date_raw, "text": text,
                "referenced_text": ref_text or (deleted_ref if deleted_ref else None),
                "referenced_deleted_text": deleted_ref or None,
                "paragraph_ids": pids, "paragraph_text": para_text or None,
                "in_table": bool(anchor.get("in_table")), "para_id": last_para, "durable_id": durable,
                "parent_para_id": ext.get("parent_para"),
                "done": None if not ext_by_para else (done in ("1", "true", "on")),
                "anchor_status": anchor_status, "unknown_fields": unknown,
            })
        by_para = {c["para_id"]: c for c in raw if c["para_id"]}
        for c in raw:
            parent = by_para.get(c["parent_para_id"]) if c["parent_para_id"] else None
            c["parent_word_comment_id"] = parent["word_comment_id"] if parent else None
            # replies are usually anchored to the same range as the parent
            if parent and not c["paragraph_ids"]:
                c["paragraph_ids"] = parent["paragraph_ids"]
                c["referenced_text"] = parent["referenced_text"]
                c["anchor_status"] = parent["anchor_status"]
            comments.append(c)
        for cid in walker.comment_anchor:
            if not any(c["word_comment_id"] == cid for c in raw):
                warnings.append(f"Comment anchor {cid} in document body has no matching entry in comments.xml")

    # ---- revisions: attach paragraph context
    revisions = []
    for key in walker.revision_order:
        r = walker.revisions[key]
        if r["change_type"] in ("insertion", "deletion", "move_from", "move_to") and not r["text"]:
            continue  # e.g. revision wrapping only a paragraph mark or a field
        p = walker.paragraphs[r["paragraph_index"]] if r["paragraph_index"] is not None else None
        r["paragraph_id"] = p.id if p else None
        r["paragraph_original"] = p.original_text if p else None
        r["paragraph_revised"] = p.revised_text if p else None
        r["in_table"] = bool(p and p.in_table)
        revisions.append(r)

    core = {}
    cp = read_part(zf, "docProps/core.xml")
    if cp:
        try:
            root = parse_xml(cp)
            for el in root:
                if isinstance(el.tag, str) and el.text:
                    core[etree.QName(el).localname] = el.text.strip()
        except UnsafeDocumentError:
            warnings.append("docProps/core.xml could not be parsed safely")
    return ParsedDocx(paragraphs=walker.paragraphs, comments=comments, revisions=revisions,
                      parts_found=parts_found, warnings=warnings, core_properties=core)
