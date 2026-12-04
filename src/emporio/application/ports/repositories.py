"""Read-only repository contracts for customer-service use cases."""

from collections.abc import Sequence
from datetime import date
from typing import Protocol

from emporio.domain.entities.models import (
    Order,
    OrderItem,
    Product,
    ProductAvailability,
    Promotion,
    Store,
)


class RepositoryUnavailable(RuntimeError):
    """Operational data could not be read."""


class ProductRepository(Protocol):
    def get_by_id(self, product_id: str) -> Product | None: ...
    def get_by_sku(self, sku: str) -> Product | None: ...
    def exact(self, text: str) -> Sequence[Product]: ...
    def search(
        self,
        text: str = "",
        *,
        category_id: str | None = None,
        brand: str | None = None,
        min_price_cents: int | None = None,
        max_price_cents: int | None = None,
        available: bool | None = None,
        limit: int = 20,
    ) -> Sequence[ProductAvailability]: ...
    def get_inventory(self, product_id: str) -> ProductAvailability | None: ...


class OrderRepository(Protocol):
    def get_authorized(self, order_id: str, customer_id: str) -> Order | None: ...
    def get_items_authorized(
        self, order_id: str, customer_id: str
    ) -> Sequence[OrderItem] | None: ...
    def history(self, customer_id: str, *, limit: int = 20) -> Sequence[Order]: ...


class PromotionRepository(Protocol):
    def effective_for_product(
        self, product_id: str, reference_date: date
    ) -> Sequence[Promotion]: ...
    def effective(self, reference_date: date) -> Sequence[Promotion]: ...


class StoreRepository(Protocol):
    def get(self) -> Store | None: ...
