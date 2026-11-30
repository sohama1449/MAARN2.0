from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, Money, Quantity, TimestampMixin
from app.models.enums import EnquiryStatus, ListingStatus, OfferStatus, OrderStatus, PaymentStatus


class MarketplaceListing(TimestampMixin, Base):
    __tablename__ = "marketplace_listings"
    __table_args__ = (Index("ix_listings_status_commodity", "status", "commodity"),)

    farmer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    crop_cycle_id: Mapped[int] = mapped_column(ForeignKey("crop_cycles.id", ondelete="RESTRICT"), index=True, nullable=False)
    commodity: Mapped[str] = mapped_column(String(80), nullable=False)
    variety: Mapped[str | None] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity_total: Mapped[float] = mapped_column(Quantity, nullable=False)
    quantity_reserved: Mapped[float] = mapped_column(Quantity, default=0, nullable=False)
    quantity_dispatched: Mapped[float] = mapped_column(Quantity, default=0, nullable=False)
    quantity_sold: Mapped[float] = mapped_column(Quantity, default=0, nullable=False)
    min_order_quantity: Mapped[float | None] = mapped_column(Quantity)
    expected_price: Mapped[float] = mapped_column(Money, nullable=False)
    price_unit: Mapped[str] = mapped_column(String(20), nullable=False)  # price per kg|quintal|tonne
    quality_grade: Mapped[str | None] = mapped_column(String(40))
    harvest_date: Mapped[date | None] = mapped_column(Date)
    is_advance_sale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    district: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    village: Mapped[str | None] = mapped_column(String(120))
    image_file_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default=ListingStatus.ACTIVE, index=True, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    moderation_reason: Mapped[str | None] = mapped_column(Text)

    @property
    def quantity_remaining(self) -> float:
        return round(
            float(self.quantity_total)
            - float(self.quantity_reserved or 0)
            - float(self.quantity_dispatched or 0)
            - float(self.quantity_sold or 0),
            3,
        )


class SavedListing(TimestampMixin, Base):
    __tablename__ = "saved_listings"
    __table_args__ = (UniqueConstraint("buyer_id", "listing_id", name="uq_saved_listing"),)

    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    listing_id: Mapped[int] = mapped_column(
        ForeignKey("marketplace_listings.id", ondelete="CASCADE"), nullable=False
    )


class BuyerEnquiry(TimestampMixin, Base):
    __tablename__ = "buyer_enquiries"

    listing_id: Mapped[int] = mapped_column(
        ForeignKey("marketplace_listings.id", ondelete="CASCADE"), index=True, nullable=False
    )
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    quantity_requested: Mapped[float] = mapped_column(Quantity, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=EnquiryStatus.OPEN, nullable=False)
    closed_reason: Mapped[str | None] = mapped_column(Text)

    messages: Mapped[list["EnquiryMessage"]] = relationship(
        order_by="EnquiryMessage.created_at", cascade="all, delete-orphan"
    )
    offers: Mapped[list["Offer"]] = relationship(order_by="Offer.created_at", cascade="all, delete-orphan")


class EnquiryMessage(TimestampMixin, Base):
    __tablename__ = "enquiry_messages"

    enquiry_id: Mapped[int] = mapped_column(ForeignKey("buyer_enquiries.id", ondelete="CASCADE"), index=True, nullable=False)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)


class Offer(TimestampMixin, Base):
    __tablename__ = "offers"

    enquiry_id: Mapped[int] = mapped_column(ForeignKey("buyer_enquiries.id", ondelete="CASCADE"), index=True, nullable=False)
    proposed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    proposer_role: Mapped[str] = mapped_column(String(10), nullable=False)
    quantity: Mapped[float] = mapped_column(Quantity, nullable=False)
    price_per_unit: Mapped[float] = mapped_column(Money, nullable=False)
    price_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    delivery_terms: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default=OfferStatus.PENDING, nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    parent_offer_id: Mapped[int | None] = mapped_column(ForeignKey("offers.id", ondelete="SET NULL"))


class MarketplaceOrder(TimestampMixin, Base):
    __tablename__ = "marketplace_orders"

    listing_id: Mapped[int] = mapped_column(ForeignKey("marketplace_listings.id", ondelete="RESTRICT"), index=True, nullable=False)
    enquiry_id: Mapped[int] = mapped_column(ForeignKey("buyer_enquiries.id", ondelete="RESTRICT"), nullable=False)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id", ondelete="RESTRICT"), unique=True, nullable=False)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    farmer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    crop_cycle_id: Mapped[int] = mapped_column(ForeignKey("crop_cycles.id", ondelete="RESTRICT"), nullable=False)
    commodity: Mapped[str] = mapped_column(String(80), nullable=False)
    quantity: Mapped[float] = mapped_column(Quantity, nullable=False)  # in listing unit
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    price_per_unit: Mapped[float] = mapped_column(Money, nullable=False)
    price_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    total_amount: Mapped[float] = mapped_column(Money, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default=OrderStatus.PENDING_CONFIRMATION, index=True, nullable=False)
    delivery_address: Mapped[str | None] = mapped_column(Text)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date)
    payment_status: Mapped[str] = mapped_column(String(30), default=PaymentStatus.NOT_TRACKED, nullable=False)
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    dispute_reason: Mapped[str | None] = mapped_column(Text)
    tracking_note: Mapped[str | None] = mapped_column(Text)

    events: Mapped[list["OrderStatusEvent"]] = relationship(
        order_by="OrderStatusEvent.created_at", cascade="all, delete-orphan"
    )


class OrderStatusEvent(TimestampMixin, Base):
    __tablename__ = "order_status_events"

    order_id: Mapped[int] = mapped_column(ForeignKey("marketplace_orders.id", ondelete="CASCADE"), index=True, nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    note: Mapped[str | None] = mapped_column(Text)
