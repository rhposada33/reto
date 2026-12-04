import json
from datetime import date
from pathlib import Path

from emporio.adapters.outbound.persistence.ingestion import ingest_dataset
from emporio.application.catalog import Search
from emporio.application.orders import CustomerContext
from emporio.bootstrap import Settings, build_application
from emporio.domain.rules import Shipping, State


def test_customer_service_snapshot(tmp_path):
    raw = Path(__file__).resolve().parents[2] / "data/raw"
    url = f"sqlite:///{(tmp_path / 'shop.db').as_posix()}"
    ingest_dataset(raw, url)
    day = date(2026, 12, 1)
    app = build_application(Settings(database_url=url), today=lambda: day)
    fixtures = {
        s["scenario_id"]: s
        for s in json.loads((raw / "evaluation_fixtures.json").read_text("utf8"))["scenarios"]
    }
    try:
        rows = app.catalog.search(
            Search(category_id="CAT-001", available=True, max_price_cents=100000)
        )
        assert {r.product.product_id for r in rows} == set(
            fixtures["product.available_acoustic_under_1000"]["expected_product_ids"]
        )
        assert app.catalog.price("Takamine GD20").final_cents == 249900
        assert app.catalog.stock("Yamaha PSR-E373").outcome == State.EMPTY
        assert app.catalog.details("Squier Affinity Stratocaster") == State.INACTIVE
        promo = next(
            p
            for p in app.catalog.active_promotions()
            if p.promotion_id == fixtures["promotion.current"]["promotion_id"]
        )
        price = app.catalog.price(promo.product_id)
        assert price.promotion == promo and price.final_cents < price.base_cents
        ctx = CustomerContext("CUS-0002")
        assert app.orders.delivery(ctx, "ORD-0002") == Shipping.DELAYED
        assert (
            app.orders.status(ctx, "ORD-0001")
            == app.orders.status(ctx, "unknown")
            == State.ORDER_UNAVAILABLE
        )
        summary = app.orders.status(CustomerContext("CUS-0001"), "ORD-0001", include_items=True)
        assert summary.total_cents == int(
            fixtures["order.pending_payment"]["expected"]["total_cents"]
        )
        assert sum(i.quantity * i.unit_price_cents for i in summary.items) == summary.subtotal_cents
        for n, state in [(3, State.ELIGIBLE), (4, State.OUTSIDE), (5, State.REVIEW)]:
            assert (
                app.orders.returns(
                    CustomerContext(f"CUS-{n:04}"), f"ORD-{n:04}", "withdrawal"
                ).outcome
                == state
            )
        assert app.store.get().city == "Campo Grande"
    finally:
        app.close()
