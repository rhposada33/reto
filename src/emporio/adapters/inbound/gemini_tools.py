"""LangChain tools delegating to the existing customer-service use cases."""

import json
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict, Field

from emporio.application.catalog import Catalog, Search
from emporio.application.orders import CustomerContext, Orders, StoreInformation
from emporio.application.policies import SearchStorePolicies
from emporio.domain.entities.models import Product


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class SearchArguments(Arguments):
    text: str = Field(default="", max_length=200, description="Nome ou modelo, se informado.")
    category_id: str | None = Field(
        default=None,
        description=(
            "Categoria: CAT-001 violões, CAT-002 guitarras, CAT-003 contrabaixos, "
            "CAT-004 teclados, CAT-005 pianos digitais, CAT-006 baterias acústicas, "
            "CAT-007 baterias eletrônicas, CAT-008 sopros, CAT-009 microfones, "
            "CAT-010 amplificadores, CAT-011 pedais e efeitos, CAT-012 acessórios."
        ),
    )
    max_price_cents: int | None = Field(
        default=None, ge=0, description="Preço máximo em centavos de reais."
    )
    min_price_cents: int | None = Field(
        default=None, ge=0, description="Preço mínimo em centavos de reais."
    )
    available: bool | None = Field(
        default=None, description="True para somente produtos em estoque."
    )
    limit: int = Field(default=10, ge=1, le=20)


class ProductArguments(Arguments):
    reference: str = Field(
        min_length=1, max_length=200, description="ID, SKU, marca e modelo ou nome."
    )


class OrderArguments(Arguments):
    order_id: str = Field(min_length=1, max_length=80, description="Identificador do pedido.")


class ReturnArguments(OrderArguments):
    reason: Literal["withdrawal", "defect", "warranty", "other"] = Field(
        description="withdrawal=arrependimento, defect=defeito, warranty=garantia, other=outro."
    )


class PromotionArguments(Arguments):
    product_id: str | None = Field(default=None, max_length=80)
    limit: int = Field(default=10, ge=1, le=20)


class PolicyArguments(Arguments):
    query: str = Field(
        min_length=1, max_length=2000, description="Pergunta sobre política da loja."
    )
    top_k: int = Field(default=3, ge=1, le=10)


class NoArguments(Arguments):
    pass


def _json_default(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"Unsupported result type: {type(value).__name__}")


def _result(value: Any) -> str:
    return json.dumps({"result": value}, default=_json_default, ensure_ascii=False)


def build_tools(
    catalog: Catalog,
    orders: Orders,
    store: StoreInformation,
    policies: SearchStorePolicies,
    customer: CustomerContext,
) -> list[StructuredTool]:
    """Bind identity at the trusted application boundary, outside tool arguments."""

    def search_products(**kwargs: Any) -> str:
        """Busque produtos ativos por categoria, preço base e disponibilidade no estoque."""
        return _result(catalog.search(Search(**kwargs)))

    def get_product_details(reference: str) -> str:
        """Consulte dados, preço atual e estoque de um produto identificado por nome, ID ou SKU."""
        product = catalog.details(reference)
        if not isinstance(product, Product):
            return _result(product)
        return _result(
            {
                "product": product,
                "price": catalog.price(product.product_id),
                "stock": catalog.stock(product.product_id),
            }
        )

    def get_order_status(order_id: str) -> str:
        """Consulte o estado de um pedido do cliente autenticado no contexto da aplicação."""
        return _result(orders.status(customer, order_id))

    def get_active_promotions(product_id: str | None = None, limit: int = 10) -> str:
        """Consulte promoções vigentes; estoque deve ser consultado separadamente."""
        return _result(catalog.active_promotions(product_id, limit))

    def search_store_policies(query: str, top_k: int = 3) -> str:
        """Busque trechos candidatos das políticas com seção e páginas de origem."""
        return _result(policies.search(query, top_k))

    def assess_return_eligibility(order_id: str, reason: str) -> str:
        """Avalie preliminarmente a devolução de um pedido autorizado; exige análise humana."""
        return _result(orders.returns(customer, order_id, reason))

    def get_store_information() -> str:
        """Consulte nome, endereço e contato cadastrado da loja fictícia."""
        return _result(store.get())

    bindings = (
        (search_products, SearchArguments),
        (get_product_details, ProductArguments),
        (get_order_status, OrderArguments),
        (get_active_promotions, PromotionArguments),
        (search_store_policies, PolicyArguments),
        (assess_return_eligibility, ReturnArguments),
        (get_store_information, NoArguments),
    )
    return [
        StructuredTool.from_function(function, args_schema=schema) for function, schema in bindings
    ]
