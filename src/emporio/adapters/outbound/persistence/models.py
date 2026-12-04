"""SQLAlchemy schema for the eight operational CSV datasets."""

from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Declarative metadata root."""


class CategoryModel(Base):
    __tablename__ = "categories"
    category_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    products: Mapped[list["ProductModel"]] = relationship(back_populates="category")


class ProductModel(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price_cents >= 0", name="ck_products_price_nonnegative"),
        CheckConstraint("active IN (0, 1)", name="ck_products_active_boolean"),
        Index("ix_products_category_id", "category_id"),
        Index("ix_products_active", "active"),
        Index("ix_products_brand_model", "brand", "model"),
        Index("ix_products_price_cents", "price_cents"),
    )
    product_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    sku: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.category_id"), nullable=False)
    brand: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[date] = mapped_column(Date, nullable=False)
    category: Mapped["CategoryModel"] = relationship(back_populates="products")
    inventory: Mapped["InventoryModel | None"] = relationship(
        back_populates="product", uselist=False
    )
    promotions: Mapped[list["PromotionModel"]] = relationship(back_populates="product")
    order_items: Mapped[list["OrderItemModel"]] = relationship(back_populates="product")


class InventoryModel(Base):
    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint("quantity_available >= 0", name="ck_inventory_quantity_nonnegative"),
    )
    product_id: Mapped[str] = mapped_column(ForeignKey("products.product_id"), primary_key=True)
    quantity_available: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[date] = mapped_column(Date, nullable=False)
    product: Mapped["ProductModel"] = relationship(back_populates="inventory")


class CustomerModel(Base):
    __tablename__ = "customers"
    customer_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(String(2), nullable=False)
    created_at: Mapped[date] = mapped_column(Date, nullable=False)
    orders: Mapped[list["OrderModel"]] = relationship(back_populates="customer")


class OrderModel(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending_payment','confirmed','processing','shipped','delivered',"
            "'cancelled','returned')",
            name="ck_orders_status",
        ),
        CheckConstraint(
            "payment_status IN ('pending','paid','failed','refunded')",
            name="ck_orders_payment_status",
        ),
        CheckConstraint(
            "purchase_channel IN ('online','physical_store')",
            name="ck_orders_purchase_channel",
        ),
        CheckConstraint(
            "subtotal_cents >= 0 AND discount_cents >= 0 AND "
            "shipping_cents >= 0 AND total_cents >= 0",
            name="ck_orders_money_nonnegative",
        ),
        CheckConstraint(
            "discount_cents <= subtotal_cents", name="ck_orders_discount_within_subtotal"
        ),
        CheckConstraint(
            "total_cents = subtotal_cents - discount_cents + shipping_cents",
            name="ck_orders_total_reconciles",
        ),
        Index("ix_orders_customer_created", "customer_id", "created_at", "order_id"),
        Index("ix_orders_status", "status"),
    )
    order_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    payment_status: Mapped[str] = mapped_column(String(32), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False)
    purchase_channel: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[date] = mapped_column(Date, nullable=False)
    paid_at: Mapped[date | None] = mapped_column(Date)
    shipped_at: Mapped[date | None] = mapped_column(Date)
    delivered_at: Mapped[date | None] = mapped_column(Date)
    estimated_delivery_at: Mapped[date | None] = mapped_column(Date)
    tracking_code: Mapped[str | None] = mapped_column(String(80))
    subtotal_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    shipping_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    total_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    customer: Mapped["CustomerModel"] = relationship(back_populates="orders")
    items: Mapped[list["OrderItemModel"]] = relationship(
        back_populates="order", order_by="OrderItemModel.order_item_id"
    )


class OrderItemModel(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_items_quantity_positive"),
        CheckConstraint(
            "unit_price_cents >= 0 AND discount_cents >= 0 AND total_cents >= 0",
            name="ck_order_items_money_nonnegative",
        ),
        CheckConstraint(
            "total_cents = quantity * unit_price_cents - discount_cents",
            name="ck_order_items_total_reconciles",
        ),
        Index("ix_order_items_order_id", "order_id"),
    )
    order_item_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.order_id"), nullable=False)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.product_id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    total_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    order: Mapped["OrderModel"] = relationship(back_populates="items")
    product: Mapped["ProductModel"] = relationship(back_populates="order_items")


class PromotionModel(Base):
    __tablename__ = "promotions"
    __table_args__ = (
        CheckConstraint(
            "discount_percentage > 0 AND discount_percentage < 100",
            name="ck_promotions_discount_range",
        ),
        CheckConstraint("active IN (0, 1)", name="ck_promotions_active_boolean"),
        CheckConstraint("ends_at >= starts_at", name="ck_promotions_validity_order"),
        Index("ix_promotions_product_dates", "product_id", "starts_at", "ends_at"),
    )
    promotion_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.product_id"), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    discount_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    starts_at: Mapped[date] = mapped_column(Date, nullable=False)
    ends_at: Mapped[date] = mapped_column(Date, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    product: Mapped["ProductModel"] = relationship(back_populates="promotions")


class StoreModel(Base):
    __tablename__ = "store"
    store_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    address: Mapped[str] = mapped_column(String(240), nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(String(2), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(16), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
