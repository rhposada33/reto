"""Deterministic tests for synthetic dataset generation and validation."""

from __future__ import annotations

import csv
import json
import shutil
from datetime import date
from pathlib import Path

import pymupdf
import pytest
from scripts.dataset_validator import DatasetValidationError, validate_dataset
from scripts.synthetic_data import (
    CSV_SCHEMAS,
    REFERENCE_PRODUCTS,
    build_datasets,
    generate_dataset,
    promotion_is_valid,
)

REFERENCE_DATE = date(2026, 12, 1)


@pytest.fixture(scope="session")
def generated_dataset(tmp_path_factory: pytest.TempPathFactory) -> Path:
    output = tmp_path_factory.mktemp("synthetic-base") / "raw"
    generate_dataset(output, seed=42, reference_date=REFERENCE_DATE)
    return output


def test_same_seed_and_reference_date_reproduce_csv_manifest_and_pdf_text(
    tmp_path: Path,
) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    generate_dataset(first, seed=42, reference_date=REFERENCE_DATE)
    generate_dataset(second, seed=42, reference_date=REFERENCE_DATE)

    for filename in (*CSV_SCHEMAS, "evaluation_fixtures.json"):
        assert (first / filename).read_bytes() == (second / filename).read_bytes()
    first_text, first_pages = _extract_pdf(first / "politicas_da_loja.pdf")
    second_text, second_pages = _extract_pdf(second / "politicas_da_loja.pdf")
    assert first_pages == second_pages
    assert first_text == second_text


def test_different_seed_changes_non_reference_data_but_keeps_reference_products() -> None:
    first = build_datasets(seed=42, reference_date=REFERENCE_DATE)
    second = build_datasets(seed=99, reference_date=REFERENCE_DATE)

    assert first["products.csv"][:8] == second["products.csv"][:8]
    assert first["products.csv"][11:] != second["products.csv"][11:]
    assert first["customers.csv"] != second["customers.csv"]


def test_record_counts_and_reference_fixtures_are_exact(generated_dataset: Path) -> None:
    counts = validate_dataset(
        generated_dataset,
        expected_seed=42,
        expected_reference_date=REFERENCE_DATE,
    )
    assert counts == {
        "categories.csv": 12,
        "products.csv": 150,
        "inventory.csv": 150,
        "customers.csv": 100,
        "orders.csv": 300,
        "order_items.csv": 750,
        "promotions.csv": 20,
        "store.csv": 1,
    }

    products = _read_csv(generated_dataset / "products.csv")
    inventory = {row["product_id"]: row for row in _read_csv(generated_dataset / "inventory.csv")}
    for index, reference in enumerate(REFERENCE_PRODUCTS, start=1):
        product = products[index - 1]
        assert product["product_id"] == f"PRD-{index:04d}"
        assert product["sku"]
        assert product["brand"] == reference["brand"]
        assert product["model"] == reference["model"]
        assert int(product["price_cents"]) == reference["price_cents"]
        assert int(inventory[product["product_id"]]["quantity_available"]) == reference["quantity"]


def test_manifest_covers_customer_service_evaluation_scenarios(generated_dataset: Path) -> None:
    manifest = json.loads(
        (generated_dataset / "evaluation_fixtures.json").read_text(encoding="utf-8")
    )
    scenario_ids = {scenario["scenario_id"] for scenario in manifest["scenarios"]}

    assert len(scenario_ids) == 21
    assert manifest["metadata"]["synthetic"] is True
    assert manifest["metadata"]["reference_date"] == REFERENCE_DATE.isoformat()
    assert "product.ambiguous_name" in scenario_ids
    assert "order.online_delivered_over_seven_days_ago" in scenario_ids
    assert "promotion.disabled" in scenario_ids


def test_item_line_totals_and_order_totals_reconcile(generated_dataset: Path) -> None:
    orders = {row["order_id"]: row for row in _read_csv(generated_dataset / "orders.csv")}
    items_by_order: dict[str, list[dict[str, str]]] = {}
    for item in _read_csv(generated_dataset / "order_items.csv"):
        quantity = int(item["quantity"])
        unit_price = int(item["unit_price_cents"])
        discount = int(item["discount_cents"])
        assert int(item["total_cents"]) == quantity * unit_price - discount
        items_by_order.setdefault(item["order_id"], []).append(item)

    for order_id, order in orders.items():
        items = items_by_order[order_id]
        gross = sum(int(item["quantity"]) * int(item["unit_price_cents"]) for item in items)
        discounts = sum(int(item["discount_cents"]) for item in items)
        line_totals = sum(int(item["total_cents"]) for item in items)
        assert int(order["subtotal_cents"]) == gross
        assert int(order["discount_cents"]) == discounts
        assert int(order["total_cents"]) == line_totals + int(order["shipping_cents"])


def test_promotion_validity_uses_inclusive_boundaries(generated_dataset: Path) -> None:
    promotions = {
        row["promotion_id"]: row for row in _read_csv(generated_dataset / "promotions.csv")
    }
    current = promotions["PROMO-0001"]

    assert promotion_is_valid(current, date.fromisoformat(current["starts_at"]))
    assert promotion_is_valid(current, date.fromisoformat(current["ends_at"]))
    assert not promotion_is_valid(promotions["PROMO-0002"], REFERENCE_DATE)
    assert not promotion_is_valid(promotions["PROMO-0003"], REFERENCE_DATE)
    assert not promotion_is_valid(promotions["PROMO-0004"], REFERENCE_DATE)


def test_validator_reports_duplicate_identifier_with_file_and_record(
    generated_dataset: Path, tmp_path: Path
) -> None:
    altered = _copy_dataset(generated_dataset, tmp_path)
    path = altered / "products.csv"
    rows = _read_csv(path)
    rows[1]["product_id"] = rows[0]["product_id"]
    _write_csv(path, rows)

    with pytest.raises(
        DatasetValidationError, match=r"products\.csv: PRD-0001: duplicate product_id"
    ):
        validate_dataset(altered)


def test_validator_reports_invalid_foreign_key(generated_dataset: Path, tmp_path: Path) -> None:
    altered = _copy_dataset(generated_dataset, tmp_path)
    path = altered / "order_items.csv"
    rows = _read_csv(path)
    rows[0]["product_id"] = "PRD-UNKNOWN"
    _write_csv(path, rows)

    with pytest.raises(
        DatasetValidationError,
        match=r"order_items\.csv: ITM-00001: unknown product_id PRD-UNKNOWN",
    ):
        validate_dataset(altered)


def test_validator_reports_incorrect_monetary_total(
    generated_dataset: Path, tmp_path: Path
) -> None:
    altered = _copy_dataset(generated_dataset, tmp_path)
    path = altered / "orders.csv"
    rows = _read_csv(path)
    rows[0]["total_cents"] = str(int(rows[0]["total_cents"]) + 1)
    _write_csv(path, rows)
    manifest_path = altered / "evaluation_fixtures.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pending_fixture = next(
        scenario
        for scenario in manifest["scenarios"]
        if scenario["scenario_id"] == "order.pending_payment"
    )
    pending_fixture["expected"]["total_cents"] = rows[0]["total_cents"]
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(
        DatasetValidationError,
        match=r"orders\.csv: ORD-0001: total_cents must equal item totals plus shipping",
    ):
        validate_dataset(altered)


def test_csv_is_utf8_and_contains_brazilian_portuguese(generated_dataset: Path) -> None:
    category_text = (generated_dataset / "categories.csv").read_bytes().decode("utf-8")
    product_text = (generated_dataset / "products.csv").read_bytes().decode("utf-8")

    assert "Violões" in category_text
    assert "Baterias acústicas" in category_text
    assert "não representam cotação de mercado" in product_text


def test_policy_pdf_has_extractable_text_all_sections_and_store_facts(
    generated_dataset: Path,
) -> None:
    text, page_count = _extract_pdf(generated_dataset / "politicas_da_loja.pdf")
    flattened = " ".join(text.split())
    store = _read_csv(generated_dataset / "store.csv")[0]

    assert 8 <= page_count <= 12
    assert "DOCUMENTO FICTÍCIO" in flattened
    assert store["name"] in flattened
    assert store["address"] in flattened
    assert store["timezone"] in flattened
    assert "direito de arrependimento" in flattened
    assert "verificação jurídica" in flattened


def test_generation_refuses_to_overwrite_without_explicit_permission(
    generated_dataset: Path,
) -> None:
    target = generated_dataset / "categories.csv"
    original = target.read_bytes()
    unrelated = generated_dataset / "keep-me.txt"
    unrelated.write_text("unrelated user file\n", encoding="utf-8")
    target.write_text("user data that must be preserved\n", encoding="utf-8")

    with pytest.raises(FileExistsError, match="--overwrite"):
        generate_dataset(generated_dataset, seed=42, reference_date=REFERENCE_DATE)

    assert target.read_text(encoding="utf-8") == "user data that must be preserved\n"
    assert unrelated.read_text(encoding="utf-8") == "unrelated user file\n"

    generate_dataset(
        generated_dataset,
        seed=42,
        reference_date=REFERENCE_DATE,
        overwrite=True,
    )
    assert target.read_bytes() == original
    assert unrelated.read_text(encoding="utf-8") == "unrelated user file\n"


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _copy_dataset(source: Path, tmp_path: Path) -> Path:
    target = tmp_path / "altered"
    shutil.copytree(source, target)
    return target


def _extract_pdf(path: Path) -> tuple[str, int]:
    with pymupdf.open(path) as document:
        return "\n".join(page.get_text() for page in document), document.page_count
