"""SQLAlchemy repository adapters with bounded, scoped read operations."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date

from sqlalchemy import and_, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload, sessionmaker

from emporio.adapters.outbound.persistence.database import normalize_search_text
from emporio.adapters.outbound.persistence.mappers import (
    map_order,
    map_order_item,
    map_product,
    map_product_availability,
    map_promotion,
    map_store,
)
from emporio.adapters.outbound.persistence.models import (
    InventoryModel,
    OrderItemModel,
    OrderModel,
    ProductModel,
    PromotionModel,
    StoreModel,
)
from emporio.application.ports.repositories import RepositoryUnavailable
from emporio.domain.entities.models import (
    Order,
    OrderItem,
    Product,
    ProductAvailability,
    Promotion,
    Store,
)

SessionFactory = sessionmaker[Session]
MAX_RESULT_LIMIT = 100


def _validate_limit(limit: int) -> None:
    if not 1 <= limit <= MAX_RESULT_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_RESULT_LIMIT}")


@contextmanager
def _read(factory: SessionFactory) -> Iterator[Session]:
    try:
        with factory() as session:
            yield session
    except SQLAlchemyError:
        raise RepositoryUnavailable("Operational data unavailable") from None


class SqlAlchemyProductRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def get_by_id(self, product_id: str) -> Product | None:
        with _read(self._session_factory) as session:
            model = session.get(ProductModel, product_id)
            return None if model is None else map_product(model)

    def get_by_sku(self, sku: str) -> Product | None:
        with _read(self._session_factory) as session:
            model = session.scalar(select(ProductModel).where(ProductModel.sku == sku))
            return None if model is None else map_product(model)

    def exact(self, text: str) -> Sequence[Product]:
        folded = normalize_search_text(text)
        statement = (
            select(ProductModel)
            .where(
                (func.unicode_fold(ProductModel.name) == folded)
                | (func.unicode_fold(ProductModel.brand + " " + ProductModel.model) == folded)
                | (func.unicode_fold(ProductModel.model) == folded)
            )
            .order_by(ProductModel.product_id)
            .limit(10)
        )
        with _read(self._session_factory) as session:
            return tuple(map_product(m) for m in session.scalars(statement))

    def get_inventory(self, product_id: str) -> ProductAvailability | None:
        with _read(self._session_factory) as session:
            pair = session.execute(
                select(ProductModel, InventoryModel)
                .outerjoin(InventoryModel, InventoryModel.product_id == ProductModel.product_id)
                .where(ProductModel.product_id == product_id)
            ).one_or_none()
            if pair is None or pair[1] is None:
                return None
            return map_product_availability(pair[0], pair[1])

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
    ) -> Sequence[ProductAvailability]:
        _validate_limit(limit)
        if min_price_cents is not None and min_price_cents < 0:
            raise ValueError("min_price_cents must be nonnegative")
        if max_price_cents is not None and max_price_cents < 0:
            raise ValueError("max_price_cents must be nonnegative")
        if (
            min_price_cents is not None
            and max_price_cents is not None
            and min_price_cents > max_price_cents
        ):
            raise ValueError("min_price_cents cannot exceed max_price_cents")

        statement = (
            select(ProductModel, InventoryModel)
            .join(InventoryModel, InventoryModel.product_id == ProductModel.product_id)
            .where(ProductModel.active.is_(True))
        )
        if category_id is not None:
            statement = statement.where(ProductModel.category_id == category_id)
        if brand is not None:
            statement = statement.where(
                func.unicode_fold(ProductModel.brand) == normalize_search_text(brand.strip())
            )
        if min_price_cents is not None:
            statement = statement.where(ProductModel.price_cents >= min_price_cents)
        if max_price_cents is not None:
            statement = statement.where(ProductModel.price_cents <= max_price_cents)
        if available is True:
            statement = statement.where(InventoryModel.quantity_available > 0)
        elif available is False:
            statement = statement.where(
                (InventoryModel.quantity_available.is_(None))
                | (InventoryModel.quantity_available == 0)
            )
        normalized = normalize_search_text(text.strip())
        if normalized:
            searchable = func.unicode_fold(
                ProductModel.name + " " + ProductModel.brand + " " + ProductModel.model
            )
            statement = statement.where(
                and_(*(func.instr(searchable, token) > 0 for token in normalized.split()))
            )
        statement = statement.order_by(
            func.unicode_fold(ProductModel.name), ProductModel.sku, ProductModel.product_id
        ).limit(limit)
        with _read(self._session_factory) as session:
            rows = session.execute(statement).all()
            return tuple(
                map_product_availability(product, inventory) for product, inventory in rows
            )


class SqlAlchemyOrderRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def get_authorized(self, order_id: str, customer_id: str) -> Order | None:
        with _read(self._session_factory) as session:
            model = session.scalar(
                select(OrderModel)
                .options(selectinload(OrderModel.items))
                .where(
                    OrderModel.order_id == order_id,
                    OrderModel.customer_id == customer_id,
                )
            )
            return None if model is None else map_order(model)

    def get_items_authorized(self, order_id: str, customer_id: str) -> Sequence[OrderItem] | None:
        with _read(self._session_factory) as session:
            owns_order = session.scalar(
                select(OrderModel.order_id).where(
                    OrderModel.order_id == order_id,
                    OrderModel.customer_id == customer_id,
                )
            )
            if owns_order is None:
                return None
            items = session.scalars(
                select(OrderItemModel)
                .where(OrderItemModel.order_id == order_id)
                .order_by(OrderItemModel.order_item_id)
            )
            return tuple(map_order_item(item) for item in items)

    def history(self, customer_id: str, *, limit: int = 20) -> Sequence[Order]:
        _validate_limit(limit)
        with _read(self._session_factory) as session:
            models = session.scalars(
                select(OrderModel)
                .options(selectinload(OrderModel.items))
                .where(OrderModel.customer_id == customer_id)
                .order_by(OrderModel.created_at.desc(), OrderModel.order_id.desc())
                .limit(limit)
            )
            return tuple(map_order(model) for model in models)


class SqlAlchemyPromotionRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def effective_for_product(self, product_id: str, reference_date: date) -> Sequence[Promotion]:
        return self._effective(reference_date, product_id=product_id)

    def effective(self, reference_date: date) -> Sequence[Promotion]:
        return self._effective(reference_date)

    def _effective(
        self, reference_date: date, *, product_id: str | None = None
    ) -> Sequence[Promotion]:
        statement = (
            select(PromotionModel)
            .join(ProductModel, ProductModel.product_id == PromotionModel.product_id)
            .where(
                PromotionModel.active.is_(True),
                ProductModel.active.is_(True),
                PromotionModel.starts_at <= reference_date,
                PromotionModel.ends_at >= reference_date,
            )
        )
        if product_id is not None:
            statement = statement.where(PromotionModel.product_id == product_id)
        statement = statement.order_by(PromotionModel.promotion_id)
        with _read(self._session_factory) as session:
            return tuple(map_promotion(model) for model in session.scalars(statement))


class SqlAlchemyStoreRepository:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    def get(self) -> Store | None:
        with _read(self._session_factory) as session:  # type: ignore[operator]
            model = session.scalar(select(StoreModel).order_by(StoreModel.store_id).limit(1))
            return None if model is None else map_store(model)
