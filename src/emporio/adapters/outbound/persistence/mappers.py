"""Translate ORM records to immutable domain entities."""

from decimal import Decimal

from emporio.adapters.outbound.persistence.models import (
    InventoryModel,
    OrderItemModel,
    OrderModel,
    ProductModel,
    PromotionModel,
    StoreModel,
)
from emporio.domain.entities.models import (
    Inventory,
    Order,
    OrderItem,
    OrderStatus,
    PaymentStatus,
    Product,
    ProductAvailability,
    Promotion,
    Store,
)


def map_product(model: ProductModel) -> Product:
    return Product(
        model.product_id,
        model.sku,
        model.category_id,
        model.brand,
        model.model,
        model.name,
        model.description,
        model.price_cents,
        model.active,
        model.created_at,
    )


def map_inventory(model: InventoryModel) -> Inventory:
    return Inventory(model.product_id, model.quantity_available, model.updated_at)


def map_product_availability(
    product: ProductModel, inventory: InventoryModel | None
) -> ProductAvailability:
    if inventory is None:
        raise ValueError(f"Inventory record missing for product {product.product_id}")
    return ProductAvailability(map_product(product), map_inventory(inventory))


def map_order_item(model: OrderItemModel) -> OrderItem:
    return OrderItem(
        model.order_item_id,
        model.order_id,
        model.product_id,
        model.quantity,
        model.unit_price_cents,
        model.discount_cents,
        model.total_cents,
    )


def map_order(model: OrderModel, *, include_items: bool = True) -> Order:
    return Order(
        order_id=model.order_id,
        customer_id=model.customer_id,
        status=OrderStatus(model.status),
        payment_status=PaymentStatus(model.payment_status),
        payment_method=model.payment_method,
        purchase_channel=model.purchase_channel,
        created_at=model.created_at,
        paid_at=model.paid_at,
        shipped_at=model.shipped_at,
        delivered_at=model.delivered_at,
        estimated_delivery_at=model.estimated_delivery_at,
        tracking_code=model.tracking_code,
        subtotal_cents=model.subtotal_cents,
        discount_cents=model.discount_cents,
        shipping_cents=model.shipping_cents,
        total_cents=model.total_cents,
        items=tuple(map_order_item(item) for item in model.items) if include_items else (),
    )


def map_promotion(model: PromotionModel) -> Promotion:
    return Promotion(
        model.promotion_id,
        model.product_id,
        model.name,
        Decimal(model.discount_percentage),
        model.starts_at,
        model.ends_at,
        model.active,
    )


def map_store(model: StoreModel) -> Store:
    return Store(
        model.store_id,
        model.name,
        model.address,
        model.city,
        model.state,
        model.postal_code,
        model.email,
        model.timezone,
    )
