"""Validate generated store datasets and their synthetic policy document."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any, NoReturn

import pymupdf

from scripts.synthetic_data_schema import (
    CATEGORY_NAMES,
    CSV_SCHEMAS,
    REFERENCE_PRODUCTS,
    REFERENCE_SKUS,
)

EXPECTED_COUNTS = {
    "categories.csv": 12,
    "products.csv": 150,
    "inventory.csv": 150,
    "customers.csv": 100,
    "orders.csv": 300,
    "order_items.csv": 750,
    "promotions.csv": 20,
    "store.csv": 1,
}

ORDER_STATUSES = {
    "pending_payment",
    "confirmed",
    "processing",
    "shipped",
    "delivered",
    "cancelled",
    "returned",
}
PAYMENT_STATUSES = {"pending", "paid", "failed", "refunded"}
PAYMENT_METHODS = {"pix", "credit_card", "debit_card", "cash"}
PURCHASE_CHANNELS = {"online", "physical_store"}
REQUIRED_SCENARIOS = {
    "product.available_acoustic_under_1000",
    "product.exact_price_lookup",
    "product.out_of_stock",
    "product.inactive",
    "product.unknown",
    "product.ambiguous_name",
    "product.similar_model_names",
    "promotion.current",
    "promotion.expired",
    "promotion.future",
    "promotion.disabled",
    "order.pending_payment",
    "order.unknown",
    "order.different_customers",
    "order.shipped_tracking",
    "order.delayed_delivery",
    "order.recent_online_delivery",
    "order.online_delivered_over_seven_days_ago",
    "order.physical_store",
    "order.cancelled",
    "order.returned",
}
REQUIRED_POLICY_SECTIONS = (
    "Informações da loja",
    "Horários de atendimento",
    "Formas de pagamento",
    "Disponibilidade de produtos",
    "Preços e promoções",
    "Processamento de pedidos",
    "Entregas e rastreamento",
    "Trocas, devoluções e direito de arrependimento",
    "Garantia e produtos com defeito",
    "Privacidade e identificação do cliente",
    "Atendimento humano e situações excepcionais",
)
RESERVED_EMAIL_SUFFIXES = ("@example.com", "@example.org", "@example.net", "@example.invalid")


class DatasetValidationError(ValueError):
    """A generated dataset violates a documented schema or consistency rule."""


def validate_dataset(
    data_dir: Path,
    expected_seed: int | None = None,
    expected_reference_date: date | None = None,
) -> dict[str, int]:
    """Validate all required files and return their record counts."""
    data_dir = data_dir.expanduser().resolve()
    tables = {
        filename: _read_csv(data_dir, filename, columns)
        for filename, columns in CSV_SCHEMAS.items()
    }
    for filename, expected_count in EXPECTED_COUNTS.items():
        rows = tables[filename]
        if len(rows) != expected_count:
            _fail(filename, "file", f"expected {expected_count} records, found {len(rows)}")

    categories = tables["categories.csv"]
    products = tables["products.csv"]
    inventory = tables["inventory.csv"]
    customers = tables["customers.csv"]
    orders = tables["orders.csv"]
    order_items = tables["order_items.csv"]
    promotions = tables["promotions.csv"]
    store_rows = tables["store.csv"]

    category_by_id = _unique_index(categories, "categories.csv", "category_id")
    product_by_id = _unique_index(products, "products.csv", "product_id")
    customer_by_id = _unique_index(customers, "customers.csv", "customer_id")
    order_by_id = _unique_index(orders, "orders.csv", "order_id")
    _unique_index(inventory, "inventory.csv", "product_id")
    _unique_index(order_items, "order_items.csv", "order_item_id")
    _unique_index(promotions, "promotions.csv", "promotion_id")
    _unique_index(store_rows, "store.csv", "store_id")
    _assert_unique(products, "products.csv", "sku")
    _assert_unique(customers, "customers.csv", "email")

    reference_value = _validate_manifest(
        data_dir,
        products,
        inventory,
        orders,
        promotions,
        expected_seed,
        expected_reference_date,
    )

    _validate_products(products, category_by_id, reference_value)
    _validate_categories(categories)
    _validate_inventory(inventory, product_by_id, reference_value)
    _validate_customers(customers, reference_value)
    _validate_orders(orders, customer_by_id, reference_value)
    ordered_customer_ids = {row["customer_id"] for row in orders}
    if not ordered_customer_ids or ordered_customer_ids == set(customer_by_id):
        _fail("orders.csv", "file", "customers with and without orders must both be represented")
    _validate_order_items(order_items, order_by_id, product_by_id, orders)
    _validate_promotions(promotions, product_by_id, reference_value)
    _validate_store(store_rows[0])
    _validate_policy_pdf(data_dir / "politicas_da_loja.pdf", store_rows[0], reference_value)

    return {filename: len(rows) for filename, rows in tables.items()}


def _read_csv(
    data_dir: Path, filename: str, required_columns: tuple[str, ...]
) -> list[dict[str, str]]:
    path = data_dir / filename
    if not path.is_file():
        _fail(filename, "file", "required file is missing")
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                _fail(filename, "header", "CSV header is missing")
            missing = set(required_columns) - set(reader.fieldnames)
            unexpected = set(reader.fieldnames) - set(required_columns)
            if missing:
                _fail(filename, "header", f"missing required columns: {', '.join(sorted(missing))}")
            if unexpected:
                _fail(filename, "header", f"unexpected columns: {', '.join(sorted(unexpected))}")
            rows: list[dict[str, str]] = []
            for line_number, row in enumerate(reader, start=2):
                if None in row or any(value is None for value in row.values()):
                    _fail(filename, f"line {line_number}", "row does not match the CSV header")
                rows.append({key: str(value) for key, value in row.items()})
            return rows
    except UnicodeDecodeError as error:
        raise DatasetValidationError(
            f"{filename}: file: expected UTF-8 encoding ({error})"
        ) from error
    except csv.Error as error:
        raise DatasetValidationError(f"{filename}: file: invalid CSV ({error})") from error


def _unique_index(
    rows: list[dict[str, str]], filename: str, identifier: str
) -> dict[str, dict[str, str]]:
    index: dict[str, dict[str, str]] = {}
    for record_number, row in enumerate(rows, start=2):
        value = row[identifier]
        if not value:
            _fail(filename, f"line {record_number}", f"{identifier} must not be empty")
        if value in index:
            _fail(filename, value, f"duplicate {identifier}")
        index[value] = row
    return index


def _assert_unique(rows: list[dict[str, str]], filename: str, field: str) -> None:
    seen: set[str] = set()
    for row in rows:
        value = row[field]
        if value in seen:
            _fail(
                filename,
                row.get("product_id", row.get("customer_id", "record")),
                f"duplicate {field}: {value}",
            )
        seen.add(value)


def _validate_manifest(
    data_dir: Path,
    products: list[dict[str, str]],
    inventory: list[dict[str, str]],
    orders: list[dict[str, str]],
    promotions: list[dict[str, str]],
    expected_seed: int | None,
    expected_reference_date: date | None,
) -> date:
    path = data_dir / "evaluation_fixtures.json"
    if not path.is_file():
        _fail(path.name, "file", "required manifest is missing")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DatasetValidationError(f"{path.name}: file: invalid UTF-8 JSON ({error})") from error
    if not isinstance(manifest, dict):
        _fail(path.name, "document", "top-level JSON value must be an object")

    metadata = manifest.get("metadata", {})
    if not isinstance(metadata, dict):
        _fail(path.name, "metadata", "metadata must be an object")
    if metadata.get("synthetic") is not True:
        _fail(path.name, "metadata", "manifest must identify the data as synthetic")
    if metadata.get("monetary_unit") != "centavos inteiros":
        _fail(path.name, "metadata", "monetary unit must be integer centavos")
    if expected_seed is not None and metadata.get("seed") != expected_seed:
        _fail(path.name, "metadata.seed", f"expected seed {expected_seed}")
    try:
        reference_date = date.fromisoformat(metadata["reference_date"])
    except (KeyError, TypeError, ValueError) as error:
        raise DatasetValidationError(
            f"{path.name}: metadata.reference_date: expected an ISO 8601 date"
        ) from error
    if expected_reference_date is not None and reference_date != expected_reference_date:
        _fail(
            path.name, "metadata.reference_date", f"expected {expected_reference_date.isoformat()}"
        )
    if metadata.get("promotion_boundaries") != "início e fim inclusivos; exige active=true":
        _fail(path.name, "metadata.promotion_boundaries", "promotion validity rule is inconsistent")

    scenarios = manifest.get("scenarios")
    if not isinstance(scenarios, list):
        _fail(path.name, "scenarios", "expected a list of scenario records")
    scenario_by_id: dict[str, dict[str, Any]] = {}
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            _fail(path.name, "scenarios", "each scenario must be an object")
        scenario_id = scenario.get("scenario_id")
        if not isinstance(scenario_id, str) or scenario_id in scenario_by_id:
            _fail(path.name, str(scenario_id), "scenario identifier is missing or duplicated")
        scenario_by_id[scenario_id] = scenario
    missing_scenarios = REQUIRED_SCENARIOS - set(scenario_by_id)
    if missing_scenarios:
        _fail(path.name, "scenarios", f"missing scenarios: {', '.join(sorted(missing_scenarios))}")

    products_by_id = {row["product_id"]: row for row in products}
    inventory_by_id = {row["product_id"]: row for row in inventory}
    orders_by_id = {row["order_id"]: row for row in orders}
    promotions_by_id = {row["promotion_id"]: row for row in promotions}

    _validate_reference_manifest(manifest, products_by_id, inventory_by_id, path.name)
    _validate_scenario_facts(
        scenario_by_id,
        products_by_id,
        inventory_by_id,
        orders_by_id,
        promotions_by_id,
        reference_date,
        path.name,
    )
    return reference_date


def _validate_reference_manifest(
    manifest: dict[str, Any],
    products: dict[str, dict[str, str]],
    inventory: dict[str, dict[str, str]],
    filename: str,
) -> None:
    references = manifest.get("reference_products")
    if not isinstance(references, list) or len(references) != len(REFERENCE_PRODUCTS):
        _fail(filename, "reference_products", "expected eight mandatory reference products")
    for index, fixture in enumerate(REFERENCE_PRODUCTS, start=1):
        product_id = f"PRD-{index:04d}"
        product = products.get(product_id)
        if product is None:
            _fail("products.csv", product_id, "mandatory reference product is missing")
        if (
            product["brand"] != fixture["brand"]
            or product["model"] != fixture["model"]
            or product["sku"] != REFERENCE_SKUS[index - 1]
            or int(product["price_cents"]) != fixture["price_cents"]
            or product["active"] != "true"
            or product["category_id"] != f"CAT-{fixture['category']:03d}"
            or int(inventory[product_id]["quantity_available"]) != fixture["quantity"]
        ):
            _fail(
                "products.csv", product_id, "mandatory reference product facts do not match fixture"
            )
        manifest_row = references[index - 1]
        if manifest_row != {
            "active": True,
            "brand": fixture["brand"],
            "model": fixture["model"],
            "price_cents": fixture["price_cents"],
            "product_id": product_id,
            "quantity_available": fixture["quantity"],
            "sku": REFERENCE_SKUS[index - 1],
        }:
            _fail(filename, product_id, "reference product manifest facts do not match CSV data")


def _validate_scenario_facts(
    scenarios: dict[str, dict[str, Any]],
    products: dict[str, dict[str, str]],
    inventory: dict[str, dict[str, str]],
    orders: dict[str, dict[str, str]],
    promotions: dict[str, dict[str, str]],
    reference_date: date,
    manifest_filename: str,
) -> None:
    available = sorted(
        product_id
        for product_id, product in products.items()
        if product["category_id"] == "CAT-001"
        and product["active"] == "true"
        and int(inventory[product_id]["quantity_available"]) > 0
        and int(product["price_cents"]) <= 100000
    )
    _expect(
        manifest_filename,
        "product.available_acoustic_under_1000",
        scenarios["product.available_acoustic_under_1000"].get("expected_product_ids") == available,
        (
            "expected product identifiers do not match active in-stock acoustic guitars "
            "up to 100000 cents"
        ),
    )

    expected_product_scenarios = {
        "product.exact_price_lookup": {"product_id": "PRD-0001", "price_cents": 89900},
        "product.out_of_stock": {
            "product_id": "PRD-0006",
            "active": True,
            "quantity_available": 0,
        },
        "product.inactive": {"product_id": "PRD-0009", "active": False},
    }
    for scenario_id, expected in expected_product_scenarios.items():
        _expect(
            manifest_filename,
            scenario_id,
            scenarios[scenario_id].get("expected") == expected,
            "expected fixture facts are incorrect",
        )

    _expect(
        manifest_filename,
        "product.unknown",
        scenarios["product.unknown"].get("expected_product_id") is None,
        "unknown product must have no expected identifier",
    )
    unknown_query = scenarios["product.unknown"].get("query", "").casefold()
    _expect(
        manifest_filename,
        "product.unknown",
        not any(unknown_query in product["name"].casefold() for product in products.values()),
        "unknown product query unexpectedly matches the catalog",
    )
    ambiguous = sorted(
        product_id
        for product_id, product in products.items()
        if "stratocaster" in product["name"].casefold()
    )
    _expect(
        manifest_filename,
        "product.ambiguous_name",
        scenarios["product.ambiguous_name"].get("expected_product_ids") == ambiguous
        and len(ambiguous) > 1,
        "ambiguous-name fixture does not match the product catalog",
    )
    similar = sorted(
        product_id
        for product_id, product in products.items()
        if product["model"].startswith("N-14")
    )
    _expect(
        manifest_filename,
        "product.similar_model_names",
        scenarios["product.similar_model_names"].get("expected_product_ids") == similar
        and len(similar) > 1,
        "similar-model fixture does not match the product catalog",
    )

    for scenario_id, promotion_id in (
        ("promotion.current", "PROMO-0001"),
        ("promotion.expired", "PROMO-0002"),
        ("promotion.future", "PROMO-0003"),
        ("promotion.disabled", "PROMO-0004"),
    ):
        _expect(
            manifest_filename,
            scenario_id,
            scenarios[scenario_id].get("promotion_id") == promotion_id,
            f"scenario must reference {promotion_id}",
        )
        promotion = promotions[promotion_id]
        valid = promotion["active"] == "true" and date.fromisoformat(
            promotion["starts_at"]
        ) <= reference_date <= date.fromisoformat(promotion["ends_at"])
        _expect(
            manifest_filename,
            scenario_id,
            scenarios[scenario_id].get("expected_active_and_valid") == valid,
            "promotion validity fact does not match the configured reference date",
        )

    order_scenarios = {
        "order.pending_payment": "ORD-0001",
        "order.shipped_tracking": "ORD-0002",
        "order.recent_online_delivery": "ORD-0003",
        "order.online_delivered_over_seven_days_ago": "ORD-0004",
        "order.physical_store": "ORD-0005",
        "order.cancelled": "ORD-0006",
        "order.returned": "ORD-0007",
    }
    factual_keys = (
        "customer_id",
        "status",
        "payment_status",
        "purchase_channel",
        "tracking_code",
        "created_at",
        "delivered_at",
        "estimated_delivery_at",
        "total_cents",
    )
    for scenario_id, order_id in order_scenarios.items():
        _expect(
            manifest_filename,
            scenario_id,
            scenarios[scenario_id].get("order_id") == order_id,
            f"scenario must reference {order_id}",
        )
        order = orders[order_id]
        expected = {key: order[key] for key in factual_keys}
        _expect(
            manifest_filename,
            scenario_id,
            scenarios[scenario_id].get("expected") == expected,
            f"expected facts do not match {order_id}",
        )
    _expect(
        manifest_filename,
        "order.unknown",
        scenarios["order.unknown"].get("expected_order_id") is None
        and scenarios["order.unknown"].get("order_id") not in orders,
        "unknown-order fixture must not identify a generated order",
    )
    different = scenarios["order.different_customers"]
    _expect(
        manifest_filename,
        "order.different_customers",
        different.get("order_ids") == ["ORD-0001", "ORD-0008"],
        "scenario must reference the two known fixture orders",
    )
    expected_customer_ids = [orders["ORD-0001"]["customer_id"], orders["ORD-0008"]["customer_id"]]
    _expect(
        manifest_filename,
        "order.different_customers",
        different.get("expected_customer_ids") == expected_customer_ids
        and expected_customer_ids[0] != expected_customer_ids[1],
        "fixture orders must belong to different customers",
    )
    delayed = (
        orders["ORD-0002"]["status"] == "shipped"
        and bool(orders["ORD-0002"]["estimated_delivery_at"])
        and date.fromisoformat(orders["ORD-0002"]["estimated_delivery_at"]) < reference_date
    )
    _expect(
        manifest_filename,
        "order.delayed_delivery",
        scenarios["order.delayed_delivery"].get("expected_delayed") is delayed and delayed,
        "delayed order must be shipped with an estimate before the reference date",
    )
    _expect(
        manifest_filename,
        "order.recent_online_delivery",
        orders["ORD-0003"]["purchase_channel"] == "online"
        and orders["ORD-0003"]["status"] == "delivered"
        and 0
        <= (reference_date - date.fromisoformat(orders["ORD-0003"]["delivered_at"])).days
        <= 7,
        "recent delivery fixture must be an online delivery within seven days",
    )
    _expect(
        manifest_filename,
        "order.online_delivered_over_seven_days_ago",
        orders["ORD-0004"]["purchase_channel"] == "online"
        and orders["ORD-0004"]["status"] == "delivered"
        and (reference_date - date.fromisoformat(orders["ORD-0004"]["delivered_at"])).days > 7,
        "older delivery fixture must be an online delivery more than seven days ago",
    )


def _validate_products(
    products: list[dict[str, str]],
    categories: dict[str, dict[str, str]],
    reference_date: date,
) -> None:
    for row in products:
        record = row["product_id"]
        if row["category_id"] not in categories:
            _fail("products.csv", record, f"unknown category_id {row['category_id']}")
        _positive_integer("products.csv", record, "price_cents", row["price_cents"])
        if row["active"] not in ("true", "false"):
            _fail("products.csv", record, "active must be true or false")
        created_at = _iso_date("products.csv", record, "created_at", row["created_at"])
        if created_at > reference_date:
            _fail("products.csv", record, "created_at must not be after the reference date")
        if not row["description"].startswith(row["name"]):
            _fail("products.csv", record, "description must identify its synthetic product")


def _validate_categories(categories: list[dict[str, str]]) -> None:
    for number, expected_name in enumerate(CATEGORY_NAMES, start=1):
        category_id = f"CAT-{number:03d}"
        category = next(
            (row for row in categories if row["category_id"] == category_id),
            None,
        )
        if category is None or category["name"] != expected_name:
            _fail(
                "categories.csv",
                category_id,
                f"category name must be {expected_name}",
            )


def _validate_inventory(
    inventory: list[dict[str, str]],
    product_by_id: dict[str, dict[str, str]],
    reference_date: date,
) -> None:
    inventory_ids = {row["product_id"] for row in inventory}
    product_ids = set(product_by_id)
    if inventory_ids != product_ids:
        _fail("inventory.csv", "file", "inventory must contain exactly one row per product")
    zero_count = 0
    low_count = 0
    sufficient_count = 0
    for row in inventory:
        record = row["product_id"]
        quantity = _nonnegative_integer(
            "inventory.csv", record, "quantity_available", row["quantity_available"]
        )
        updated = _iso_date("inventory.csv", record, "updated_at", row["updated_at"])
        if updated > reference_date:
            _fail("inventory.csv", record, "updated_at must not be after the reference date")
        zero_count += quantity == 0
        low_count += 0 < quantity <= 2
        sufficient_count += quantity >= 3
    if not zero_count or not low_count or not sufficient_count:
        _fail("inventory.csv", "file", "must include zero, low, and sufficient stock examples")


def _validate_customers(customers: list[dict[str, str]], reference_date: date) -> None:
    for row in customers:
        record = row["customer_id"]
        for field in ("name", "email", "city"):
            if not row[field].strip():
                _fail("customers.csv", record, f"{field} must not be empty")
        if not row["email"].endswith(RESERVED_EMAIL_SUFFIXES):
            _fail("customers.csv", record, "email must use a reserved example domain")
        if row["state"] != "MS":
            _fail("customers.csv", record, "synthetic customer state must be MS")
        created = _iso_date("customers.csv", record, "created_at", row["created_at"])
        if created > reference_date:
            _fail("customers.csv", record, "created_at must not be after the reference date")


def _validate_orders(
    orders: list[dict[str, str]],
    customers: dict[str, dict[str, str]],
    reference_date: date,
) -> None:
    allowed_payment = {
        "pending_payment": {"pending"},
        "confirmed": {"paid"},
        "processing": {"paid"},
        "shipped": {"paid"},
        "delivered": {"paid"},
        "cancelled": {"failed"},
        "returned": {"refunded"},
    }
    status_counts: Counter[str] = Counter()
    for row in orders:
        record = row["order_id"]
        status = row["status"]
        if row["customer_id"] not in customers:
            _fail("orders.csv", record, f"unknown customer_id {row['customer_id']}")
        if status not in ORDER_STATUSES:
            _fail("orders.csv", record, f"unsupported status {status}")
        status_counts[status] += 1
        if row["payment_status"] not in PAYMENT_STATUSES:
            _fail("orders.csv", record, f"unsupported payment_status {row['payment_status']}")
        if row["payment_status"] not in allowed_payment[status]:
            _fail("orders.csv", record, "order status and payment status are incompatible")
        if row["payment_method"] not in PAYMENT_METHODS:
            _fail("orders.csv", record, f"unsupported payment_method {row['payment_method']}")
        if row["purchase_channel"] not in PURCHASE_CHANNELS:
            _fail("orders.csv", record, f"unsupported purchase_channel {row['purchase_channel']}")
        if row["payment_method"] == "cash" and row["purchase_channel"] != "physical_store":
            _fail("orders.csv", record, "cash payment is only available for physical-store orders")

        dates: dict[str, date | None] = {}
        for field in (
            "created_at",
            "paid_at",
            "shipped_at",
            "delivered_at",
            "estimated_delivery_at",
        ):
            parsed_date = _iso_date("orders.csv", record, field, row[field]) if row[field] else None
            dates[field] = parsed_date
            if (
                field != "estimated_delivery_at"
                and parsed_date is not None
                and parsed_date > reference_date
            ):
                _fail("orders.csv", record, f"{field} must not be after the reference date")

        created = dates["created_at"]
        if created is None:
            _fail("orders.csv", record, "created_at is required")
        paid = dates["paid_at"]
        shipped = dates["shipped_at"]
        delivered = dates["delivered_at"]
        estimated = dates["estimated_delivery_at"]
        if paid and paid < created:
            _fail("orders.csv", record, "paid_at must not precede created_at")
        if shipped and (not paid or shipped < paid):
            _fail("orders.csv", record, "shipped_at must follow a recorded payment")
        if delivered and delivered < (shipped or paid or created):
            _fail("orders.csv", record, "delivered_at must follow the prior order event")
        if estimated and estimated < created:
            _fail("orders.csv", record, "estimated_delivery_at must not precede created_at")

        if status == "pending_payment" and any((paid, shipped, delivered)):
            _fail(
                "orders.csv",
                record,
                "pending payment cannot have paid, shipped, or delivered dates",
            )
        if status in ("confirmed", "processing") and (not paid or shipped or delivered):
            _fail(
                "orders.csv", record, "confirmed/processing orders require payment and no shipment"
            )
        if status == "shipped" and (
            row["purchase_channel"] != "online"
            or not paid
            or not shipped
            or delivered
            or not estimated
            or not row["tracking_code"].startswith("SYNTH-TRACK-")
        ):
            _fail(
                "orders.csv",
                record,
                "shipped online order requires dates, estimate, and synthetic tracking",
            )
        if status == "delivered":
            if not paid or not delivered:
                _fail("orders.csv", record, "delivered order requires payment and delivered_at")
            if row["purchase_channel"] == "online" and (
                not shipped or not row["tracking_code"].startswith("SYNTH-TRACK-")
            ):
                _fail(
                    "orders.csv",
                    record,
                    "online delivered order requires shipment and synthetic tracking",
                )
            if row["purchase_channel"] == "physical_store" and (shipped or row["tracking_code"]):
                _fail(
                    "orders.csv",
                    record,
                    "physical-store delivery must not have shipping or tracking",
                )
        if status == "cancelled" and any((paid, shipped, delivered, row["tracking_code"])):
            _fail(
                "orders.csv",
                record,
                "cancelled fixture orders must have failed payment and no shipment",
            )
        if status == "returned" and (
            row["purchase_channel"] != "online"
            or not paid
            or not shipped
            or not delivered
            or not row["tracking_code"].startswith("SYNTH-TRACK-")
        ):
            _fail(
                "orders.csv",
                record,
                "returned online order requires payment, shipment, delivery, and tracking",
            )

        for field in ("subtotal_cents", "discount_cents", "shipping_cents", "total_cents"):
            _nonnegative_integer("orders.csv", record, field, row[field])
    if not ORDER_STATUSES.issubset(status_counts):
        _fail("orders.csv", "file", "every supported order status must be represented")


def _validate_order_items(
    items: list[dict[str, str]],
    orders: dict[str, dict[str, str]],
    products: dict[str, dict[str, str]],
    order_rows: list[dict[str, str]],
) -> None:
    item_counts: Counter[str] = Counter()
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for row in items:
        record = row["order_item_id"]
        order_id = row["order_id"]
        if order_id not in orders:
            _fail("order_items.csv", record, f"unknown order_id {order_id}")
        if row["product_id"] not in products:
            _fail("order_items.csv", record, f"unknown product_id {row['product_id']}")
        quantity = _positive_integer("order_items.csv", record, "quantity", row["quantity"])
        unit_price = _nonnegative_integer(
            "order_items.csv", record, "unit_price_cents", row["unit_price_cents"]
        )
        discount = _nonnegative_integer(
            "order_items.csv", record, "discount_cents", row["discount_cents"]
        )
        total = _nonnegative_integer("order_items.csv", record, "total_cents", row["total_cents"])
        gross = quantity * unit_price
        if discount > gross or total != gross - discount:
            _fail(
                "order_items.csv",
                record,
                "line total must equal quantity * unit_price minus line discount",
            )
        item_counts[order_id] += 1
        aggregate = totals[order_id]
        aggregate[0] += gross
        aggregate[1] += discount
        aggregate[2] += total

    for order in order_rows:
        order_id = order["order_id"]
        if item_counts[order_id] == 0:
            _fail("orders.csv", order_id, "every order must contain at least one item")
        gross, discount, item_total = totals[order_id]
        if gross != int(order["subtotal_cents"]):
            _fail(
                "orders.csv",
                order_id,
                "subtotal_cents must equal the gross total of its order items",
            )
        if discount != int(order["discount_cents"]):
            _fail(
                "orders.csv", order_id, "discount_cents must equal the sum of line-level discounts"
            )
        if int(order["total_cents"]) != item_total + int(order["shipping_cents"]):
            _fail("orders.csv", order_id, "total_cents must equal item totals plus shipping")


def _validate_promotions(
    promotions: list[dict[str, str]],
    products: dict[str, dict[str, str]],
    reference_date: date,
) -> None:
    active_by_product: dict[str, list[tuple[date, date, str]]] = defaultdict(list)
    reference_ids = {f"PRD-{number:04d}" for number in range(1, 9)}
    for row in promotions:
        record = row["promotion_id"]
        if row["product_id"] not in products:
            _fail("promotions.csv", record, f"unknown product_id {row['product_id']}")
        percentage = _positive_integer(
            "promotions.csv", record, "discount_percentage", row["discount_percentage"]
        )
        if percentage >= 100:
            _fail("promotions.csv", record, "discount_percentage must be less than 100")
        starts = _iso_date("promotions.csv", record, "starts_at", row["starts_at"])
        ends = _iso_date("promotions.csv", record, "ends_at", row["ends_at"])
        if starts > ends:
            _fail("promotions.csv", record, "starts_at must be on or before ends_at")
        if row["active"] not in ("true", "false"):
            _fail("promotions.csv", record, "active must be true or false")
        if row["active"] == "true":
            active_by_product[row["product_id"]].append((starts, ends, record))
            if row["product_id"] in reference_ids and starts <= reference_date <= ends:
                _fail(
                    "promotions.csv",
                    record,
                    "mandatory reference products must have no effective promotion",
                )

    for product_id, intervals in active_by_product.items():
        intervals.sort()
        for previous, current in zip(intervals, intervals[1:], strict=False):
            if current[0] <= previous[1]:
                _fail(
                    "promotions.csv",
                    current[2],
                    f"active promotion overlaps {previous[2]} for product {product_id}",
                )


def _validate_store(row: dict[str, str]) -> None:
    expected = {
        "store_id": "STORE-001",
        "name": "Empório da Música",
        "city": "Campo Grande",
        "state": "MS",
        "postal_code": "00000-000",
        "timezone": "America/Campo_Grande",
    }
    for field, value in expected.items():
        if row[field] != value:
            _fail(
                "store.csv", row["store_id"], f"{field} must equal the documented fictional value"
            )
    if not row["address"].startswith("Endereço fictício:"):
        _fail("store.csv", row["store_id"], "store address must be explicitly fictional")
    if not row["email"].endswith("@emporiodamusica.example.com"):
        _fail(
            "store.csv", row["store_id"], "store contact must use the reserved example.com domain"
        )


def _validate_policy_pdf(path: Path, store: dict[str, str], reference_date: date) -> None:
    if not path.is_file():
        _fail(path.name, "file", "required synthetic policy PDF is missing")
    try:
        with pymupdf.open(path) as document:
            page_count = document.page_count
            text = "\n".join(page.get_text() for page in document)
    except (pymupdf.FileDataError, OSError) as error:
        raise DatasetValidationError(
            f"{path.name}: file: invalid or unreadable PDF ({error})"
        ) from error
    if not 8 <= page_count <= 12:
        _fail(path.name, "document", f"expected 8-12 pages, found {page_count}")
    normalized = " ".join(text.split())
    required_text = (
        "DOCUMENTO FICTÍCIO",
        "Empório da Música",
        reference_date.isoformat(),
        store["city"],
        store["state"],
        store["timezone"],
        store["address"],
        store["email"],
    )
    for expected in required_text:
        if expected not in normalized:
            _fail(path.name, "document", f"policy text is missing store/reference value {expected}")
    for section in REQUIRED_POLICY_SECTIONS:
        if section not in normalized:
            _fail(path.name, "document", f"policy text is missing required section {section}")
    for policy_phrase in (
        "sete dias corridos",
        "verificação jurídica",
        "atendimento humano",
        "não limita outros direitos",
        "09:00 às 18:00",
        "09:00 às 13:00",
    ):
        if policy_phrase not in normalized:
            _fail(path.name, "document", f"policy text is missing required rule {policy_phrase}")


def _iso_date(filename: str, record: str, field: str, value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise DatasetValidationError(
            f"{filename}: {record}: {field} must be an ISO 8601 date"
        ) from error
    if parsed.isoformat() != value:
        _fail(filename, record, f"{field} must use canonical YYYY-MM-DD format")
    return parsed


def _nonnegative_integer(filename: str, record: str, field: str, value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as error:
        raise DatasetValidationError(f"{filename}: {record}: {field} must be an integer") from error
    if parsed < 0:
        _fail(filename, record, f"{field} must not be negative")
    return parsed


def _positive_integer(filename: str, record: str, field: str, value: str) -> int:
    parsed = _nonnegative_integer(filename, record, field, value)
    if parsed <= 0:
        _fail(filename, record, f"{field} must be a positive integer")
    return parsed


def _expect(filename: str, record: str, condition: bool, rule: str) -> None:
    if not condition:
        _fail(filename, record, rule)


def _fail(filename: str, record: str, rule: str) -> NoReturn:
    raise DatasetValidationError(f"{filename}: {record}: {rule}")
