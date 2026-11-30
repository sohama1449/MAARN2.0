"""Digital Mandi state machines and quantity ledger (pure Python, fully unit-tested).

Order lifecycle:
    pending_confirmation -> confirmed -> preparing -> dispatched -> delivered -> completed
    cancellation allowed before dispatch; disputes after dispatch; admins resolve disputes.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.domain.enums import EnquiryStatus, OrderStatus


class TransitionError(ValueError):
    """Raised when a requested state change is not permitted."""


# (from_status, to_status) -> roles allowed to perform it
ORDER_TRANSITIONS: dict[tuple[str, str], set[str]] = {
    (OrderStatus.PENDING_CONFIRMATION, OrderStatus.CONFIRMED): {"farmer"},
    (OrderStatus.PENDING_CONFIRMATION, OrderStatus.CANCELLED): {"farmer", "buyer"},
    (OrderStatus.CONFIRMED, OrderStatus.PREPARING): {"farmer"},
    (OrderStatus.CONFIRMED, OrderStatus.CANCELLED): {"farmer", "buyer"},
    (OrderStatus.PREPARING, OrderStatus.DISPATCHED): {"farmer"},
    (OrderStatus.PREPARING, OrderStatus.CANCELLED): {"farmer", "buyer"},
    (OrderStatus.DISPATCHED, OrderStatus.DELIVERED): {"buyer"},
    (OrderStatus.DISPATCHED, OrderStatus.DISPUTED): {"buyer"},
    (OrderStatus.DELIVERED, OrderStatus.COMPLETED): {"buyer", "farmer"},
    (OrderStatus.DELIVERED, OrderStatus.DISPUTED): {"buyer"},
    (OrderStatus.DISPUTED, OrderStatus.COMPLETED): {"admin"},
    (OrderStatus.DISPUTED, OrderStatus.CANCELLED): {"admin"},
}

TERMINAL_ORDER_STATES = {OrderStatus.COMPLETED, OrderStatus.CANCELLED}

ENQUIRY_TRANSITIONS: dict[tuple[str, str], set[str]] = {
    (EnquiryStatus.OPEN, EnquiryStatus.RESPONDED): {"farmer"},
    (EnquiryStatus.OPEN, EnquiryStatus.NEGOTIATING): {"farmer", "buyer"},
    (EnquiryStatus.OPEN, EnquiryStatus.REJECTED): {"farmer"},
    (EnquiryStatus.OPEN, EnquiryStatus.WITHDRAWN): {"buyer"},
    (EnquiryStatus.RESPONDED, EnquiryStatus.NEGOTIATING): {"farmer", "buyer"},
    (EnquiryStatus.RESPONDED, EnquiryStatus.REJECTED): {"farmer"},
    (EnquiryStatus.RESPONDED, EnquiryStatus.WITHDRAWN): {"buyer"},
    (EnquiryStatus.NEGOTIATING, EnquiryStatus.ACCEPTED): {"farmer", "buyer"},
    (EnquiryStatus.NEGOTIATING, EnquiryStatus.REJECTED): {"farmer"},
    (EnquiryStatus.NEGOTIATING, EnquiryStatus.WITHDRAWN): {"buyer"},
    (EnquiryStatus.ACCEPTED, EnquiryStatus.ORDERED): {"buyer"},
    (EnquiryStatus.ACCEPTED, EnquiryStatus.WITHDRAWN): {"buyer"},
}

OPEN_ENQUIRY_STATES = {EnquiryStatus.OPEN, EnquiryStatus.RESPONDED, EnquiryStatus.NEGOTIATING}


def check_order_transition(current: str, target: str, actor_role: str) -> None:
    allowed = ORDER_TRANSITIONS.get((current, target))
    if allowed is None:
        raise TransitionError(f"An order cannot move from '{current}' to '{target}'.")
    if actor_role not in allowed:
        raise TransitionError(f"A {actor_role} cannot move an order from '{current}' to '{target}'.")


def allowed_order_actions(current: str, actor_role: str) -> list[str]:
    return [to for (frm, to), roles in ORDER_TRANSITIONS.items() if frm == current and actor_role in roles]


def check_enquiry_transition(current: str, target: str, actor_role: str) -> None:
    if current == target:
        return
    allowed = ENQUIRY_TRANSITIONS.get((current, target))
    if allowed is None:
        raise TransitionError(f"An enquiry cannot move from '{current}' to '{target}'.")
    if actor_role not in allowed:
        raise TransitionError(f"A {actor_role} cannot move an enquiry from '{current}' to '{target}'.")


@dataclass
class ListingLedger:
    """Quantity buckets of a listing, all in the listing's unit."""

    total: float
    reserved: float = 0.0
    dispatched: float = 0.0
    sold: float = 0.0

    @property
    def remaining(self) -> float:
        return round(self.total - self.reserved - self.dispatched - self.sold, 3)

    def reserve(self, qty: float) -> None:
        if qty <= 0:
            raise TransitionError("Quantity must be positive.")
        if qty - self.remaining > 1e-9:
            raise TransitionError(
                f"Only {self.remaining} is available; cannot reserve {qty}. Overselling is not permitted."
            )
        self.reserved = round(self.reserved + qty, 3)

    def release(self, qty: float) -> None:
        if qty - self.reserved > 1e-9:
            raise TransitionError("Cannot release more than the reserved quantity.")
        self.reserved = round(self.reserved - qty, 3)

    def dispatch(self, qty: float) -> None:
        if qty - self.reserved > 1e-9:
            raise TransitionError("Cannot dispatch more than the reserved quantity.")
        self.reserved = round(self.reserved - qty, 3)
        self.dispatched = round(self.dispatched + qty, 3)

    def cancel_dispatched(self, qty: float) -> None:
        """Dispute resolved as cancellation after dispatch: goods are returned to stock."""
        if qty - self.dispatched > 1e-9:
            raise TransitionError("Cannot return more than the dispatched quantity.")
        self.dispatched = round(self.dispatched - qty, 3)

    def complete(self, qty: float) -> None:
        if qty - self.dispatched > 1e-9:
            raise TransitionError("Cannot complete more than the dispatched quantity.")
        self.dispatched = round(self.dispatched - qty, 3)
        self.sold = round(self.sold + qty, 3)

    def set_total(self, new_total: float) -> None:
        committed = self.reserved + self.dispatched + self.sold
        if new_total + 1e-9 < committed:
            raise TransitionError(
                f"Total cannot be below the quantity already committed to orders ({round(committed, 3)})."
            )
        self.total = round(new_total, 3)


def apply_order_ledger(ledger: ListingLedger, current: str, target: str, qty: float) -> None:
    """Move listing quantities for an order status change.

    Reservation happens when the order is created (see ``ListingLedger.reserve``).
    """
    if target == OrderStatus.DISPATCHED:
        ledger.dispatch(qty)
    elif target == OrderStatus.COMPLETED:
        ledger.complete(qty)
    elif target == OrderStatus.CANCELLED:
        if current in {OrderStatus.PENDING_CONFIRMATION, OrderStatus.CONFIRMED, OrderStatus.PREPARING}:
            ledger.release(qty)
        elif current == OrderStatus.DISPUTED:
            ledger.cancel_dispatched(qty)


def cycle_available_quantity(
    harvested: float, losses: float, sold_off_platform: float, committed_to_listings: float
) -> float:
    """Quantity of a crop cycle's harvest that can still be newly listed."""
    return round(harvested - losses - sold_off_platform - committed_to_listings, 3)
