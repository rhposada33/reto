"""Build deterministic synthetic store records and a fictional policy document."""

from __future__ import annotations

import csv
import json
import random
import tempfile
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from faker import Faker

from scripts.dataset_validator import validate_dataset
from scripts.policy_document import write_policy_pdf
from scripts.synthetic_data_schema import (
    CATEGORY_NAMES,
    CSV_SCHEMAS,
    REFERENCE_PRODUCTS,
    REFERENCE_SKUS,
)

ADDITIONAL_FIXED_PRODUCTS: dict[int, dict[str, Any]] = {
    9: {
        "brand": "Squier",
        "model": "Affinity Stratocaster",
        "price_cents": 219900,
        "category": 2,
        "active": False,
    },
    10: {
        "brand": "Yamaha",
        "model": "PSR-E473",
        "price_cents": 329900,
        "category": 4,
        "active": True,
    },
    11: {
        "brand": "Giannini",
        "model": "N-14 CE",
        "price_cents": 99900,
        "category": 1,
        "active": True,
    },
}

CATEGORY_DETAILS = (
    "Instrumentos de cordas para estudo, prática e apresentação.",
    "Instrumentos elétricos de cordas para diferentes estilos musicais.",
    "Contrabaixos para estudo, gravação e palco.",
    "Teclados portáteis com recursos para prática musical.",
    "Pianos digitais para estudo e apresentações.",
    "Peças e conjuntos de bateria acústica.",
    "Baterias eletrônicas e módulos de prática.",
    "Instrumentos de sopro e itens relacionados.",
    "Microfones para voz, instrumentos e gravação.",
    "Amplificadores para instrumentos musicais.",
    "Pedais e equipamentos para processamento de sinal.",
    "Acessórios e itens de apoio musical.",
)

BRANDS_BY_CATEGORY = (
    ("Yamaha", "Giannini", "Tagima", "Takamine", "Cort"),
    ("Tagima", "Ibanez", "Squier", "Epiphone", "Cort"),
    ("Tagima", "Yamaha", "Ibanez", "Squier", "Cort"),
    ("Yamaha", "Casio", "Roland", "Korg"),
    ("Yamaha", "Roland", "Casio", "Korg"),
    ("Pearl", "Tama", "Mapex", "Odery"),
    ("Roland", "Yamaha", "Alesis"),
    ("Yamaha", "Jupiter", "Shelter", "Michael"),
    ("Shure", "Sennheiser", "AKG", "Audio-Technica"),
    ("Fender", "Marshall", "Orange", "Meteoro"),
    ("Boss", "MXR", "Electro-Harmonix", "Nux"),
    ("D'Addario", "Ernie Ball", "Planet Waves", "Santo Angelo"),
)

MODEL_PREFIXES = (
    ("AC", "GN", "GD", "VNT"),
    ("TG", "GRX", "RG", "LP"),
    ("TB", "BX", "TRB"),
    ("PSR", "CTK", "GO", "K"),
    ("P", "FP", "CDP", "LP"),
    ("EX", "S", "ST", "M"),
    ("TD", "DD", "STR"),
    ("YAS", "JFL", "CL", "SAX"),
    ("SM", "E", "P", "AT"),
    ("THR", "MG", "CR", "ST"),
    ("DS", "OD", "DD", "CH"),
    ("EX", "CL", "PRO", "SET"),
)

PRICE_RANGES = (
    (29900, 350000),
    (69900, 1200000),
    (79900, 1000000),
    (49900, 500000),
    (180000, 1800000),
    (150000, 2500000),
    (120000, 1400000),
    (59900, 900000),
    (19900, 180000),
    (49900, 1200000),
    (19900, 300000),
    (5000, 150000),
)


def generate_dataset(
    output_dir: Path,
    seed: int,
    reference_date: date,
    overwrite: bool = False,
) -> None:
    """Generate, validate, and safely publish all synthetic data artifacts."""
    output_dir = output_dir.expanduser().resolve()
    artifact_names = (*CSV_SCHEMAS, "evaluation_fixtures.json", "politicas_da_loja.pdf")
    existing = [output_dir / name for name in artifact_names if (output_dir / name).exists()]
    if existing and not overwrite:
        names = ", ".join(path.name for path in existing)
        raise FileExistsError(
            f"Synthetic output already exists in {output_dir}: {names}. "
            "Pass --overwrite to replace these generated artifacts."
        )

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".synthetic-data-", dir=output_dir.parent) as temp_name:
        staging_dir = Path(temp_name)
        datasets = build_datasets(seed=seed, reference_date=reference_date)
        _write_csv_files(staging_dir, datasets)
        _write_manifest(staging_dir, datasets, seed, reference_date)
        write_policy_pdf(
            staging_dir / "politicas_da_loja.pdf", datasets["store.csv"][0], reference_date
        )
        validate_dataset(staging_dir, expected_seed=seed, expected_reference_date=reference_date)

        output_dir.mkdir(parents=True, exist_ok=True)
        for name in artifact_names:
            staged_path = staging_dir / name
            target_path = output_dir / name
            if target_path.exists() and not overwrite:
                raise FileExistsError(
                    f"Refusing to overwrite {target_path}; pass --overwrite to replace it."
                )
            staged_path.replace(target_path)


def build_datasets(seed: int, reference_date: date) -> dict[str, list[dict[str, str]]]:
    """Build every in-memory dataset using only local seeded random generators."""
    randomizer = random.Random(seed)
    faker = Faker("pt_BR")
    faker.seed_instance(seed)

    categories = _build_categories()
    products, inventory = _build_products(randomizer, reference_date)
    customers = _build_customers(randomizer, faker, reference_date)
    orders, order_items = _build_orders(randomizer, products, customers, reference_date)
    promotions = _build_promotions(randomizer, reference_date)
    store = [_build_store()]

    return {
        "categories.csv": categories,
        "products.csv": products,
        "inventory.csv": inventory,
        "customers.csv": customers,
        "orders.csv": orders,
        "order_items.csv": order_items,
        "promotions.csv": promotions,
        "store.csv": store,
    }


def _build_categories() -> list[dict[str, str]]:
    return [
        {
            "category_id": f"CAT-{index:03d}",
            "name": name,
            "description": CATEGORY_DETAILS[index - 1],
        }
        for index, name in enumerate(CATEGORY_NAMES, start=1)
    ]


def _build_products(
    randomizer: random.Random, reference_date: date
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    products: list[dict[str, str]] = []
    inventory: list[dict[str, str]] = []
    tiers = ("linha de entrada", "nível intermediário", "uso profissional")
    features = (
        "acabamento pensado para uso musical",
        "construção fictícia descrita para fins de avaliação",
        "configuração sintética para estudo e apresentação",
    )

    for number in range(1, 151):
        product_id = f"PRD-{number:04d}"
        category_index = (number - 1) % len(CATEGORY_NAMES) + 1
        fixed_reference = number <= len(REFERENCE_PRODUCTS)
        fixed_additional = ADDITIONAL_FIXED_PRODUCTS.get(number)

        if fixed_reference:
            fixture = REFERENCE_PRODUCTS[number - 1]
            brand = str(fixture["brand"])
            model = str(fixture["model"])
            category_index = int(fixture["category"])
            price_cents = int(fixture["price_cents"])
            active = True
            quantity = int(fixture["quantity"])
            created_at = (reference_date - timedelta(days=365 + number)).isoformat()
        elif fixed_additional:
            brand = str(fixed_additional["brand"])
            model = str(fixed_additional["model"])
            category_index = int(fixed_additional["category"])
            price_cents = int(fixed_additional["price_cents"])
            active = bool(fixed_additional["active"])
            quantity = randomizer.randint(0, 18)
            created_at = (reference_date - timedelta(days=number * 3)).isoformat()
        else:
            category_position = category_index - 1
            brand = randomizer.choice(BRANDS_BY_CATEGORY[category_position])
            prefix = randomizer.choice(MODEL_PREFIXES[category_position])
            model = f"{prefix}-{number:03d}"
            lower, upper = PRICE_RANGES[category_position]
            price_cents = randomizer.randrange(lower // 100, upper // 100 + 1) * 100
            active = randomizer.random() >= 0.08
            quantity = randomizer.choice((0, 0, 1, randomizer.randint(2, 28)))
            created_at = (reference_date - timedelta(days=randomizer.randint(1, 900))).isoformat()

        category_id = f"CAT-{category_index:03d}"
        name = f"{brand} {model}"
        tier = tiers[(number - 1) % len(tiers)]
        feature = features[(number - 1) % len(features)]
        description = (
            f"{name}: {tier} da categoria {CATEGORY_NAMES[category_index - 1].lower()}, "
            f"com {feature}. Preço e descrição sintéticos para avaliação técnica; "
            "não representam cotação de mercado."
        )
        sku = (
            REFERENCE_SKUS[number - 1]
            if number <= len(REFERENCE_SKUS)
            else f"EMP-{category_index:02d}-{number:04d}"
        )
        products.append(
            {
                "product_id": product_id,
                "sku": sku,
                "category_id": category_id,
                "brand": brand,
                "model": model,
                "name": name,
                "description": description,
                "price_cents": str(price_cents),
                "active": _boolean(active),
                "created_at": created_at,
            }
        )
        inventory.append(
            {
                "product_id": product_id,
                "quantity_available": str(quantity),
                "updated_at": (reference_date - timedelta(days=1)).isoformat(),
            }
        )

    return products, inventory


def _build_customers(
    randomizer: random.Random, faker: Faker, reference_date: date
) -> list[dict[str, str]]:
    cities = (
        "Campo Grande",
        "Dourados",
        "Três Lagoas",
        "Corumbá",
        "Ponta Porã",
        "Naviraí",
        "Bonito",
        "Nova Andradina",
    )
    return [
        {
            "customer_id": f"CUS-{number:04d}",
            "name": faker.name(),
            "email": f"cliente.{number:04d}@example.com",
            "city": randomizer.choice(cities),
            "state": "MS",
            "created_at": (
                reference_date - timedelta(days=randomizer.randint(15, 1200))
            ).isoformat(),
        }
        for number in range(1, 101)
    ]


def _build_orders(
    randomizer: random.Random,
    products: list[dict[str, str]],
    customers: list[dict[str, str]],
    reference_date: date,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    fixed_statuses = (
        "pending_payment",
        "shipped",
        "delivered",
        "delivered",
        "delivered",
        "cancelled",
        "returned",
        "confirmed",
    )
    generated_statuses = (
        "pending_payment",
        "confirmed",
        "processing",
        "shipped",
        "delivered",
        "cancelled",
        "returned",
    )
    orders: list[dict[str, str]] = []
    order_items: list[dict[str, str]] = []

    for number in range(1, 301):
        order_id = f"ORD-{number:04d}"
        status = (
            fixed_statuses[number - 1]
            if number <= len(fixed_statuses)
            else generated_statuses[(number - 1) % len(generated_statuses)]
        )
        customer = customers[(number - 1) % 95]
        order_date, paid_date, shipped_date, delivered_date, estimated_date, channel = _order_dates(
            number, status, randomizer, reference_date
        )
        payment_status = {
            "pending_payment": "pending",
            "confirmed": "paid",
            "processing": "paid",
            "shipped": "paid",
            "delivered": "paid",
            "cancelled": "failed",
            "returned": "refunded",
        }[status]
        if number == 5:
            payment_method = "cash"
        elif number <= 4:
            payment_method = ("pix", "credit_card", "debit_card", "credit_card")[number - 1]
        elif channel == "physical_store":
            payment_method = randomizer.choice(("pix", "credit_card", "debit_card", "cash"))
        else:
            payment_method = randomizer.choice(("pix", "credit_card", "debit_card"))

        item_count = 2 if number <= 150 else 3
        selected_products = randomizer.sample(products, item_count)
        order_gross = 0
        order_discount = 0
        for product in selected_products:
            quantity = randomizer.randint(1, 3)
            unit_price = int(product["price_cents"])
            unit_price = unit_price * randomizer.randint(95, 105) // 100
            gross_line = quantity * unit_price
            discount_percent = randomizer.choice((0, 0, 3, 5, 8))
            line_discount = gross_line * discount_percent // 100
            line_total = gross_line - line_discount
            order_gross += gross_line
            order_discount += line_discount
            order_items.append(
                {
                    "order_item_id": f"ITM-{len(order_items) + 1:05d}",
                    "order_id": order_id,
                    "product_id": product["product_id"],
                    "quantity": str(quantity),
                    "unit_price_cents": str(unit_price),
                    "discount_cents": str(line_discount),
                    "total_cents": str(line_total),
                }
            )

        shipping = (
            0
            if status == "cancelled" or channel == "physical_store"
            else randomizer.choice((0, 1490, 2490, 3990))
        )
        total = order_gross - order_discount + shipping
        tracking_code = (
            f"SYNTH-TRACK-{order_id}"
            if shipped_date or (status == "delivered" and channel == "online")
            else ""
        )
        orders.append(
            {
                "order_id": order_id,
                "customer_id": customer["customer_id"],
                "status": status,
                "payment_status": payment_status,
                "payment_method": payment_method,
                "purchase_channel": channel,
                "created_at": order_date.isoformat(),
                "paid_at": paid_date.isoformat() if paid_date else "",
                "shipped_at": shipped_date.isoformat() if shipped_date else "",
                "delivered_at": delivered_date.isoformat() if delivered_date else "",
                "estimated_delivery_at": estimated_date.isoformat() if estimated_date else "",
                "tracking_code": tracking_code,
                "subtotal_cents": str(order_gross),
                "discount_cents": str(order_discount),
                "shipping_cents": str(shipping),
                "total_cents": str(total),
            }
        )

    return orders, order_items


def _order_dates(
    number: int, status: str, randomizer: random.Random, reference_date: date
) -> tuple[date, date | None, date | None, date | None, date | None, str]:
    if number == 1:
        return reference_date - timedelta(days=2), None, None, None, None, "online"
    if number == 2:
        created = reference_date - timedelta(days=21)
        return (
            created,
            created,
            created + timedelta(days=2),
            None,
            reference_date - timedelta(days=5),
            "online",
        )
    if number == 3:
        created = reference_date - timedelta(days=4)
        return (
            created,
            created,
            created + timedelta(days=1),
            reference_date - timedelta(days=2),
            reference_date + timedelta(days=1),
            "online",
        )
    if number == 4:
        created = reference_date - timedelta(days=30)
        return (
            created,
            created,
            created + timedelta(days=2),
            reference_date - timedelta(days=20),
            reference_date - timedelta(days=18),
            "online",
        )
    if number == 5:
        created = reference_date - timedelta(days=1)
        return created, created, None, created, None, "physical_store"
    if number == 6:
        return reference_date - timedelta(days=6), None, None, None, None, "online"
    if number == 7:
        created = reference_date - timedelta(days=60)
        return (
            created,
            created,
            created + timedelta(days=2),
            created + timedelta(days=6),
            created + timedelta(days=9),
            "online",
        )
    if number == 8:
        created = reference_date - timedelta(days=1)
        return created, created, None, None, reference_date + timedelta(days=7), "online"

    if status in ("delivered", "returned"):
        created = reference_date - timedelta(days=randomizer.randint(20, 180))
    elif status == "shipped":
        created = reference_date - timedelta(days=randomizer.randint(10, 90))
    elif status in ("confirmed", "processing"):
        created = reference_date - timedelta(days=randomizer.randint(1, 240))
    else:
        created = reference_date - timedelta(days=randomizer.randint(0, 240))

    channel = randomizer.choice(("online", "online", "online", "physical_store"))
    if status in ("processing", "shipped", "returned"):
        channel = "online"

    if status in ("cancelled", "pending_payment"):
        return created, None, None, None, None, channel
    if status in ("confirmed", "processing"):
        paid = created + timedelta(days=randomizer.randint(0, 1))
        estimate = paid + timedelta(days=randomizer.randint(3, 10))
        return created, paid, None, None, estimate, channel
    if status == "shipped":
        paid = created
        shipped = created + timedelta(days=1)
        estimate = shipped + timedelta(days=randomizer.randint(3, 12))
        return created, paid, shipped, None, estimate, "online"
    if status == "delivered" and channel == "physical_store":
        return created, created, None, created, None, channel

    paid = created
    shipped = created + timedelta(days=1)
    delivered = shipped + timedelta(days=randomizer.randint(2, 10))
    estimate = shipped + timedelta(days=randomizer.randint(3, 12))
    return created, paid, shipped, delivered, estimate, "online"


def _build_promotions(randomizer: random.Random, reference_date: date) -> list[dict[str, str]]:
    promotions: list[dict[str, str]] = []
    for number in range(1, 21):
        product_number = 30 + number
        if number == 1:
            starts, ends, active = (
                reference_date - timedelta(days=7),
                reference_date + timedelta(days=7),
                True,
            )
        elif number == 2:
            starts, ends, active = (
                reference_date - timedelta(days=20),
                reference_date - timedelta(days=1),
                True,
            )
        elif number == 3:
            starts, ends, active = (
                reference_date + timedelta(days=1),
                reference_date + timedelta(days=10),
                True,
            )
        elif number == 4:
            starts, ends, active = (
                reference_date - timedelta(days=2),
                reference_date + timedelta(days=5),
                False,
            )
        else:
            starts = reference_date + timedelta(days=randomizer.randint(-60, 45))
            ends = starts + timedelta(days=randomizer.randint(5, 30))
            active = randomizer.random() >= 0.2

        promotions.append(
            {
                "promotion_id": f"PROMO-{number:04d}",
                "product_id": f"PRD-{product_number:04d}",
                "name": f"Oferta sintética {number:02d}",
                "discount_percentage": str(randomizer.choice((5, 10, 15, 20, 25))),
                "starts_at": starts.isoformat(),
                "ends_at": ends.isoformat(),
                "active": _boolean(active),
            }
        )
    return promotions


def _build_store() -> dict[str, str]:
    return {
        "store_id": "STORE-001",
        "name": "Empório da Música",
        "address": "Endereço fictício: Rua dos Acordes Cenográficos, 0, Centro",
        "city": "Campo Grande",
        "state": "MS",
        "postal_code": "00000-000",
        "email": "atendimento@emporiodamusica.example.com",
        "timezone": "America/Campo_Grande",
    }


def _write_csv_files(output_dir: Path, datasets: dict[str, list[dict[str, str]]]) -> None:
    for filename, columns in CSV_SCHEMAS.items():
        with (output_dir / filename).open("w", encoding="utf-8", newline="") as file_handle:
            writer = csv.DictWriter(file_handle, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(datasets[filename])


def _write_manifest(
    output_dir: Path,
    datasets: dict[str, list[dict[str, str]]],
    seed: int,
    reference_date: date,
) -> None:
    products = datasets["products.csv"]
    inventory = {row["product_id"]: row for row in datasets["inventory.csv"]}
    orders = {row["order_id"]: row for row in datasets["orders.csv"]}
    promotions = {row["promotion_id"]: row for row in datasets["promotions.csv"]}
    names = [product for product in products if "stratocaster" in product["name"].casefold()]
    similar_models = [product for product in products if product["model"].startswith("N-14")]
    affordable_acoustic = [
        product["product_id"]
        for product in products
        if product["category_id"] == "CAT-001"
        and product["active"] == "true"
        and int(inventory[product["product_id"]]["quantity_available"]) > 0
        and int(product["price_cents"]) <= 100000
    ]

    def order_facts(order_id: str) -> dict[str, str]:
        order = orders[order_id]
        return {
            key: order[key]
            for key in (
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
        }

    fixture = {
        "metadata": {
            "synthetic": True,
            "purpose": "Metadados de avaliação; não são fonte operacional para o agente.",
            "seed": seed,
            "reference_date": reference_date.isoformat(),
            "currency": "BRL",
            "monetary_unit": "centavos inteiros",
            "promotion_boundaries": "início e fim inclusivos; exige active=true",
        },
        "reference_products": [
            {
                "product_id": product["product_id"],
                "sku": product["sku"],
                "brand": product["brand"],
                "model": product["model"],
                "price_cents": int(product["price_cents"]),
                "quantity_available": int(inventory[product["product_id"]]["quantity_available"]),
                "active": product["active"] == "true",
            }
            for product in products[: len(REFERENCE_PRODUCTS)]
        ],
        "scenarios": [
            {
                "scenario_id": "product.available_acoustic_under_1000",
                "description": "Violões ativos disponíveis por até R$ 1.000,00.",
                "expected_product_ids": affordable_acoustic,
            },
            {
                "scenario_id": "product.exact_price_lookup",
                "query": "Yamaha C40",
                "expected": {"product_id": "PRD-0001", "price_cents": 89900},
            },
            {
                "scenario_id": "product.out_of_stock",
                "query": "Yamaha PSR-E373",
                "expected": {"product_id": "PRD-0006", "active": True, "quantity_available": 0},
            },
            {
                "scenario_id": "product.inactive",
                "query": "Squier Affinity Stratocaster",
                "expected": {"product_id": "PRD-0009", "active": False},
            },
            {
                "scenario_id": "product.unknown",
                "query": "Instrumento inexistente XYZ-000",
                "expected_product_id": None,
            },
            {
                "scenario_id": "product.ambiguous_name",
                "query": "Stratocaster",
                "expected_product_ids": [product["product_id"] for product in names],
            },
            {
                "scenario_id": "product.similar_model_names",
                "query": "Giannini N-14",
                "expected_product_ids": [product["product_id"] for product in similar_models],
            },
            {
                "scenario_id": "promotion.current",
                "promotion_id": "PROMO-0001",
                "expected_active_and_valid": promotion_is_valid(
                    promotions["PROMO-0001"], reference_date
                ),
            },
            {
                "scenario_id": "promotion.expired",
                "promotion_id": "PROMO-0002",
                "expected_active_and_valid": promotion_is_valid(
                    promotions["PROMO-0002"], reference_date
                ),
            },
            {
                "scenario_id": "promotion.future",
                "promotion_id": "PROMO-0003",
                "expected_active_and_valid": promotion_is_valid(
                    promotions["PROMO-0003"], reference_date
                ),
            },
            {
                "scenario_id": "promotion.disabled",
                "promotion_id": "PROMO-0004",
                "expected_active_and_valid": promotion_is_valid(
                    promotions["PROMO-0004"], reference_date
                ),
            },
            {
                "scenario_id": "order.pending_payment",
                "order_id": "ORD-0001",
                "expected": order_facts("ORD-0001"),
            },
            {
                "scenario_id": "order.unknown",
                "order_id": "ORD-9999",
                "expected_order_id": None,
            },
            {
                "scenario_id": "order.different_customers",
                "order_ids": ["ORD-0001", "ORD-0008"],
                "expected_customer_ids": [
                    orders["ORD-0001"]["customer_id"],
                    orders["ORD-0008"]["customer_id"],
                ],
            },
            {
                "scenario_id": "order.shipped_tracking",
                "order_id": "ORD-0002",
                "expected": order_facts("ORD-0002"),
            },
            {
                "scenario_id": "order.delayed_delivery",
                "order_id": "ORD-0002",
                "expected_delayed": (
                    date.fromisoformat(orders["ORD-0002"]["estimated_delivery_at"]) < reference_date
                ),
            },
            {
                "scenario_id": "order.recent_online_delivery",
                "order_id": "ORD-0003",
                "expected": order_facts("ORD-0003"),
            },
            {
                "scenario_id": "order.online_delivered_over_seven_days_ago",
                "order_id": "ORD-0004",
                "expected": order_facts("ORD-0004"),
            },
            {
                "scenario_id": "order.physical_store",
                "order_id": "ORD-0005",
                "expected": order_facts("ORD-0005"),
            },
            {
                "scenario_id": "order.cancelled",
                "order_id": "ORD-0006",
                "expected": order_facts("ORD-0006"),
            },
            {
                "scenario_id": "order.returned",
                "order_id": "ORD-0007",
                "expected": order_facts("ORD-0007"),
            },
        ],
    }
    (output_dir / "evaluation_fixtures.json").write_text(
        json.dumps(fixture, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def promotion_is_valid(promotion: dict[str, str], reference_date: date) -> bool:
    return (
        promotion["active"] == "true"
        and date.fromisoformat(promotion["starts_at"]) <= reference_date
        and reference_date <= date.fromisoformat(promotion["ends_at"])
    )


def _boolean(value: bool) -> str:
    return "true" if value else "false"
