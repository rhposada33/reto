"""Validated CSV-to-SQLite import with staged atomic replacement."""

import csv
import logging
import os
import uuid
from datetime import date
from pathlib import Path

from scripts.dataset_validator import EXPECTED_COUNTS, DatasetValidationError, validate_dataset
from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from emporio.adapters.outbound.persistence.database import (
    DatabaseResources,
    create_database_resources,
    foreign_key_violations,
    integrity_check,
)
from emporio.adapters.outbound.persistence.models import (
    CategoryModel,
    CustomerModel,
    InventoryModel,
    OrderItemModel,
    OrderModel,
    ProductModel,
    PromotionModel,
    StoreModel,
)

LOGGER = logging.getLogger("emporio.persistence.ingestion")
TABLE_MODELS = {
    "categories": CategoryModel,
    "products": ProductModel,
    "inventory": InventoryModel,
    "customers": CustomerModel,
    "orders": OrderModel,
    "order_items": OrderItemModel,
    "promotions": PromotionModel,
    "store": StoreModel,
}
IMPORT_ORDER = (
    "categories",
    "products",
    "inventory",
    "customers",
    "orders",
    "order_items",
    "promotions",
    "store",
)
DATE_COLUMNS = {
    "products": ("created_at",),
    "inventory": ("updated_at",),
    "customers": ("created_at",),
    "orders": ("created_at", "paid_at", "shipped_at", "delivered_at", "estimated_delivery_at"),
    "promotions": ("starts_at", "ends_at"),
}
INTEGER_COLUMNS = {
    "products": ("price_cents",),
    "inventory": ("quantity_available",),
    "orders": ("subtotal_cents", "discount_cents", "shipping_cents", "total_cents"),
    "order_items": ("quantity", "unit_price_cents", "discount_cents", "total_cents"),
}
BOOLEAN_COLUMNS = {
    "products": ("active",),
    "promotions": ("active",),
}
EXPECTED_TABLE_COUNTS = {
    filename.removesuffix(".csv"): count for filename, count in EXPECTED_COUNTS.items()
}


class IngestionError(RuntimeError):
    """Ingestion was rejected or failed without replacing the target database."""


def _parse_row(table: str, raw: dict[str, str]) -> dict[str, object]:
    parsed: dict[str, object] = {}
    for key, value in raw.items():
        if key in DATE_COLUMNS.get(table, ()):
            parsed[key] = date.fromisoformat(value) if value else None
        elif key in INTEGER_COLUMNS.get(table, ()):
            parsed[key] = int(value)
        elif key in BOOLEAN_COLUMNS.get(table, ()):
            parsed[key] = value.lower() == "true"
        elif table == "promotions" and key == "discount_percentage":
            parsed[key] = value
        else:
            parsed[key] = value or None
    return parsed


def _read_rows(directory: Path, table: str) -> list[dict[str, object]]:
    source = directory / f"{table}.csv"
    with source.open(encoding="utf-8-sig", newline="") as csv_file:
        return [_parse_row(table, row) for row in csv.DictReader(csv_file)]


def _insert_data(resources: DatabaseResources, directory: Path) -> dict[str, int]:
    resources.initialize_schema()
    with resources.session_factory.begin() as session:
        for table in IMPORT_ORDER:
            model = TABLE_MODELS[table]
            session.add_all(model(**row) for row in _read_rows(directory, table))
            session.flush()
    with resources.engine.connect() as connection:
        return {
            table: int(connection.scalar(select(func.count()).select_from(model)) or 0)
            for table, model in TABLE_MODELS.items()
        }


def _database_file(database_url: str) -> Path:
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        raise IngestionError("CSV ingestion currently supports SQLite database URLs only")
    if url.database in (None, "", ":memory:"):
        raise IngestionError("Ingestion requires a file-backed SQLite database URL")
    return Path(url.database).expanduser().resolve()


def ingest_dataset(
    input_dir: Path,
    database_url: str,
    *,
    rebuild: bool = False,
) -> dict[str, int]:
    """Validate, load to a staging SQLite file, verify, then publish atomically."""
    input_dir = input_dir.expanduser().resolve()
    try:
        validated_counts = validate_dataset(input_dir)
    except (DatasetValidationError, OSError, ValueError) as error:
        raise IngestionError(f"Dataset validation failed: {error}") from error
    for table, expected in EXPECTED_TABLE_COUNTS.items():
        if validated_counts.get(f"{table}.csv") != expected:
            raise IngestionError(f"Unexpected {table} record count in validated dataset")

    destination = _database_file(database_url)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and not rebuild:
        raise IngestionError(
            f"Database already exists: {destination}; pass --rebuild to replace it safely"
        )

    staging = destination.with_name(
        f"{destination.stem}.{uuid.uuid4().hex}.staging{destination.suffix or '.db'}"
    )
    staging_url = f"sqlite:///{staging.as_posix()}"
    resources = create_database_resources(staging_url)
    try:
        counts = _insert_data(resources, input_dir)
        if counts != EXPECTED_TABLE_COUNTS:
            raise IngestionError(f"Imported record counts do not match expectations: {counts}")
        violations = foreign_key_violations(resources.engine)
        if violations:
            raise IngestionError(f"Database foreign key check failed: {violations[:3]}")
        checks = integrity_check(resources.engine)
        if checks != ["ok"]:
            raise IngestionError(f"SQLite integrity check failed: {checks}")
    except IngestionError as error:
        resources.dispose()
        try:
            staging.unlink(missing_ok=True)
        except OSError:
            LOGGER.exception("Could not remove failed staging database %s", staging)
        raise error
    except Exception as error:
        resources.dispose()
        try:
            staging.unlink(missing_ok=True)
        except OSError:
            LOGGER.exception("Could not remove failed staging database %s", staging)
        # SQLAlchemy exceptions include bound row values; do not expose them in CLI logs.
        raise IngestionError(
            f"Database import failed ({type(error).__name__}); staging data was discarded"
        ) from None
    finally:
        resources.dispose()

    try:
        os.replace(staging, destination)
    except OSError as error:
        staging.unlink(missing_ok=True)
        raise IngestionError(f"Could not publish staged database {destination}: {error}") from error
    LOGGER.info("Imported operational dataset into %s: %s", destination, counts)
    return counts
