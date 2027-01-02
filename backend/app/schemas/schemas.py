import re
from decimal import Decimal
from pydantic import BaseModel, Field, ConfigDict, field_validator
from typing import Optional, List, Dict, Any
from datetime import datetime, date

SUPPORTED_CURRENCIES = {"USD", "VES", "COP"}
ALLOWED_BS_RATE_MODES = {"MANUAL", "BCV_USD", "BCV_EUR"}
CURRENCY_SYMBOLS: Dict[str, str] = {
    "USD": "$",
    "VES": "Bs.",
    "COP": "COP",
}

DEFAULT_CASH_DENOMINATIONS: Dict[str, List[int]] = {
    "USD": [1, 2, 5, 10, 20, 50, 100],
    "VES": [5, 10, 20, 50, 100, 200, 500],
    "COP": [2000, 5000, 10000, 20000, 50000, 100000],
}

class CashDenominationsSchema(BaseModel):
    USD: List[int] = Field(..., min_length=1, description="Denominaciones enteras positivas en USD")
    VES: List[int] = Field(..., min_length=1, description="Denominaciones enteras positivas en VES")
    COP: Optional[List[int]] = Field(
        default_factory=lambda: [2000, 5000, 10000, 20000, 50000, 100000],
        description="Denominaciones enteras positivas en COP"
    )

    @field_validator("USD", "VES")
    @classmethod
    def validate_denominations(cls, v: List[int]) -> List[int]:
        if not v:
            raise ValueError("Debe haber al menos una denominación por moneda.")
        cleaned: List[int] = []
        seen = set()
        for item in v:
            if isinstance(item, bool) or not isinstance(item, int) or item <= 0:
                raise ValueError("Todas las denominaciones deben ser enteros positivos (> 0).")
            if item in seen:
                raise ValueError(f"Denominación duplicada no permitida: {item}")
            seen.add(item)
            cleaned.append(item)
        return sorted(cleaned)

    @field_validator("COP")
    @classmethod
    def validate_cop_denominations(cls, v: Optional[List[int]]) -> List[int]:
        if v is None:
            return list(DEFAULT_CASH_DENOMINATIONS["COP"])
        if len(v) == 0:
            raise ValueError("Debe haber al menos una denominación para COP.")
        cleaned: List[int] = []
        seen = set()
        for item in v:
            if isinstance(item, bool) or not isinstance(item, int) or item <= 0:
                raise ValueError("Todas las denominaciones deben ser enteros positivos (> 0).")
            if item in seen:
                raise ValueError(f"Denominación duplicada no permitida: {item}")
            seen.add(item)
            cleaned.append(item)
        return sorted(cleaned)

class SystemSettingsUpdate(BaseModel):
    base_currency: Optional[str] = Field("USD", description="Moneda base del negocio: USD | VES | COP")
    enabled_currencies: Optional[List[str]] = Field(default=None, description="Monedas secundarias habilitadas")
    exchange_rates: Optional[Dict[str, float]] = Field(default=None, description="Tasas respecto a 1 unidad de moneda base")
    current_exchange_rate_bs: Optional[float] = Field(default=None, gt=0, description="Tasa en Bs.")
    bs_rate_mode: Optional[str] = Field(default=None, description="Modo de tasa en Bs: MANUAL | BCV_USD | BCV_EUR")
    tax_rate: float = Field(16.0, ge=0)
    enable_taxes: bool = True
    auto_sync_pos: bool = True
    enable_pos_module: Optional[bool] = None
    cash_advance_enabled: Optional[bool] = None
    cash_advance_allow_usd: Optional[bool] = None
    cash_advance_commission_type: Optional[str] = None
    cash_advance_commission_value: Optional[float] = Field(None, ge=0)
    cash_advance_require_supervisor: Optional[bool] = None
    currency_symbol: Optional[str] = None
    cash_denominations: Optional[CashDenominationsSchema] = None

    @field_validator("bs_rate_mode")
    @classmethod
    def validate_bs_rate_mode(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        code = v.strip().upper()
        if code not in ALLOWED_BS_RATE_MODES:
            raise ValueError(f"Modo de tasa Bs inválido '{v}'. Permitidos: MANUAL, BCV_USD, BCV_EUR.")
        return code

    @field_validator("base_currency")
    @classmethod
    def validate_base_curr(cls, v: Optional[str]) -> str:
        code = (v or "USD").strip().upper()
        if code not in SUPPORTED_CURRENCIES:
            raise ValueError(f"Moneda base inválida '{v}'. Permitidas: USD, VES, COP.")
        return code

class SystemSettingsResponse(BaseModel):
    id: str
    business_id: str
    base_currency: str = "USD"
    enabled_currencies: List[str] = Field(default_factory=lambda: ["VES"])
    exchange_rates: Dict[str, float] = Field(
        default_factory=lambda: {"USD": 1.0, "VES": 36.50, "COP": 4200.0}
    )
    current_exchange_rate_bs: float
    bs_rate_mode: str = "MANUAL"
    tax_rate: float
    enable_taxes: bool
    auto_sync_pos: bool
    enable_pos_module: bool = False
    cash_advance_enabled: bool = True
    cash_advance_allow_usd: bool = False
    cash_advance_commission_type: str = "percentage"
    cash_advance_commission_value: float = 0.0
    cash_advance_require_supervisor: bool = False
    currency_symbol: str
    cash_denominations: Dict[str, List[int]] = Field(
        default_factory=lambda: dict(DEFAULT_CASH_DENOMINATIONS)
    )
    updated_at: datetime


class BcvRateResponse(BaseModel):
    usd_rate: Decimal
    eur_rate: Decimal
    value_date: Optional[str] = None
    source: str
    is_fallback_cache: bool = False
    synced_at: datetime

    model_config = ConfigDict(from_attributes=True)

class BranchCreate(BaseModel):
    name: str
    address: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    phone: Optional[str] = None
    manager_user_id: Optional[str] = None
    manager_name: Optional[str] = None

class BranchUpdate(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    phone: Optional[str] = None
    manager_user_id: Optional[str] = None
    manager_name: Optional[str] = None
    is_active: Optional[bool] = None

class BranchResponse(BaseModel):
    id: str
    name: str
    address: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    phone: Optional[str] = None
    manager_user_id: Optional[str] = None
    manager_name: Optional[str] = None
    active_cash_registers_count: int = 0
    is_active: bool
    created_at: datetime

class CashRegisterCreate(BaseModel):
    branch_id: str
    name: str
    register_type: Optional[str] = "DESKTOP"
    hardware_uuid: Optional[str] = None
    allowed_user_ids: List[str] = []
    payment_methods: List[str] = []

class CashRegisterUpdate(BaseModel):
    branch_id: Optional[str] = None
    name: Optional[str] = None
    register_type: Optional[str] = None
    hardware_uuid: Optional[str] = None
    is_active: Optional[bool] = None
    allowed_user_ids: Optional[List[str]] = None
    payment_methods: Optional[List[str]] = None

class CashRegisterResponse(BaseModel):
    id: str
    branch_id: str
    branch_name: Optional[str] = None
    name: str
    register_type: str = "DESKTOP"
    hardware_uuid: Optional[str] = None
    is_active: bool = True
    status: str = "CLOSED"
    current_operator: Optional[str] = None
    today_sales_total: float = 0.0
    allowed_user_ids: List[str] = []
    payment_methods: List[str] = []
    created_at: datetime
    device_paired: Optional[bool] = False
    device_token_preview: Optional[str] = None
    paired_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None

class CashRegisterPairingRequest(BaseModel):
    pairing_code: Optional[str] = None
    hardware_uuid: Optional[str] = None
    device_name: Optional[str] = None
    client_version: Optional[str] = "1.0.0"
    branch_id: Optional[str] = None

class CashRegisterPairingConfirm(BaseModel):
    pairing_code: str
    branch_id: str
    name: Optional[str] = None
    business_id: Optional[str] = None

class PaymentReportCreate(BaseModel):
    order_id: Optional[str] = None
    concept: Optional[str] = "Pago de Factura"
    payment_method: str
    origin_bank: Optional[str] = None
    dest_bank: Optional[str] = None
    payer_name: Optional[str] = None
    payer_id_or_phone: Optional[str] = None
    payer_email: Optional[str] = None
    reference_number: Optional[str] = None
    amount_paid: float
    currency: str = "VES"
    exchange_rate: Optional[float] = 37.5000
    payment_date: date
    receipt_url: Optional[str] = None
    notes: Optional[str] = None

class PaymentReportItemSchema(BaseModel):
    id: str
    business_id: Optional[str] = None
    order_id: Optional[str] = None
    subscription_id: Optional[str] = None
    concept: str
    payment_method: str
    origin_bank: Optional[str] = None
    dest_bank: Optional[str] = None
    payer_name: Optional[str] = None
    payer_id_or_phone: Optional[str] = None
    payer_email: Optional[str] = None
    reference_number: Optional[str] = None
    amount_paid: float
    currency: str
    exchange_rate: float
    amount_base_equivalent: float
    receipt_url: Optional[str] = None
    status: str
    rejection_reason: Optional[str] = None
    notes: Optional[str] = None
    verified_by: Optional[str] = None
    verified_by_user_id: Optional[str] = None
    verified_at: Optional[datetime] = None
    payment_date: date
    created_at: datetime

class PaymentReportVerifySchema(BaseModel):
    verified_by: Optional[str] = "Administrador"
    notes: Optional[str] = None

class PaymentReportRejectSchema(BaseModel):
    rejection_reason: str
    rejected_by: Optional[str] = "Administrador"

class PaymentReportAccepted(BaseModel):
    message: str
    report_id: str
    status: str = "pending"

class TrafficLight(BaseModel):
    status: str
    color: str
    label: str
    description: str

class ResourceUsageItem(BaseModel):
    used: int
    limit: int
    percentage: float

class ResourceUsage(BaseModel):
    branches: ResourceUsageItem
    cash_registers: ResourceUsageItem

class AccountStatusResponse(BaseModel):
    plan_name: str
    billing_cycle: str
    expires_at: datetime
    days_remaining: int
    traffic_light: TrafficLight
    resource_usage: ResourceUsage

class PosPushPayload(BaseModel):
    cash_register_id: str
    pos_session_uuid: str
    turn_data: dict
    sales: List[dict]

class PosPushResponse(BaseModel):
    status: str = "SYNC_SUCCESS"
    synced_sales_count: int
    inventory_updated: bool = True
    server_timestamp: datetime

# Inventory Schemas
class ComboItemSchema(BaseModel):
    product_id: str
    product_name: Optional[str] = None
    quantity: float = Field(..., gt=0)

ALLOWED_UNIT_MEASURES = {"UND", "KG", "LT", "CAJA", "PAQ"}

def normalize_product_type(value: Optional[str]) -> str:
    raw = (value or "physical").strip().lower()
    mapping = {
        "fisico": "physical",
        "físico": "physical",
        "physical": "physical",
        "servicio": "service",
        "service": "service",
        "virtual": "virtual",
        "combo": "virtual",
    }
    if raw not in mapping:
        raise ValueError(f"TipoProducto inválido '{value}'. Valores permitidos: Fisico, Servicio (o physical, service, virtual).")
    return mapping[raw]

def normalize_tax_type(value: Optional[str]) -> str:
    raw = (value or "none").strip().lower()
    mapping = {
        "exento": "none",
        "none": "none",
        "sin impuesto": "none",
        "iva": "vat",
        "vat": "vat",
        "islr": "islr",
    }
    if raw not in mapping:
        raise ValueError(f"RegimenFiscal inválido '{value}'. Valores permitidos: Exento, IVA, ISLR (o none, vat, islr).")
    return mapping[raw]

def normalize_unit_measure(value: Optional[str]) -> str:
    raw = (value or "UND").strip().upper()
    if not raw:
        return "UND"
    if raw not in ALLOWED_UNIT_MEASURES:
        raise ValueError(f"UnidadMedida inválida '{value}'. Valores permitidos: {', '.join(sorted(ALLOWED_UNIT_MEASURES))}.")
    return raw

class ProductCreate(BaseModel):
    sku: str = Field(..., min_length=3, max_length=80)
    name: str = Field(..., min_length=2, max_length=150)
    barcode: Optional[str] = None
    description: Optional[str] = None
    category_id: Optional[str] = None
    category: Optional[str] = "General"
    cost_price: float = Field(0.0, ge=0)
    sale_price: float = Field(..., gt=0)
    wholesale_price: Optional[float] = Field(0.0, ge=0)
    package_quantity: Optional[int] = Field(1, ge=1)
    product_type: Optional[str] = "physical"
    tax_type: Optional[str] = "none"
    unit_measure: Optional[str] = "UND"
    current_stock: Optional[float] = Field(0.0, ge=0)
    min_stock_alert: Optional[float] = Field(5.0, ge=0)
    image_url: Optional[str] = None
    show_in_catalog: Optional[bool] = True
    combo_items: Optional[List[ComboItemSchema]] = []
    branch_id: Optional[str] = None

    @field_validator("sku")
    @classmethod
    def clean_sku(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 3:
            raise ValueError("El SKU debe tener al menos 3 caracteres.")
        return s

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 2:
            raise ValueError("El Nombre debe tener al menos 2 caracteres.")
        return s

    @field_validator("barcode")
    @classmethod
    def clean_barcode(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = str(v).strip()
        return s if s else None

    @field_validator("product_type")
    @classmethod
    def validate_product_type(cls, v: Optional[str]) -> str:
        return normalize_product_type(v)

    @field_validator("tax_type")
    @classmethod
    def validate_tax_type(cls, v: Optional[str]) -> str:
        return normalize_tax_type(v)

    @field_validator("unit_measure")
    @classmethod
    def validate_unit_measure(cls, v: Optional[str]) -> str:
        return normalize_unit_measure(v)

class ProductBulkImportRequest(BaseModel):
    branch_id: Optional[str] = None
    items: List[Dict[str, Any]] = Field(..., min_length=1)

class ProductUpdate(BaseModel):
    sku: Optional[str] = None
    name: Optional[str] = None
    barcode: Optional[str] = None
    description: Optional[str] = None
    category_id: Optional[str] = None
    category: Optional[str] = None
    cost_price: Optional[float] = Field(None, ge=0)
    sale_price: Optional[float] = Field(None, gt=0)
    wholesale_price: Optional[float] = Field(None, ge=0)
    package_quantity: Optional[int] = Field(None, ge=1)
    product_type: Optional[str] = None
    tax_type: Optional[str] = None
    unit_measure: Optional[str] = None
    current_stock: Optional[float] = Field(None, ge=0)
    min_stock_alert: Optional[float] = Field(None, ge=0)
    image_url: Optional[str] = None
    show_in_catalog: Optional[bool] = None
    combo_items: Optional[List[ComboItemSchema]] = None
    branch_id: Optional[str] = None

    @field_validator("product_type")
    @classmethod
    def validate_opt_product_type(cls, v: Optional[str]) -> Optional[str]:
        return normalize_product_type(v) if v is not None else None

    @field_validator("tax_type")
    @classmethod
    def validate_opt_tax_type(cls, v: Optional[str]) -> Optional[str]:
        return normalize_tax_type(v) if v is not None else None

    @field_validator("unit_measure")
    @classmethod
    def validate_opt_unit_measure(cls, v: Optional[str]) -> Optional[str]:
        return normalize_unit_measure(v) if v is not None else None

class StockAdjustmentDTO(BaseModel):
    product_id: str
    new_quantity: Optional[float] = None
    new_stock: Optional[float] = None
    quantity_change: Optional[float] = None
    justification: Optional[str] = ""
    reason: Optional[str] = "MANUAL_ADJUSTMENT"
    notes: Optional[str] = None
    branch_id: Optional[str] = None

class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=2)
    parent_id: Optional[str] = None
    slug: Optional[str] = None
    description: Optional[str] = None
    is_active: bool = True

class CategoryResponse(BaseModel):
    id: str
    name: str
    parent_id: Optional[str] = None
    full_path: Optional[str] = None
    slug: Optional[str] = None
    description: Optional[str] = None
    is_active: bool = True

class ShrinkageCreate(BaseModel):
    product_id: str
    product_name: Optional[str] = None
    branch_id: Optional[str] = "branch-1"
    quantity: float = Field(..., gt=0)
    reason: str = "Dañado/Vencido"
    justification: Optional[str] = ""
    notes: Optional[str] = None

class InventoryTransactionResponse(BaseModel):
    id: str
    business_id: str
    product_id: str
    product_name: Optional[str] = None
    product_sku: Optional[str] = None
    branch_id: Optional[str] = None
    tx_type: str
    reason: str
    quantity: float
    unit_cost_usd: float = 0.0
    total_cost_usd: float = 0.0
    reference_id: Optional[str] = None
    terminal_id: Optional[str] = None
    created_at: datetime

class StockTransferCreate(BaseModel):
    origin_branch_id: str
    destination_branch_id: str
    product_id: str
    quantity: float = Field(..., gt=0)
    notes: Optional[str] = None

# Supplier & Purchase Schemas
class SupplierPayableLedgerItem(BaseModel):
    id: str
    supplier_id: str
    purchase_id: Optional[str] = None
    tx_type: str = "CHARGE"
    amount_usd: float
    exchange_rate: float
    reference: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime

class SupplierCreate(BaseModel):
    name: str
    identification_type: Optional[str] = "RIF"
    identification_number: Optional[str] = None
    rif: Optional[str] = None
    email: Optional[str] = ""
    phone: Optional[str] = ""
    address: Optional[str] = ""
    category: Optional[str] = "Varios"
    payment_terms: Optional[str] = None
    payment_terms_days: Optional[int] = 15
    notes: Optional[str] = None
    is_active: bool = True

class SupplierUpdate(BaseModel):
    name: Optional[str] = None
    identification_type: Optional[str] = None
    identification_number: Optional[str] = None
    rif: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    category: Optional[str] = None
    payment_terms: Optional[str] = None
    payment_terms_days: Optional[int] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None

class PurchaseItemCreate(BaseModel):
    product_id: str
    product_name: Optional[str] = None
    product_sku: Optional[str] = ""
    quantity: float = Field(..., gt=0)
    lot_number: Optional[str] = None
    unit_cost_usd: Optional[float] = None
    cost_usd: Optional[float] = None
    cost_bs: Optional[float] = 0.0
    total_cost_usd: Optional[float] = None
    total_usd: Optional[float] = None

class PurchaseCreate(BaseModel):
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = "Proveedor General"
    supplier_rif: Optional[str] = "J-00000000-0"
    invoice_number: Optional[str] = None
    branch_id: Optional[str] = None
    branch_name: Optional[str] = None
    total_amount_usd: float = Field(..., ge=0)
    total_amount_bs: Optional[float] = 0.0
    exchange_rate: Optional[float] = 1.0
    payment_type: str = "cash"
    paid_amount_usd: Optional[float] = None
    credit_days: Optional[int] = 0
    notes: Optional[str] = None
    items: List[PurchaseItemCreate]

class PurchasePayDTO(BaseModel):
    amount_usd: float = Field(..., gt=0)
    exchange_rate: Optional[float] = 1.0
    notes: Optional[str] = None
    reference: Optional[str] = None

class PaymentMethodCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    code: str = Field(..., min_length=1, max_length=50)
    currency: str = Field(default="VES", max_length=10)
    is_digital: bool = False
    applies_igtf: bool = False
    requires_reference: bool = False
    allow_decimals: bool = True
    is_active: bool = True
    image_url: Optional[str] = None

class PaymentMethodUpdate(BaseModel):
    name: Optional[str] = None
    currency: Optional[str] = None
    is_digital: Optional[bool] = None
    applies_igtf: Optional[bool] = None
    requires_reference: Optional[bool] = None
    allow_decimals: Optional[bool] = None
    is_active: Optional[bool] = None
    image_url: Optional[str] = None

class PaymentMethodResponse(BaseModel):
    id: int
    name: str
    code: str
    currency: str
    is_digital: bool
    applies_igtf: bool
    requires_reference: bool
    allow_decimals: bool
    is_system: bool
    is_active: bool
    image_url: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

# ==========================================
# Xion-Pay External Integration Schemas
# ==========================================

class XionPayConfigResponse(BaseModel):
    official_exchange_rate: float = Field(..., gt=0, description="Tasa oficial de cobro provista por Xion-Pay")
    currency: str = "USD"
    base_currency: str = "VES"
    api_status: str = "ONLINE"
    last_synced_at: datetime
    notes: Optional[str] = "Tasa provista por la pasarela Xion-Pay, independiente de la tasa de cambio del tenant/POS."

class XionPayPlanSchema(BaseModel):
    id: str
    code: str
    name: str
    description: Optional[str] = None
    max_branches: int = 1
    max_cash_registers: int = 1
    price_monthly: float = Field(..., ge=0)
    price_semiannual: float = Field(..., ge=0)
    price_annual: float = Field(..., ge=0)
    is_active: bool = True

class XionPayDestinationAccountSchema(BaseModel):
    id: str
    method: str
    bank_code: Optional[str] = None
    bank_name: Optional[str] = None
    account_holder: str
    tax_id: Optional[str] = None
    phone: Optional[str] = None
    account_number: Optional[str] = None
    email: Optional[str] = None
    binance_id: Optional[str] = None
    label: Optional[str] = None

class XionPaySyncPayload(BaseModel):
    official_exchange_rate: Optional[float] = Field(None, gt=0, description="Nueva tasa oficial de cobro de suscripciones")
    plans: Optional[List[XionPayPlanSchema]] = None
    destination_accounts: Optional[List[XionPayDestinationAccountSchema]] = None

class XionPaySyncResponse(BaseModel):
    status: str = "SYNCED"
    message: str
    synced_at: datetime
    official_exchange_rate: float
    plans_count: int
    accounts_count: int

class XionPayLeadCreate(BaseModel):
    email: str
    commercial_name: Optional[str] = None
    contact_name: Optional[str] = None
    phone: Optional[str] = None
    tax_id: Optional[str] = None
    id_doc_type: Optional[str] = "J"
    plan_code: Optional[str] = "basic"
    trial_days: Optional[int] = 30
    webhook_url: Optional[str] = "https://xion-manager.onrender.com/api/v1/licenses/sync"

    # Nomenclatura en español (alternativa / compatibilidad)
    nombre_contacto: Optional[str] = None
    nombre_comercial: Optional[str] = None
    telefono_contacto: Optional[str] = None
    documento_identidad_tipo: Optional[str] = None
    documento_identidad_numero: Optional[str] = None
    codigo_plan: Optional[str] = None
    dias_prueba: Optional[int] = None
    source: Optional[str] = "xion-manager"

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

class XionPayLeadResponse(BaseModel):
    client_id: Optional[str] = None
    commercial_name: Optional[str] = None
    contact_name: Optional[str] = None
    tax_id: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    status: Optional[str] = "trial"
    trial_days_granted: Optional[int] = 30
    trial_ends_at: Optional[str] = None
    trial_days_remaining: Optional[int] = 30
    license_token: Optional[str] = None
    webhook_secret: Optional[str] = None
    message: Optional[str] = None

    model_config = ConfigDict(extra="ignore")

class XionPayWebhookPayload(BaseModel):
    event: str
    tenant_id: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
    payment_id: Optional[str] = None
    status: Optional[str] = None
    license_token: Optional[str] = None
    rejection_reason: Optional[str] = None
    subscription: Optional[Dict[str, Any]] = None
    timestamp: Optional[str] = None

class XionPayWebhookResponse(BaseModel):
    status: str = "received"
    event: str
    processed: bool = True
    message: str

class GoogleAuthRequest(BaseModel):
    id_token: str = Field(..., description="Google ID Token / Credential provisto por Google Identity Services")

class StandardLoginRequest(BaseModel):
    email: str = Field(..., description="Correo corporativo o de usuario")
    password: str = Field(..., min_length=4, description="Contraseña del usuario")

class RegisterUserRequest(BaseModel):
    full_name: str = Field(..., min_length=2, description="Nombre completo del usuario")
    email: str = Field(..., description="Correo electrónico del usuario")
    password: str = Field(..., min_length=6, description="Contraseña del usuario")
    phone: Optional[str] = None

class CompanyInfoSchema(BaseModel):
    legal_name: str
    trade_name: str
    tax_id: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    country: Optional[str] = "Venezuela"
    state: Optional[str] = "Zulia"
    municipality: Optional[str] = "Maracaibo"
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    @field_validator("tax_id")
    @classmethod
    def validate_tax_id(cls, v: str) -> str:
        clean = v.strip().upper()
        # Acepta Cédula (V-, E-) o RIF (J-, G-) con números
        pattern = r"^[JVEGjveg]-?\d{5,10}(-?\d)?$"
        if not re.match(pattern, clean):
            raise ValueError("El RIF o Cédula debe tener un formato válido (Ej. V-12345678 o J-12345678-9).")
        prefix = clean[0].upper()
        digits = re.sub(r"[^\d]", "", clean)
        if prefix in ("V", "E"):
            return f"{prefix}-{digits}"
        elif len(digits) > 8:
            return f"{prefix}-{digits[:-1]}-{digits[-1]}"
        else:
            return f"{prefix}-{digits}"

class OnboardingCompleteRequest(BaseModel):
    user_id: Optional[str] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None
    primary_company: CompanyInfoSchema
    additional_companies: Optional[List[CompanyInfoSchema]] = []
    currency_symbol: Optional[str] = "Bs."
    base_currency: Optional[str] = "USD"
    enabled_currencies: Optional[List[str]] = None
    exchange_rates: Optional[Dict[str, float]] = None
    current_exchange_rate_bs: Optional[float] = 36.50
    tax_rate: Optional[float] = 16.00
    enable_taxes: Optional[bool] = True
    auto_sync_pos: Optional[bool] = True
    preferences: Optional[Dict[str, Any]] = None
    plan_code: Optional[str] = "TRIAL"
    billing_cycle: Optional[str] = "MONTHLY"

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            clean = v.strip()
            if clean:
                if re.search(r"\d", clean):
                    raise ValueError("El nombre completo solo debe contener letras y espacios.")
                if len(clean) < 2:
                    raise ValueError("El nombre completo debe tener al menos 2 caracteres.")
            return clean
        return v

    @field_validator("current_exchange_rate_bs")
    @classmethod
    def validate_exchange_rate(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and v <= 0:
            raise ValueError("La tasa de cambio oficial debe ser un número positivo mayor a 0.")
        return v

    @field_validator("tax_rate")
    @classmethod
    def validate_tax_rate(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and (v < 0 or v > 100):
            raise ValueError("La tasa IVA debe estar entre 0% y 100%.")
        return v

class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]
    session_id: Optional[str] = None
    is_new_user: Optional[bool] = None
    preferences: Optional[Dict[str, Any]] = None

class UserPreferenceUpdate(BaseModel):
    theme: Optional[str] = Field(None, description="Tema visual: 'dark' | 'light' | 'system'")
    language: Optional[str] = Field(None, description="Código de idioma: 'es' | 'en'")
    default_currency: Optional[str] = Field(None, description="Moneda por defecto: 'USD' | 'VES'")
    sound_enabled: Optional[bool] = Field(None, description="Efectos de sonido activos")
    table_rows_per_page: Optional[int] = Field(None, ge=5, le=100, description="Paginación de tablas")
    compact_mode: Optional[bool] = Field(None, description="Modo compacto de interfaz")
    notifications: Optional[Dict[str, Any]] = Field(None, description="Configuración de notificaciones")
    pos_quick_keys: Optional[Dict[str, Any]] = Field(None, description="Atajos de teclado del POS")
    ui_preferences: Optional[Dict[str, Any]] = Field(None, description="Preferencias UI del usuario")

class UserPreferenceResponse(BaseModel):
    id: str
    user_id: str
    business_id: Optional[str] = None
    theme: str = "dark"
    language: str = "es"
    default_currency: str = "USD"
    sound_enabled: bool = True
    table_rows_per_page: int = 25
    compact_mode: bool = False
    notifications: Dict[str, Any] = Field(default_factory=dict)
    pos_quick_keys: Dict[str, Any] = Field(default_factory=dict)
    ui_preferences: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    model_config = ConfigDict(extra="ignore")

class UserSessionResponse(BaseModel):
    id: str
    user_id: str
    business_id: Optional[str] = None
    token_jti: str
    terminal_id: Optional[str] = None
    device_info: Optional[str] = None
    ip_address: Optional[str] = None
    is_active: bool = True
    expires_at: str
    last_activity_at: Optional[str] = None
    created_at: str
    is_current: bool = False

    model_config = ConfigDict(extra="ignore")

class RoleAccessResponse(BaseModel):
    role: str
    default_module: str
    allowed_modules: List[str] = Field(default_factory=list)
    allowed_actions: Dict[str, List[str]] = Field(default_factory=dict)

    model_config = ConfigDict(extra="ignore")


class UserMeResponse(BaseModel):
    user: Dict[str, Any]
    preferences: Optional[UserPreferenceResponse] = None
    session: Optional[UserSessionResponse] = None
    access: Optional[RoleAccessResponse] = None

    model_config = ConfigDict(extra="ignore")


# ==========================================
# Client & Accounts Receivable (CxC) Schemas
# ==========================================

class ClientCreate(BaseModel):
    name: str = Field(..., min_length=2, description="Nombre o razón social del cliente")
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    identification_type: str = Field(default="CI", description="CI, RIF o Pasaporte")
    identification_number: str = Field(..., min_length=5, description="Cédula, RIF o identificador")
    credit_limit: Optional[float] = Field(default=0.0, ge=0)
    credit_limit_usd: Optional[float] = Field(default=0.0, ge=0)
    is_active: bool = True

    model_config = ConfigDict(extra="ignore")


class ClientUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    identification_type: Optional[str] = None
    identification_number: Optional[str] = None
    credit_limit: Optional[float] = None
    credit_limit_usd: Optional[float] = None
    is_active: Optional[bool] = None

    model_config = ConfigDict(extra="ignore")


class ClientResponse(BaseModel):
    id: str
    business_id: Optional[str] = None
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    identification_type: str = "CI"
    identification_number: str
    credit_limit: float = 0.0
    credit_limit_usd: float = 0.0
    current_debt: float = 0.0
    last_reminder_sent_at: Optional[str] = None
    is_active: bool = True
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    model_config = ConfigDict(extra="ignore")


class ClientReceivablePaymentCreate(BaseModel):
    amount_usd: float = Field(..., gt=0, description="Monto en USD del abono/pago")
    exchange_rate: Optional[float] = Field(default=1.0, gt=0)
    payment_method: Optional[str] = Field(default="CASH_USD")
    reference: Optional[str] = None
    notes: Optional[str] = None

    model_config = ConfigDict(extra="ignore")


class ClientLedgerResponse(BaseModel):
    id: str
    client_id: str
    sale_id: Optional[str] = None
    tx_type: str
    amount_usd: float
    exchange_rate: float = 1.0
    reference: Optional[str] = None
    notes: Optional[str] = None
    created_at: Optional[str] = None

    model_config = ConfigDict(extra="ignore")


# ========================================================
# Sales, Multi-Payment & POS Transactional Schemas
# ========================================================

class SalePaymentCreate(BaseModel):
    payment_method_id: str
    payment_method_label: Optional[str] = None
    currency: Optional[str] = "USD"
    exchange_rate: Optional[float] = 1.0
    amount_tendered: float = Field(..., gt=0)
    amount_usd: float = Field(..., gt=0)
    change_amount: Optional[float] = 0.0
    change_currency: Optional[str] = None
    change_method: Optional[str] = None
    exchange_rate_snapshot: Optional[float] = None
    bill_serials: Optional[List[str]] = None
    reference_code: Optional[str] = None

    model_config = ConfigDict(extra="ignore")


class SaleItemCreate(BaseModel):
    product_id: str
    product_name: Optional[str] = None
    quantity: float = Field(..., gt=0)
    unit_price_usd: float = Field(..., ge=0)
    tax_rate: Optional[float] = 16.0
    tax_amount_usd: Optional[float] = 0.0
    total_price_usd: float = Field(..., ge=0)

    model_config = ConfigDict(extra="ignore")


class SaleCreate(BaseModel):
    client_id: Optional[str] = None
    client_name: Optional[str] = "Cliente Final"
    branch_id: Optional[str] = None
    cash_session_id: Optional[str] = None
    cash_register_id: Optional[str] = None
    device_id: Optional[str] = None
    invoice_number: Optional[str] = None
    subtotal_usd: float = Field(..., ge=0)
    tax_amount_usd: Optional[float] = 0.0
    igtf_amount_usd: Optional[float] = 0.0
    total_amount_usd: float = Field(..., ge=0)
    total_amount_bs: Optional[float] = 0.0
    exchange_rate: Optional[float] = 1.0
    payments: List[SalePaymentCreate] = Field(default_factory=list)
    items: List[SaleItemCreate] = Field(..., min_length=1)

    model_config = ConfigDict(extra="ignore")


class SaleRefundRequest(BaseModel):
    reason: str = Field(..., min_length=3)
    supervisor_id: Optional[str] = None
    restock_items: Optional[bool] = True

    model_config = ConfigDict(extra="ignore")


class CashSessionOpen(BaseModel):
    branch_id: Optional[str] = None
    cash_register_id: Optional[str] = None
    opening_balance_usd: float = Field(default=0.0, ge=0)
    opening_balance_bs: float = Field(default=0.0, ge=0)

    model_config = ConfigDict(extra="ignore")


class CashSessionClose(BaseModel):
    closing_balance_usd: float = Field(..., ge=0)
    closing_balance_bs: float = Field(..., ge=0)
    difference_notes: Optional[str] = None

    model_config = ConfigDict(extra="ignore")


class CashSessionResponse(BaseModel):
    id: str
    business_id: str
    branch_id: str
    cash_register_id: Optional[str] = None
    user_id: Optional[str] = None
    user_email: Optional[str] = None
    status: str
    opening_balance_usd: float
    opening_balance_bs: float
    closing_balance_usd: Optional[float] = None
    closing_balance_bs: Optional[float] = None
    total_sales_usd: float = 0.0
    total_sales_bs: float = 0.0
    difference_notes: Optional[str] = None
    opening_time: Optional[str] = None
    closing_time: Optional[str] = None
    created_at: Optional[str] = None

    model_config = ConfigDict(extra="ignore")


class SaleResponse(BaseModel):
    id: str
    business_id: str
    branch_id: str
    cash_session_id: Optional[str] = None
    device_id: Optional[str] = None
    cash_register_id: Optional[str] = None
    client_id: Optional[str] = None
    client_name: str = "Cliente Final"
    invoice_number: Optional[str] = None
    subtotal_usd: float
    tax_amount_usd: float = 0.0
    igtf_amount_usd: float = 0.0
    total_amount_usd: float
    total_amount_bs: float
    exchange_rate: float
    status: str
    items_count: Optional[int] = 0
    payments: Optional[List[dict]] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    model_config = ConfigDict(extra="ignore")


# ========================================================
# CATÁLOGO WEB PÚBLICO (CONFIGURACIÓN Y VISIBILIDAD)
# ========================================================

RESERVED_CATALOG_SLUGS = {
    "admin", "login", "api", "dashboard", "settings",
    "catalogo", "catalog", "public", "static", "docs",
    "redoc", "health", "webhooks", "auth", "register",
}

ALLOWED_PRICE_DISPLAY_MODES = {
    "USD_ONLY", "VES_ONLY", "COP_ONLY",
    "BASE_ONLY", "BOTH", "ALL", "HIDDEN"
}


class CatalogConfigUpsert(BaseModel):
    branch_id: Optional[str] = None
    slug: str = Field(..., min_length=3, max_length=80)
    is_active: bool = False
    display_name: str = Field(..., min_length=2, max_length=150)
    description: Optional[str] = Field(None, max_length=500)
    whatsapp_number: Optional[str] = Field(None, max_length=30)
    price_display_mode: str = Field("BOTH")
    hide_out_of_stock: bool = False
    min_stock_threshold: int = Field(0, ge=0, le=100000)

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        cleaned = (v or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", cleaned):
            raise ValueError("El slug solo puede contener letras minúsculas, números y guiones (sin espacios ni símbolos).")
        if cleaned in RESERVED_CATALOG_SLUGS:
            raise ValueError(f"El slug '{cleaned}' está reservado por el sistema. Elige otro identificador.")
        return cleaned

    @field_validator("whatsapp_number")
    @classmethod
    def sanitize_whatsapp(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        digits = re.sub(r"\D+", "", str(v))
        if not digits:
            return None
        if len(digits) < 7 or len(digits) > 15:
            raise ValueError("El número de WhatsApp debe tener formato internacional de 7 a 15 dígitos (ej. 584141234567).")
        return digits

    @field_validator("price_display_mode")
    @classmethod
    def validate_price_mode(cls, v: str) -> str:
        mode = (v or "BOTH").strip().upper()
        if mode not in ALLOWED_PRICE_DISPLAY_MODES:
            raise ValueError(f"Modo de precio inválido '{v}'.")
        return mode


class CatalogBulkVisibilityRequest(BaseModel):
    product_ids: List[str] = Field(..., min_length=1)
    show_in_catalog: bool


class CatalogCategoryVisibilityRequest(BaseModel):
    show_in_catalog: bool









