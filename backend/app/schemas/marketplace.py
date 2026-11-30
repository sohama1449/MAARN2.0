from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import MASS_UNITS, ORM, NonNegMoney, PositiveQty, Str80, Str120, Str200, Text


def _mass(v: str | None) -> str | None:
    if v is not None and v not in MASS_UNITS:
        raise ValueError("Unit must be kg, quintal or tonne")
    return v


class ListingCreate(BaseModel):
    crop_cycle_id: int
    title: Str200
    description: Text | None = None
    variety: Str120 | None = None
    quantity_total: PositiveQty
    unit: str
    min_order_quantity: PositiveQty | None = None
    expected_price: NonNegMoney
    price_unit: str
    quality_grade: Str80 | None = None
    harvest_date: date | None = None
    is_advance_sale: bool = False
    image_file_ids: list[int] = Field(default_factory=list, max_length=6)
    publish: bool = True

    _u = field_validator("unit", "price_unit")(lambda cls, v: _mass(v))


class ListingUpdate(BaseModel):
    title: Str200 | None = None
    description: Text | None = None
    variety: Str120 | None = None
    quantity_total: PositiveQty | None = None
    min_order_quantity: PositiveQty | None = None
    expected_price: NonNegMoney | None = None
    quality_grade: Str80 | None = None
    harvest_date: date | None = None
    image_file_ids: list[int] | None = Field(default=None, max_length=6)
    status: Literal["draft", "active", "paused", "deactivated"] | None = None


class ListingOut(ORM):
    id: int
    farmer_id: int
    crop_cycle_id: int
    commodity: str
    variety: str | None
    title: str
    description: str | None
    unit: str
    quantity_total: float
    quantity_reserved: float
    quantity_dispatched: float
    quantity_sold: float
    quantity_remaining: float
    min_order_quantity: float | None
    expected_price: float
    price_unit: str
    quality_grade: str | None
    harvest_date: date | None
    is_advance_sale: bool
    state: str
    district: str
    village: str | None
    image_file_ids: list
    status: str
    published_at: datetime | None
    created_at: datetime
    farmer_name: str | None = None
    is_saved: bool | None = None


class EnquiryCreate(BaseModel):
    listing_id: int
    quantity_requested: PositiveQty
    message: Text = Field(min_length=1)


class EnquiryMessageIn(BaseModel):
    body: Text = Field(min_length=1)


class EnquiryAction(BaseModel):
    action: Literal["reject", "withdraw"]
    reason: Text | None = None


class OfferCreate(BaseModel):
    enquiry_id: int
    quantity: PositiveQty
    price_per_unit: NonNegMoney
    price_unit: str
    delivery_terms: Text | None = None

    _u = field_validator("price_unit")(lambda cls, v: _mass(v))


class OfferRespond(BaseModel):
    action: Literal["accept", "reject", "withdraw"]


class OfferOut(ORM):
    id: int
    enquiry_id: int
    proposed_by_id: int
    proposer_role: str
    quantity: float
    price_per_unit: float
    price_unit: str
    delivery_terms: str | None
    status: str
    responded_at: datetime | None
    parent_offer_id: int | None
    created_at: datetime


class EnquiryMessageOut(ORM):
    id: int
    sender_id: int
    body: str
    created_at: datetime


class EnquiryOut(ORM):
    id: int
    listing_id: int
    buyer_id: int
    farmer_id: int
    quantity_requested: float
    message: str
    status: str
    closed_reason: str | None
    created_at: datetime
    updated_at: datetime
    messages: list[EnquiryMessageOut] = []
    offers: list[OfferOut] = []
    listing_title: str | None = None
    listing_unit: str | None = None
    commodity: str | None = None
    counterparty_name: str | None = None
    order_id: int | None = None


class OrderCreate(BaseModel):
    offer_id: int
    delivery_address: Text = Field(min_length=5)
    expected_delivery_date: date | None = None


class OrderUpdate(BaseModel):
    status: Literal["confirmed", "preparing", "dispatched", "delivered", "completed", "cancelled", "disputed"] | None = None
    note: Text | None = None
    tracking_note: Text | None = None
    payment_status: Literal["reported_by_buyer", "confirmed_by_farmer"] | None = None


class OrderEventOut(ORM):
    id: int
    from_status: str | None
    to_status: str
    actor_id: int | None
    note: str | None
    created_at: datetime


class OrderOut(ORM):
    id: int
    listing_id: int
    enquiry_id: int
    offer_id: int
    buyer_id: int
    farmer_id: int
    crop_cycle_id: int
    commodity: str
    quantity: float
    unit: str
    price_per_unit: float
    price_unit: str
    total_amount: float
    status: str
    delivery_address: str | None
    expected_delivery_date: date | None
    payment_status: str
    cancel_reason: str | None
    dispute_reason: str | None
    tracking_note: str | None
    created_at: datetime
    updated_at: datetime
    events: list[OrderEventOut] = []
    allowed_actions: list[str] = []
    counterparty: dict | None = None


class VerificationSubmit(BaseModel):
    gstin: str | None = None
    business_registration_number: Str80 | None = None
    business_address: Text = Field(min_length=5)
    notes: Text | None = None
    document_file_ids: list[int] = Field(default_factory=list, max_length=10)


class ReviewDecision(BaseModel):
    reason: Text | None = None
