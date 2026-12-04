from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock
from zoneinfo import ZoneInfo

import pymupdf
import pytest

from emporio.application.catalog import Candidates, Catalog, Search
from emporio.application.orders import CustomerContext, Orders, StoreInformation
from emporio.application.ports.repositories import RepositoryUnavailable
from emporio.domain.entities.models import Order, OrderStatus, PaymentStatus, Product, Promotion
from emporio.domain.rules import Shipping, State, assess, availability, quote, shipping

DAY = date(2026, 12, 1)
PRODUCT = Product("p", "sku", "cat", "Brand", "Model", "Violão", "", 101, True, DAY)
OFFER = Promotion("promo", "p", "Oferta", Decimal("50"), DAY, DAY, True)
ORDER = Order(
    "o",
    "c",
    OrderStatus.DELIVERED,
    PaymentStatus.PAID,
    "pix",
    "online",
    DAY,
    None,
    None,
    DAY,
    DAY,
    None,
    101,
    0,
    0,
    101,
)


@pytest.mark.parametrize(
    "active,stock,requested,expected",
    [
        (True, 2, 2, State.OK),
        (True, 2, 3, State.SHORT),
        (True, 0, 1, State.EMPTY),
        (False, 4, 1, State.INACTIVE),
        (True, None, 1, State.UNKNOWN_STOCK),
        (True, 1, 0, State.INVALID),
    ],
)
def test_availability(active, stock, requested, expected):
    assert availability(active, stock, requested) == expected


@pytest.mark.parametrize("rate,discount", [("0", 0), ("50", 51), ("100", 101)])
def test_price_rounding(rate, discount):
    result = quote(PRODUCT, (replace(OFFER, discount_percentage=Decimal(rate)),), DAY)
    assert result.discount_cents == discount and result.final_cents == 101 - discount


def test_invalid_or_overlapping_prices_require_review():
    for rate in ("-1", "101", "NaN"):
        assert (
            quote(PRODUCT, (replace(OFFER, discount_percentage=Decimal(rate)),), DAY)
            == State.REVIEW
        )
    assert quote(PRODUCT, (OFFER, OFFER), DAY) == State.REVIEW
    for offers, day in [
        ((), DAY),
        ((OFFER,), DAY - timedelta(days=1)),
        ((OFFER,), DAY + timedelta(days=1)),
        ((replace(OFFER, active=False),), DAY),
    ]:
        assert quote(PRODUCT, offers, day).final_cents == 101


@pytest.mark.parametrize(
    "status,estimate,day,expected",
    [
        (OrderStatus.CONFIRMED, None, DAY, Shipping.PENDING),
        (OrderStatus.SHIPPED, None, DAY, Shipping.UNKNOWN),
        (OrderStatus.SHIPPED, DAY, DAY, Shipping.TRANSIT),
        (OrderStatus.SHIPPED, DAY, DAY + timedelta(days=1), Shipping.DELAYED),
        (OrderStatus.CANCELLED, DAY, DAY, Shipping.CANCELLED),
        (OrderStatus.RETURNED, DAY, DAY, Shipping.RETURNED),
    ],
)
def test_shipping(status, estimate, day, expected):
    assert (
        shipping(
            replace(ORDER, status=status, estimated_delivery_at=estimate, delivered_at=None), day
        )
        == expected
    )


@pytest.mark.parametrize(
    "changes,reason,elapsed,expected",
    [
        ({}, "withdrawal", 0, State.ELIGIBLE),
        ({}, "withdrawal", 7, State.ELIGIBLE),
        ({}, "withdrawal", 8, State.OUTSIDE),
        ({"purchase_channel": "physical_store"}, "withdrawal", 1, State.REVIEW),
        ({"delivered_at": None}, "withdrawal", 0, State.INCOMPLETE),
        ({"status": OrderStatus.CANCELLED}, "withdrawal", 1, State.REVIEW),
        ({"status": OrderStatus.RETURNED}, "withdrawal", 1, State.REVIEW),
        ({}, "defect", 10, State.REVIEW),
        ({}, "exception", 1, State.REVIEW),
    ],
)
def test_preliminary_assessments(changes, reason, elapsed, expected):
    result = assess(replace(ORDER, **changes), reason, DAY + timedelta(days=elapsed))
    assert result.outcome == expected and result.human_review


def test_policy_and_calendar():
    with pymupdf.open(
        Path(__file__).resolve().parents[2] / "data/raw/politicas_da_loja.pdf"
    ) as doc:
        assert "sete dias corridos" in " ".join(doc[6].get_text().split())
    assert (
        datetime(2026, 12, 2, 3, 59, tzinfo=UTC).astimezone(ZoneInfo("America/Campo_Grande")).date()
        == DAY
    )


def test_authorization():
    repo = Mock()
    service = Orders(repo, lambda: DAY)
    anon = CustomerContext()
    assert (
        service.status(anon, "o")
        == service.delivery(anon, "o")
        == service.returns(anon, "o", "defect")
        == service.history(anon)
        == State.LOGIN
    )
    assert not repo.mock_calls
    repo.get_authorized.return_value = None
    ctx = CustomerContext("c")
    assert service.status(ctx, "other") == service.status(ctx, "unknown") == State.ORDER_UNAVAILABLE
    repo.get_authorized.assert_called_with("unknown", "c")
    repo.history.return_value = []
    assert service.history(ctx) == ()
    repo.history.assert_called_once_with("c", limit=20)


def test_catalog_with_empty_and_ambiguous_results():
    products = Mock()
    service = Catalog(products, Mock(), lambda: DAY)
    for request in (
        Search(limit=101),
        Search(min_price_cents=-1),
        Search(min_price_cents=3, max_price_cents=2),
    ):
        assert service.search(request) == State.INVALID
    assert not products.mock_calls
    products.get_by_id.return_value = products.get_by_sku.return_value = None
    products.exact.return_value = products.search.return_value = ()
    assert service.details("missing") == service.search(Search()) == State.MISSING
    products.exact.return_value = (PRODUCT, replace(PRODUCT, product_id="other"))
    assert isinstance(service.details("Model"), Candidates)
    products.get_by_id.return_value = PRODUCT
    products.get_inventory.return_value = None
    assert service.stock("p").outcome == State.UNKNOWN_STOCK


def test_store_failure_distinct_from_missing():
    repo = Mock()
    repo.get.return_value = None
    assert StoreInformation(repo).get() == State.MISSING
    repo.get.side_effect = RepositoryUnavailable()
    with pytest.raises(RepositoryUnavailable):
        StoreInformation(repo).get()
