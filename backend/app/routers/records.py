"""Farming-lifecycle records: soil, observations, activities, irrigation, fertilizer,
inventory, harvest, storage/post-harvest, expenses and off-platform sales.

Every endpoint scopes queries by ``owner_id`` and validates that referenced farms,
crop cycles and inventory items belong to the authenticated farmer. Operations
that touch several tables (inventory balances, linked expenses) run in a single
database transaction.
"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_owned, require_farmer
from app.domain import soil as soil_rules
from app.domain.units import UnitError, convert_mass
from app.models import (
    Crop,
    CropCycle,
    CropObservation,
    CropSale,
    Expense,
    FarmActivity,
    FertilizerApplication,
    HarvestRecord,
    InputItem,
    InputPurchase,
    InputUsage,
    IrrigationRecord,
    SoilReport,
    StorageRecord,
    StoredFile,
    User,
)
from app.schemas.common import Message
from app.schemas.farm import (
    ActivityIn,
    ActivityOut,
    ActivityUpdate,
    ExpenseIn,
    ExpenseOut,
    FertilizerIn,
    FertilizerOut,
    HarvestIn,
    HarvestOut,
    InputItemIn,
    InputItemOut,
    InputPurchaseIn,
    InputPurchaseOut,
    InputUsageIn,
    InputUsageOut,
    IrrigationIn,
    IrrigationOut,
    ObservationIn,
    ObservationOut,
    SaleIn,
    SaleOut,
    SoilReportIn,
    SoilReportOut,
    StorageIn,
    StorageOut,
)
from app.services.farm_service import (
    INPUT_TO_EXPENSE,
    STORAGE_TO_EXPENSE,
    add_linked_expense,
    cycle_availability,
    delete_linked_expenses,
    owned_cycle,
    owned_farm,
)

router = APIRouter(tags=["farm-records"])
Farmer = Depends(require_farmer)
DB = Depends(get_db)


def _check_files(db: Session, user_id: int, file_ids: list[int]) -> None:
    for fid in file_ids:
        get_owned(db, StoredFile, fid, user_id)


# ── Soil ─────────────────────────────────────────────────────────────────
def _soil_out(db: Session, r: SoilReport, user_id: int) -> SoilReportOut:
    out = SoilReportOut.model_validate(r)
    values = {k: getattr(r, k) for k in soil_rules.VALID_RANGES}
    crop_range = None
    cycle = (
        db.query(CropCycle)
        .filter(CropCycle.owner_id == user_id, CropCycle.farm_id == r.farm_id, CropCycle.status.in_(["planned", "active"]))
        .order_by(CropCycle.created_at.desc())
        .first()
    )
    if cycle and cycle.crop_id:
        crop = db.get(Crop, cycle.crop_id)
        if crop and crop.ph_min is not None and crop.ph_max is not None:
            crop_range = (crop.ph_min, crop.ph_max)
    out.interpretation = soil_rules.interpret(values, crop_range)
    return out


@router.get("/soil-reports", response_model=list[SoilReportOut])
def list_soil(farm_id: int | None = None, user: User = Farmer, db: Session = DB):
    q = db.query(SoilReport).filter(SoilReport.owner_id == user.id)
    if farm_id:
        q = q.filter(SoilReport.farm_id == farm_id)
    return [_soil_out(db, r, user.id) for r in q.order_by(SoilReport.tested_on.desc()).all()]


@router.post("/soil-reports", response_model=SoilReportOut, status_code=201)
def create_soil(body: SoilReportIn, user: User = Farmer, db: Session = DB):
    owned_farm(db, body.farm_id, user.id)
    if body.report_file_id:
        _check_files(db, user.id, [body.report_file_id])
    r = SoilReport(owner_id=user.id, **body.model_dump())
    db.add(r)
    db.commit()
    db.refresh(r)
    return _soil_out(db, r, user.id)


@router.get("/soil-reports/{rid}", response_model=SoilReportOut)
def get_soil(rid: int, user: User = Farmer, db: Session = DB):
    return _soil_out(db, get_owned(db, SoilReport, rid, user.id), user.id)


@router.put("/soil-reports/{rid}", response_model=SoilReportOut)
def update_soil(rid: int, body: SoilReportIn, user: User = Farmer, db: Session = DB):
    r = get_owned(db, SoilReport, rid, user.id)
    owned_farm(db, body.farm_id, user.id)
    if body.report_file_id:
        _check_files(db, user.id, [body.report_file_id])
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    db.commit()
    db.refresh(r)
    return _soil_out(db, r, user.id)


@router.delete("/soil-reports/{rid}", response_model=Message)
def delete_soil(rid: int, user: User = Farmer, db: Session = DB):
    db.delete(get_owned(db, SoilReport, rid, user.id))
    db.commit()
    return Message(message="Soil report deleted")


# ── Crop observations (incl. pest and disease) ───────────────────────────
@router.get("/observations", response_model=list[ObservationOut])
def list_observations(crop_cycle_id: int | None = None, observation_type: str | None = None, user: User = Farmer, db: Session = DB):
    q = db.query(CropObservation).filter(CropObservation.owner_id == user.id)
    if crop_cycle_id:
        q = q.filter(CropObservation.crop_cycle_id == crop_cycle_id)
    if observation_type:
        q = q.filter(CropObservation.observation_type == observation_type)
    return q.order_by(CropObservation.observed_on.desc(), CropObservation.id.desc()).all()


def _validate_observation(db: Session, user_id: int, body: ObservationIn) -> None:
    owned_cycle(db, body.crop_cycle_id, user_id, writable=True)
    _check_files(db, user_id, body.image_file_ids)
    if body.follow_up_of_id:
        prev = get_owned(db, CropObservation, body.follow_up_of_id, user_id)
        if prev.crop_cycle_id != body.crop_cycle_id:
            raise HTTPException(status_code=422, detail="A follow-up must belong to the same crop cycle")


@router.post("/observations", response_model=ObservationOut, status_code=201)
def create_observation(body: ObservationIn, user: User = Farmer, db: Session = DB):
    _validate_observation(db, user.id, body)
    o = CropObservation(owner_id=user.id, **body.model_dump())
    db.add(o)
    db.commit()
    db.refresh(o)
    return o


@router.put("/observations/{oid}", response_model=ObservationOut)
def update_observation(oid: int, body: ObservationIn, user: User = Farmer, db: Session = DB):
    o = get_owned(db, CropObservation, oid, user.id)
    _validate_observation(db, user.id, body)
    # Fields not sent (e.g. attached images) are kept.
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(o, k, v)
    db.commit()
    db.refresh(o)
    return o


@router.delete("/observations/{oid}", response_model=Message)
def delete_observation(oid: int, user: User = Farmer, db: Session = DB):
    o = get_owned(db, CropObservation, oid, user.id)
    owned_cycle(db, o.crop_cycle_id, user.id, writable=True)
    db.delete(o)
    db.commit()
    return Message(message="Observation deleted")


# ── Activities / calendar ────────────────────────────────────────────────
@router.get("/activities", response_model=list[ActivityOut])
def list_activities(
    farm_id: int | None = None,
    crop_cycle_id: int | None = None,
    status: str | None = None,
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    user: User = Farmer,
    db: Session = DB,
):
    q = db.query(FarmActivity).filter(FarmActivity.owner_id == user.id)
    if farm_id:
        q = q.filter(FarmActivity.farm_id == farm_id)
    if crop_cycle_id:
        q = q.filter(FarmActivity.crop_cycle_id == crop_cycle_id)
    if status:
        q = q.filter(FarmActivity.status.in_(status.split(",")))
    if date_from:
        q = q.filter(FarmActivity.scheduled_date >= date_from)
    if date_to:
        q = q.filter(FarmActivity.scheduled_date <= date_to)
    return q.order_by(FarmActivity.scheduled_date).all()


@router.post("/activities", response_model=ActivityOut, status_code=201)
def create_activity(body: ActivityIn, user: User = Farmer, db: Session = DB):
    owned_farm(db, body.farm_id, user.id)
    if body.crop_cycle_id:
        c = owned_cycle(db, body.crop_cycle_id, user.id, writable=True)
        if c.farm_id != body.farm_id:
            raise HTTPException(status_code=422, detail="Crop cycle does not belong to this farm")
    a = FarmActivity(owner_id=user.id, **body.model_dump())
    db.add(a)
    db.commit()
    db.refresh(a)
    return a


@router.patch("/activities/{aid}", response_model=ActivityOut)
def update_activity(aid: int, body: ActivityUpdate, user: User = Farmer, db: Session = DB):
    a = get_owned(db, FarmActivity, aid, user.id)
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(a, k, v)
    if a.status == "done" and a.completed_date is None:
        a.completed_date = date.today()
    if "scheduled_date" in data:
        a.reminder_sent_at = None
    db.commit()
    db.refresh(a)
    return a


@router.delete("/activities/{aid}", response_model=Message)
def delete_activity(aid: int, user: User = Farmer, db: Session = DB):
    db.delete(get_owned(db, FarmActivity, aid, user.id))
    db.commit()
    return Message(message="Activity deleted")


# ── Irrigation ───────────────────────────────────────────────────────────
def _irrigation_expense(db: Session, user_id: int, rec: IrrigationRecord, cycle: CropCycle) -> None:
    delete_linked_expenses(db, user_id, "irrigation", rec.id)
    exp = add_linked_expense(
        db, owner_id=user_id, farm_id=cycle.farm_id, crop_cycle_id=cycle.id, category="irrigation",
        description=f"Irrigation ({rec.method}) on {rec.irrigated_on}", amount=rec.cost,
        incurred_on=rec.irrigated_on, source="irrigation", source_record_id=rec.id,
    )
    rec.expense_id = exp.id if exp else None


@router.get("/irrigation", response_model=list[IrrigationOut])
def list_irrigation(crop_cycle_id: int | None = None, user: User = Farmer, db: Session = DB):
    q = db.query(IrrigationRecord).filter(IrrigationRecord.owner_id == user.id)
    if crop_cycle_id:
        q = q.filter(IrrigationRecord.crop_cycle_id == crop_cycle_id)
    return q.order_by(IrrigationRecord.irrigated_on.desc()).all()


@router.post("/irrigation", response_model=IrrigationOut, status_code=201)
def create_irrigation(body: IrrigationIn, user: User = Farmer, db: Session = DB):
    cycle = owned_cycle(db, body.crop_cycle_id, user.id, writable=True)
    rec = IrrigationRecord(owner_id=user.id, **body.model_dump())
    db.add(rec)
    db.flush()
    _irrigation_expense(db, user.id, rec, cycle)
    db.commit()
    db.refresh(rec)
    return rec


@router.put("/irrigation/{rid}", response_model=IrrigationOut)
def update_irrigation(rid: int, body: IrrigationIn, user: User = Farmer, db: Session = DB):
    rec = get_owned(db, IrrigationRecord, rid, user.id)
    cycle = owned_cycle(db, body.crop_cycle_id, user.id, writable=True)
    for k, v in body.model_dump().items():
        setattr(rec, k, v)
    rec.expense_id = None
    db.flush()
    _irrigation_expense(db, user.id, rec, cycle)
    db.commit()
    db.refresh(rec)
    return rec


@router.delete("/irrigation/{rid}", response_model=Message)
def delete_irrigation(rid: int, user: User = Farmer, db: Session = DB):
    rec = get_owned(db, IrrigationRecord, rid, user.id)
    owned_cycle(db, rec.crop_cycle_id, user.id, writable=True)
    rec.expense_id = None
    db.flush()
    delete_linked_expenses(db, user.id, "irrigation", rec.id)
    db.delete(rec)
    db.commit()
    return Message(message="Irrigation record deleted")


# ── Inventory ────────────────────────────────────────────────────────────
@router.get("/inventory/items", response_model=list[InputItemOut])
def list_items(category: str | None = None, user: User = Farmer, db: Session = DB):
    q = db.query(InputItem).filter(InputItem.owner_id == user.id)
    if category:
        q = q.filter(InputItem.category == category)
    return q.order_by(InputItem.name).all()


@router.post("/inventory/items", response_model=InputItemOut, status_code=201)
def create_item(body: InputItemIn, user: User = Farmer, db: Session = DB):
    if body.farm_id:
        owned_farm(db, body.farm_id, user.id)
    item = InputItem(owner_id=user.id, quantity_on_hand=0, **body.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.put("/inventory/items/{iid}", response_model=InputItemOut)
def update_item(iid: int, body: InputItemIn, user: User = Farmer, db: Session = DB):
    item = get_owned(db, InputItem, iid, user.id)
    if body.farm_id:
        owned_farm(db, body.farm_id, user.id)
    for k, v in body.model_dump().items():
        setattr(item, k, v)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/inventory/items/{iid}", response_model=Message)
def delete_item(iid: int, user: User = Farmer, db: Session = DB):
    item = get_owned(db, InputItem, iid, user.id)
    if db.query(InputPurchase).filter_by(input_item_id=item.id).count() or db.query(InputUsage).filter_by(input_item_id=item.id).count():
        raise HTTPException(status_code=409, detail="This item has purchase or usage history and cannot be deleted.")
    db.delete(item)
    db.commit()
    return Message(message="Inventory item deleted")


def _expense_farm(db: Session, user_id: int, item: InputItem, cycle_id: int | None) -> tuple[int, int | None]:
    if cycle_id:
        cycle = owned_cycle(db, cycle_id, user_id, writable=True)
        return cycle.farm_id, cycle.id
    if item.farm_id:
        return item.farm_id, None
    raise HTTPException(status_code=422, detail="Link the purchase to a crop cycle, or assign the item to a farm, to record its cost.")


@router.get("/inventory/purchases", response_model=list[InputPurchaseOut])
def list_purchases(input_item_id: int | None = None, crop_cycle_id: int | None = None, user: User = Farmer, db: Session = DB):
    q = db.query(InputPurchase).filter(InputPurchase.owner_id == user.id)
    if input_item_id:
        q = q.filter(InputPurchase.input_item_id == input_item_id)
    if crop_cycle_id:
        q = q.filter(InputPurchase.crop_cycle_id == crop_cycle_id)
    return q.order_by(InputPurchase.purchased_on.desc()).all()


@router.post("/inventory/purchases", response_model=InputPurchaseOut, status_code=201)
def create_purchase(body: InputPurchaseIn, user: User = Farmer, db: Session = DB):
    item = get_owned(db, InputItem, body.input_item_id, user.id)
    data = body.model_dump(exclude={"record_expense"})
    if body.crop_cycle_id:
        owned_cycle(db, body.crop_cycle_id, user.id, writable=True)
    p = InputPurchase(owner_id=user.id, **data)
    db.add(p)
    item.quantity_on_hand = round(float(item.quantity_on_hand) + body.quantity, 3)
    db.flush()
    if body.record_expense:
        farm_id, cycle_id = _expense_farm(db, user.id, item, body.crop_cycle_id)
        exp = add_linked_expense(
            db, owner_id=user.id, farm_id=farm_id, crop_cycle_id=cycle_id,
            category=INPUT_TO_EXPENSE.get(item.category, "other"),
            description=f"Purchase: {item.name} ({body.quantity} {item.unit})", amount=body.total_cost,
            incurred_on=body.purchased_on, source="input_purchase", source_record_id=p.id, vendor=body.supplier,
        )
        p.expense_id = exp.id if exp else None
    db.commit()
    db.refresh(p)
    return p


@router.delete("/inventory/purchases/{pid}", response_model=Message)
def delete_purchase(pid: int, user: User = Farmer, db: Session = DB):
    p = get_owned(db, InputPurchase, pid, user.id)
    item = get_owned(db, InputItem, p.input_item_id, user.id)
    if float(item.quantity_on_hand) + 1e-9 < float(p.quantity):
        raise HTTPException(status_code=409, detail="Part of this purchase has already been used; it cannot be deleted.")
    item.quantity_on_hand = round(float(item.quantity_on_hand) - float(p.quantity), 3)
    p.expense_id = None
    db.flush()
    delete_linked_expenses(db, user.id, "input_purchase", p.id)
    db.delete(p)
    db.commit()
    return Message(message="Purchase deleted")


def _consume(db: Session, item: InputItem, qty: float) -> None:
    if float(item.quantity_on_hand) + 1e-9 < qty:
        raise HTTPException(
            status_code=409,
            detail=f"Only {item.quantity_on_hand} {item.unit} of {item.name} is in inventory. Record a purchase first.",
        )
    item.quantity_on_hand = round(float(item.quantity_on_hand) - qty, 3)


@router.get("/inventory/usage", response_model=list[InputUsageOut])
def list_usage(input_item_id: int | None = None, crop_cycle_id: int | None = None, user: User = Farmer, db: Session = DB):
    q = db.query(InputUsage).filter(InputUsage.owner_id == user.id)
    if input_item_id:
        q = q.filter(InputUsage.input_item_id == input_item_id)
    if crop_cycle_id:
        q = q.filter(InputUsage.crop_cycle_id == crop_cycle_id)
    return q.order_by(InputUsage.used_on.desc()).all()


@router.post("/inventory/usage", response_model=InputUsageOut, status_code=201)
def create_usage(body: InputUsageIn, user: User = Farmer, db: Session = DB):
    item = get_owned(db, InputItem, body.input_item_id, user.id)
    if body.crop_cycle_id:
        owned_cycle(db, body.crop_cycle_id, user.id, writable=True)
    _consume(db, item, body.quantity)
    u = InputUsage(owner_id=user.id, **body.model_dump())
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


@router.delete("/inventory/usage/{uid}", response_model=Message)
def delete_usage(uid: int, user: User = Farmer, db: Session = DB):
    u = get_owned(db, InputUsage, uid, user.id)
    if db.query(FertilizerApplication).filter_by(input_usage_id=u.id).count():
        raise HTTPException(status_code=409, detail="Delete the linked fertilizer application instead.")
    item = get_owned(db, InputItem, u.input_item_id, user.id)
    item.quantity_on_hand = round(float(item.quantity_on_hand) + float(u.quantity), 3)
    db.delete(u)
    db.commit()
    return Message(message="Usage record deleted")


# ── Fertilizer applications ──────────────────────────────────────────────
@router.get("/fertilizer-applications", response_model=list[FertilizerOut])
def list_fertilizer(crop_cycle_id: int | None = None, user: User = Farmer, db: Session = DB):
    q = db.query(FertilizerApplication).filter(FertilizerApplication.owner_id == user.id)
    if crop_cycle_id:
        q = q.filter(FertilizerApplication.crop_cycle_id == crop_cycle_id)
    return q.order_by(FertilizerApplication.applied_on.desc()).all()


@router.post("/fertilizer-applications", response_model=FertilizerOut, status_code=201)
def create_fertilizer(body: FertilizerIn, user: User = Farmer, db: Session = DB):
    cycle = owned_cycle(db, body.crop_cycle_id, user.id, writable=True)
    rec = FertilizerApplication(owner_id=user.id, **body.model_dump())
    db.add(rec)
    if body.input_item_id:
        item = get_owned(db, InputItem, body.input_item_id, user.id)
        if item.unit != body.unit:
            raise HTTPException(status_code=422, detail=f"Use the inventory unit '{item.unit}' for {item.name}.")
        _consume(db, item, body.quantity)
        usage = InputUsage(owner_id=user.id, input_item_id=item.id, crop_cycle_id=cycle.id, used_on=body.applied_on,
                           quantity=body.quantity, purpose=f"Fertilizer application: {body.product_name}")
        db.add(usage)
        db.flush()
        rec.input_usage_id = usage.id
    db.flush()
    exp = add_linked_expense(
        db, owner_id=user.id, farm_id=cycle.farm_id, crop_cycle_id=cycle.id, category="fertilizer",
        description=f"Fertilizer: {body.product_name}", amount=body.cost, incurred_on=body.applied_on,
        source="fertilizer", source_record_id=rec.id,
    )
    rec.expense_id = exp.id if exp else None
    db.commit()
    db.refresh(rec)
    return rec


@router.delete("/fertilizer-applications/{rid}", response_model=Message)
def delete_fertilizer(rid: int, user: User = Farmer, db: Session = DB):
    rec = get_owned(db, FertilizerApplication, rid, user.id)
    owned_cycle(db, rec.crop_cycle_id, user.id, writable=True)
    if rec.input_usage_id:
        usage = db.get(InputUsage, rec.input_usage_id)
        if usage:
            item = db.get(InputItem, usage.input_item_id)
            if item:
                item.quantity_on_hand = round(float(item.quantity_on_hand) + float(usage.quantity), 3)
            rec.input_usage_id = None
            db.flush()
            db.delete(usage)
    rec.expense_id = None
    db.flush()
    delete_linked_expenses(db, user.id, "fertilizer", rec.id)
    db.delete(rec)
    db.commit()
    return Message(message="Fertilizer application deleted (inventory restored)")


# ── Harvest ──────────────────────────────────────────────────────────────
def _harvest_expenses(db: Session, user_id: int, rec: HarvestRecord, cycle: CropCycle) -> None:
    delete_linked_expenses(db, user_id, "harvest", rec.id)
    for category, amount in (("labour", rec.labour_cost), ("machinery", rec.machinery_cost)):
        add_linked_expense(
            db, owner_id=user_id, farm_id=cycle.farm_id, crop_cycle_id=cycle.id, category=category,
            description=f"Harvest {category} on {rec.harvested_on}", amount=amount,
            incurred_on=rec.harvested_on, source="harvest", source_record_id=rec.id,
        )


@router.get("/harvests", response_model=list[HarvestOut])
def list_harvests(crop_cycle_id: int | None = None, user: User = Farmer, db: Session = DB):
    q = db.query(HarvestRecord).filter(HarvestRecord.owner_id == user.id)
    if crop_cycle_id:
        q = q.filter(HarvestRecord.crop_cycle_id == crop_cycle_id)
    return q.order_by(HarvestRecord.harvested_on.desc()).all()


@router.post("/harvests", response_model=HarvestOut, status_code=201)
def create_harvest(body: HarvestIn, user: User = Farmer, db: Session = DB):
    cycle = owned_cycle(db, body.crop_cycle_id, user.id, writable=True)
    if cycle.status == "planned":
        raise HTTPException(status_code=422, detail="Record the sowing date before recording a harvest.")
    rec = HarvestRecord(owner_id=user.id, **body.model_dump())
    db.add(rec)
    db.flush()
    _harvest_expenses(db, user.id, rec, cycle)
    cycle.harvest_readiness = "harvested"
    db.commit()
    db.refresh(rec)
    return rec


@router.put("/harvests/{rid}", response_model=HarvestOut)
def update_harvest(rid: int, body: HarvestIn, user: User = Farmer, db: Session = DB):
    rec = get_owned(db, HarvestRecord, rid, user.id)
    if body.crop_cycle_id != rec.crop_cycle_id:
        raise HTTPException(status_code=422, detail="A harvest cannot be moved to another crop cycle")
    cycle = owned_cycle(db, rec.crop_cycle_id, user.id, writable=True)
    for k, v in body.model_dump().items():
        setattr(rec, k, v)
    db.flush()
    if cycle_availability(db, cycle)["available_kg"] < -1e-6:
        db.rollback()
        raise HTTPException(status_code=409, detail="This change would leave less harvest than is already listed or sold.")
    _harvest_expenses(db, user.id, rec, cycle)
    db.commit()
    db.refresh(rec)
    return rec


@router.delete("/harvests/{rid}", response_model=Message)
def delete_harvest(rid: int, user: User = Farmer, db: Session = DB):
    rec = get_owned(db, HarvestRecord, rid, user.id)
    cycle = owned_cycle(db, rec.crop_cycle_id, user.id, writable=True)
    delete_linked_expenses(db, user.id, "harvest", rec.id)
    db.delete(rec)
    db.flush()
    if cycle_availability(db, cycle)["available_kg"] < -1e-6:
        db.rollback()
        raise HTTPException(status_code=409, detail="This harvest is already listed or sold and cannot be deleted.")
    db.commit()
    return Message(message="Harvest record deleted")


# ── Storage and post-harvest ─────────────────────────────────────────────
def _storage_expense(db: Session, user_id: int, rec: StorageRecord, cycle: CropCycle) -> None:
    delete_linked_expenses(db, user_id, "post_harvest", rec.id)
    cat = STORAGE_TO_EXPENSE.get(rec.record_type)
    if cat:
        add_linked_expense(
            db, owner_id=user_id, farm_id=cycle.farm_id, crop_cycle_id=cycle.id, category=cat,
            description=f"{rec.record_type.title()} on {rec.recorded_on}", amount=rec.cost,
            incurred_on=rec.recorded_on, source="post_harvest", source_record_id=rec.id,
        )


@router.get("/storage-records", response_model=list[StorageOut])
def list_storage(crop_cycle_id: int | None = None, record_type: str | None = None, user: User = Farmer, db: Session = DB):
    q = db.query(StorageRecord).filter(StorageRecord.owner_id == user.id)
    if crop_cycle_id:
        q = q.filter(StorageRecord.crop_cycle_id == crop_cycle_id)
    if record_type:
        q = q.filter(StorageRecord.record_type == record_type)
    return q.order_by(StorageRecord.recorded_on.desc()).all()


@router.post("/storage-records", response_model=StorageOut, status_code=201)
def create_storage(body: StorageIn, user: User = Farmer, db: Session = DB):
    cycle = owned_cycle(db, body.crop_cycle_id, user.id, writable=True)
    rec = StorageRecord(owner_id=user.id, **body.model_dump())
    db.add(rec)
    db.flush()
    if rec.record_type == "loss" and cycle_availability(db, cycle)["available_kg"] < -1e-6:
        db.rollback()
        raise HTTPException(status_code=409, detail="Recorded loss exceeds the unlisted, unsold harvest quantity.")
    _storage_expense(db, user.id, rec, cycle)
    db.commit()
    db.refresh(rec)
    return rec


@router.delete("/storage-records/{rid}", response_model=Message)
def delete_storage(rid: int, user: User = Farmer, db: Session = DB):
    rec = get_owned(db, StorageRecord, rid, user.id)
    owned_cycle(db, rec.crop_cycle_id, user.id, writable=True)
    delete_linked_expenses(db, user.id, "post_harvest", rec.id)
    db.delete(rec)
    db.commit()
    return Message(message="Record deleted")


# ── Expenses ─────────────────────────────────────────────────────────────
@router.get("/expenses", response_model=list[ExpenseOut])
def list_expenses(
    farm_id: int | None = None, crop_cycle_id: int | None = None, kind: str | None = None,
    user: User = Farmer, db: Session = DB,
):
    q = db.query(Expense).filter(Expense.owner_id == user.id)
    if farm_id:
        q = q.filter(Expense.farm_id == farm_id)
    if crop_cycle_id:
        q = q.filter(Expense.crop_cycle_id == crop_cycle_id)
    if kind:
        q = q.filter(Expense.kind == kind)
    return q.order_by(Expense.incurred_on.desc(), Expense.id.desc()).all()


def _validate_expense(db: Session, user_id: int, body: ExpenseIn) -> None:
    owned_farm(db, body.farm_id, user_id)
    if body.crop_cycle_id:
        cycle = owned_cycle(db, body.crop_cycle_id, user_id, writable=True)
        if cycle.farm_id != body.farm_id:
            raise HTTPException(status_code=422, detail="Crop cycle does not belong to this farm")


@router.post("/expenses", response_model=ExpenseOut, status_code=201)
def create_expense(body: ExpenseIn, user: User = Farmer, db: Session = DB):
    _validate_expense(db, user.id, body)
    e = Expense(owner_id=user.id, source="manual", **body.model_dump())
    db.add(e)
    db.commit()
    db.refresh(e)
    return e


@router.put("/expenses/{eid}", response_model=ExpenseOut)
def update_expense(eid: int, body: ExpenseIn, user: User = Farmer, db: Session = DB):
    e = get_owned(db, Expense, eid, user.id)
    if e.source != "manual":
        raise HTTPException(status_code=409, detail="This expense was created from another record; edit that record instead.")
    _validate_expense(db, user.id, body)
    for k, v in body.model_dump().items():
        setattr(e, k, v)
    db.commit()
    db.refresh(e)
    return e


@router.delete("/expenses/{eid}", response_model=Message)
def delete_expense(eid: int, user: User = Farmer, db: Session = DB):
    e = get_owned(db, Expense, eid, user.id)
    if e.source != "manual":
        raise HTTPException(status_code=409, detail="This expense was created from another record; delete that record instead.")
    if e.crop_cycle_id:
        owned_cycle(db, e.crop_cycle_id, user.id, writable=True)
    db.delete(e)
    db.commit()
    return Message(message="Expense deleted")


# ── Off-platform sales ───────────────────────────────────────────────────
@router.get("/sales", response_model=list[SaleOut])
def list_sales(crop_cycle_id: int | None = None, user: User = Farmer, db: Session = DB):
    q = db.query(CropSale).filter(CropSale.owner_id == user.id)
    if crop_cycle_id:
        q = q.filter(CropSale.crop_cycle_id == crop_cycle_id)
    return q.order_by(CropSale.sold_on.desc()).all()


@router.post("/sales", response_model=SaleOut, status_code=201)
def create_sale(body: SaleIn, user: User = Farmer, db: Session = DB):
    cycle = owned_cycle(db, body.crop_cycle_id, user.id, writable=True)
    avail = cycle_availability(db, cycle)["available_kg"]
    try:
        qty_kg = convert_mass(body.quantity, body.unit, "kg")
    except UnitError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if qty_kg - avail > 1e-6:
        raise HTTPException(status_code=409, detail=f"Only {avail} kg of recorded harvest is unlisted and unsold.")
    s = CropSale(owner_id=user.id, **body.model_dump())
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


@router.delete("/sales/{sid}", response_model=Message)
def delete_sale(sid: int, user: User = Farmer, db: Session = DB):
    s = get_owned(db, CropSale, sid, user.id)
    if s.marketplace_order_id:
        raise HTTPException(status_code=409, detail="Digital Mandi sales are recorded from completed orders and cannot be deleted.")
    owned_cycle(db, s.crop_cycle_id, user.id, writable=True)
    db.delete(s)
    db.commit()
    return Message(message="Sale deleted")
