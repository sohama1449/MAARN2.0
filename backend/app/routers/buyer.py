from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_buyer_profile, require_buyer
from app.domain.enums import VerificationStatus
from app.domain.validators import is_valid_gstin
from app.models import BuyerVerificationRequest, StoredFile, User
from app.schemas.auth import BuyerProfileOut, BuyerProfileUpdate
from app.schemas.marketplace import VerificationSubmit
from app.services.audit import audit

router = APIRouter(prefix="/buyer", tags=["buyer"])

PERMISSIONS = {
    "unverified": {
        "allowed": ["Browse and search produce listings", "Save listings", "Manage your profile",
                    "Submit business verification"],
        "restricted": ["Send enquiries to farmers", "Make or accept offers", "Place orders"],
    },
    "verified": {"allowed": ["All marketplace actions"], "restricted": []},
}


def _request_out(db: Session, r: BuyerVerificationRequest) -> dict:
    docs = db.query(StoredFile).filter(StoredFile.related_type == "buyer_verification", StoredFile.related_id == r.id).all()
    return {
        "id": r.id,
        "status": r.status,
        "submitted_gstin": r.submitted_gstin,
        "submitted_registration_number": r.submitted_registration_number,
        "submitted_address": r.submitted_address,
        "buyer_notes": r.buyer_notes,
        "reviewed_at": r.reviewed_at,
        "review_reason": r.review_reason,
        "created_at": r.created_at,
        "documents": [{"id": d.id, "name": d.original_name, "url": f"/api/files/{d.id}"} for d in docs],
    }


@router.get("/profile", response_model=dict)
def get_profile(user: User = Depends(require_buyer), db: Session = Depends(get_db)):
    p = get_buyer_profile(db, user)
    verified = p.verification_status == VerificationStatus.APPROVED
    return {
        "profile": BuyerProfileOut.model_validate(p).model_dump(),
        "permissions": PERMISSIONS["verified" if verified else "unverified"],
        "verification_requests": [_request_out(db, r) for r in p.verification_requests],
    }


@router.put("/profile", response_model=BuyerProfileOut)
def update_profile(body: BuyerProfileUpdate, request: Request, user: User = Depends(require_buyer), db: Session = Depends(get_db)):
    p = get_buyer_profile(db, user)
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        if v is not None:
            setattr(p, k, v)
    if "contact_person" in data and data["contact_person"]:
        user.full_name = data["contact_person"]
    audit(db, "buyer.profile_update", user.id, "buyer_profile", p.id, request, {"fields": sorted(data)})
    db.commit()
    db.refresh(p)
    return p


@router.post("/verification", response_model=dict, status_code=201)
def submit_verification(body: VerificationSubmit, request: Request, user: User = Depends(require_buyer), db: Session = Depends(get_db)):
    p = get_buyer_profile(db, user)
    if not user.email_verified:
        raise HTTPException(status_code=403, detail="Verify your email address before submitting business verification.")
    if p.verification_status in {VerificationStatus.PENDING, VerificationStatus.UNDER_REVIEW}:
        raise HTTPException(status_code=409, detail="A verification request is already being reviewed.")
    if p.verification_status == VerificationStatus.APPROVED:
        raise HTTPException(status_code=409, detail="Your business is already verified.")
    gstin = (body.gstin or "").strip().upper() or None
    if gstin and not is_valid_gstin(gstin):
        raise HTTPException(status_code=422, detail="GSTIN is not valid (format or checksum).")
    if not gstin and not body.business_registration_number and not body.document_file_ids:
        raise HTTPException(status_code=422, detail="Provide a GSTIN, a business registration number, or at least one supporting document.")
    req = BuyerVerificationRequest(
        buyer_profile_id=p.id, status=VerificationStatus.PENDING, submitted_gstin=gstin,
        submitted_registration_number=body.business_registration_number, submitted_address=body.business_address,
        buyer_notes=body.notes,
    )
    db.add(req)
    db.flush()
    for fid in body.document_file_ids:
        f = db.get(StoredFile, fid)
        if f is None or f.owner_id != user.id or f.related_type != "buyer_verification" or f.related_id not in (None, req.id):
            raise HTTPException(status_code=422, detail="Invalid verification document")
        f.related_id = req.id
    p.verification_status = VerificationStatus.PENDING
    p.business_address = body.business_address
    if gstin:
        p.gstin = gstin
    if body.business_registration_number:
        p.business_registration_number = body.business_registration_number
    audit(db, "buyer.verification_submitted", user.id, "verification_request", req.id, request)
    db.commit()
    return _request_out(db, req)
