import uuid
from datetime import datetime, date
from decimal import Decimal
from typing import Optional, List
from sqlalchemy import String, Text, Numeric, Integer, Float, Boolean, ForeignKey, Date, DateTime, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base

def generate_uuid():
    return str(uuid.uuid4())

class Business(Base):
    __tablename__ = "businesses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    legal_name: Mapped[str] = mapped_column(String(150), nullable=False)
    trade_name: Mapped[str] = mapped_column(String(150), nullable=False)
    tax_id: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(30), nullable=False)
    email: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    country: Mapped[str] = mapped_column(String(60), default="Venezuela")
    state: Mapped[str] = mapped_column(String(80), default="Zulia")
    municipality: Mapped[str] = mapped_column(String(80), default="Maracaibo")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(30), default="active")
    license_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    limits: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    suspension_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class SystemSettings(Base):
    __tablename__ = "business_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    base_currency: Mapped[str] = mapped_column(String(10), default="USD")
    enabled_currencies: Mapped[Optional[list]] = mapped_column(
        JSON,
        nullable=True,
        default=lambda: ["VES"]
    )
    exchange_rates: Mapped[Optional[dict]] = mapped_column(
        JSON,
        nullable=True,
        default=None
    )
    current_exchange_rate_bs: Mapped[float] = mapped_column(Numeric(12, 4), default=36.50)
    bs_rate_mode: Mapped[str] = mapped_column(String(20), default="MANUAL")
    tax_rate: Mapped[float] = mapped_column(Numeric(5, 2), default=16.00)
    enable_taxes: Mapped[bool] = mapped_column(Boolean, default=True)
    auto_sync_pos: Mapped[bool] = mapped_column(Boolean, default=True)
    enable_pos_module: Mapped[bool] = mapped_column(Boolean, default=False)
    cash_advance_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    cash_advance_allow_usd: Mapped[bool] = mapped_column(Boolean, default=False)
    cash_advance_commission_type: Mapped[str] = mapped_column(String(20), default="percentage")  # none | percentage | fixed
    cash_advance_commission_value: Mapped[float] = mapped_column(Numeric(12, 4), default=0.0)
    cash_advance_require_supervisor: Mapped[bool] = mapped_column(Boolean, default=False)
    currency_symbol: Mapped[str] = mapped_column(String(10), default="Bs.")
    cash_denominations: Mapped[Optional[dict]] = mapped_column(
        JSON,
        nullable=True,
        default=lambda: {
            "USD": [1, 2, 5, 10, 20, 50, 100],
            "VES": [5, 10, 20, 50, 100, 200, 500],
            "COP": [2000, 5000, 10000, 20000, 50000, 100000],
        }
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class XionPayConfig(Base):
    __tablename__ = "xion_pay_config"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    official_exchange_rate: Mapped[float] = mapped_column(Numeric(12, 4), default=37.5000)
    currency: Mapped[str] = mapped_column(String(10), default="USD")
    base_currency: Mapped[str] = mapped_column(String(10), default="VES")
    api_status: Mapped[str] = mapped_column(String(20), default="ONLINE")
    last_synced_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    xion_pay_plan_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    max_branches: Mapped[int] = mapped_column(Integer, default=1)
    max_cash_registers: Mapped[int] = mapped_column(Integer, default=1)
    price_monthly: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    price_semiannual: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    price_annual: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class BusinessSubscription(Base):
    __tablename__ = "business_subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("subscription_plans.id"), nullable=False, index=True)
    billing_cycle: Mapped[str] = mapped_column(String(20), nullable=False)
    extra_cash_registers: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    grace_period_until: Mapped[Optional[datetime]] = mapped_column(DateTime)
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class PaymentReport(Base):
    __tablename__ = "payment_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    subscription_id: Mapped[Optional[str]] = mapped_column(ForeignKey("business_subscriptions.id"), nullable=True, index=True)
    concept: Mapped[Optional[str]] = mapped_column(String(150), default="Pago de Factura")
    payment_method: Mapped[str] = mapped_column(String(50), nullable=False)
    origin_bank: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    dest_bank: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    payer_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    payer_id_or_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    payer_email: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    reference_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    amount_paid: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="VES")
    exchange_rate: Mapped[float] = mapped_column(Numeric(18, 4), default=37.5000)
    amount_base_equivalent: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False)
    receipt_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    rejection_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verified_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    verified_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Branch(Base):
    __tablename__ = "branches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude: Mapped[Optional[float]] = mapped_column(Float)
    phone: Mapped[Optional[str]] = mapped_column(String(30))
    manager_user_id: Mapped[Optional[str]] = mapped_column(String(36))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class CashRegister(Base):
    __tablename__ = "cash_registers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), nullable=False, index=True)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    register_type: Mapped[str] = mapped_column(String(20), default="DESKTOP")  # DESKTOP | MOBILE
    hardware_uuid: Mapped[Optional[str]] = mapped_column(String(150))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    allowed_user_ids: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON list of user IDs
    payment_methods: Mapped[Optional[str]] = mapped_column(Text, nullable=True)   # JSON list of method codes
    device_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    paired_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[Optional[str]] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True, index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(ForeignKey("branches.id", ondelete="SET NULL"), index=True)
    email: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    access_pin: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)  # PIN heredado 4 dígitos (opcional)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(30))
    role: Mapped[str] = mapped_column(String(30), default="CASHIER")
    approval_status: Mapped[str] = mapped_column(String(20), default="PENDING")
    avatar_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    sessions: Mapped[List["UserSession"]] = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    preferences: Mapped[Optional["UserPreference"]] = relationship("UserPreference", back_populates="user", uselist=False, cascade="all, delete-orphan")

class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    business_id: Mapped[Optional[str]] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True, index=True)
    token_jti: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    refresh_token_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    terminal_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    device_info: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped["User"] = relationship("User", back_populates="sessions")
    business: Mapped["Business"] = relationship("Business")

class UserPreference(Base):
    __tablename__ = "user_preferences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    business_id: Mapped[Optional[str]] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True, index=True)
    theme: Mapped[str] = mapped_column(String(20), default="dark")
    language: Mapped[str] = mapped_column(String(10), default="es")
    default_currency: Mapped[str] = mapped_column(String(10), default="USD")
    sound_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    table_rows_per_page: Mapped[int] = mapped_column(Integer, default=25)
    compact_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    notifications: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    pos_quick_keys: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    ui_preferences: Mapped[Optional[dict]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user: Mapped["User"] = relationship("User", back_populates="preferences")
    business: Mapped["Business"] = relationship("Business")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    parent_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    google_taxonomy_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    show_in_catalog: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id: Mapped[Optional[str]] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    category: Mapped[Optional[str]] = mapped_column(String(100), default="General")
    barcode: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    sku: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cost_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False, default=0.0)
    sale_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    wholesale_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False, default=0.0)
    package_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    product_type: Mapped[str] = mapped_column(String(20), nullable=False, default="physical")  # physical | service | virtual
    tax_type: Mapped[str] = mapped_column(String(20), nullable=False, default="none")         # none | vat | islr
    unit_measure: Mapped[str] = mapped_column(String(20), nullable=False, default="UND")      # UND | KG | LT | CAJA | PAQ
    current_stock: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False, default=0.0)
    cached_stock_quantity: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False, default=0.0)
    min_stock_alert: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=5.0)
    image_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    show_in_catalog: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_synced: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class ProductComposition(Base):
    __tablename__ = "product_compositions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    parent_id: Mapped[str] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    child_id: Mapped[str] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    quantity_required: Mapped[float] = mapped_column(Numeric(12, 4), default=1.0)

class BranchInventory(Base):
    __tablename__ = "branch_inventory"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    current_stock: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CatalogConfig(Base):
    __tablename__ = "catalog_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False, default="")
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    whatsapp_number: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    price_display_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="BOTH")  # USD_ONLY | VES_ONLY | BOTH | HIDDEN
    hide_out_of_stock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    min_stock_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    identification_type: Mapped[str] = mapped_column(String(20), default="RIF")
    rif: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    identification_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(100), default="Varios")
    payment_terms: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    payment_terms_days: Mapped[int] = mapped_column(Integer, default=15)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    current_balance_usd: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Purchase(Base):
    __tablename__ = "purchases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id: Mapped[Optional[str]] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True, index=True)
    supplier_name: Mapped[str] = mapped_column(String(255), nullable=False)
    supplier_rif: Mapped[Optional[str]] = mapped_column(String(50), default="J-00000000-0")
    invoice_number: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    total_amount_usd: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    total_amount_bs: Mapped[float] = mapped_column(Numeric(16, 2), nullable=False)
    exchange_rate: Mapped[float] = mapped_column(Numeric(12, 4), default=1.0)
    payment_type: Mapped[str] = mapped_column(String(20), default="cash") # cash, credit
    payment_status: Mapped[str] = mapped_column(String(20), default="paid") # paid, pending, partial
    paid_amount_usd: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    pending_amount_usd: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    credit_days: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_synced: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class PurchaseItem(Base):
    __tablename__ = "purchase_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    purchase_id: Mapped[str] = mapped_column(ForeignKey("purchases.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    product_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    quantity: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    unit_cost_usd: Mapped[Optional[float]] = mapped_column(Numeric(12, 4), nullable=True)
    cost_usd: Mapped[float] = mapped_column(Numeric(12, 4), default=0.0)
    cost_bs: Mapped[float] = mapped_column(Numeric(14, 4), default=0.0)
    total_cost_usd: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)
    total_usd: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    lot_number: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)

class SupplierPayablesLedger(Base):
    __tablename__ = "supplier_payables_ledger"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    supplier_id: Mapped[str] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True)
    purchase_id: Mapped[Optional[str]] = mapped_column(ForeignKey("purchases.id", ondelete="SET NULL"), nullable=True, index=True)
    tx_type: Mapped[str] = mapped_column(String(30), default="CHARGE") # CHARGE, PAYMENT, DISCOUNT
    amount_usd: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    exchange_rate: Mapped[float] = mapped_column(Numeric(12, 4), default=1.0)
    reference: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    product_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    tx_type: Mapped[str] = mapped_column(String(10), nullable=False)
    reason: Mapped[str] = mapped_column(String(50), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    unit_cost_usd: Mapped[float] = mapped_column(Numeric(12, 4), default=0.0)
    total_cost_usd: Mapped[float] = mapped_column(Numeric(12, 4), default=0.0)
    reference_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    terminal_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    is_synced: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

class InventoryShrinkage(Base):
    __tablename__ = "inventory_shrinkage"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    supervisor_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    product_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    product_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    quantity: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    cost_loss_usd: Mapped[float] = mapped_column(Numeric(12, 4), default=0.0)
    reason: Mapped[str] = mapped_column(String(100), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    justification: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(36))
    cash_register_id: Mapped[Optional[str]] = mapped_column(String(36))
    action_type: Mapped[str] = mapped_column(String(60), nullable=False)
    module: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[Optional[dict]] = mapped_column(JSON)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

class PaymentMethod(Base):
    __tablename__ = "payment_methods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)
    business_id: Mapped[Optional[str]] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="VES", nullable=False)
    is_digital: Mapped[bool] = mapped_column(Boolean, default=False)
    applies_igtf: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_reference: Mapped[bool] = mapped_column(Boolean, default=False)
    allow_decimals: Mapped[bool] = mapped_column(Boolean, default=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    image_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class StaffPairing(Base):
    __tablename__ = "staff_pairings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    pairing_code: Mapped[str] = mapped_column(String(10), unique=True, index=True, nullable=False)
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    business_id: Mapped[Optional[str]] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True, index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True)
    branch_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    full_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    role: Mapped[str] = mapped_column(String(20), default="CASHIER")
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class CashRegisterPairing(Base):
    __tablename__ = "cash_register_pairings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    pairing_code: Mapped[str] = mapped_column(String(10), unique=True, index=True, nullable=False)
    cash_register_id: Mapped[Optional[str]] = mapped_column(ForeignKey("cash_registers.id", ondelete="CASCADE"), nullable=True, index=True)
    business_id: Mapped[Optional[str]] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True, index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True)
    branch_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    name: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    hardware_uuid: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    device_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    client_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    device_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    identification_type: Mapped[str] = mapped_column(String(20), default="CI")
    identification_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    credit_limit_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    current_debt: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    last_reminder_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_synced: Mapped[bool] = mapped_column(Boolean, default=False)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ClientReceivablesLedger(Base):
    __tablename__ = "client_receivables_ledger"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    sale_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    tx_type: Mapped[str] = mapped_column(String(20), default="CHARGE") # 'CHARGE', 'PAYMENT', 'DISCOUNT'
    amount_usd: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    exchange_rate: Mapped[float] = mapped_column(Numeric(12, 4), default=1.0)
    reference: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CashSession(Base):
    __tablename__ = "cash_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), nullable=False, index=True)
    cash_register_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    user_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True) # open, closed
    opening_balance_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    opening_balance_bs: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    opening_balance_ves: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    closing_balance_usd: Mapped[Optional[float]] = mapped_column(Numeric(12, 2), nullable=True)
    closing_balance_bs: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)
    closing_balance_ves: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True, default=0.0)
    expected_cash_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    expected_cash_ves: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    cash_count_details: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    total_sales_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    total_sales_bs: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    difference_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    opening_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    closing_time: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Sale(Base):
    __tablename__ = "sales"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), nullable=False, index=True)
    cash_session_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    device_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    cash_register_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    client_id: Mapped[Optional[str]] = mapped_column(ForeignKey("clients.id", ondelete="SET NULL"), nullable=True, index=True)
    client_name: Mapped[str] = mapped_column(String(255), default="Cliente Final")
    invoice_number: Mapped[Optional[str]] = mapped_column(String(60), nullable=True, index=True)
    subtotal_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    tax_amount_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    igtf_amount_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    total_amount_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    total_amount_bs: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    exchange_rate: Mapped[float] = mapped_column(Numeric(12, 4), default=1.0)
    status: Mapped[str] = mapped_column(String(20), default="completed", index=True) # completed, refunded, cancelled
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_synced: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SaleItem(Base):
    __tablename__ = "sale_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    sale_id: Mapped[str] = mapped_column(ForeignKey("sales.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    unit_price_usd: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    tax_rate: Mapped[float] = mapped_column(Numeric(5, 2), default=16.0)
    tax_amount_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    total_price_usd: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)


class SalePayment(Base):
    __tablename__ = "sale_payments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    sale_id: Mapped[str] = mapped_column(ForeignKey("sales.id", ondelete="CASCADE"), nullable=False, index=True)
    payment_method_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    payment_method_label: Mapped[str] = mapped_column(String(100), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD")
    exchange_rate: Mapped[float] = mapped_column(Numeric(12, 4), default=1.0)
    amount_tendered: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    amount_usd: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    change_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    change_currency: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    change_method: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    exchange_rate_snapshot: Mapped[Optional[float]] = mapped_column(Numeric(12, 4), nullable=True)
    bill_serials: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    reference_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DeliveryNote(Base):
    __tablename__ = "delivery_notes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), nullable=False, index=True)
    sale_id: Mapped[Optional[str]] = mapped_column(ForeignKey("sales.id", ondelete="SET NULL"), nullable=True, index=True)
    document_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    client_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    client_name: Mapped[str] = mapped_column(String(255), default="Cliente Final")
    status: Mapped[str] = mapped_column(String(20), default="EMITIDA", index=True) # EMITIDA, ANULADA
    subtotal_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    total_amount_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    total_amount_bs: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0)
    exchange_rate: Mapped[float] = mapped_column(Numeric(12, 4), default=1.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DeliveryNoteItem(Base):
    __tablename__ = "delivery_note_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    delivery_note_id: Mapped[str] = mapped_column(ForeignKey("delivery_notes.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(String(36), nullable=False)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    unit_price_usd: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    total_price_usd: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)


class Return(Base):
    __tablename__ = "returns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    sale_id: Mapped[str] = mapped_column(ForeignKey("sales.id", ondelete="CASCADE"), nullable=False, index=True)
    supervisor_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    refund_amount_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    restock_items: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ReturnItem(Base):
    __tablename__ = "return_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    return_id: Mapped[str] = mapped_column(ForeignKey("returns.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(String(36), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    unit_price_usd: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)


class HeldSale(Base):
    __tablename__ = "held_sales"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    origin_register_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    origin_register_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    cashier_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    client_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    client_identifier: Mapped[str] = mapped_column(String(100), default="")
    client_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    client_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    items_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    total_usd: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    item_count: Mapped[float] = mapped_column(Numeric(12, 3), default=0.0)
    status: Mapped[str] = mapped_column(String(20), default="OPEN", index=True)  # OPEN | CLAIMED | CANCELLED
    claimed_by_register_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    claimed_by_register_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    claimed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class BcvExchangeRate(Base):
    """
    Registro centralizado de tasas oficiales del Banco Central de Venezuela (BCV)
    para USD y EUR con precisión decimal exacta (4 decimales), Fecha Valor y trazabilidad de fuente.
    """
    __tablename__ = "bcv_exchange_rates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    usd_rate: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    eur_rate: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    value_date: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="BCV_SCRAPING")
    is_fallback_cache: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    synced_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class SupervisorAuthCode(Base):
    """
    Credenciales de Supervisor homologadas 1:1 con TRIAK POS (Crockford Base32 + SHA-256/Salt).
    Zero Plaintext: nunca persiste el código en texto plano, solo (code_hash, salt, code_prefix).
    """
    __tablename__ = "supervisor_auth_codes"
    __table_args__ = (
        UniqueConstraint("business_id", "user_id", name="uq_supervisor_auth_biz_user"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    salt: Mapped[str] = mapped_column(String(64), nullable=False)
    code_prefix: Mapped[str] = mapped_column(String(8), nullable=False)
    qr_payload_version: Mapped[str] = mapped_column(String(10), default="v1")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    max_uses: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    times_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class CashAdvance(Base):
    """
    Operación de Tesorería: Avance de Efectivo (Canje de Métodos de Pago).
    NUNCA se registra como venta ni modifica inventario.
    Separa explícitamente el monto canjeado de la comisión (Ingreso por Servicio / Comisión).
    """
    __tablename__ = "cash_advances"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    business_id: Mapped[str] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    cash_session_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    cash_register_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    user_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Cajero")
    supervisor_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    cash_currency: Mapped[str] = mapped_column(String(10), nullable=False)  # USD | VES
    cash_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    cash_amount_usd: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    bill_breakdown_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=False, default=dict)
    commission_type: Mapped[str] = mapped_column(String(20), nullable=False, default="none")  # none | percentage | fixed
    commission_rate: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False, default=0.0)
    commission_amount_cash_currency: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0)
    commission_amount_usd: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0)
    payment_method_id: Mapped[str] = mapped_column(String(64), nullable=False)
    payment_method_label: Mapped[str] = mapped_column(String(120), nullable=False)
    payment_currency: Mapped[str] = mapped_column(String(10), nullable=False, default="VES")
    received_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    received_amount_usd: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    exchange_rate_snapshot: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False, default=36.5)
    reference_code: Mapped[str] = mapped_column(String(100), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)






