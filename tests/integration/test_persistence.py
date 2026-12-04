"""SQLite persistence integration tests backed by isolated temporary databases."""

import csv
import hashlib
import json
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

from emporio.adapters.outbound.persistence import ingestion
from emporio.adapters.outbound.persistence.database import (
    create_database_resources,
    foreign_key_violations,
    integrity_check,
    normalize_search_text,
)
from emporio.adapters.outbound.persistence.ingestion import (
    EXPECTED_TABLE_COUNTS,
    IngestionError,
    ingest_dataset,
)
from emporio.adapters.outbound.persistence.models import (
    InventoryModel,
    OrderItemModel,
    ProductModel,
    PromotionModel,
)
from emporio.adapters.outbound.persistence.repositories import (
    SqlAlchemyOrderRepository,
    SqlAlchemyProductRepository,
    SqlAlchemyPromotionRepository,
    SqlAlchemyStoreRepository,
)

ROOT = Path(__file__).resolve().parents[2]
RAW_DATA = ROOT / "data" / "raw"


@pytest.fixture(scope="module")
def evaluation_scenarios():
    manifest = json.loads((RAW_DATA / "evaluation_fixtures.json").read_text(encoding="utf-8"))
    return {scenario["scenario_id"]: scenario for scenario in manifest["scenarios"]}


@pytest.fixture(scope="module")
def persisted(tmp_path_factory):
    database_file = tmp_path_factory.mktemp("persistence") / "emporio.db"
    database_url = f"sqlite:///{database_file.as_posix()}"
    ingest_dataset(RAW_DATA, database_url)
    resources = create_database_resources(database_url)
    yield database_file, resources
    resources.dispose()


def test_ingestion_imports_expected_rows_and_checks_sqlite(persisted):
    _, resources = persisted
    assert EXPECTED_TABLE_COUNTS == {
        "categories": 12,
        "products": 150,
        "inventory": 150,
        "customers": 100,
        "orders": 300,
        "order_items": 750,
        "promotions": 20,
        "store": 1,
    }
    assert integrity_check(resources.engine) == ["ok"]
    assert foreign_key_violations(resources.engine) == []
    with resources.engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        table_names = set(
            connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).scalars()
        )
    assert table_names == set(EXPECTED_TABLE_COUNTS)


def test_existing_database_refuses_reingestion_without_rebuild(persisted):
    database_file, _ = persisted
    original = hashlib.sha256(database_file.read_bytes()).hexdigest()
    with pytest.raises(IngestionError, match="already exists"):
        ingest_dataset(RAW_DATA, f"sqlite:///{database_file.as_posix()}")
    assert hashlib.sha256(database_file.read_bytes()).hexdigest() == original


def test_explicit_rebuild_replaces_database_after_validation(tmp_path):
    database_file = tmp_path / "rebuild.db"
    database_url = f"sqlite:///{database_file.as_posix()}"
    ingest_dataset(RAW_DATA, database_url)
    counts = ingest_dataset(RAW_DATA, database_url, rebuild=True)
    assert counts == EXPECTED_TABLE_COUNTS


def test_failed_rebuild_preserves_existing_database_and_removes_staging(persisted, monkeypatch):
    database_file, resources = persisted
    before = hashlib.sha256(database_file.read_bytes()).hexdigest()
    real_reader = ingestion._read_rows

    def fail_after_initial_tables(directory: Path, table: str):
        if table == "customers":
            raise OSError("synthetic disk read failure")
        return real_reader(directory, table)

    monkeypatch.setattr(ingestion, "_read_rows", fail_after_initial_tables)
    with pytest.raises(IngestionError, match="Database import failed"):
        ingest_dataset(RAW_DATA, f"sqlite:///{database_file.as_posix()}", rebuild=True)
    assert hashlib.sha256(database_file.read_bytes()).hexdigest() == before
    assert not list(database_file.parent.glob("*.staging.db"))
    assert integrity_check(resources.engine) == ["ok"]


def test_missing_input_fails_before_creating_or_replacing_database(tmp_path):
    destination = tmp_path / "new.db"
    with pytest.raises(IngestionError, match="Dataset validation failed"):
        ingest_dataset(tmp_path / "missing", f"sqlite:///{destination.as_posix()}")
    assert not destination.exists()


@pytest.mark.parametrize(
    "model,values",
    [
        (
            ProductModel,
            dict(
                product_id="bad",
                sku="bad",
                category_id="CAT-001",
                brand="X",
                model="X",
                name="X",
                description="X",
                price_cents=-1,
                active=True,
                created_at=date(2026, 1, 1),
            ),
        ),
        (
            InventoryModel,
            dict(product_id="PRD-0001", quantity_available=-1, updated_at=date(2026, 1, 1)),
        ),
        (
            OrderItemModel,
            dict(
                order_item_id="bad",
                order_id="ORD-0001",
                product_id="PRD-0001",
                quantity=0,
                unit_price_cents=100,
                discount_cents=0,
                total_cents=0,
            ),
        ),
        (
            PromotionModel,
            dict(
                promotion_id="bad",
                product_id="PRD-0001",
                name="bad",
                discount_percentage=10,
                starts_at=date(2026, 2, 1),
                ends_at=date(2026, 1, 1),
                active=True,
            ),
        ),
    ],
)
def test_database_constraints_reject_invalid_rows(persisted, model, values):
    _, resources = persisted
    with pytest.raises(IntegrityError):
        with resources.session_factory.begin() as session:
            session.add(model(**values))


def test_duplicate_sku_is_rejected(persisted):
    _, resources = persisted
    with pytest.raises(IntegrityError):
        with resources.session_factory.begin() as session:
            session.add(
                ProductModel(
                    product_id="DUPLICATE",
                    sku="EMP-VIO-YAM-C40",
                    category_id="CAT-001",
                    brand="Yamaha",
                    model="C40",
                    name="Duplicate",
                    description="",
                    price_cents=1,
                    active=True,
                    created_at=date(2026, 1, 1),
                )
            )


def test_duplicate_primary_key_is_rejected(persisted):
    _, resources = persisted
    with pytest.raises(IntegrityError):
        with resources.session_factory.begin() as session:
            session.add(
                ProductModel(
                    product_id="PRD-0001",
                    sku="UNIQUE-TEST-SKU",
                    category_id="CAT-001",
                    brand="Yamaha",
                    model="Other",
                    name="Duplicate ID",
                    description="",
                    price_cents=100,
                    active=True,
                    created_at=date(2026, 1, 1),
                )
            )


def test_invalid_foreign_key_is_rejected(persisted):
    _, resources = persisted
    with pytest.raises(IntegrityError):
        with resources.session_factory.begin() as session:
            session.add(
                InventoryModel(
                    product_id="MISSING", quantity_available=1, updated_at=date(2026, 1, 1)
                )
            )


def test_product_repositories_lookup_and_search(persisted, evaluation_scenarios):
    _, resources = persisted
    repository = SqlAlchemyProductRepository(resources.session_factory)
    with resources.session_factory.begin() as session:
        session.add(
            ProductModel(
                product_id="ACCENTED",
                sku="ACCENTED-001",
                category_id="CAT-001",
                brand="Teste",
                model="Português",
                name="Violões guitarra",
                description="fixture de busca",
                price_cents=100,
                active=True,
                created_at=date(2026, 1, 1),
            )
        )
        session.add(
            InventoryModel(
                product_id="ACCENTED",
                quantity_available=1,
                updated_at=date(2026, 1, 1),
            )
        )
    product = repository.get_by_sku("EMP-VIO-YAM-C40")
    assert product is not None
    assert product.product_id == "PRD-0001"
    assert product.price_cents == 89900
    assert not hasattr(product, "__table__")
    assert repository.get_by_id("unknown") is None

    accented = repository.search("VIOL\u00d5ES", category_id="CAT-001", limit=100)
    assert len(accented) > 0
    assert all(item.product.category_id == "CAT-001" for item in accented)
    assert any(item.product.product_id == "ACCENTED" for item in accented)
    assert normalize_search_text("Viol\u00c3\u00b5es") == "violoes"
    assert repository.search("yamaha", brand="YAMAHA")
    assert {item.product.product_id for item in repository.search("C40 Yamaha")} == {"PRD-0001"}
    assert repository.search(max_price_cents=89900)
    bounded_price = repository.search(max_price_cents=89900)
    assert all(item.product.price_cents <= 89900 for item in bounded_price)
    assert "PRD-0001" in {
        item.product.product_id for item in repository.search("Yamaha C40", min_price_cents=89900)
    }
    similar = {item.product.product_id for item in repository.search("Giannini N-14", limit=100)}
    assert similar == set(
        evaluation_scenarios["product.similar_model_names"]["expected_product_ids"]
    )
    available = repository.get_inventory("PRD-0001")
    assert available is not None and available.inventory.quantity_available == 12
    out_of_stock_fixture = repository.search("PSR-E373")
    assert len(out_of_stock_fixture) == 1
    assert out_of_stock_fixture[0].product.product_id == "PRD-0006"
    assert out_of_stock_fixture[0].inventory.quantity_available == 0
    inactive = repository.get_by_sku("EMP-GUI-SQU-AFFINITY")
    assert inactive is not None and inactive.active is False
    assert repository.search("Affinity", limit=100) == ()
    expected_acoustic = set(
        evaluation_scenarios["product.available_acoustic_under_1000"]["expected_product_ids"]
    )
    expected_acoustic.add("ACCENTED")
    acoustic = repository.search(
        category_id="CAT-001", max_price_cents=100000, available=True, limit=100
    )
    assert {item.product.product_id for item in acoustic} == expected_acoustic


def test_product_availability_filters_literal_wildcards_and_result_limits(persisted):
    _, resources = persisted
    repository = SqlAlchemyProductRepository(resources.session_factory)
    available = repository.search(available=True)
    out_of_stock = repository.search(available=False)
    assert available and all(item.inventory.quantity_available > 0 for item in available)
    assert all(item.inventory.quantity_available == 0 for item in out_of_stock)
    assert repository.search("%") == ()
    assert repository.search("' OR 1=1 --") == ()
    assert len(repository.search(limit=3)) == 3
    assert [item.product.sku for item in repository.search(limit=3)] == [
        item.product.sku for item in repository.search(limit=3)
    ]
    with pytest.raises(ValueError):
        repository.search(limit=101)
    with pytest.raises(ValueError):
        repository.search(min_price_cents=100, max_price_cents=1)


def test_order_repository_scopes_every_read_to_customer(persisted, evaluation_scenarios):
    _, resources = persisted
    repository = SqlAlchemyOrderRepository(resources.session_factory)
    authorized = repository.get_authorized("ORD-0001", "CUS-0001")
    assert authorized is not None and authorized.items
    expected_pending = evaluation_scenarios["order.pending_payment"]["expected"]
    assert authorized.total_cents == int(expected_pending["total_cents"])
    assert authorized.created_at.isoformat() == expected_pending["created_at"]
    physical_store_order = repository.get_authorized("ORD-0005", "CUS-0005")
    assert physical_store_order is not None
    assert physical_store_order.purchase_channel == "physical_store"
    assert repository.get_authorized("ORD-0001", "CUS-0002") is None
    assert repository.get_authorized("unknown", "CUS-0001") is None
    assert repository.get_items_authorized("ORD-0001", "CUS-0002") is None
    items = repository.get_items_authorized("ORD-0001", "CUS-0001")
    assert items is not None and items
    with (RAW_DATA / "order_items.csv").open(encoding="utf-8", newline="") as source:
        historical_item = next(
            row for row in csv.DictReader(source) if row["order_id"] == "ORD-0001"
        )
    matched_item = next(
        item for item in items if item.order_item_id == historical_item["order_item_id"]
    )
    assert matched_item.unit_price_cents == int(historical_item["unit_price_cents"])
    history = repository.history("CUS-0001", limit=5)
    assert history and all(order.customer_id == "CUS-0001" for order in history)
    assert len(repository.history("CUS-0001", limit=1)) == 1


def test_promotions_use_inclusive_explicit_date_and_active_product(persisted, evaluation_scenarios):
    _, resources = persisted
    repository = SqlAlchemyPromotionRepository(resources.session_factory)
    with resources.session_factory.begin() as session:
        session.add(
            PromotionModel(
                promotion_id="INACTIVE-PROMO",
                product_id="PRD-0009",
                name="Test promotion for inactive product",
                discount_percentage=10,
                starts_at=date(2026, 11, 1),
                ends_at=date(2026, 12, 31),
                active=True,
            )
        )
    promotions = repository.effective(date(2026, 12, 1))
    current_id = evaluation_scenarios["promotion.current"]["promotion_id"]
    effective_ids = {promotion.promotion_id for promotion in promotions}
    assert current_id in effective_ids
    for scenario_id in ("promotion.expired", "promotion.future", "promotion.disabled"):
        fixture_id = evaluation_scenarios[scenario_id]["promotion_id"]
        assert fixture_id not in effective_ids
    for promotion in promotions:
        assert promotion.active
        assert promotion.starts_at <= date(2026, 12, 1) <= promotion.ends_at
        assert repository.effective_for_product(promotion.product_id, date(2026, 12, 1))
    current = next(item for item in promotions if item.promotion_id == current_id)
    assert current in repository.effective(current.starts_at)
    assert current in repository.effective(current.ends_at)
    assert repository.effective(date(1900, 1, 1)) == ()
    assert repository.effective(date(2100, 1, 1)) == ()
    assert repository.effective_for_product("PRD-0009", date(2026, 12, 1)) == ()


def test_store_repository_returns_store_and_missing_is_explicit(persisted):
    _, resources = persisted
    repository = SqlAlchemyStoreRepository(resources.session_factory)
    store = repository.get()
    assert store is not None and store.store_id == "STORE-001"
    assert store.city == "Campo Grande"

    empty_file = Path(resources.engine.url.database).with_name("empty-store.db")
    empty = create_database_resources(f"sqlite:///{empty_file.as_posix()}")
    try:
        empty.initialize_schema()
        assert SqlAlchemyStoreRepository(empty.session_factory).get() is None
    finally:
        empty.dispose()
