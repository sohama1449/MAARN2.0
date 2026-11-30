from __future__ import annotations

import math

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db, utcnow
from app.core.deps import get_current_user, require_farmer
from app.domain.enums import CropCycleStatus
from app.models import Crop, CropCycle, Farm, FarmBoundary, FarmerProfile, SoilReport, StoredFile, User
from app.schemas.common import Message
from app.schemas.farm import BoundaryIn, CropRefOut, FarmCreate, FarmOut, FarmUpdate
from app.services.audit import audit
from app.services.farm_service import owned_farm

router = APIRouter(tags=["farms"])

OPEN_STATES = [CropCycleStatus.PLANNED, CropCycleStatus.ACTIVE, CropCycleStatus.HARVESTED]


def _out(db: Session, farm: Farm) -> FarmOut:
    out = FarmOut.model_validate(farm)
    out.has_boundary = farm.boundary is not None
    out.active_crop_cycles = (
        db.query(func.count(CropCycle.id)).filter(CropCycle.farm_id == farm.id, CropCycle.status.in_(OPEN_STATES)).scalar()
        or 0
    )
    return out


def _polygon_area_ha(ring: list[list[float]]) -> float:
    """Approximate geodesic polygon area (spherical excess formula), hectares."""
    r = 6378137.0
    total = 0.0
    for i in range(len(ring) - 1):
        lon1, lat1 = map(math.radians, ring[i][:2])
        lon2, lat2 = map(math.radians, ring[i + 1][:2])
        total += (lon2 - lon1) * (2 + math.sin(lat1) + math.sin(lat2))
    return abs(total * r * r / 2.0) / 10000.0


@router.get("/farms", response_model=list[FarmOut])
def list_farms(user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farms = db.query(Farm).filter(Farm.owner_id == user.id, Farm.archived_at.is_(None)).order_by(Farm.created_at).all()
    return [_out(db, f) for f in farms]


@router.post("/farms", response_model=FarmOut, status_code=201)
def create_farm(body: FarmCreate, request: Request, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farm = Farm(owner_id=user.id, **body.model_dump())
    db.add(farm)
    fp = db.query(FarmerProfile).filter_by(user_id=user.id).first()
    if fp and not fp.onboarding_completed:
        fp.onboarding_completed = True
    db.flush()
    audit(db, "farm.create", user.id, "farm", farm.id, request)
    db.commit()
    db.refresh(farm)
    return _out(db, farm)


@router.get("/farms/{farm_id}", response_model=FarmOut)
def get_farm(farm_id: int, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    return _out(db, owned_farm(db, farm_id, user.id))


@router.put("/farms/{farm_id}", response_model=FarmOut)
def update_farm(farm_id: int, body: FarmUpdate, request: Request, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farm = owned_farm(db, farm_id, user.id)
    data = body.model_dump(exclude_unset=True)
    if ("latitude" in data) != ("longitude" in data):
        raise HTTPException(status_code=422, detail="Update latitude and longitude together")
    for k, v in data.items():
        setattr(farm, k, v)
    audit(db, "farm.update", user.id, "farm", farm.id, request, {"fields": sorted(data)})
    db.commit()
    db.refresh(farm)
    return _out(db, farm)


@router.delete("/farms/{farm_id}", response_model=Message)
def delete_farm(farm_id: int, request: Request, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    """Farms with crop history are archived (history retained); empty farms are deleted."""
    farm = owned_farm(db, farm_id, user.id)
    open_cycles = db.query(CropCycle).filter(CropCycle.farm_id == farm.id, CropCycle.status.in_(OPEN_STATES)).count()
    if open_cycles:
        raise HTTPException(status_code=409, detail="Close or abandon the farm's open crop cycles first.")
    has_history = db.query(CropCycle).filter(CropCycle.farm_id == farm.id).count() > 0
    if has_history:
        farm.archived_at = utcnow()
        msg = "Farm archived. Its crop history is retained."
    else:
        db.delete(farm)
        msg = "Farm deleted."
    audit(db, "farm.delete", user.id, "farm", farm_id, request, {"archived": has_history})
    db.commit()
    return Message(message=msg)


@router.put("/farms/{farm_id}/boundary", response_model=dict)
def set_boundary(farm_id: int, body: BoundaryIn, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farm = owned_farm(db, farm_id, user.id)
    area = round(_polygon_area_ha(body.geojson["coordinates"][0]), 4)
    if farm.boundary:
        farm.boundary.geojson = body.geojson
        farm.boundary.computed_area_hectares = area
    else:
        db.add(FarmBoundary(farm_id=farm.id, owner_id=user.id, geojson=body.geojson, computed_area_hectares=area))
    db.commit()
    return {"farm_id": farm.id, "geojson": body.geojson, "computed_area_hectares": area}


@router.get("/farms/{farm_id}/boundary", response_model=dict)
def get_boundary(farm_id: int, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farm = owned_farm(db, farm_id, user.id)
    if not farm.boundary:
        return {"farm_id": farm.id, "geojson": None, "computed_area_hectares": None}
    return {"farm_id": farm.id, "geojson": farm.boundary.geojson, "computed_area_hectares": farm.boundary.computed_area_hectares}


@router.get("/farms/{farm_id}/history", response_model=dict)
def farm_history(farm_id: int, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farm = owned_farm(db, farm_id, user.id)
    cycles = db.query(CropCycle).filter(CropCycle.farm_id == farm.id).order_by(CropCycle.created_at.desc()).all()
    soils = db.query(SoilReport).filter(SoilReport.farm_id == farm.id).order_by(SoilReport.tested_on.desc()).all()
    docs = db.query(StoredFile).filter(StoredFile.owner_id == user.id, StoredFile.related_type == "farm_document",
                                       StoredFile.related_id == farm.id).all()
    return {
        "farm_id": farm.id,
        "crop_cycles": [
            {"id": c.id, "crop_name": c.crop_name, "season": c.season, "season_year": c.season_year,
             "status": c.status, "sowing_date": c.sowing_date, "closed_at": c.closed_at}
            for c in cycles
        ],
        "soil_reports": [{"id": s.id, "tested_on": s.tested_on, "laboratory": s.laboratory} for s in soils],
        "documents": [{"id": d.id, "name": d.original_name, "uploaded_at": d.created_at} for d in docs],
    }


@router.get("/crops", response_model=list[CropRefOut])
def list_crops(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Reference crops installed by administrators (each with a documented source)."""
    return db.query(Crop).filter(Crop.is_active.is_(True)).order_by(Crop.name).all()
