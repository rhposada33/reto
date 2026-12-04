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


def build_embedder(settings: Settings | None = None):
    """Explicitly initialize one reusable local embedding adapter."""
    from emporio.adapters.outbound.retrieval.embeddings import LocalE5Embedder

    config = settings or load_settings()
    return LocalE5Embedder(
        config.embedding_model,
        revision=config.embedding_model_revision,
        batch_size=config.embedding_batch_size,
        device=config.embedding_device,
    )


def build_policy_indexer(settings: Settings | None = None):
    """Construct the explicit policy indexing workflow without loading model weights."""
    from emporio.adapters.outbound.retrieval.embeddings import DIMENSION
    from emporio.adapters.outbound.retrieval.indexing import PolicyIndexer
    from emporio.adapters.outbound.retrieval.tokenizer import E5TokenCounter

    config = settings or load_settings()
    tokenizer = E5TokenCounter(config.embedding_model, revision=config.embedding_model_revision)
    return PolicyIndexer(
        config.vector_store_path,
        config.vector_collection_name,
        tokenizer,
        lambda: build_embedder(config),
        model_id=config.embedding_model,
        revision=config.embedding_model_revision,
        dimension=DIMENSION,
        size=config.rag_chunk_size_tokens,
        overlap=config.rag_chunk_overlap_tokens,
    )


def build_policy_search(settings: Settings | None = None):
    """Bind a reusable semantic search service to the validated active generation."""
    from emporio.adapters.outbound.retrieval.embeddings import EmbeddingError
    from emporio.adapters.outbound.retrieval.retriever import SemanticPolicyRetriever
    from emporio.application.policies import SearchStorePolicies
    from emporio.application.ports.retrieval import PolicyEmbeddingFailure, PolicyIndexUnavailable

    config = settings or load_settings()
    try:
        indexer = build_policy_indexer(config)
        store, manifest = indexer.open_validated(config.raw_data_path / "politicas_da_loja.pdf")
    except Exception as error:
        raise PolicyIndexUnavailable("Policy index is missing, invalid, or incompatible") from error
    try:
        embedder = build_embedder(config)
    except EmbeddingError as error:
        raise PolicyEmbeddingFailure("Policy embedding model could not be loaded") from error
    if (
        embedder.model_id != manifest.model_id
        or embedder.dimension != manifest.dimension
        or embedder.resolved_revision != manifest.resolved_revision
    ):
        raise PolicyIndexUnavailable("Policy embedding model is incompatible with the index")
    return SearchStorePolicies(
        SemanticPolicyRetriever(embedder, store, manifest.generation),
        default_top_k=config.rag_top_k,
        max_top_k=config.rag_max_top_k,
    )


def build_gemini_service(
    application: Application, policies, customer, settings: Settings | None = None
):
    """Compose Gemini with existing use cases and a trusted customer context."""
    from emporio.adapters.inbound.gemini_tools import build_tools
    from emporio.adapters.outbound.gemini import create_gemini_service

    tools = build_tools(
        application.catalog, application.orders, application.store, policies, customer
    )
    return create_gemini_service(settings or load_settings(), tools)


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
