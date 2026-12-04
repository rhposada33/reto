"""Operational domain records represented with standard-library types."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum


class OrderStatus(StrEnum):
    PENDING_PAYMENT = "pending_payment"
    CONFIRMED = "confirmed"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    RETURNED = "returned"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    REFUNDED = "refunded"


@dataclass(frozen=True, slots=True)
class Category:
    category_id: str
    name: str
    description: str


@dataclass(frozen=True, slots=True)
class Product:
    product_id: str
    sku: str
    category_id: str
    brand: str
    model: str
    name: str
    description: str
    price_cents: int
    active: bool
    created_at: date


@dataclass(frozen=True, slots=True)
class Inventory:
    product_id: str
    quantity_available: int
    updated_at: date


@dataclass(frozen=True, slots=True)
class ProductAvailability:
    product: Product
    inventory: Inventory


@dataclass(frozen=True, slots=True)
class Customer:
    customer_id: str
    name: str
    email: str
    city: str
    state: str
    created_at: date


@dataclass(frozen=True, slots=True)
class OrderItem:
    order_item_id: str
    order_id: str
    product_id: str
    quantity: int
    unit_price_cents: int
    discount_cents: int
    total_cents: int


@dataclass(frozen=True, slots=True)
class Order:
    order_id: str
    customer_id: str
    status: OrderStatus
    payment_status: PaymentStatus
    payment_method: str
    purchase_channel: str
    created_at: date
    paid_at: date | None
    shipped_at: date | None
    delivered_at: date | None
    estimated_delivery_at: date | None
    tracking_code: str | None
    subtotal_cents: int
    discount_cents: int
    shipping_cents: int
    total_cents: int
    items: tuple[OrderItem, ...] = ()


@dataclass(frozen=True, slots=True)
class Promotion:
    promotion_id: str
    product_id: str
    name: str
    discount_percentage: Decimal
    starts_at: date
    ends_at: date
    active: bool


@dataclass(frozen=True, slots=True)
class Store:
    store_id: str
    name: str
    address: str
    city: str
    state: str
    postal_code: str
    email: str
    timezone: str
