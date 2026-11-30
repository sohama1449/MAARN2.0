"""Shared farm/crop-cycle helpers: ownership checks, linked expenses, availability and economics."""
from __future__ import annotations

from datetime import date

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.deps import get_owned
from app.domain import economics
from app.domain.enums import CropCycleStatus, ListingStatus
from app.domain.marketplace import cycle_available_quantity
from app.domain.units import UnitError, convert_mass
from app.models import (
    CropCycle,
    CropSale,
    Expense,
    Farm,
    HarvestRecord,
    MarketplaceListing,
    StorageRecord,
)

INPUT_TO_EXPENSE = {
    "seed": "seed",
    "fertilizer": "fertilizer",
    "organic_manure": "fertilizer",
    "pesticide": "pesticide",
    "herbicide": "pesticide",
    "irrigation_material": "irrigation",
    "equipment": "machinery",
    "other": "other",
}
STORAGE_TO_EXPENSE = {
    "storage": "storage",
    "transport": "transport",
    "packaging": "packaging",
    "processing": "other",
}


def owned_farm(db: Session, farm_id: int, user_id: int) -> Farm:
    farm = get_owned(db, Farm, farm_id, user_id)
    if farm.archived_at is not None:
        raise HTTPException(status_code=404, detail="Farm not found")
    return farm


def owned_cycle(db: Session, cycle_id: int, user_id: int, writable: bool = False) -> CropCycle:
    cycle = get_owned(db, CropCycle, cycle_id, user_id)
    if writable and cycle.status == CropCycleStatus.CLOSED:
        raise HTTPException(status_code=409, detail="This crop cycle is closed; its records are read-only.")
    return cycle


def add_linked_expense(
    db: Session,
    *,
    owner_id: int,
    farm_id: int,
    crop_cycle_id: int | None,
    category: str,
    description: str,
    amount: float | None,
    incurred_on: date,
    source: str,
    source_record_id: int,
    vendor: str | None = None,
) -> Expense | None:
    if amount is None or amount <= 0:
        return None
    exp = Expense(
        owner_id=owner_id,
        farm_id=farm_id,
        crop_cycle_id=crop_cycle_id,
        kind="actual",
        category=category,
        description=description[:255],
        amount=amount,
        incurred_on=incurred_on,
        vendor=vendor,
        source=source,
        source_record_id=source_record_id,
    )
    db.add(exp)
    db.flush()
    return exp


def delete_linked_expenses(db: Session, owner_id: int, source: str, source_record_id: int) -> None:
    db.query(Expense).filter(
        Expense.owner_id == owner_id, Expense.source == source, Expense.source_record_id == source_record_id
    ).delete(synchronize_session=False)


# ── Availability for marketplace listing ─────────────────────────────────
def _sum_kg(rows) -> float:
    total = 0.0
    for qty, unit in rows:
        if qty is None or unit is None:
            continue
        try:
            total += convert_mass(qty, unit, "kg")
        except UnitError:
            continue
    return total


def listing_committed_kg(listing: MarketplaceListing) -> float:
    """Quantity of a listing that is counted against harvest availability."""
    if listing.status in {ListingStatus.DEACTIVATED, ListingStatus.REMOVED_BY_MODERATOR}:
        qty = float(listing.quantity_reserved) + float(listing.quantity_dispatched) + float(listing.quantity_sold)
    else:
        qty = float(listing.quantity_total)
    return convert_mass(qty, listing.unit, "kg")


def cycle_availability(db: Session, cycle: CropCycle, exclude_listing_id: int | None = None) -> dict:
    harvested = _sum_kg(db.query(HarvestRecord.quantity, HarvestRecord.unit).filter_by(crop_cycle_id=cycle.id).all())
    losses = _sum_kg(
        db.query(StorageRecord.quantity, StorageRecord.unit).filter_by(crop_cycle_id=cycle.id, record_type="loss").all()
    )
    offline = _sum_kg(
        db.query(CropSale.quantity, CropSale.unit)
        .filter(CropSale.crop_cycle_id == cycle.id, CropSale.marketplace_order_id.is_(None))
        .all()
    )
    listings = db.query(MarketplaceListing).filter(MarketplaceListing.crop_cycle_id == cycle.id).all()
    committed = sum(listing_committed_kg(l) for l in listings if l.id != exclude_listing_id)
    return {
        "harvested_kg": round(harvested, 3),
        "losses_kg": round(losses, 3),
        "sold_off_platform_kg": round(offline, 3),
        "listed_kg": round(committed, 3),
        "available_kg": cycle_available_quantity(harvested, losses, offline, committed),
    }


# ── Economics ────────────────────────────────────────────────────────────
def cycle_economics(db: Session, cycle: CropCycle, report_unit: str = "quintal") -> dict:
    expenses = db.query(Expense).filter(Expense.owner_id == cycle.owner_id, Expense.crop_cycle_id == cycle.id).all()
    sales = db.query(CropSale).filter(CropSale.crop_cycle_id == cycle.id).all()
    harvests = db.query(HarvestRecord).filter(HarvestRecord.crop_cycle_id == cycle.id).all()
    data = economics.EconomicsInput(
        area=float(cycle.area),
        area_unit=cycle.area_unit,
        expenses=[economics.ExpenseLine(e.category, float(e.amount), e.kind) for e in expenses],
        sales=[economics.SaleLine(float(s.quantity), s.unit, float(s.price_per_unit)) for s in sales],
        harvests=[economics.HarvestLine(float(h.quantity), h.unit) for h in harvests],
        estimated_yield=cycle.estimated_yield,
        estimated_yield_unit=cycle.estimated_yield_unit,
        expected_price_per_unit=cycle.expected_price_per_unit,
        expected_price_unit=cycle.expected_price_unit,
        report_unit=report_unit,
    )
    result = economics.calculate(data)
    result["crop_cycle"] = {
        "id": cycle.id,
        "crop_name": cycle.crop_name,
        "variety_name": cycle.variety_name,
        "season": cycle.season,
        "season_year": cycle.season_year,
        "status": cycle.status,
        "farm_id": cycle.farm_id,
    }
    result["counts"] = {"expenses": len(expenses), "sales": len(sales), "harvests": len(harvests)}
    return result


def expense_totals_by_cycle(db: Session, owner_id: int) -> dict[int, float]:
    rows = (
        db.query(Expense.crop_cycle_id, func.sum(Expense.amount))
        .filter(Expense.owner_id == owner_id, Expense.kind == "actual", Expense.crop_cycle_id.isnot(None))
        .group_by(Expense.crop_cycle_id)
        .all()
    )
    return {cid: float(total or 0) for cid, total in rows}
