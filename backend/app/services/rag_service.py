"""Database-backed RAG: ingestion of identified agricultural documents and retrieval
with source citations. Answers are generated only from retrieved chunks."""
from __future__ import annotations

import hashlib
import logging
import threading

import numpy as np
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain import rag_core
from app.models import KnowledgeChunk, KnowledgeDocument
from app.services import llm_service

log = logging.getLogger("agrimind.rag")

_embedder: rag_core.Embedder | None = None
_cache: dict = {"key": None, "matrix": None, "chunk_ids": []}
_lock = threading.Lock()


def get_embedder() -> rag_core.Embedder:
    global _embedder
    if _embedder is None:
        s = get_settings()
        if s.EMBEDDING_BACKEND == "sentence-transformers":
            _embedder = rag_core.SentenceTransformerEmbedder(s.EMBEDDING_MODEL)
        else:
            _embedder = rag_core.HashingEmbedder()
    return _embedder


def ingest(db: Session, *, data: bytes, content_type: str, title: str, publisher: str, source_url: str | None,
           published_year: int | None, language: str, crops: list[str], topics: list[str],
           file_id: int | None, uploaded_by_id: int) -> KnowledgeDocument:
    sha = hashlib.sha256(data).hexdigest()
    if db.query(KnowledgeDocument).filter_by(sha256=sha).first():
        raise ValueError("This document has already been added to the knowledge base.")
    doc = KnowledgeDocument(title=title, publisher=publisher, source_url=source_url, published_year=published_year,
                            language=language, crops=crops, topics=topics, file_id=file_id, sha256=sha,
                            status="processing", uploaded_by_id=uploaded_by_id)
    db.add(doc)
    db.flush()
    try:
        pages = rag_core.extract_text(data, content_type)
        chunks = rag_core.chunk_pages(pages)
        if not chunks:
            raise rag_core.ExtractionError("No usable text chunks were produced")
        emb = get_embedder()
        vectors = emb.embed([c.text for c in chunks]) if emb.stores_vectors else None
        for i, c in enumerate(chunks):
            db.add(KnowledgeChunk(document_id=doc.id, chunk_index=c.index, page_number=c.page, text=c.text,
                                  embedding=[float(x) for x in vectors[i]] if vectors is not None else None))
        doc.status = "ready"
        doc.chunk_count = len(chunks)
        doc.embedding_backend = emb.name
    except rag_core.ExtractionError as exc:
        doc.status = "failed"
        doc.error = str(exc)
    db.commit()
    db.refresh(doc)
    _invalidate()
    return doc


def _invalidate() -> None:
    with _lock:
        _cache.update({"key": None, "matrix": None, "chunk_ids": []})


def _index(db: Session):
    key = db.query(func.count(KnowledgeChunk.id), func.max(KnowledgeChunk.id)).join(KnowledgeDocument).filter(
        KnowledgeDocument.status == "ready").one()
    with _lock:
        if _cache["key"] == key and _cache["matrix"] is not None:
            return _cache["matrix"], _cache["chunk_ids"]
    rows = (db.query(KnowledgeChunk.id, KnowledgeChunk.text, KnowledgeChunk.embedding)
            .join(KnowledgeDocument).filter(KnowledgeDocument.status == "ready").order_by(KnowledgeChunk.id).all())
    if not rows:
        return None, []
    emb = get_embedder()
    if emb.stores_vectors:
        matrix = np.asarray([r.embedding for r in rows], dtype=np.float32)
    else:
        matrix = emb.embed([r.text for r in rows])
    ids = [r.id for r in rows]
    with _lock:
        _cache.update({"key": key, "matrix": matrix, "chunk_ids": ids})
    return matrix, ids


def retrieve(db: Session, query: str, k: int | None = None, crop: str | None = None) -> list[dict]:
    s = get_settings()
    matrix, ids = _index(db)
    if matrix is None:
        return []
    emb = get_embedder()
    qtext = f"{crop} {query}" if crop else query
    qv = emb.embed([qtext])
    hits = rag_core.top_k(rag_core.similarity(qv, matrix), k or s.RAG_TOP_K, s.RAG_MIN_SCORE)
    results = []
    for idx, score in hits:
        chunk = db.get(KnowledgeChunk, ids[idx])
        doc = db.get(KnowledgeDocument, chunk.document_id)
        results.append({
            "chunk_id": chunk.id, "score": round(score, 4), "text": chunk.text,
            "document": {"id": doc.id, "title": doc.title, "publisher": doc.publisher, "url": doc.source_url,
                         "year": doc.published_year, "page": chunk.page_number},
        })
    return results


def answer(db: Session, question: str, language: str = "en", crop: str | None = None, extra_context: str | None = None) -> dict:
    """Grounded answer. If nothing relevant is retrieved, the response says so and no LLM call is made."""
    hits = retrieve(db, question, crop=crop)
    if not hits:
        return {"status": "no_sources", "answer": None, "citations": [],
                "message": "No supporting document was found in the AgriMind knowledge base for this question."}
    context = "\n\n".join(
        f"[S{i + 1}] ({h['document']['title']}, {h['document']['publisher']}"
        f"{', p.' + str(h['document']['page']) if h['document']['page'] else ''})\n{h['text']}"
        for i, h in enumerate(hits)
    )
    system = (
        "You are AgriMind AI's agronomy assistant. Answer ONLY from the numbered sources provided. "
        "Cite sources inline as [S1], [S2]. If the sources do not answer the question, say that clearly. "
        "Never invent dosages, figures or sources. Recommend consulting the local Krishi Vigyan Kendra or "
        "agriculture officer for chemical use. " + llm_service.language_instruction(language)
    )
    user = f"Sources:\n{context}\n\n"
    if extra_context:
        user += f"Farm context (from the farmer's records):\n{extra_context}\n\n"
    user += f"Question: {question}"
    result = llm_service.chat([{"role": "system", "content": system}, {"role": "user", "content": user}], max_tokens=900)
    cited = [h for i, h in enumerate(hits) if f"[S{i + 1}]" in result.text]
    return {
        "status": "ok",
        "answer": result.text,
        "citations": [{"label": f"S{hits.index(h) + 1}", **h["document"], "score": h["score"]} for h in (cited or hits)],
        "model": result.model,
    }
