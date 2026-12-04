from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from emporio.application.catalog import valid_limit
from emporio.application.ports.repositories import OrderRepository, StoreRepository
from emporio.domain.entities.models import Order, OrderStatus, PaymentStatus, Store
from emporio.domain.rules import Assessment, Shipping, State, assess, shipping


@dataclass(frozen=True)
class CustomerContext:
    """Only a trusted caller can supply the verified identity."""

    verified_customer_id: str | None = None


@dataclass(frozen=True)
class PurchasedItem:
    product_id: str
    quantity: int
    unit_price_cents: int
    discount_cents: int
    total_cents: int


@dataclass(frozen=True)
class OrderSummary:
    order_id: str
    status: OrderStatus
    payment_status: PaymentStatus
    purchased: date
    shipping: Shipping
    estimated: date | None
    delivered: date | None
    tracking: str | None
    subtotal_cents: int
    discount_cents: int
    shipping_cents: int
    total_cents: int
    items: tuple[PurchasedItem, ...]


def summarize(order: Order, day: date, include_items: bool) -> OrderSummary:
    return OrderSummary(
        order.order_id,
        order.status,
        order.payment_status,
        order.created_at,
        shipping(order, day),
        order.estimated_delivery_at,
        order.delivered_at,
        order.tracking_code,
        order.subtotal_cents,
        order.discount_cents,
        order.shipping_cents,
        order.total_cents,
        tuple(
            PurchasedItem(
                i.product_id, i.quantity, i.unit_price_cents, i.discount_cents, i.total_cents
            )
            for i in order.items
        )
        if include_items
        else (),
    )


@dataclass(frozen=True)
class Orders:
    repository: OrderRepository
    today: Callable[[], date]

    def _lookup(self, context: CustomerContext, order_id: str) -> Order | State:
        customer = context.verified_customer_id
        if not customer or not customer.strip():
            return State.LOGIN
        if not isinstance(order_id, str) or not order_id.strip():
            return State.INVALID
        return self.repository.get_authorized(order_id.strip(), customer) or State.ORDER_UNAVAILABLE

    def status(
        self, context: CustomerContext, order_id: str, *, include_items: bool = False
    ) -> OrderSummary | State:
        order = self._lookup(context, order_id)
        return order if isinstance(order, State) else summarize(order, self.today(), include_items)

    def history(
        self, context: CustomerContext, limit: int = 20
    ) -> tuple[OrderSummary, ...] | State:
        customer = context.verified_customer_id
        if not customer or not customer.strip():
            return State.LOGIN
        if not valid_limit(limit):
            return State.INVALID
        day = self.today()
        return tuple(
            summarize(o, day, True) for o in self.repository.history(customer, limit=limit)
        )

    def delivery(self, context: CustomerContext, order_id: str) -> Shipping | State:
        order = self._lookup(context, order_id)
        return order if isinstance(order, State) else shipping(order, self.today())

    def returns(self, context: CustomerContext, order_id: str, reason: str) -> Assessment | State:
        order = self._lookup(context, order_id)
        if isinstance(order, State):
            return order
        return assess(order, reason, self.today())


@dataclass(frozen=True)
class StoreInformation:
    repository: StoreRepository

    def get(self) -> Store | State:
        return self.repository.get() or State.MISSING
