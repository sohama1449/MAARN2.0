"""Secure file storage. Files are stored with random names outside any public path."""
from __future__ import annotations

import hashlib
import secrets
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.image_checks import ImageValidationError, sanitize_image, validate_image
from app.models import StoredFile

PDF_MAGIC = b"%PDF-"

PURPOSES = {
    # purpose: (kind, private)
    "crop_image": ("image", True),
    "listing_image": ("image", False),
    "soil_report": ("image_or_pdf", True),
    "farm_document": ("image_or_pdf", True),
    "buyer_verification": ("image_or_pdf", True),
    "knowledge_document": ("pdf_or_text", False),
}


def upload_root() -> Path:
    root = Path(get_settings().UPLOAD_DIRECTORY).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


async def read_limited(upload: UploadFile, max_bytes: int) -> bytes:
    data = await upload.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds the {max_bytes // (1024 * 1024)} MB limit")
    if not data:
        raise HTTPException(status_code=422, detail="Empty file")
    return data


def _validate_pdf(data: bytes) -> None:
    if not data.startswith(PDF_MAGIC):
        raise HTTPException(status_code=415, detail="File is not a valid PDF")
    from pypdf import PdfReader
    import io

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise HTTPException(status_code=415, detail="Encrypted PDFs are not accepted")
        _ = len(reader.pages)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=415, detail="PDF could not be read")


def validate_and_prepare(data: bytes, purpose: str, filename: str) -> tuple[bytes, str]:
    """Return (bytes_to_store, content_type)."""
    s = get_settings()
    kind, _ = PURPOSES[purpose]
    img_max = s.MAX_IMAGE_UPLOAD_MB * 1024 * 1024
    if data.startswith(PDF_MAGIC):
        if kind not in {"image_or_pdf", "pdf_or_text"}:
            raise HTTPException(status_code=415, detail="PDF files are not accepted here")
        _validate_pdf(data)
        return data, "application/pdf"
    if kind == "pdf_or_text":
        if not filename.lower().endswith((".txt", ".md")):
            raise HTTPException(status_code=415, detail="Knowledge documents must be PDF, .txt or .md")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(status_code=415, detail="Text documents must be UTF-8 encoded")
        return data, "text/markdown" if filename.lower().endswith(".md") else "text/plain"
    try:
        validate_image(data, img_max)
    except ImageValidationError as exc:
        raise HTTPException(status_code=415, detail=str(exc))
    return sanitize_image(data), "image/jpeg"


def save_file(db: Session, owner_id: int, purpose: str, related_id: int | None, original_name: str,
              data: bytes, content_type: str, meta: dict | None = None) -> StoredFile:
    stored_name = secrets.token_hex(20)
    path = upload_root() / stored_name
    path.write_bytes(data)
    _, private = PURPOSES[purpose]
    rec = StoredFile(
        owner_id=owner_id,
        related_type=purpose,
        related_id=related_id,
        original_name=Path(original_name or "file").name[:255],
        stored_name=stored_name,
        content_type=content_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        is_private=private,
        meta=meta or {},
    )
    db.add(rec)
    db.flush()
    return rec


def file_path(rec: StoredFile) -> Path:
    path = (upload_root() / rec.stored_name).resolve()
    if path.parent != upload_root():
        raise HTTPException(status_code=404, detail="File not found")
    return path


def read_bytes(rec: StoredFile) -> bytes:
    p = file_path(rec)
    if not p.exists():
        raise HTTPException(status_code=404, detail="File content missing")
    return p.read_bytes()


def delete_file(db: Session, rec: StoredFile) -> None:
    p = file_path(rec)
    if p.exists():
        p.unlink()
    db.delete(rec)
