"""Legal knowledge base: extraction, clause-aware chunking, embedding and indexing (stored in the main database)."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.document_processing.clauses import segment_clauses
from app.document_processing.ooxml import parse_docx
from app.document_processing.pdf import parse_pdf
from app.models import ClauseLibrary, DocumentChunk, KnowledgeDocument
from app.services.storage import get_storage
from app.services.vector_store import index_chunks

SOURCE_PRIORITY = {"policy": 1.0, "guideline": 0.95, "template": 0.95, "clause": 0.95, "checklist": 0.9,
                   "approved_agreement": 0.85, "historical_agreement": 0.7}


def _blocks_from(doc: KnowledgeDocument) -> list[dict]:
    if doc.file_id:
        from app.models import DocumentFile
        f = Session.object_session(doc).get(DocumentFile, doc.file_id)
        data = get_storage().get(f.storage_key)
        if f.file_kind == "docx":
            p = parse_docx(data)
            return [{"id": x.id, "text": x.revised_text, "style": x.style} for x in p.paragraphs]
        pdf = parse_pdf(data)
        return pdf.blocks
    return [{"id": f"t-{i}", "text": line, "style": None} for i, line in enumerate((doc.plain_text or "").split("\n"))]


def index_knowledge_document(db: Session, doc_id) -> KnowledgeDocument:
    doc = db.get(KnowledgeDocument, doc_id)
    doc.index_status, doc.error = "indexing", None
    db.commit()
    try:
        db.execute(delete(DocumentChunk).where(DocumentChunk.knowledge_document_id == doc.id))
        blocks = _blocks_from(doc)
        doc.plain_text = "\n".join(b["text"] for b in blocks)
        rows = []
        for i, c in enumerate(segment_clauses(blocks)):
            text = f"{c.title}\n{c.text}".strip()
            if not text:
                continue
            for j in range(0, len(text), 1200):
                rows.append(DocumentChunk(knowledge_document_id=doc.id, chunk_index=len(rows), text=text[j:j + 1300],
                                          clause_ref=c.clause_ref, department_id=doc.department_id,
                                          approval_status=doc.approval_status, source_kind="knowledge", access_level=doc.access_level,
                                          meta={"title": doc.title, "doc_type": doc.doc_type, "clause_title": c.title,
                                                "is_current": doc.is_current, "priority": SOURCE_PRIORITY.get(doc.doc_type, 0.7)}))
        db.add_all(rows)
        db.flush()
        index_chunks(db, rows)
        doc.chunk_count, doc.index_status, doc.indexed_at = len(rows), "indexed", datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        doc = db.get(KnowledgeDocument, doc_id)
        doc.index_status, doc.error = "failed", f"{type(exc).__name__}: {str(exc)[:300]}"
        db.commit()
    return doc


def sync_clause_library(db: Session) -> KnowledgeDocument:
    """Mirror approved library clauses into a knowledge document so RAG can cite them."""
    doc = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.doc_type == "clause", KnowledgeDocument.title == "Approved Clause Library"))
    if not doc:
        doc = KnowledgeDocument(title="Approved Clause Library", doc_type="clause", approval_status="approved",
                                access_level="all", description="Automatically synchronised from the clause library")
        db.add(doc)
        db.flush()
    rows = db.scalars(select(ClauseLibrary).where(ClauseLibrary.approval_status == "approved", ClauseLibrary.is_latest.is_(True))).all()
    doc.plain_text = "\n".join(f"{i + 1}. {c.title}\n{c.clause_text}" for i, c in enumerate(rows))
    db.flush()
    return index_knowledge_document(db, doc.id)
