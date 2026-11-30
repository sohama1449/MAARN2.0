"""RAG core: extraction, chunking, local embeddings and similarity retrieval.

No hosted LLM is used for embeddings. Two local backends are available:

* ``hashing`` (default) - scikit-learn HashingVectorizer with word 1-2 grams and
  L2 normalisation. Stateless, deterministic, no model download.
* ``sentence-transformers`` - optional dense local model (install the package and
  set EMBEDDING_BACKEND=sentence-transformers).
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass

import numpy as np


@dataclass
class Page:
    number: int | None
    text: str


@dataclass
class Chunk:
    index: int
    page: int | None
    text: str


class ExtractionError(ValueError):
    pass


def extract_text(data: bytes, content_type: str) -> list[Page]:
    if content_type == "application/pdf":
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise ExtractionError("Encrypted PDFs are not supported")
            pages = [Page(i + 1, (p.extract_text() or "")) for i, p in enumerate(reader.pages)]
        except ExtractionError:
            raise
        except Exception as exc:  # pypdf raises many error types for malformed files
            raise ExtractionError(f"Could not read PDF: {exc.__class__.__name__}") from exc
    elif content_type in {"text/plain", "text/markdown"}:
        try:
            pages = [Page(None, data.decode("utf-8"))]
        except UnicodeDecodeError as exc:
            raise ExtractionError("Text files must be UTF-8 encoded") from exc
    else:
        raise ExtractionError(f"Unsupported document type: {content_type}")
    total = sum(len(p.text.strip()) for p in pages)
    if total < 50:
        raise ExtractionError(
            "No extractable text found (scanned PDFs need OCR before upload)."
        )
    return pages


def _clean(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_pages(pages: list[Page], max_chars: int = 900, overlap: int = 150) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page in pages:
        text = _clean(page.text)
        if not text:
            continue
        paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        buf = ""
        for para in paras:
            while len(para) > max_chars:  # very long paragraph: hard split on sentence/space
                cut = para.rfind(". ", 0, max_chars)
                cut = cut + 1 if cut > max_chars // 2 else para.rfind(" ", 0, max_chars)
                cut = cut if cut > overlap else max_chars  # guarantees forward progress
                if buf:
                    chunks.append(Chunk(len(chunks), page.number, buf))
                    buf = ""
                chunks.append(Chunk(len(chunks), page.number, para[:cut].strip()))
                para = para[max(0, cut - overlap):].strip()
            if len(buf) + len(para) + 2 <= max_chars:
                buf = f"{buf}\n\n{para}" if buf else para
            else:
                if buf:
                    chunks.append(Chunk(len(chunks), page.number, buf))
                tail = buf[-overlap:] if buf else ""
                buf = f"{tail}\n\n{para}".strip() if tail else para
        if buf:
            chunks.append(Chunk(len(chunks), page.number, buf))
    return [c for c in chunks if len(c.text) >= 40]


class Embedder:
    name: str

    def embed(self, texts: list[str]) -> np.ndarray:  # rows L2-normalised
        raise NotImplementedError

    @property
    def stores_vectors(self) -> bool:
        return False


class HashingEmbedder(Embedder):
    name = "sklearn-hashing-1-2gram"

    def __init__(self) -> None:
        from sklearn.feature_extraction.text import HashingVectorizer

        self._vec = HashingVectorizer(
            n_features=2**18, ngram_range=(1, 2), alternate_sign=False, norm="l2", lowercase=True,
            token_pattern=r"(?u)\b\w\w+\b",
        )

    def embed(self, texts: list[str]):
        return self._vec.transform(texts)


class SentenceTransformerEmbedder(Embedder):
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer  # optional dependency

        self._model = SentenceTransformer(model_name)
        self.name = f"st:{model_name}"

    def embed(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self._model.encode(texts, normalize_embeddings=True))

    @property
    def stores_vectors(self) -> bool:
        return True


def similarity(query_vec, matrix) -> np.ndarray:
    """Cosine similarity for L2-normalised rows (sparse or dense)."""
    scores = matrix @ query_vec.T
    if hasattr(scores, "toarray"):
        scores = scores.toarray()
    return np.asarray(scores).ravel()


def top_k(scores: np.ndarray, k: int, min_score: float) -> list[tuple[int, float]]:
    if scores.size == 0:
        return []
    order = np.argsort(-scores)[:k]
    return [(int(i), float(scores[i])) for i in order if scores[i] >= min_score]
