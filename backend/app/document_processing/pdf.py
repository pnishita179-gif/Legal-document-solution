"""PDF extraction with PyMuPDF; Tesseract OCR for image-only pages."""
from __future__ import annotations

import io
import logging
import shutil
from dataclasses import dataclass, field

from app.core.config import settings

log = logging.getLogger(__name__)


@dataclass
class ParsedPdf:
    blocks: list[dict]
    page_count: int
    ocr_pages: list[int] = field(default_factory=list)
    ocr_unavailable_pages: list[int] = field(default_factory=list)
    tables: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    @property
    def text(self) -> str:
        return "\n".join(b["text"] for b in self.blocks)

    def to_content_json(self) -> dict:
        return {"format": "pdf", "blocks": self.blocks, "page_count": self.page_count, "ocr_pages": self.ocr_pages,
                "ocr_unavailable_pages": self.ocr_unavailable_pages, "tables": self.tables, "warnings": self.warnings}


def ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return False
    cmd = settings.TESSERACT_CMD or shutil.which("tesseract")
    return bool(cmd)


def _ocr_page(page) -> str:
    import pytesseract
    from PIL import Image

    if settings.TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
    pix = page.get_pixmap(dpi=300)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    return pytesseract.image_to_string(img)


def parse_pdf(data: bytes) -> ParsedPdf:
    import pymupdf as fitz

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:  # noqa: BLE001
        raise ValueError("File is not a readable PDF") from exc
    if doc.needs_pass:
        raise ValueError("Encrypted PDFs are not supported")
    blocks: list[dict] = []
    result = ParsedPdf(blocks=blocks, page_count=doc.page_count, metadata={k: v for k, v in (doc.metadata or {}).items() if v})
    can_ocr = ocr_available()
    n = 0
    for pno in range(doc.page_count):
        page = doc[pno]
        page_num = pno + 1
        raw = page.get_text("dict")
        text_blocks = []
        sizes = []
        for b in raw.get("blocks", []):
            if b.get("type") != 0:
                continue
            lines = []
            bsize = []
            bold = False
            for line in b.get("lines", []):
                spans = line.get("spans", [])
                lines.append("".join(s.get("text", "") for s in spans))
                for s in spans:
                    bsize.append(s.get("size", 0))
                    bold = bold or bool(s.get("flags", 0) & 16) or "Bold" in s.get("font", "")
            t = " ".join(x.strip() for x in lines if x.strip())
            if t:
                avg = sum(bsize) / len(bsize) if bsize else 0
                sizes.append(avg)
                text_blocks.append((t, avg, bold, b.get("bbox")))
        page_text_len = sum(len(t[0]) for t in text_blocks)
        if page_text_len < 25 and page.get_images():
            if can_ocr:
                try:
                    ocr_text = _ocr_page(page)
                    result.ocr_pages.append(page_num)
                    for para in [p.strip() for p in ocr_text.split("\n\n") if p.strip()]:
                        n += 1
                        blocks.append({"id": f"pg{page_num}-b{n}", "text": " ".join(para.split()), "page": page_num,
                                       "style": None, "ocr": True})
                except Exception as exc:  # noqa: BLE001
                    log.warning("OCR failed on page %s: %s", page_num, type(exc).__name__)
                    result.ocr_unavailable_pages.append(page_num)
                    result.warnings.append(f"OCR failed on page {page_num}")
            else:
                result.ocr_unavailable_pages.append(page_num)
                result.warnings.append(f"Page {page_num} appears to be scanned but Tesseract OCR is not installed")
            continue
        body = sorted(sizes)[len(sizes) // 2] if sizes else 0
        for t, size, bold, bbox in text_blocks:
            n += 1
            style = "Heading1" if (size >= body + 1.5 or (bold and len(t) < 90)) else None
            blocks.append({"id": f"pg{page_num}-b{n}", "text": t, "page": page_num, "style": style, "ocr": False,
                           "bbox": [round(x, 1) for x in bbox] if bbox else None})
        try:
            for ti, tab in enumerate(page.find_tables().tables):
                result.tables.append({"page": page_num, "index": ti, "rows": tab.extract()})
        except Exception:  # noqa: BLE001 - table finder is best effort
            pass
    return result
