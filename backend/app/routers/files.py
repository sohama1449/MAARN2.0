from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_buyer_profile, get_current_user, get_owned
from app.domain.enums import Role
from app.models import BuyerVerificationRequest, MarketplaceListing, StoredFile, User
from app.schemas.common import Message
from app.services import storage_service
from app.services.farm_service import owned_farm

router = APIRouter(prefix="/files", tags=["files"])

ROLE_PURPOSES = {
    Role.FARMER: {"crop_image", "listing_image", "soil_report", "farm_document"},
    Role.BUYER: {"buyer_verification"},
    Role.ADMIN: {"knowledge_document"},
}


def _file_out(f: StoredFile) -> dict:
    return {
        "id": f.id,
        "purpose": f.related_type,
        "related_id": f.related_id,
        "original_name": f.original_name,
        "content_type": f.content_type,
        "size_bytes": f.size_bytes,
        "created_at": f.created_at,
        "url": f"/api/files/{f.id}",
    }


@router.post("", response_model=dict, status_code=201)
async def upload(
    purpose: str = Form(...),
    related_id: int | None = Form(default=None),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if purpose not in ROLE_PURPOSES.get(user.role, set()):
        raise HTTPException(status_code=403, detail="You cannot upload this type of file")
    if purpose == "farm_document":
        if related_id is None:
            raise HTTPException(status_code=422, detail="Select the farm this document belongs to")
        owned_farm(db, related_id, user.id)
    if purpose == "buyer_verification":
        profile = get_buyer_profile(db, user)
        if related_id is not None:
            req = db.get(BuyerVerificationRequest, related_id)
            if req is None or req.buyer_profile_id != profile.id:
                raise HTTPException(status_code=404, detail="Verification request not found")
    s = get_settings()
    limit = (s.MAX_DOCUMENT_UPLOAD_MB if purpose in {"soil_report", "farm_document", "buyer_verification", "knowledge_document"}
             else s.MAX_IMAGE_UPLOAD_MB) * 1024 * 1024
    data = await storage_service.read_limited(file, limit)
    prepared, ctype = storage_service.validate_and_prepare(data, purpose, file.filename or "upload")
    rec = storage_service.save_file(db, user.id, purpose, related_id, file.filename or "upload", prepared, ctype)
    db.commit()
    return _file_out(rec)


@router.get("", response_model=list[dict])
def my_files(purpose: str | None = None, related_id: int | None = None,
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(StoredFile).filter(StoredFile.owner_id == user.id)
    if purpose:
        q = q.filter(StoredFile.related_type == purpose)
    if related_id is not None:
        q = q.filter(StoredFile.related_id == related_id)
    return [_file_out(f) for f in q.order_by(StoredFile.created_at.desc()).all()]


def _can_read(db: Session, user: User, f: StoredFile) -> bool:
    if f.owner_id == user.id:
        return True
    if user.role == Role.ADMIN and f.related_type in {"buyer_verification", "knowledge_document", "listing_image"}:
        return True
    if f.related_type == "listing_image":
        # Visible when attached to a listing that is publicly active.
        listing = (
            db.query(MarketplaceListing)
            .filter(MarketplaceListing.farmer_id == f.owner_id, MarketplaceListing.status == "active")
            .all()
        )
        return any(f.id in (l.image_file_ids or []) for l in listing)
    return False


@router.get("/{file_id}")
def download(file_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = db.get(StoredFile, file_id)
    if f is None or not _can_read(db, user, f):
        raise HTTPException(status_code=404, detail="File not found")
    data = storage_service.read_bytes(f)
    disposition = "inline" if f.content_type.startswith("image/") else "attachment"
    safe_name = "".join(c for c in f.original_name if c.isalnum() or c in "._- ")[:100] or "file"
    return Response(
        content=data,
        media_type=f.content_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=300",
        },
    )


@router.delete("/{file_id}", response_model=Message)
def delete(file_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = get_owned(db, StoredFile, file_id, user.id)
    if f.related_type == "buyer_verification" and f.related_id is not None:
        raise HTTPException(status_code=409, detail="Documents attached to a submitted verification request are retained for review.")
    storage_service.delete_file(db, f)
    db.commit()
    return Message(message="File deleted")
