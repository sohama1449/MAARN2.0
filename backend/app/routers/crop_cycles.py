from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db, utcnow
from app.core.deps import require_farmer
from app.domain.enums import CropCycleStatus, OrderStatus
from app.models import Crop, CropCycle, CropStageEvent, Farm, MarketplaceOrder, ProfitabilityReport, User
from app.schemas.farm import CloseCycle, CropCycleCreate, CropCycleOut, CropCycleUpdate, StageUpdate
from app.services.audit import audit
from app.services.farm_service import cycle_availability, cycle_economics, owned_cycle, owned_farm

router = APIRouter(prefix="/crop-cycles", tags=["crop-cycles"])

OPEN_ORDER = [OrderStatus.PENDING_CONFIRMATION, OrderStatus.CONFIRMED, OrderStatus.PREPARING,
              OrderStatus.DISPATCHED, OrderStatus.DELIVERED, OrderStatus.DISPUTED]


def _out(db: Session, c: CropCycle) -> CropCycleOut:
    out = CropCycleOut.model_validate(c)
    farm = db.get(Farm, c.farm_id)
    out.farm_name = farm.name if farm else None
    return out


@router.get("", response_model=list[CropCycleOut])
def list_cycles(
    farm_id: int | None = None,
    status: str | None = Query(default=None, max_length=100),
    user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
):
    q = db.query(CropCycle).filter(CropCycle.owner_id == user.id)
    if farm_id is not None:
        q = q.filter(CropCycle.farm_id == farm_id)
    if status:
        q = q.filter(CropCycle.status.in_(status.split(",")))
    return [_out(db, c) for c in q.order_by(CropCycle.created_at.desc()).all()]


@router.post("", response_model=CropCycleOut, status_code=201)
def create_cycle(body: CropCycleCreate, request: Request, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    farm = owned_farm(db, body.farm_id, user.id)
    data = body.model_dump()
    if body.crop_id is not None:
        crop = db.get(Crop, body.crop_id)
        if crop is None or not crop.is_active:
            raise HTTPException(status_code=404, detail="Reference crop not found")
        if not data["growth_stages"] and crop.growth_stages:
            data["growth_stages"] = list(crop.growth_stages)
    cycle = CropCycle(owner_id=user.id, status=CropCycleStatus.PLANNED, **data)
    db.add(cycle)
    db.flush()
    audit(db, "crop_cycle.create", user.id, "crop_cycle", cycle.id, request, {"farm_id": farm.id})
    db.commit()
    db.refresh(cycle)
    return _out(db, cycle)


@router.get("/{cycle_id}", response_model=CropCycleOut)
def get_cycle(cycle_id: int, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    return _out(db, owned_cycle(db, cycle_id, user.id))


@router.put("/{cycle_id}", response_model=CropCycleOut)
def update_cycle(cycle_id: int, body: CropCycleUpdate, request: Request, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    cycle = owned_cycle(db, cycle_id, user.id, writable=True)
    data = body.model_dump(exclude_unset=True)
    new_status = data.pop("status", None)
    for k, v in data.items():
        setattr(cycle, k, v)
    if cycle.sowing_date and cycle.status == CropCycleStatus.PLANNED:
        cycle.status = CropCycleStatus.ACTIVE
    if new_status and new_status != cycle.status:
        if new_status == CropCycleStatus.ACTIVE and not cycle.sowing_date:
            raise HTTPException(status_code=422, detail="Record the sowing date to mark the crop cycle active.")
        if new_status == CropCycleStatus.PLANNED and cycle.sowing_date:
            raise HTTPException(status_code=422, detail="A sown crop cycle cannot return to planned.")
        cycle.status = new_status
    audit(db, "crop_cycle.update", user.id, "crop_cycle", cycle.id, request, {"fields": sorted(data)})
    db.commit()
    db.refresh(cycle)
    return _out(db, cycle)


@router.post("/{cycle_id}/stage", response_model=CropCycleOut)
def update_stage(cycle_id: int, body: StageUpdate, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    cycle = owned_cycle(db, cycle_id, user.id, writable=True)
    stages = list(cycle.growth_stages or [])
    if body.stage not in stages:
        stages.append(body.stage)  # farmer-defined stage for crops without reference stages
        cycle.growth_stages = stages
    cycle.current_stage = body.stage
    db.add(CropStageEvent(owner_id=user.id, crop_cycle_id=cycle.id, stage=body.stage,
                          observed_on=body.observed_on, notes=body.notes))
    if cycle.status == CropCycleStatus.PLANNED and cycle.sowing_date:
        cycle.status = CropCycleStatus.ACTIVE
    db.commit()
    db.refresh(cycle)
    return _out(db, cycle)


@router.get("/{cycle_id}/availability", response_model=dict)
def availability(cycle_id: int, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    return cycle_availability(db, owned_cycle(db, cycle_id, user.id))


@router.get("/{cycle_id}/economics", response_model=dict)
def economics(cycle_id: int, unit: str = Query(default="quintal", pattern="^(kg|quintal|tonne)$"),
              user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    return cycle_economics(db, owned_cycle(db, cycle_id, user.id), unit)


@router.post("/{cycle_id}/close", response_model=dict)
def close_cycle(cycle_id: int, body: CloseCycle, request: Request, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    cycle = owned_cycle(db, cycle_id, user.id, writable=True)
    open_orders = db.query(MarketplaceOrder).filter(
        MarketplaceOrder.crop_cycle_id == cycle.id, MarketplaceOrder.status.in_(OPEN_ORDER)
    ).count()
    if open_orders:
        raise HTTPException(status_code=409, detail="This crop has open marketplace orders. Complete or cancel them first.")
    report = cycle_economics(db, cycle)
    cycle.status = CropCycleStatus.CLOSED
    cycle.closed_at = utcnow()
    cycle.closure_notes = body.closure_notes
    snap = ProfitabilityReport(owner_id=user.id, crop_cycle_id=cycle.id, farm_id=cycle.farm_id,
                               report_type="crop_closure", data=report)
    db.add(snap)
    audit(db, "crop_cycle.close", user.id, "crop_cycle", cycle.id, request)
    db.commit()
    return {"message": "Crop cycle closed. Its full history is retained.", "report_id": snap.id, "report": report}
