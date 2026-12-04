"""Pure rules derived from fictional store policy v1.0, sections 04–09."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from emporio.domain.entities.models import Order, OrderStatus, Product, Promotion


class State(StrEnum):
    OK = "ok"
    INVALID = "invalid_request"
    MISSING = "not_found"
    AMBIGUOUS = "ambiguous_product"
    INACTIVE = "inactive"
    UNKNOWN_STOCK = "inventory_unavailable"
    EMPTY = "out_of_stock"
    SHORT = "insufficient_stock"
    LOGIN = "authentication_required"
    ORDER_UNAVAILABLE = "order_unavailable"
    REVIEW = "human_review"
    INCOMPLETE = "insufficient_information"
    ELIGIBLE = "preliminary_eligibility"
    OUTSIDE = "outside_withdrawal_window"


def availability(active: bool, stock: int | None, requested: int) -> State:
    if type(requested) is not int or requested < 1:
        return State.INVALID
    if not active:
        return State.INACTIVE
    if stock is None:
        return State.UNKNOWN_STOCK
    if stock == 0:
        return State.EMPTY
    return State.OK if stock >= requested else State.SHORT


@dataclass(frozen=True)
class Quote:
    base_cents: int
    discount_cents: int
    final_cents: int
    promotion: Promotion | None
    reference_date: date
    currency: str = "BRL"


def effective(p: Promotion, day: date) -> bool:
    return p.active and p.starts_at <= day <= p.ends_at


def quote(product: Product, offers: tuple[Promotion, ...], day: date) -> Quote | State:
    if not product.active:
        return State.INACTIVE
    valid = [p for p in offers if p.product_id == product.product_id and effective(p, day)]
    if len(valid) > 1:
        return State.REVIEW
    promo = valid[0] if valid else None
    rate = promo.discount_percentage if promo else Decimal(0)
    if not rate.is_finite() or not 0 <= rate <= 100:
        return State.REVIEW
    discount = int((product.price_cents * rate / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return Quote(product.price_cents, discount, product.price_cents - discount, promo, day)


class Shipping(StrEnum):
    PENDING = "not_yet_shipped"
    TRANSIT = "in_transit"
    DELAYED = "delayed"
    UNKNOWN = "estimate_unavailable"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    RETURNED = "returned"
    REVIEW = "human_review"


def shipping(order: Order, day: date) -> Shipping:
    if order.status in (OrderStatus.CANCELLED, OrderStatus.RETURNED, OrderStatus.DELIVERED):
        return Shipping(order.status.value)
    if order.delivered_at:
        return Shipping.REVIEW
    if order.status != OrderStatus.SHIPPED:
        return Shipping.PENDING
    if not order.estimated_delivery_at:
        return Shipping.UNKNOWN
    return Shipping.DELAYED if day > order.estimated_delivery_at else Shipping.TRANSIT


@dataclass(frozen=True)
class Assessment:
    outcome: State
    reason: str
    received: date | None
    assessed: date
    deadline: date | None = None
    section: str = "v1.0 §08"
    human_review: bool = True


def assess(order: Order, reason: str, day: date) -> Assessment:
    received = order.delivered_at
    if reason != "withdrawal":
        return Assessment(
            State.REVIEW,
            reason or "unspecified",
            received,
            day,
            section="v1.0 §09" if reason in ("warranty", "defect") else "v1.0 §11",
        )
    if order.status in (OrderStatus.CANCELLED, OrderStatus.RETURNED):
        return Assessment(State.REVIEW, order.status.value, received, day)
    if order.purchase_channel != "online":
        return Assessment(State.REVIEW, "channel_review", received, day)
    if order.status != OrderStatus.DELIVERED or received is None or received > day:
        return Assessment(State.INCOMPLETE, "receipt_unconfirmed", received, day)
    deadline = received + timedelta(days=7)
    return Assessment(
        State.ELIGIBLE if day <= deadline else State.OUTSIDE,
        "online_withdrawal",
        received,
        day,
        deadline,
    )
