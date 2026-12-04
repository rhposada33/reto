"""Composition root entry points for application initialization."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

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
