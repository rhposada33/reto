"""Customer-facing catalog reads. Expected failures are explicit outcome codes."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from emporio.application.ports.repositories import ProductRepository, PromotionRepository
from emporio.domain.entities.models import Product, ProductAvailability, Promotion
from emporio.domain.rules import Quote, State, availability, effective, quote


def valid_limit(limit: int) -> bool:
    return type(limit) is int and 1 <= limit <= 100


@dataclass(frozen=True)
class Search:
    text: str = ""
    category_id: str | None = None
    brand: str | None = None
    min_price_cents: int | None = None
    max_price_cents: int | None = None
    available: bool | None = None
    limit: int = 20


@dataclass(frozen=True)
class Candidates:
    products: tuple[Product, ...]
    outcome: State = State.AMBIGUOUS


@dataclass(frozen=True)
class Stock:
    outcome: State
    quantity: int | None


@dataclass(frozen=True)
class Catalog:
    products: ProductRepository
    promotions: PromotionRepository
    today: Callable[[], date]

    def search(self, request: Search) -> tuple[ProductAvailability, ...] | State:
        low, high = request.min_price_cents, request.max_price_cents
        if not valid_limit(request.limit) or any(
            type(n) is not int or n < 0 for n in (low, high) if n is not None
        ):
            return State.INVALID
        if low is not None and high is not None and low > high:
            return State.INVALID
        if not isinstance(request.text, str) or any(
            v is not None and not isinstance(v, str) for v in (request.category_id, request.brand)
        ):
            return State.INVALID
        if request.available is not None and type(request.available) is not bool:
            return State.INVALID
        return (
            tuple(
                self.products.search(
                    request.text,
                    category_id=request.category_id,
                    brand=request.brand,
                    min_price_cents=low,
                    max_price_cents=high,
                    available=request.available,
                    limit=request.limit,
                )
            )
            or State.MISSING
        )

    def details(self, reference: str) -> Product | Candidates | State:
        if not isinstance(reference, str) or not reference.strip():
            return State.INVALID
        key = reference.strip()
        direct = self.products.get_by_id(key) or self.products.get_by_sku(key)
        if direct:
            return direct if direct.active else State.INACTIVE
        exact = tuple(self.products.exact(key))
        if len(exact) == 1:
            return exact[0] if exact[0].active else State.INACTIVE
        if exact:
            return Candidates(exact)
        matches = tuple(row.product for row in self.products.search(key, limit=10))
        if not matches:
            return State.MISSING
        if len(matches) > 1:
            return Candidates(matches)
        return matches[0]

    def stock(self, reference: str, quantity: int = 1) -> Stock | Candidates | State:
        if type(quantity) is not int or quantity < 1:
            return State.INVALID
        product = self.details(reference)
        if not isinstance(product, Product):
            return product
        pair = self.products.get_inventory(product.product_id)
        count = pair.inventory.quantity_available if pair else None
        return Stock(availability(product.active, count, quantity), count)

    def price(self, reference: str) -> Quote | Candidates | State:
        product = self.details(reference)
        if not isinstance(product, Product):
            return product
        day = self.today()
        return quote(
            product, tuple(self.promotions.effective_for_product(product.product_id, day)), day
        )

    def active_promotions(
        self, product_id: str | None = None, limit: int = 20
    ) -> tuple[Promotion, ...] | State:
        if not valid_limit(limit) or (
            product_id is not None and (not isinstance(product_id, str) or not product_id.strip())
        ):
            return State.INVALID
        day = self.today()
        rows = (
            self.promotions.effective(day)
            if product_id is None
            else self.promotions.effective_for_product(product_id, day)
        )
        return (
            tuple(
                sorted((p for p in rows if effective(p, day)), key=lambda p: p.promotion_id)[:limit]
            )
            or State.MISSING
        )
