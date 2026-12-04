"""Composition root entry points for application initialization."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from emporio.application.catalog import Catalog
from emporio.application.orders import Orders, StoreInformation
from emporio.config import PROJECT_ROOT, Settings

if TYPE_CHECKING:
    from emporio.adapters.outbound.persistence.database import DatabaseResources
    from emporio.application.ports.repositories import (
        OrderRepository,
        ProductRepository,
        PromotionRepository,
        StoreRepository,
    )


def load_settings(env_file: str | Path | None = PROJECT_ROOT / ".env") -> Settings:
    """Load validated settings without initializing external integrations."""
    # Pydantic supports `_env_file` at runtime, though its constructor stubs omit the option.
    return Settings(_env_file=env_file)  # type: ignore[call-arg]


def build_persistence(settings: Settings | None = None) -> PersistenceContainer:
    """Construct persistence resources and repositories without initializing the schema."""
    from emporio.adapters.outbound.persistence.database import create_database_resources
    from emporio.adapters.outbound.persistence.repositories import (
        SqlAlchemyOrderRepository,
        SqlAlchemyProductRepository,
        SqlAlchemyPromotionRepository,
        SqlAlchemyStoreRepository,
    )

    configured = settings or load_settings()
    resources = create_database_resources(configured.database_url)
    return PersistenceContainer(
        resources=resources,
        products=SqlAlchemyProductRepository(resources.session_factory),
        orders=SqlAlchemyOrderRepository(resources.session_factory),
        promotions=SqlAlchemyPromotionRepository(resources.session_factory),
        store=SqlAlchemyStoreRepository(resources.session_factory),
    )


@dataclass(slots=True)
class PersistenceContainer:
    """Explicitly owned database resources and repository adapters."""

    resources: DatabaseResources
    products: ProductRepository
    orders: OrderRepository
    promotions: PromotionRepository
    store: StoreRepository

    def close(self) -> None:
        """Release pooled database connections."""
        self.resources.dispose()


def store_today() -> date:
    return datetime.now(ZoneInfo("America/Campo_Grande")).date()


@dataclass(frozen=True)
class Application:
    catalog: Catalog
    orders: Orders
    store: StoreInformation
    persistence: PersistenceContainer

    def close(self) -> None:
        self.persistence.close()


def build_application(
    settings: Settings | None = None, *, today: Callable[[], date] = store_today
) -> Application:
    persistence = build_persistence(settings)
    return Application(
        Catalog(persistence.products, persistence.promotions, today),
        Orders(persistence.orders, today),
        StoreInformation(persistence.store),
        persistence,
    )
