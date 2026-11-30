"""Farm, crop-cycle and farming-lifecycle records.

Every farmer-owned table carries ``owner_id`` so that every query can be
filtered by the authenticated user at the database level.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, Money, Quantity, TimestampMixin
from app.models.enums import ActivityStatus, CropCycleStatus, ExpenseKind


class Farm(TimestampMixin, Base):
    __tablename__ = "farms"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    district: Mapped[str] = mapped_column(String(80), nullable=False)
    village: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    area: Mapped[float] = mapped_column(Quantity, nullable=False)
    area_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    ownership_type: Mapped[str | None] = mapped_column(String(30))  # owned | leased | shared | other
    lease_end_date: Mapped[date | None] = mapped_column(Date)
    soil_type: Mapped[str | None] = mapped_column(String(60))
    irrigation_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    irrigation_sources: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    boundary: Mapped["FarmBoundary | None"] = relationship(
        back_populates="farm", uselist=False, cascade="all, delete-orphan"
    )
    crop_cycles: Mapped[list["CropCycle"]] = relationship(back_populates="farm")


class FarmBoundary(TimestampMixin, Base):
    __tablename__ = "farm_boundaries"

    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), unique=True, nullable=False)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    geojson: Mapped[dict] = mapped_column(JSON, nullable=False)  # GeoJSON Polygon
    computed_area_hectares: Mapped[float | None] = mapped_column(Float)

    farm: Mapped[Farm] = relationship(back_populates="boundary")


class Crop(TimestampMixin, Base):
    """Reference crop data. Installed by administrators with an identifiable source;
    never generated automatically."""

    __tablename__ = "crops"

    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    local_names: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # {"mr": "...", "hi": "..."}
    scientific_name: Mapped[str | None] = mapped_column(String(120))
    category: Mapped[str | None] = mapped_column(String(40))
    seasons: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    duration_days_min: Mapped[int | None] = mapped_column(Integer)
    duration_days_max: Mapped[int | None] = mapped_column(Integer)
    growth_stages: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    ph_min: Mapped[float | None] = mapped_column(Float)
    ph_max: Mapped[float | None] = mapped_column(Float)
    temp_min_c: Mapped[float | None] = mapped_column(Float)
    temp_max_c: Mapped[float | None] = mapped_column(Float)
    rainfall_min_mm: Mapped[float | None] = mapped_column(Float)
    rainfall_max_mm: Mapped[float | None] = mapped_column(Float)
    suitable_soils: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    source_title: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500))
    source_publisher: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    varieties: Mapped[list["CropVariety"]] = relationship(back_populates="crop", cascade="all, delete-orphan")


class CropVariety(TimestampMixin, Base):
    __tablename__ = "crop_varieties"

    crop_id: Mapped[int] = mapped_column(ForeignKey("crops.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    duration_days: Mapped[int | None] = mapped_column(Integer)
    recommended_states: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    characteristics: Mapped[str | None] = mapped_column(Text)
    source_title: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500))

    crop: Mapped[Crop] = relationship(back_populates="varieties")


class CropCycle(TimestampMixin, Base):
    __tablename__ = "crop_cycles"
    __table_args__ = (Index("ix_crop_cycles_owner_status", "owner_id", "status"),)

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), index=True, nullable=False)
    crop_id: Mapped[int | None] = mapped_column(ForeignKey("crops.id", ondelete="SET NULL"))
    crop_name: Mapped[str] = mapped_column(String(80), nullable=False)
    variety_name: Mapped[str | None] = mapped_column(String(120))
    season: Mapped[str | None] = mapped_column(String(20))
    season_year: Mapped[int | None] = mapped_column(Integer)
    area: Mapped[float] = mapped_column(Quantity, nullable=False)
    area_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=CropCycleStatus.PLANNED, nullable=False)
    growth_stages: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    current_stage: Mapped[str | None] = mapped_column(String(60))
    planned_sowing_date: Mapped[date | None] = mapped_column(Date)
    sowing_date: Mapped[date | None] = mapped_column(Date)
    expected_harvest_date: Mapped[date | None] = mapped_column(Date)
    # Sowing details
    seed_quantity: Mapped[float | None] = mapped_column(Quantity)
    seed_unit: Mapped[str | None] = mapped_column(String(20))
    seed_treatment: Mapped[str | None] = mapped_column(Text)
    planting_method: Mapped[str | None] = mapped_column(String(60))
    spacing: Mapped[str | None] = mapped_column(String(60))
    irrigation_method: Mapped[str | None] = mapped_column(String(60))
    field_preparation: Mapped[str | None] = mapped_column(Text)
    # Estimates (always labelled as estimates)
    estimated_yield: Mapped[float | None] = mapped_column(Quantity)
    estimated_yield_unit: Mapped[str | None] = mapped_column(String(20))
    expected_price_per_unit: Mapped[float | None] = mapped_column(Money)
    expected_price_unit: Mapped[str | None] = mapped_column(String(20))
    harvest_readiness: Mapped[str | None] = mapped_column(String(40))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closure_notes: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)

    farm: Mapped[Farm] = relationship(back_populates="crop_cycles")
    stage_events: Mapped[list["CropStageEvent"]] = relationship(
        back_populates="crop_cycle", order_by="CropStageEvent.observed_on", cascade="all, delete-orphan"
    )


class CropStageEvent(TimestampMixin, Base):
    __tablename__ = "crop_stage_events"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    crop_cycle_id: Mapped[int] = mapped_column(
        ForeignKey("crop_cycles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    stage: Mapped[str] = mapped_column(String(60), nullable=False)
    observed_on: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    crop_cycle: Mapped[CropCycle] = relationship(back_populates="stage_events")


class SoilReport(TimestampMixin, Base):
    __tablename__ = "soil_reports"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), index=True, nullable=False)
    tested_on: Mapped[date] = mapped_column(Date, nullable=False)
    laboratory: Mapped[str | None] = mapped_column(String(200))
    sample_label: Mapped[str | None] = mapped_column(String(80))
    ph: Mapped[float | None] = mapped_column(Float)
    nitrogen_kg_ha: Mapped[float | None] = mapped_column(Float)
    phosphorus_kg_ha: Mapped[float | None] = mapped_column(Float)
    potassium_kg_ha: Mapped[float | None] = mapped_column(Float)
    organic_carbon_pct: Mapped[float | None] = mapped_column(Float)
    ec_ds_m: Mapped[float | None] = mapped_column(Float)
    texture: Mapped[str | None] = mapped_column(String(40))
    other_measurements: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    report_file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_files.id", ondelete="SET NULL"))
    notes: Mapped[str | None] = mapped_column(Text)


class CropObservation(TimestampMixin, Base):
    """Field observations including pest sightings and disease symptoms."""

    __tablename__ = "crop_observations"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    crop_cycle_id: Mapped[int] = mapped_column(
        ForeignKey("crop_cycles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    observed_on: Mapped[date] = mapped_column(Date, nullable=False)
    observation_type: Mapped[str] = mapped_column(String(30), nullable=False)
    stage: Mapped[str | None] = mapped_column(String(60))
    plant_condition: Mapped[str | None] = mapped_column(String(60))
    pest_or_disease_name: Mapped[str | None] = mapped_column(String(120))
    symptoms: Mapped[str | None] = mapped_column(Text)
    severity: Mapped[str | None] = mapped_column(String(20))
    affected_area_pct: Mapped[float | None] = mapped_column(Float)
    treatment: Mapped[str | None] = mapped_column(Text)
    treatment_date: Mapped[date | None] = mapped_column(Date)
    follow_up_of_id: Mapped[int | None] = mapped_column(ForeignKey("crop_observations.id", ondelete="SET NULL"))
    image_file_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    ai_screening: Mapped[dict | None] = mapped_column(JSON)
    notes: Mapped[str | None] = mapped_column(Text)


class FarmActivity(TimestampMixin, Base):
    __tablename__ = "farm_activities"
    __table_args__ = (Index("ix_farm_activities_owner_date", "owner_id", "scheduled_date"),)

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), index=True, nullable=False)
    crop_cycle_id: Mapped[int | None] = mapped_column(ForeignKey("crop_cycles.id", ondelete="CASCADE"))
    activity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False)
    completed_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default=ActivityStatus.PLANNED, nullable=False)
    remind_days_before: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    email_reminder: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    labour_count: Mapped[int | None] = mapped_column(Integer)
    machinery: Mapped[str | None] = mapped_column(String(120))


class IrrigationRecord(TimestampMixin, Base):
    __tablename__ = "irrigation_records"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    crop_cycle_id: Mapped[int] = mapped_column(
        ForeignKey("crop_cycles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    irrigated_on: Mapped[date] = mapped_column(Date, nullable=False)
    method: Mapped[str] = mapped_column(String(40), nullable=False)
    water_quantity: Mapped[float | None] = mapped_column(Quantity)
    water_unit: Mapped[str | None] = mapped_column(String(20))  # litres | m3 | mm
    duration_minutes: Mapped[int | None] = mapped_column(Integer)
    field_section: Mapped[str | None] = mapped_column(String(80))
    cost: Mapped[float | None] = mapped_column(Money)
    expense_id: Mapped[int | None] = mapped_column(ForeignKey("expenses.id", ondelete="SET NULL"))
    notes: Mapped[str | None] = mapped_column(Text)


class InputItem(TimestampMixin, Base):
    """Inventory item; ``quantity_on_hand`` is maintained transactionally by purchases and usage."""

    __tablename__ = "input_items"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    farm_id: Mapped[int | None] = mapped_column(ForeignKey("farms.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    nutrient_composition: Mapped[str | None] = mapped_column(String(80))  # e.g. "N-P-K 10-26-26"
    quantity_on_hand: Mapped[float] = mapped_column(Quantity, default=0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class InputPurchase(TimestampMixin, Base):
    __tablename__ = "input_purchases"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    input_item_id: Mapped[int] = mapped_column(ForeignKey("input_items.id", ondelete="CASCADE"), nullable=False)
    crop_cycle_id: Mapped[int | None] = mapped_column(ForeignKey("crop_cycles.id", ondelete="SET NULL"))
    purchased_on: Mapped[date] = mapped_column(Date, nullable=False)
    quantity: Mapped[float] = mapped_column(Quantity, nullable=False)
    total_cost: Mapped[float] = mapped_column(Money, nullable=False)
    supplier: Mapped[str | None] = mapped_column(String(150))
    invoice_number: Mapped[str | None] = mapped_column(String(80))
    expense_id: Mapped[int | None] = mapped_column(ForeignKey("expenses.id", ondelete="SET NULL"))
    notes: Mapped[str | None] = mapped_column(Text)


class InputUsage(TimestampMixin, Base):
    __tablename__ = "input_usages"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    input_item_id: Mapped[int] = mapped_column(ForeignKey("input_items.id", ondelete="CASCADE"), nullable=False)
    crop_cycle_id: Mapped[int | None] = mapped_column(ForeignKey("crop_cycles.id", ondelete="SET NULL"))
    used_on: Mapped[date] = mapped_column(Date, nullable=False)
    quantity: Mapped[float] = mapped_column(Quantity, nullable=False)
    purpose: Mapped[str | None] = mapped_column(String(200))


class FertilizerApplication(TimestampMixin, Base):
    __tablename__ = "fertilizer_applications"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    crop_cycle_id: Mapped[int] = mapped_column(
        ForeignKey("crop_cycles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    input_item_id: Mapped[int | None] = mapped_column(ForeignKey("input_items.id", ondelete="SET NULL"))
    input_usage_id: Mapped[int | None] = mapped_column(ForeignKey("input_usages.id", ondelete="SET NULL"))
    product_name: Mapped[str] = mapped_column(String(150), nullable=False)
    nutrient_composition: Mapped[str | None] = mapped_column(String(80))
    quantity: Mapped[float] = mapped_column(Quantity, nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    applied_on: Mapped[date] = mapped_column(Date, nullable=False)
    method: Mapped[str | None] = mapped_column(String(60))
    cost: Mapped[float | None] = mapped_column(Money)
    expense_id: Mapped[int | None] = mapped_column(ForeignKey("expenses.id", ondelete="SET NULL"))
    notes: Mapped[str | None] = mapped_column(Text)


class HarvestRecord(TimestampMixin, Base):
    __tablename__ = "harvest_records"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    crop_cycle_id: Mapped[int] = mapped_column(
        ForeignKey("crop_cycles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    harvested_on: Mapped[date] = mapped_column(Date, nullable=False)
    quantity: Mapped[float] = mapped_column(Quantity, nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    quality_grade: Mapped[str | None] = mapped_column(String(40))
    moisture_pct: Mapped[float | None] = mapped_column(Float)
    other_measurements: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    labour_cost: Mapped[float | None] = mapped_column(Money)
    machinery_cost: Mapped[float | None] = mapped_column(Money)
    notes: Mapped[str | None] = mapped_column(Text)


class StorageRecord(TimestampMixin, Base):
    """Storage, losses/wastage, packaging, transport and processing events after harvest."""

    __tablename__ = "storage_records"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    crop_cycle_id: Mapped[int] = mapped_column(
        ForeignKey("crop_cycles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    record_type: Mapped[str] = mapped_column(String(30), nullable=False)  # storage|loss|packaging|transport|processing
    recorded_on: Mapped[date] = mapped_column(Date, nullable=False)
    location: Mapped[str | None] = mapped_column(String(150))
    quantity: Mapped[float | None] = mapped_column(Quantity)
    unit: Mapped[str | None] = mapped_column(String(20))
    quality_observation: Mapped[str | None] = mapped_column(Text)
    cost: Mapped[float | None] = mapped_column(Money)
    notes: Mapped[str | None] = mapped_column(Text)


class Expense(TimestampMixin, Base):
    __tablename__ = "expenses"
    __table_args__ = (Index("ix_expenses_owner_cycle", "owner_id", "crop_cycle_id"),)

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), nullable=False)
    crop_cycle_id: Mapped[int | None] = mapped_column(ForeignKey("crop_cycles.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(10), default=ExpenseKind.ACTUAL, nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    amount: Mapped[float] = mapped_column(Money, nullable=False)
    incurred_on: Mapped[date] = mapped_column(Date, nullable=False)
    vendor: Mapped[str | None] = mapped_column(String(150))
    source: Mapped[str] = mapped_column(String(30), default="manual", nullable=False)  # manual|irrigation|input_purchase|...
    # Links auto-generated expenses to the record that produced them (deleted together).
    source_record_id: Mapped[int | None] = mapped_column(Integer)


class CropSale(TimestampMixin, Base):
    """Actual sales. Marketplace orders create these on completion; off-platform sales
    are entered by the farmer."""

    __tablename__ = "crop_sales"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    crop_cycle_id: Mapped[int] = mapped_column(
        ForeignKey("crop_cycles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sold_on: Mapped[date] = mapped_column(Date, nullable=False)
    quantity: Mapped[float] = mapped_column(Quantity, nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    price_per_unit: Mapped[float] = mapped_column(Money, nullable=False)
    buyer_name: Mapped[str | None] = mapped_column(String(200))
    channel: Mapped[str] = mapped_column(String(30), default="off_platform", nullable=False)  # digital_mandi|apmc|...
    marketplace_order_id: Mapped[int | None] = mapped_column(
        ForeignKey("marketplace_orders.id", ondelete="SET NULL"), unique=True
    )
    notes: Mapped[str | None] = mapped_column(Text)


class ProfitabilityReport(TimestampMixin, Base):
    """Snapshot produced when a crop cycle is closed (or on demand)."""

    __tablename__ = "profitability_reports"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    crop_cycle_id: Mapped[int | None] = mapped_column(ForeignKey("crop_cycles.id", ondelete="CASCADE"), index=True)
    farm_id: Mapped[int | None] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"))
    report_type: Mapped[str] = mapped_column(String(30), nullable=False)  # crop_closure|crop_snapshot|farm|calculator
    data: Mapped[dict] = mapped_column(JSON, nullable=False)
