"""Semantic search over document chunks stored in the main database.

Each chunk's embedding is saved on its `document_chunks` row. Search compares the question's embedding with every chunk
the user is allowed to see (cosine similarity). Permission filtering happens here, before anything reaches the AI.
This is fast enough for thousands of documents and needs no separate vector database.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings import LOCAL_MODEL, cosine, embed_texts
from app.models import DocumentChunk


def index_chunks(db: Session, chunks: list[DocumentChunk]) -> str:
    """Compute and store embeddings for the given chunks. Returns the embedding model used."""
    if not chunks:
        return "none"
    vectors, model = embed_texts([c.text for c in chunks])
    for c, v in zip(chunks, vectors):
        c.embedding, c.embedding_model = v, model
    db.flush()
    return model


def _visible(c: DocumentChunk, allowed: set[str] | None, wanted: set[str] | None, kb_levels: list[str], department_id: str | None) -> bool:
    if c.source_kind == "knowledge":
        if wanted:  # the user restricted the search to specific agreements
            return False
        return c.access_level in kb_levels or (c.access_level == "department" and bool(department_id) and str(c.department_id) == department_id)
    aid = str(c.agreement_id)
    return (wanted is None or aid in wanted) and (allowed is None or aid in allowed)


def semantic_search(db: Session, query: str, k: int = 8, *, allowed_agreements: list[uuid.UUID] | None,
                    kb_levels: list[str], department_id=None, agreement_ids: list[uuid.UUID] | None = None):
    """Return the k most similar chunks the user may see, as (chunk, score) pairs.

    allowed_agreements=None means the user can see every agreement.
    """
    vecs, model = embed_texts([query])
    vec = vecs[0]
    chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.embedding.is_not(None))).all()
    # Chunks indexed with a different embedding model (e.g. before watsonx.ai was connected, or after the model changed)
    # cannot be compared with this query. Re-index them once with the current model, when it is the watsonx model.
    stale = [c for c in chunks if c.embedding_model != model]
    if stale and model != LOCAL_MODEL:
        try:
            index_chunks(db, stale)
            db.commit()
        except Exception:  # noqa: BLE001 - search still works on the chunks that match
            db.rollback()
    allowed = {str(a) for a in allowed_agreements} if allowed_agreements is not None else None
    wanted = {str(a) for a in agreement_ids} if agreement_ids else None
    dept = str(department_id) if department_id else None
    scored = [(c, cosine(vec, c.embedding)) for c in chunks
              if c.embedding_model == model and len(c.embedding or []) == len(vec) and _visible(c, allowed, wanted, kb_levels, dept)]
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:k]
