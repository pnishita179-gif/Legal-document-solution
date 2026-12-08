"""Minimal writer for genuine OOXML .docx packages with comments and tracked changes.

Used to generate the fictional demo agreements and the parser test fixtures. Output opens in Microsoft Word.

Paragraph items:
  "plain text"
  ("ins", text, author, date)          tracked insertion
  ("del", text, author, date)          tracked deletion
  ("move_from", text, author, date, name) / ("move_to", text, author, date, name)
  ("fmt", text, author, date)          bold run with a tracked formatting change
  ("cs", id, ...)  commentRangeStart for one or more comment ids
  ("ce", id, ...)  commentRangeEnd + commentReference for one or more ids
  ("cref", id)     point comment (reference only)
  ("runs", [text, text, ...])          text split across several runs (for multi-run tests)
"""
from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS_DECL = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
    'xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml" '
    'xmlns:w16cid="http://schemas.microsoft.com/office/word/2016/wordml/cid" '
    'xmlns:w16cex="http://schemas.microsoft.com/office/word/2018/wordml/cex" '
    'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" mc:Ignorable="w14 w15 w16cid w16cex"'
)


def _t(text: str, tag: str = "w:t") -> str:
    return f'<{tag} xml:space="preserve">{escape(text)}</{tag}>'


@dataclass
class Comment:
    id: str
    author: str | None
    initials: str | None
    date: str | None
    text: str
    parent: str | None = None
    done: bool = False


@dataclass
class DocxBuilder:
    title: str = "Document"
    author: str = "Legal Document Intelligence Solution Demo Generator"
    include_extended: bool = True
    include_ids: bool = True
    include_extensible: bool = True
    body: list[str] = field(default_factory=list)
    comments: list[Comment] = field(default_factory=list)
    _rev: int = 100
    _para_seq: int = 0x10000000

    # ------------------------------------------------------------------ content
    def _next_rev(self) -> int:
        self._rev += 1
        return self._rev

    def _next_para_id(self) -> str:
        self._para_seq += 7
        return f"{self._para_seq:08X}"

    def _items(self, items) -> str:
        out = []
        for it in items:
            if isinstance(it, str):
                out.append(f"<w:r>{_t(it)}</w:r>")
                continue
            kind = it[0]
            if kind == "ins":
                _, text, author, date = it
                out.append(f'<w:ins w:id="{self._next_rev()}" w:author="{escape(author)}" w:date="{date}"><w:r>{_t(text)}</w:r></w:ins>')
            elif kind == "del":
                _, text, author, date = it
                out.append(f'<w:del w:id="{self._next_rev()}" w:author="{escape(author)}" w:date="{date}"><w:r>{_t(text, "w:delText")}</w:r></w:del>')
            elif kind in ("move_from", "move_to"):
                _, text, author, date, name = it
                tag = "moveFrom" if kind == "move_from" else "moveTo"
                rng = self._next_rev()
                ttag = "w:delText" if kind == "move_from" else "w:t"
                out.append(
                    f'<w:{tag}RangeStart w:id="{rng}" w:author="{escape(author)}" w:date="{date}" w:name="{name}"/>'
                    f'<w:{tag} w:id="{self._next_rev()}" w:author="{escape(author)}" w:date="{date}"><w:r>{_t(text, ttag if kind == "move_to" else "w:t")}</w:r></w:{tag}>'
                    f'<w:{tag}RangeEnd w:id="{rng}"/>')
            elif kind == "fmt":
                _, text, author, date = it
                out.append(f'<w:r><w:rPr><w:b/><w:rPrChange w:id="{self._next_rev()}" w:author="{escape(author)}" w:date="{date}"><w:rPr/></w:rPrChange></w:rPr>{_t(text)}</w:r>')
            elif kind == "cs":
                out.extend(f'<w:commentRangeStart w:id="{cid}"/>' for cid in it[1:])
            elif kind == "ce":
                for cid in it[1:]:
                    out.append(f'<w:commentRangeEnd w:id="{cid}"/>')
                    out.append(f'<w:r><w:rPr><w:rStyle w:val="CommentReference"/></w:rPr><w:commentReference w:id="{cid}"/></w:r>')
            elif kind == "cref":
                out.append(f'<w:r><w:rPr><w:rStyle w:val="CommentReference"/></w:rPr><w:commentReference w:id="{it[1]}"/></w:r>')
            elif kind == "runs":
                out.extend(f"<w:r>{_t(x)}</w:r>" for x in it[1])
            else:
                raise ValueError(kind)
        return "".join(out)

    def _p(self, items, style: str | None = None) -> str:
        ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        return f'<w:p w14:paraId="{self._next_para_id()}" w14:textId="77777777">{ppr}{self._items(items)}</w:p>'

    def heading(self, text: str, level: int = 1, bookmark: str | None = None):
        """bookmark: a hidden Word bookmark name (starts with "_", max 40 chars) placed around the heading."""
        if not bookmark:
            self.body.append(self._p([text], style=f"Heading{level}"))
            return self
        bid = self._next_rev()
        self.body.append(f'<w:p w14:paraId="{self._next_para_id()}" w14:textId="77777777"><w:pPr><w:pStyle w:val="Heading{level}"/></w:pPr>'
                         f'<w:bookmarkStart w:id="{bid}" w:name="{escape(bookmark[:40])}"/><w:r>{_t(text)}</w:r><w:bookmarkEnd w:id="{bid}"/></w:p>')
        return self

    def title_para(self, text: str):
        self.body.append(self._p([text], style="Title"))
        return self

    def para(self, *items, style: str | None = None):
        self.body.append(self._p(list(items), style=style))
        return self

    def raw(self, xml: str):
        self.body.append(xml)
        return self

    def table(self, rows: list[list[list]]):
        """rows -> cells -> paragraph item lists."""
        trs = []
        for row in rows:
            tcs = []
            for cell in row:
                tcs.append(f'<w:tc><w:tcPr><w:tcW w:w="3000" w:type="dxa"/></w:tcPr>{self._p(cell)}</w:tc>')
            trs.append(f"<w:tr>{''.join(tcs)}</w:tr>")
        self.body.append('<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="0" w:type="auto"/>'
                         '<w:tblBorders><w:top w:val="single" w:sz="4"/><w:left w:val="single" w:sz="4"/>'
                         '<w:bottom w:val="single" w:sz="4"/><w:right w:val="single" w:sz="4"/>'
                         '<w:insideH w:val="single" w:sz="4"/><w:insideV w:val="single" w:sz="4"/></w:tblBorders>'
                         f'</w:tblPr>{"".join(trs)}</w:tbl>')
        return self

    def comment(self, id: str, author: str | None, initials: str | None, date: str | None, text: str,
                parent: str | None = None, done: bool = False):
        self.comments.append(Comment(str(id), author, initials, date, text, parent, done))
        return self

    # ------------------------------------------------------------------ package
    def _comments_xml(self) -> tuple[str, dict[str, str]]:
        para_ids: dict[str, str] = {}
        parts = []
        for c in self.comments:
            pid = self._next_para_id()
            para_ids[c.id] = pid
            attrs = f'w:id="{c.id}"'
            if c.author is not None:
                attrs += f' w:author="{escape(c.author)}"'
            if c.date is not None:
                attrs += f' w:date="{c.date}"'
            if c.initials is not None:
                attrs += f' w:initials="{escape(c.initials)}"'
            parts.append(
                f'<w:comment {attrs}><w:p w14:paraId="{pid}" w14:textId="77777777"><w:pPr><w:pStyle w:val="CommentText"/></w:pPr>'
                f'<w:r><w:rPr><w:rStyle w:val="CommentReference"/></w:rPr><w:annotationRef/></w:r>'
                f'<w:r>{_t(c.text)}</w:r></w:p></w:comment>')
        return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:comments {NS_DECL}>{"".join(parts)}</w:comments>', para_ids

    def build(self) -> bytes:
        document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {NS_DECL}><w:body>'
                    f'{"".join(self.body)}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                    '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/>'
                    '</w:sectPr></w:body></w:document>')
        has_comments = bool(self.comments)
        overrides = [
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>',
            '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>',
            '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
        ]
        rels = ['<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>']
        files: dict[str, str] = {}
        if has_comments:
            cx, para_ids = self._comments_xml()
            files["word/comments.xml"] = cx
            overrides.append('<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>')
            rels.append('<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>')
            import hashlib
            durable = {c.id: f"{int(hashlib.md5((c.author or '') .encode() + c.text.encode()).hexdigest()[:7], 16):08X}" for c in self.comments}
            if self.include_extended:
                ex = []
                for c in self.comments:
                    a = f'w15:paraId="{para_ids[c.id]}" w15:done="{1 if c.done else 0}"'
                    if c.parent:
                        a += f' w15:paraIdParent="{para_ids[c.parent]}"'
                    ex.append(f"<w15:commentEx {a}/>")
                files["word/commentsExtended.xml"] = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w15:commentsEx {NS_DECL}>{"".join(ex)}</w15:commentsEx>'
                overrides.append('<Override PartName="/word/commentsExtended.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.commentsExtended+xml"/>')
                rels.append('<Relationship Id="rId3" Type="http://schemas.microsoft.com/office/2011/relationships/commentsExtended" Target="commentsExtended.xml"/>')
            if self.include_ids:
                ids = "".join(f'<w16cid:commentId w16cid:paraId="{para_ids[c.id]}" w16cid:durableId="{durable[c.id]}"/>' for c in self.comments)
                files["word/commentsIds.xml"] = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w16cid:commentsIds {NS_DECL}>{ids}</w16cid:commentsIds>'
                overrides.append('<Override PartName="/word/commentsIds.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.commentsIds+xml"/>')
                rels.append('<Relationship Id="rId4" Type="http://schemas.microsoft.com/office/2016/09/relationships/commentsIds" Target="commentsIds.xml"/>')
            if self.include_extensible:
                cex = "".join(f'<w16cex:commentExtensible w16cex:durableId="{durable[c.id]}" w16cex:dateUtc="{c.date}"/>'
                              for c in self.comments if c.date)
                files["word/commentsExtensible.xml"] = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w16cex:commentsExtensible {NS_DECL}>{cex}</w16cex:commentsExtensible>'
                overrides.append('<Override PartName="/word/commentsExtensible.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.commentsExtensible+xml"/>')
                rels.append('<Relationship Id="rId5" Type="http://schemas.microsoft.com/office/2018/08/relationships/commentsExtensible" Target="commentsExtensible.xml"/>')
        content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                         '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         '<Default Extension="xml" ContentType="application/xml"/>' + "".join(overrides) + "</Types>")
        root_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                     '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                     '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                     '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
                     '</Relationships>')
        doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(rels) + "</Relationships>")
        core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
                'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                f'<dc:title>{escape(self.title)}</dc:title><dc:creator>{escape(self.author)}</dc:creator></cp:coreProperties>')
        styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                  f'<w:styles {NS_DECL}>'
                  '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:sz w:val="22"/></w:rPr></w:rPrDefault>'
                  '<w:pPrDefault><w:pPr><w:spacing w:after="160" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
                  '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
                  '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:jc w:val="center"/></w:pPr><w:rPr><w:b/><w:sz w:val="36"/></w:rPr></w:style>'
                  '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="240"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:sz w:val="26"/></w:rPr></w:style>'
                  '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:pPr><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/></w:rPr></w:style>'
                  '<w:style w:type="paragraph" w:styleId="CommentText"><w:name w:val="annotation text"/><w:basedOn w:val="Normal"/><w:rPr><w:sz w:val="20"/></w:rPr></w:style>'
                  '<w:style w:type="character" w:styleId="CommentReference"><w:name w:val="annotation reference"/><w:rPr><w:sz w:val="16"/></w:rPr></w:style>'
                  '<w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/></w:style>'
                  '</w:styles>')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", content_types)
            zf.writestr("_rels/.rels", root_rels)
            zf.writestr("word/document.xml", document)
            zf.writestr("word/_rels/document.xml.rels", doc_rels)
            zf.writestr("word/styles.xml", styles)
            zf.writestr("docProps/core.xml", core)
            for name, xml in files.items():
                zf.writestr(name, xml)
        return buf.getvalue()
