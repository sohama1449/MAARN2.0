from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domain.enums import ActivityStatus, ActivityType, ExpenseCategory, InputCategory, ObservationType, Severity
from app.schemas.common import AREA_UNITS, MASS_UNITS, ORM, NonNegMoney, PositiveQty, Str80, Str120, Str200, Text

OWNERSHIP = Literal["owned", "leased", "shared", "other"]
SEASONS = Literal["kharif", "rabi", "zaid", "perennial", "other"]


def _area_unit(v: str | None) -> str | None:
    if v is not None and v not in AREA_UNITS:
        raise ValueError("Area unit must be acre, hectare or guntha")
    return v


def _mass_unit(v: str | None) -> str | None:
    if v is not None and v not in MASS_UNITS:
        raise ValueError("Unit must be kg, quintal or tonne")
    return v


# ── Farms ────────────────────────────────────────────────────────────────
class FarmBase(BaseModel):
    name: Str120
    state: Str80
    district: Str80
    village: Str120
    address: Text | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    area: PositiveQty
    area_unit: str
    ownership_type: OWNERSHIP | None = None
    lease_end_date: date | None = None
    soil_type: Str80 | None = None
    irrigation_available: bool = False
    irrigation_sources: list[Str80] = Field(default_factory=list, max_length=10)
    notes: Text | None = None

    _u = field_validator("area_unit")(lambda cls, v: _area_unit(v))

    @model_validator(mode="after")
    def _coords_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both latitude and longitude, or neither")
        return self


class FarmCreate(FarmBase):
    pass


class FarmUpdate(BaseModel):
    name: Str120 | None = None
    state: Str80 | None = None
    district: Str80 | None = None
    village: Str120 | None = None
    address: Text | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    area: PositiveQty | None = None
    area_unit: str | None = None
    ownership_type: OWNERSHIP | None = None
    lease_end_date: date | None = None
    soil_type: Str80 | None = None
    irrigation_available: bool | None = None
    irrigation_sources: list[Str80] | None = None
    notes: Text | None = None

    _u = field_validator("area_unit")(lambda cls, v: _area_unit(v))


class FarmOut(ORM):
    id: int
    name: str
    state: str
    district: str
    village: str
    address: str | None
    latitude: float | None
    longitude: float | None
    area: float
    area_unit: str
    ownership_type: str | None
    lease_end_date: date | None
    soil_type: str | None
    irrigation_available: bool
    irrigation_sources: list
    notes: str | None
    created_at: datetime
    updated_at: datetime
    has_boundary: bool = False
    active_crop_cycles: int = 0


class BoundaryIn(BaseModel):
    geojson: dict

    @field_validator("geojson")
    @classmethod
    def _polygon(cls, v: dict) -> dict:
        if v.get("type") != "Polygon" or not isinstance(v.get("coordinates"), list) or not v["coordinates"]:
            raise ValueError("Boundary must be a GeoJSON Polygon")
        ring = v["coordinates"][0]
        if len(ring) < 4 or ring[0] != ring[-1]:
            raise ValueError("Polygon ring must be closed and have at least 4 positions")
        for pt in ring:
            if not (isinstance(pt, list) and len(pt) >= 2 and -180 <= pt[0] <= 180 and -90 <= pt[1] <= 90):
                raise ValueError("Invalid coordinate in polygon")
        return v


# ── Crops (reference data) ───────────────────────────────────────────────
class CropRefIn(BaseModel):
    name: Str80
    local_names: dict[str, str] = Field(default_factory=dict)
    scientific_name: Str120 | None = None
    category: Str80 | None = None
    seasons: list[str] = Field(default_factory=list)
    duration_days_min: int | None = Field(default=None, ge=1, le=2000)
    duration_days_max: int | None = Field(default=None, ge=1, le=2000)
    growth_stages: list[Str80] = Field(default_factory=list, max_length=20)
    ph_min: float | None = Field(default=None, ge=0, le=14)
    ph_max: float | None = Field(default=None, ge=0, le=14)
    temp_min_c: float | None = None
    temp_max_c: float | None = None
    rainfall_min_mm: float | None = Field(default=None, ge=0)
    rainfall_max_mm: float | None = Field(default=None, ge=0)
    suitable_soils: list[str] = Field(default_factory=list)
    notes: Text | None = None
    source_title: Str200
    source_url: str | None = Field(default=None, max_length=500)
    source_publisher: Str200 | None = None


class CropRefOut(ORM):
    id: int
    name: str
    local_names: dict
    scientific_name: str | None
    category: str | None
    seasons: list
    duration_days_min: int | None
    duration_days_max: int | None
    growth_stages: list
    ph_min: float | None
    ph_max: float | None
    temp_min_c: float | None
    temp_max_c: float | None
    rainfall_min_mm: float | None
    rainfall_max_mm: float | None
    suitable_soils: list
    notes: str | None
    source_title: str
    source_url: str | None
    source_publisher: str | None
    is_active: bool


# ── Crop cycles ──────────────────────────────────────────────────────────
class CropCycleCreate(BaseModel):
    farm_id: int
    crop_id: int | None = None
    crop_name: Str80
    variety_name: Str120 | None = None
    season: SEASONS | None = None
    season_year: int | None = Field(default=None, ge=2000, le=2100)
    area: PositiveQty
    area_unit: str
    growth_stages: list[Str80] = Field(default_factory=list, max_length=20)
    planned_sowing_date: date | None = None
    expected_harvest_date: date | None = None
    estimated_yield: PositiveQty | None = None
    estimated_yield_unit: str | None = None
    expected_price_per_unit: NonNegMoney | None = None
    expected_price_unit: str | None = None
    notes: Text | None = None

    _a = field_validator("area_unit")(lambda cls, v: _area_unit(v))
    _y = field_validator("estimated_yield_unit", "expected_price_unit")(lambda cls, v: _mass_unit(v))


class CropCycleUpdate(BaseModel):
    variety_name: Str120 | None = None
    season: SEASONS | None = None
    season_year: int | None = Field(default=None, ge=2000, le=2100)
    area: PositiveQty | None = None
    area_unit: str | None = None
    growth_stages: list[Str80] | None = None
    planned_sowing_date: date | None = None
    sowing_date: date | None = None
    expected_harvest_date: date | None = None
    seed_quantity: PositiveQty | None = None
    seed_unit: Str80 | None = None
    seed_treatment: Text | None = None
    planting_method: Str80 | None = None
    spacing: Str80 | None = None
    irrigation_method: Str80 | None = None
    field_preparation: Text | None = None
    estimated_yield: PositiveQty | None = None
    estimated_yield_unit: str | None = None
    expected_price_per_unit: NonNegMoney | None = None
    expected_price_unit: str | None = None
    harvest_readiness: Literal["not_ready", "approaching", "ready", "harvested"] | None = None
    status: Literal["planned", "active", "harvested", "abandoned"] | None = None
    notes: Text | None = None

    _a = field_validator("area_unit")(lambda cls, v: _area_unit(v))
    _y = field_validator("estimated_yield_unit", "expected_price_unit")(lambda cls, v: _mass_unit(v))


class StageUpdate(BaseModel):
    stage: Str80
    observed_on: date
    notes: Text | None = None


class CloseCycle(BaseModel):
    closure_notes: Text | None = None


class StageEventOut(ORM):
    id: int
    stage: str
    observed_on: date
    notes: str | None


class CropCycleOut(ORM):
    id: int
    farm_id: int
    crop_id: int | None
    crop_name: str
    variety_name: str | None
    season: str | None
    season_year: int | None
    area: float
    area_unit: str
    status: str
    growth_stages: list
    current_stage: str | None
    planned_sowing_date: date | None
    sowing_date: date | None
    expected_harvest_date: date | None
    seed_quantity: float | None
    seed_unit: str | None
    seed_treatment: str | None
    planting_method: str | None
    spacing: str | None
    irrigation_method: str | None
    field_preparation: str | None
    estimated_yield: float | None
    estimated_yield_unit: str | None
    expected_price_per_unit: float | None
    expected_price_unit: str | None
    harvest_readiness: str | None
    closed_at: datetime | None
    closure_notes: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    stage_events: list[StageEventOut] = []
    farm_name: str | None = None


# ── Operational records ──────────────────────────────────────────────────
class SoilReportIn(BaseModel):
    farm_id: int
    tested_on: date
    laboratory: Str200 | None = None
    sample_label: Str80 | None = None
    ph: float | None = Field(default=None, ge=0, le=14)
    nitrogen_kg_ha: float | None = Field(default=None, ge=0, le=5000)
    phosphorus_kg_ha: float | None = Field(default=None, ge=0, le=1000)
    potassium_kg_ha: float | None = Field(default=None, ge=0, le=5000)
    organic_carbon_pct: float | None = Field(default=None, ge=0, le=20)
    ec_ds_m: float | None = Field(default=None, ge=0, le=100)
    texture: Str80 | None = None
    other_measurements: dict[str, float] = Field(default_factory=dict)
    report_file_id: int | None = None
    notes: Text | None = None


class SoilReportOut(ORM):
    id: int
    farm_id: int
    tested_on: date
    laboratory: str | None
    sample_label: str | None
    ph: float | None
    nitrogen_kg_ha: float | None
    phosphorus_kg_ha: float | None
    potassium_kg_ha: float | None
    organic_carbon_pct: float | None
    ec_ds_m: float | None
    texture: str | None
    other_measurements: dict
    report_file_id: int | None
    notes: str | None
    created_at: datetime
    interpretation: dict | None = None


class ObservationIn(BaseModel):
    crop_cycle_id: int
    observed_on: date
    observation_type: ObservationType
    stage: Str80 | None = None
    plant_condition: Str80 | None = None
    pest_or_disease_name: Str120 | None = None
    symptoms: Text | None = None
    severity: Severity | None = None
    affected_area_pct: float | None = Field(default=None, ge=0, le=100)
    treatment: Text | None = None
    treatment_date: date | None = None
    follow_up_of_id: int | None = None
    image_file_ids: list[int] = Field(default_factory=list, max_length=6)
    notes: Text | None = None


class ObservationOut(ORM):
    id: int
    crop_cycle_id: int
    observed_on: date
    observation_type: str
    stage: str | None
    plant_condition: str | None
    pest_or_disease_name: str | None
    symptoms: str | None
    severity: str | None
    affected_area_pct: float | None
    treatment: str | None
    treatment_date: date | None
    follow_up_of_id: int | None
    image_file_ids: list
    ai_screening: dict | None
    notes: str | None
    created_at: datetime


class ActivityIn(BaseModel):
    farm_id: int
    crop_cycle_id: int | None = None
    activity_type: ActivityType
    title: Str200
    description: Text | None = None
    scheduled_date: date
    completed_date: date | None = None
    status: ActivityStatus = ActivityStatus.PLANNED
    remind_days_before: int = Field(default=1, ge=0, le=30)
    email_reminder: bool = False
    labour_count: int | None = Field(default=None, ge=0, le=10000)
    machinery: Str120 | None = None


class ActivityUpdate(BaseModel):
    title: Str200 | None = None
    description: Text | None = None
    scheduled_date: date | None = None
    completed_date: date | None = None
    status: ActivityStatus | None = None
    remind_days_before: int | None = Field(default=None, ge=0, le=30)
    email_reminder: bool | None = None
    labour_count: int | None = Field(default=None, ge=0, le=10000)
    machinery: Str120 | None = None


class ActivityOut(ORM):
    id: int
    farm_id: int
    crop_cycle_id: int | None
    activity_type: str
    title: str
    description: str | None
    scheduled_date: date
    completed_date: date | None
    status: str
    remind_days_before: int
    email_reminder: bool
    labour_count: int | None
    machinery: str | None
    created_at: datetime


class IrrigationIn(BaseModel):
    crop_cycle_id: int
    irrigated_on: date
    method: Str80
    water_quantity: PositiveQty | None = None
    water_unit: Literal["litres", "m3", "mm"] | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=24 * 60)
    field_section: Str80 | None = None
    cost: NonNegMoney | None = None
    notes: Text | None = None


class IrrigationOut(ORM):
    id: int
    crop_cycle_id: int
    irrigated_on: date
    method: str
    water_quantity: float | None
    water_unit: str | None
    duration_minutes: int | None
    field_section: str | None
    cost: float | None
    expense_id: int | None
    notes: str | None
    created_at: datetime


class FertilizerIn(BaseModel):
    crop_cycle_id: int
    input_item_id: int | None = None
    product_name: Str120
    nutrient_composition: Str80 | None = None
    quantity: PositiveQty
    unit: Str80
    applied_on: date
    method: Str80 | None = None
    cost: NonNegMoney | None = None
    notes: Text | None = None


class FertilizerOut(ORM):
    id: int
    crop_cycle_id: int
    input_item_id: int | None
    product_name: str
    nutrient_composition: str | None
    quantity: float
    unit: str
    applied_on: date
    method: str | None
    cost: float | None
    expense_id: int | None
    notes: str | None
    created_at: datetime


class InputItemIn(BaseModel):
    farm_id: int | None = None
    name: Str120
    category: InputCategory
    unit: Str80
    nutrient_composition: Str80 | None = None
    notes: Text | None = None


class InputItemOut(ORM):
    id: int
    farm_id: int | None
    name: str
    category: str
    unit: str
    nutrient_composition: str | None
    quantity_on_hand: float
    notes: str | None
    created_at: datetime


class InputPurchaseIn(BaseModel):
    input_item_id: int
    crop_cycle_id: int | None = None
    purchased_on: date
    quantity: PositiveQty
    total_cost: NonNegMoney
    supplier: Str120 | None = None
    invoice_number: Str80 | None = None
    record_expense: bool = True
    notes: Text | None = None


class InputPurchaseOut(ORM):
    id: int
    input_item_id: int
    crop_cycle_id: int | None
    purchased_on: date
    quantity: float
    total_cost: float
    supplier: str | None
    invoice_number: str | None
    expense_id: int | None
    notes: str | None
    created_at: datetime


class InputUsageIn(BaseModel):
    input_item_id: int
    crop_cycle_id: int | None = None
    used_on: date
    quantity: PositiveQty
    purpose: Str200 | None = None


class InputUsageOut(ORM):
    id: int
    input_item_id: int
    crop_cycle_id: int | None
    used_on: date
    quantity: float
    purpose: str | None
    created_at: datetime


class HarvestIn(BaseModel):
    crop_cycle_id: int
    harvested_on: date
    quantity: PositiveQty
    unit: str
    quality_grade: Str80 | None = None
    moisture_pct: float | None = Field(default=None, ge=0, le=100)
    other_measurements: dict[str, float] = Field(default_factory=dict)
    labour_cost: NonNegMoney | None = None
    machinery_cost: NonNegMoney | None = None
    notes: Text | None = None

    _u = field_validator("unit")(lambda cls, v: _mass_unit(v))


class HarvestOut(ORM):
    id: int
    crop_cycle_id: int
    harvested_on: date
    quantity: float
    unit: str
    quality_grade: str | None
    moisture_pct: float | None
    other_measurements: dict
    labour_cost: float | None
    machinery_cost: float | None
    notes: str | None
    created_at: datetime


class StorageIn(BaseModel):
    crop_cycle_id: int
    record_type: Literal["storage", "loss", "packaging", "transport", "processing"]
    recorded_on: date
    location: Str120 | None = None
    quantity: PositiveQty | None = None
    unit: str | None = None
    quality_observation: Text | None = None
    cost: NonNegMoney | None = None
    notes: Text | None = None

    _u = field_validator("unit")(lambda cls, v: _mass_unit(v))

    @model_validator(mode="after")
    def _loss_qty(self):
        if self.record_type == "loss" and (self.quantity is None or self.unit is None):
            raise ValueError("Loss records require a quantity and unit")
        return self


class StorageOut(ORM):
    id: int
    crop_cycle_id: int
    record_type: str
    recorded_on: date
    location: str | None
    quantity: float | None
    unit: str | None
    quality_observation: str | None
    cost: float | None
    notes: str | None
    created_at: datetime


class ExpenseIn(BaseModel):
    farm_id: int
    crop_cycle_id: int | None = None
    kind: Literal["planned", "actual"] = "actual"
    category: ExpenseCategory
    description: Str200
    amount: NonNegMoney
    incurred_on: date
    vendor: Str120 | None = None


class ExpenseOut(ORM):
    id: int
    farm_id: int
    crop_cycle_id: int | None
    kind: str
    category: str
    description: str
    amount: float
    incurred_on: date
    vendor: str | None
    source: str
    created_at: datetime


class SaleIn(BaseModel):
    crop_cycle_id: int
    sold_on: date
    quantity: PositiveQty
    unit: str
    price_per_unit: NonNegMoney
    buyer_name: Str200 | None = None
    channel: Literal["off_platform", "apmc", "direct", "fpo", "other"] = "off_platform"
    notes: Text | None = None

    _u = field_validator("unit")(lambda cls, v: _mass_unit(v))


class SaleOut(ORM):
    id: int
    crop_cycle_id: int
    sold_on: date
    quantity: float
    unit: str
    price_per_unit: float
    buyer_name: str | None
    channel: str
    marketplace_order_id: int | None
    notes: str | None
    created_at: datetime
