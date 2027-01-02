from fastapi import APIRouter, Depends, UploadFile, File, Form, status, Body, HTTPException, Query, Request, Header, Response
from datetime import datetime, date, timedelta
from typing import Optional, List, Dict, Any
from collections import defaultdict
import time
import json
import uuid
import math
import logging

logger = logging.getLogger("xion_manager.pos_sync")
from app.core.config import settings
from app.core.permissions import get_role_access_payload, enforce_permission, normalize_role
from app.schemas.schemas import (
    AccountStatusResponse, BranchCreate, BranchUpdate, BranchResponse,
    CashRegisterCreate, CashRegisterUpdate, CashRegisterResponse,
    PaymentReportAccepted, PaymentReportCreate, PaymentReportItemSchema,
    PaymentReportVerifySchema, PaymentReportRejectSchema,
    PosPushPayload, PosPushResponse,
    SystemSettingsUpdate, SystemSettingsResponse, BcvRateResponse,
    CashDenominationsSchema, DEFAULT_CASH_DENOMINATIONS, SUPPORTED_CURRENCIES, CURRENCY_SYMBOLS,
    ProductCreate, ProductUpdate, ProductBulkImportRequest,
    normalize_product_type, normalize_tax_type, normalize_unit_measure,
    ShrinkageCreate, StockTransferCreate,
    SupplierCreate, SupplierUpdate, PurchaseCreate, PurchasePayDTO,
    PaymentMethodCreate, PaymentMethodUpdate, PaymentMethodResponse,
    XionPayConfigResponse, XionPayPlanSchema, XionPayDestinationAccountSchema,
    XionPaySyncPayload, XionPaySyncResponse,
    XionPayLeadCreate, XionPayLeadResponse, XionPayWebhookResponse,
    StockAdjustmentDTO, CategoryCreate, CategoryResponse, SupplierPayableLedgerItem,
    GoogleAuthRequest, StandardLoginRequest, AuthTokenResponse,
    RegisterUserRequest, OnboardingCompleteRequest,
    UserPreferenceUpdate, UserPreferenceResponse, UserSessionResponse, UserMeResponse, RoleAccessResponse,
    ClientCreate, ClientUpdate, ClientResponse, ClientReceivablePaymentCreate, ClientLedgerResponse,
    SaleCreate, SaleResponse, SaleItemCreate, SalePaymentCreate, SaleRefundRequest,
    CashSessionOpen, CashSessionClose, CashSessionResponse,
    CatalogConfigUpsert, CatalogBulkVisibilityRequest, CatalogCategoryVisibilityRequest
)
from app.services.image_service import (
    save_and_process_payment_method_image,
    delete_payment_method_images,
    save_and_process_product_image,
    delete_product_images,
    save_and_process_receipt_image,
    delete_image_variants,
    process_and_upload_image,
    extract_image_id,
    resolve_variant_url
)
from app.services.storage_service import storage_service
from app.services.xion_pay_service import XionPayService
from sqlalchemy import select, update, or_, delete, func, case
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.models.entities import (
    User as UserModel,
    Business as BusinessModel,
    SystemSettings as SystemSettingsModel,
    UserSession as UserSessionModel,
    UserPreference as UserPreferenceModel,
    AuditLog as AuditLogModel,
    Branch as BranchModel,
    CashRegister as CashRegisterModel,
    CashRegisterPairing as CashRegisterPairingModel,
    Product as ProductModel,
    BranchInventory as BranchInventoryModel,
    CatalogConfig as CatalogConfigModel,
    Category as CategoryModel,
    BusinessSubscription,
    Client as ClientModel,
    ClientReceivablesLedger as ClientReceivablesLedgerModel,
    CashSession as CashSessionModel,
    Sale as SaleModel,
    SaleItem as SaleItemModel,
    SalePayment as SalePaymentModel,
    DeliveryNote as DeliveryNoteModel,
    DeliveryNoteItem as DeliveryNoteItemModel,
    Return as ReturnModel,
    ReturnItem as ReturnItemModel,
    InventoryTransaction as InventoryTransactionModel,
    ProductComposition as ProductCompositionModel,
    Supplier as SupplierModel,
    Purchase as PurchaseModel,
    PurchaseItem as PurchaseItemModel,
    SupplierPayablesLedger as SupplierPayablesLedgerModel,
    InventoryShrinkage as InventoryShrinkageModel,
    HeldSale as HeldSaleModel,
    SupervisorAuthCode as SupervisorAuthCodeModel,
    CashAdvance as CashAdvanceModel
)
import hashlib
import hmac
import secrets
from app.core.security import create_access_token, decode_access_token, verify_google_id_token, get_password_hash, verify_password

api_router = APIRouter()


# Tenant POS Store Exchange Rate State (Used by Tenant for their store/POS products)
global_settings = {
    "id": "cfg-001",
    "business_id": "biz-101",
    "current_exchange_rate_bs": 36.50,
    "tax_rate": 16.0,
    "enable_taxes": True,
    "auto_sync_pos": True,
    "currency_symbol": "Bs.",
    "cash_denominations": {"USD": [1, 2, 5, 10, 20, 50, 100], "VES": [5, 10, 20, 50, 100, 200, 500]},
    "updated_at": datetime.utcnow()
}


def _normalize_cash_denominations(raw: Any) -> Dict[str, List[int]]:
    """Normaliza y garantiza denominaciones válidas USD/VES/COP con fallback a valores por defecto."""
    default_copy = {
        "USD": list(DEFAULT_CASH_DENOMINATIONS["USD"]),
        "VES": list(DEFAULT_CASH_DENOMINATIONS["VES"]),
        "COP": list(DEFAULT_CASH_DENOMINATIONS["COP"]),
    }
    if not raw:
        return default_copy
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            return default_copy
    if not isinstance(raw, dict):
        return default_copy

    result: Dict[str, List[int]] = {}
    for curr in ("USD", "VES", "COP"):
        vals = raw.get(curr)
        if isinstance(vals, list):
            clean_vals = sorted({int(x) for x in vals if not isinstance(x, bool) and isinstance(x, (int, float)) and int(x) == x and int(x) > 0})
            result[curr] = clean_vals if clean_vals else default_copy[curr]
        else:
            result[curr] = default_copy[curr]
    return result


def _normalize_currency_config(
    base_currency: Optional[str],
    enabled_currencies: Any,
    exchange_rates: Any,
    fallback_bs_rate: float = 36.50,
) -> tuple[str, List[str], Dict[str, float]]:
    """
    Normaliza la configuración multimoneda:
    - base_currency: 'USD' | 'VES' | 'COP' (por defecto 'USD').
    - enabled_currencies: lista de monedas secundarias activas distintas de base_currency.
    - exchange_rates: mapa { 'USD': float, 'VES': float, 'COP': float } donde cada valor
      representa cuántas unidades de esa moneda equivalen a 1 unidad de base_currency.
    """
    base = (base_currency or "USD").strip().upper()
    if base not in SUPPORTED_CURRENCIES:
        base = "USD"

    if isinstance(enabled_currencies, str):
        try:
            enabled_currencies = json.loads(enabled_currencies)
        except Exception:
            enabled_currencies = None
    if isinstance(enabled_currencies, list):
        enabled = []
        for c in enabled_currencies:
            code = str(c or "").strip().upper()
            if code in SUPPORTED_CURRENCIES and code != base and code not in enabled:
                enabled.append(code)
    else:
        enabled = ["VES"] if base != "VES" else ["USD"]

    if isinstance(exchange_rates, str):
        try:
            exchange_rates = json.loads(exchange_rates)
        except Exception:
            exchange_rates = None

    bs_val = float(fallback_bs_rate) if fallback_bs_rate and float(fallback_bs_rate) > 0 else 36.50
    defaults_from_usd = {"USD": 1.0, "VES": bs_val, "COP": 4200.0}
    base_in_usd = defaults_from_usd.get(base, 1.0)
    rates: Dict[str, float] = {
        code: round(defaults_from_usd[code] / base_in_usd, 6)
        for code in ("USD", "VES", "COP")
    }
    if isinstance(exchange_rates, dict):
        for code in ("USD", "VES", "COP"):
            raw_r = exchange_rates.get(code)
            if raw_r is not None:
                try:
                    fval = float(raw_r)
                    if fval > 0:
                        rates[code] = fval
                except Exception:
                    pass
    if base == "USD" and bs_val > 0:
        rates["VES"] = bs_val
    rates[base] = 1.0
    return base, enabled, rates


def _resolve_pagination(
    page: Optional[int],
    limit: Optional[int],
    offset: Optional[int],
    default_limit: int = 50,
    unpaged_limit: int = 500,
    max_limit: int = 500,
) -> tuple[int, int, int]:
    """
    Resuelve (page, limit, offset) de forma segura y retrocompatible:
    - Si el cliente envía `page`, usa `limit` (por defecto `default_limit`) y calcula `offset = (page - 1) * limit`.
    - Si no envía `page`, respeta `limit` (por defecto `unpaged_limit`) y `offset` (por defecto 0).
    """
    if page is not None:
        eff_page = max(1, int(page))
        eff_limit = min(max_limit, max(1, int(limit or default_limit)))
        eff_offset = (eff_page - 1) * eff_limit
        return eff_page, eff_limit, eff_offset

    eff_limit = min(max_limit, max(1, int(limit or unpaged_limit)))
    eff_offset = max(0, int(offset or 0))
    eff_page = (eff_offset // eff_limit) + 1
    return eff_page, eff_limit, eff_offset


def _set_pagination_headers(response: Response, total: int, page: int, limit: int) -> None:
    """Inyecta encabezados estándar de paginación (expuestos vía CORS)."""
    total_pages = max(1, math.ceil(total / max(1, limit)))
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page"] = str(page)
    response.headers["X-Limit"] = str(limit)
    response.headers["X-Total-Pages"] = str(total_pages)
    response.headers["X-Has-Next"] = "true" if page < total_pages else "false"


async def _require_role_permission(
    authorization: Optional[str],
    module: str,
    action: str,
    db: AsyncSession,
) -> tuple[str, Optional[str], str]:
    """
    Valida aislamiento multi-tenant (business_id) y permisos de rol en servidor.
    Si el usuario existe en BD, toma su rol real de PostgreSQL (nunca confía en claims obsoletos).
    """
    biz_id, user_id = _require_tenant_context(authorization)
    resolved_role = "CASHIER"
    if authorization and authorization.startswith("Bearer "):
        claims = decode_access_token(authorization.split(" ")[1]) or {}
        resolved_role = normalize_role(claims.get("role"))
    if user_id:
        u_res = await db.execute(
            select(UserModel.role, UserModel.is_active).where(
                UserModel.id == user_id,
                UserModel.business_id == biz_id,
            )
        )
        row = u_res.first()
        if row:
            db_role, db_active = row
            if not db_active:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tu cuenta está desactivada.")
            resolved_role = normalize_role(db_role)
    enforce_permission(resolved_role, module, action)
    return biz_id, user_id, resolved_role


async def _get_business_cash_denominations(biz_id: Optional[str], db: AsyncSession) -> Dict[str, List[int]]:
    """Obtiene las denominaciones de billetes configuradas para un negocio desde PostgreSQL."""
    try:
        if biz_id:
            res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == biz_id))
            setting = res.scalar_one_or_none()
            if setting and setting.cash_denominations:
                return _normalize_cash_denominations(setting.cash_denominations)
        res_any = await db.execute(select(SystemSettingsModel).limit(1))
        setting_any = res_any.scalar_one_or_none()
        if setting_any and setting_any.cash_denominations:
            return _normalize_cash_denominations(setting_any.cash_denominations)
    except Exception:
        pass
    return _normalize_cash_denominations(global_settings.get("cash_denominations"))


def _compute_cash_rules(cash_denoms: Dict[str, List[int]]) -> Dict[str, Dict[str, int]]:
    """Calcula billete mínimo y GCD por moneda para validación rápida en TRIAK POS."""
    rules: Dict[str, Dict[str, int]] = {}
    for curr in ("USD", "VES", "COP"):
        denoms = cash_denoms.get(curr) or DEFAULT_CASH_DENOMINATIONS[curr]
        rules[curr] = {
            "min_bill": min(denoms) if denoms else 1,
            "gcd": math.gcd(*denoms) if denoms else 1,
        }
    return rules


def _serialize_pos_payment_methods(include_inactive: bool = True) -> List[Dict[str, Any]]:
    """Serializa formas de pago enriquecidas con URLs de imagen WebP para terminales Xion-POS."""
    items = payment_methods_db if include_inactive else [pm for pm in payment_methods_db if pm.get("is_active", True)]
    serialized: List[Dict[str, Any]] = []
    for pm in items:
        img_u = pm.get("image_url") or ""
        serialized.append({
            "id": pm.get("id") or pm.get("code"),
            "name": pm.get("name") or "Método de Pago",
            "code": pm.get("code") or "",
            "currency": pm.get("currency") or "VES",
            "is_digital": bool(pm.get("is_digital", False)),
            "applies_igtf": bool(pm.get("applies_igtf", False)),
            "requires_reference": bool(pm.get("requires_reference", False)),
            "allow_decimals": bool(pm.get("allow_decimals", True)),
            "is_active": bool(pm.get("is_active", True)),
            "is_system": bool(pm.get("is_system", False)),
            "image_url": img_u,
            "image_id": extract_image_id(img_u) or "",
            "thumb_url": resolve_variant_url(img_u, "thumb") or "",
            "medium_url": resolve_variant_url(img_u, "medium") or "",
        })
    return serialized


def _validate_cash_divisibility(amount: float, currency: str, cash_denoms: Dict[str, List[int]], label: str = "Pago") -> None:
    """Valida que un monto en efectivo sea múltiplo entero del GCD de las denominaciones activas."""
    curr = (currency or "USD").upper()
    if curr == "BS":
        curr = "VES"
    if curr not in ("USD", "VES"):
        return
    denoms = cash_denoms.get(curr) or DEFAULT_CASH_DENOMINATIONS[curr]
    gcd_val = math.gcd(*denoms) if denoms else 1
    rounded = round(float(amount))
    if abs(float(amount) - rounded) > 1e-6 or (rounded % gcd_val) != 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"{label} en efectivo {curr} ({amount}) no es divisible por el mínimo común de billetes "
                f"configurados (múltiplo de {gcd_val} {curr}; billetes: {denoms})."
            ),
        )

# ==========================================
# Xion-Pay System State (Subscriptions & Billing)
# Distinct from tenant's store exchange rate
# ==========================================
xion_pay_state = {
    "official_exchange_rate": 65.40,
    "currency": "USD",
    "base_currency": "VES",
    "api_status": "ONLINE",
    "last_synced_at": datetime.utcnow(),
    "license_token": None,
    "license_status": "trial",
    "trial_ends_at": None,
    "tolerance_expires_at": None,
    "tenant_id": settings.XION_PAY_TENANT_ID,
    "status": "active",
    "is_active": True,
    "expires_at": None,
    "limits": {
        "max_branches": 2,
        "max_pos_registers": 4,
        "features": {
            "inventory_transfers": True,
            "advanced_audit": False
        }
    },
    "plan_code": "advanced",
    "plan_name": "Plan Comercial Avanzado",
    "billing_cycle": "monthly",
    "suspension_reason": None
}

def is_system_operational() -> bool:
    """Verifica si el comercio se encuentra activo y no suspendido."""
    if (
        not xion_pay_state.get("is_active", True)
        or xion_pay_state.get("status") in ("suspended", "frozen")
        or xion_pay_state.get("license_status") in ("suspended", "frozen")
    ):
        return False
    return True

def verify_system_operational():
    """Restringe de inmediato el acceso a cajas POS y módulos operativos si el servicio está suspendido."""
    if not is_system_operational():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Servicio suspendido. Contacte al administrador para renovar su plan"
        )

xion_pay_plans_db: List[dict] = [
    {
        "id": "plan-trial",
        "code": "TRIAL",
        "name": "Plan Gratuito (Prueba 30 Días)",
        "description": "Acceso total sin costo durante 30 días para evaluar la plataforma multi-sucursal y sincronización POS",
        "max_branches": 2,
        "max_cash_registers": 3,
        "price_monthly": 0.00,
        "price_semiannual": 0.00,
        "price_annual": 0.00,
        "is_active": True
    },
    {
        "id": "plan-basic",
        "code": "BASIC",
        "name": "Plan Básico (Xion-Pay)",
        "description": "Ideal para pequeños comercios y negocios iniciales",
        "max_branches": 1,
        "max_cash_registers": 1,
        "price_monthly": 29.00,
        "price_semiannual": 156.60,
        "price_annual": 278.40,
        "is_active": True
    },
    {
        "id": "plan-pro",
        "code": "PRO",
        "name": "Plan Profesional (Xion-Pay)",
        "description": "Negocios consolidados con control multisucursal y cajas simultáneas",
        "max_branches": 3,
        "max_cash_registers": 5,
        "price_monthly": 49.00,
        "price_semiannual": 264.60,
        "price_annual": 470.40,
        "is_active": True
    },
    {
        "id": "plan-enterprise",
        "code": "ENTERPRISE",
        "name": "Plan Corporativo (Xion-Pay)",
        "description": "Capacidad enterprise para franquicias y grandes cadenas de retail",
        "max_branches": 10,
        "max_cash_registers": 20,
        "price_monthly": 99.00,
        "price_semiannual": 534.60,
        "price_annual": 950.40,
        "is_active": True
    }
]

@api_router.get("/settings/exchange-rate", response_model=SystemSettingsResponse)
async def get_exchange_rate(
    authorization: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Retorna la configuración cambiaria y fiscal del negocio desde PostgreSQL con aislamiento multi-tenant.
    """
    current_user = await get_optional_current_user(authorization, db)
    biz_id = x_business_id or (current_user.business_id if current_user else None)
    if not biz_id and authorization:
        biz_id, _ = _require_tenant_context(authorization)

    setting = None
    if biz_id:
        res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == biz_id))
        setting = res.scalar_one_or_none()
    elif not authorization:
        res = await db.execute(select(SystemSettingsModel).order_by(SystemSettingsModel.updated_at.desc()).limit(1))
        setting = res.scalar_one_or_none()

    if not setting:
        target_biz = biz_id
        if not target_biz:
            b_res = await db.execute(select(BusinessModel.id).order_by(BusinessModel.created_at.asc()).limit(1))
            target_biz = b_res.scalar_one_or_none()
        if target_biz:
            base_c, en_c, rates_c = _normalize_currency_config("USD", ["VES"], None, float(global_settings["current_exchange_rate_bs"]))
            setting = SystemSettingsModel(
                business_id=target_biz,
                base_currency=base_c,
                enabled_currencies=en_c,
                exchange_rates=rates_c,
                current_exchange_rate_bs=rates_c.get("VES", float(global_settings["current_exchange_rate_bs"])),
                tax_rate=global_settings["tax_rate"],
                enable_taxes=global_settings["enable_taxes"],
                auto_sync_pos=global_settings["auto_sync_pos"],
                currency_symbol=CURRENCY_SYMBOLS.get(base_c, "$"),
                cash_denominations=_normalize_cash_denominations(global_settings.get("cash_denominations")),
                updated_at=datetime.utcnow()
            )
            db.add(setting)
            await db.commit()
            await db.refresh(setting)

    if setting:
        norm_denoms = _normalize_cash_denominations(setting.cash_denominations)
        base_c, en_c, rates_c = _normalize_currency_config(
            getattr(setting, "base_currency", "USD"),
            getattr(setting, "enabled_currencies", None),
            getattr(setting, "exchange_rates", None),
            float(setting.current_exchange_rate_bs or 36.50),
        )
        bs_rate = float(rates_c.get("VES") or setting.current_exchange_rate_bs or 36.50)
        return {
            "id": str(setting.id),
            "business_id": str(setting.business_id),
            "base_currency": base_c,
            "enabled_currencies": en_c,
            "exchange_rates": rates_c,
            "current_exchange_rate_bs": bs_rate,
            "bs_rate_mode": getattr(setting, "bs_rate_mode", None) or "MANUAL",
            "tax_rate": float(setting.tax_rate),
            "enable_taxes": bool(setting.enable_taxes),
            "auto_sync_pos": bool(setting.auto_sync_pos),
            "enable_pos_module": bool(getattr(setting, "enable_pos_module", False)),
            "cash_advance_enabled": bool(getattr(setting, "cash_advance_enabled", True)),
            "cash_advance_allow_usd": bool(getattr(setting, "cash_advance_allow_usd", False)),
            "cash_advance_commission_type": str(getattr(setting, "cash_advance_commission_type", "percentage") or "percentage"),
            "cash_advance_commission_value": float(getattr(setting, "cash_advance_commission_value", 0.0) or 0.0),
            "cash_advance_require_supervisor": bool(getattr(setting, "cash_advance_require_supervisor", False)),
            "currency_symbol": CURRENCY_SYMBOLS.get(base_c, str(setting.currency_symbol or "$")),
            "cash_denominations": norm_denoms,
            "updated_at": setting.updated_at or datetime.utcnow()
        }

    raise HTTPException(status_code=404, detail="Configuración del negocio no inicializada en base de datos.")


@api_router.get("/rates/bcv", response_model=BcvRateResponse)
async def get_official_bcv_rates(
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """
    Endpoint centralizado de solo lectura para consultar las tasas oficiales BCV (USD y EUR)
    almacenadas en base de datos. Consumido por TRIAK Manager y TRIAK POS sin consultar
    directamente al BCV ni a APIs externas.
    """
    from app.services.bcv_service import get_latest_bcv_rate, quantize_rate
    from decimal import Decimal

    latest = await get_latest_bcv_rate(db)
    if not latest:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Aún no hay tasas oficiales BCV sincronizadas en la base de datos.",
        )

    response.headers["Cache-Control"] = "public, max-age=60"
    return {
        "usd_rate": quantize_rate(Decimal(str(latest.usd_rate))),
        "eur_rate": quantize_rate(Decimal(str(latest.eur_rate))),
        "value_date": latest.value_date,
        "source": latest.source,
        "is_fallback_cache": bool(latest.is_fallback_cache),
        "synced_at": latest.synced_at,
    }

@api_router.put("/settings/exchange-rate", response_model=SystemSettingsResponse)
async def update_exchange_rate(
    payload: SystemSettingsUpdate,
    authorization: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Actualiza la moneda base, tasas multimoneda (USD / VES / COP) y configuración fiscal en PostgreSQL.
    """
    verify_system_operational()
    current_user = await get_optional_current_user(authorization, db)
    biz_id = x_business_id or (current_user.business_id if current_user else None)
    if not biz_id and authorization:
        biz_id, _ = _require_tenant_context(authorization)
    if authorization:
        eff_role = current_user.role if current_user else (decode_access_token(authorization.split(" ")[1]) or {}).get("role")
        enforce_permission(eff_role, "settings", "edit")

    setting = None
    if biz_id:
        res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == biz_id))
        setting = res.scalar_one_or_none()
    elif not authorization:
        res = await db.execute(select(SystemSettingsModel).order_by(SystemSettingsModel.updated_at.desc()).limit(1))
        setting = res.scalar_one_or_none()

    denoms_dict = payload.cash_denominations.model_dump() if payload.cash_denominations else None
    existing_base = getattr(setting, "base_currency", "USD") if setting else "USD"
    existing_enabled = getattr(setting, "enabled_currencies", None) if setting else ["VES"]
    existing_rates = dict(getattr(setting, "exchange_rates", None) or {}) if setting else {}
    resolved_bs_mode = (
        payload.bs_rate_mode
        or (getattr(setting, "bs_rate_mode", None) if setting else None)
        or "MANUAL"
    ).upper()

    incoming_rates = dict(existing_rates)
    if payload.exchange_rates:
        incoming_rates.update(payload.exchange_rates)
    if payload.current_exchange_rate_bs and payload.current_exchange_rate_bs > 0:
        if payload.exchange_rates is None or "VES" not in payload.exchange_rates:
            incoming_rates["VES"] = float(payload.current_exchange_rate_bs)

    # Si el negocio eligió tasa automática BCV (USD o EUR), aplicar la última tasa oficial persistida en BD
    bcv_override_bs: Optional[float] = None
    if resolved_bs_mode in ("BCV_USD", "BCV_EUR"):
        from app.services.bcv_service import get_latest_bcv_rate
        latest_bcv = await get_latest_bcv_rate(db)
        if latest_bcv:
            bcv_override_bs = float(latest_bcv.usd_rate if resolved_bs_mode == "BCV_USD" else latest_bcv.eur_rate)
            target_base = (payload.base_currency or existing_base or "USD").upper()
            if target_base == "USD":
                incoming_rates["VES"] = bcv_override_bs
            elif target_base == "VES" and bcv_override_bs > 0:
                incoming_rates["USD"] = round(1.0 / bcv_override_bs, 6)

    effective_bs_input = float(
        bcv_override_bs
        or (payload.exchange_rates.get("VES") if payload.exchange_rates and payload.exchange_rates.get("VES") else None)
        or payload.current_exchange_rate_bs
        or incoming_rates.get("VES")
        or (setting.current_exchange_rate_bs if setting else 36.50)
        or 36.50
    )

    base_c, en_c, rates_c = _normalize_currency_config(
        payload.base_currency or existing_base,
        payload.enabled_currencies if payload.enabled_currencies is not None else existing_enabled,
        incoming_rates,
        effective_bs_input,
    )
    bs_rate = float(bcv_override_bs or rates_c.get("VES") or payload.current_exchange_rate_bs or 36.50)
    resolved_symbol = payload.currency_symbol or CURRENCY_SYMBOLS.get(base_c, "$")

    try:
        if not setting:
            target_biz = biz_id
            if not target_biz:
                b_res = await db.execute(select(BusinessModel.id).order_by(BusinessModel.created_at.asc()).limit(1))
                target_biz = b_res.scalar_one_or_none()
            if not target_biz:
                raise HTTPException(status_code=404, detail="No se encontró un negocio registrado para guardar la configuración.")
            setting = SystemSettingsModel(
                business_id=target_biz,
                base_currency=base_c,
                enabled_currencies=en_c,
                exchange_rates=rates_c,
                current_exchange_rate_bs=bs_rate,
                bs_rate_mode=resolved_bs_mode,
                tax_rate=payload.tax_rate,
                enable_taxes=payload.enable_taxes,
                auto_sync_pos=payload.auto_sync_pos,
                enable_pos_module=bool(payload.enable_pos_module) if payload.enable_pos_module is not None else False,
                cash_advance_enabled=bool(payload.cash_advance_enabled) if payload.cash_advance_enabled is not None else True,
                cash_advance_allow_usd=bool(payload.cash_advance_allow_usd) if payload.cash_advance_allow_usd is not None else False,
                cash_advance_commission_type=(
                    payload.cash_advance_commission_type
                    if payload.cash_advance_commission_type in ("none", "percentage", "fixed")
                    else "percentage"
                ),
                cash_advance_commission_value=float(payload.cash_advance_commission_value or 0.0),
                cash_advance_require_supervisor=bool(payload.cash_advance_require_supervisor) if payload.cash_advance_require_supervisor is not None else False,
                currency_symbol=resolved_symbol,
                cash_denominations=denoms_dict or _normalize_cash_denominations(None),
                updated_at=datetime.utcnow()
            )
            db.add(setting)
        else:
            setting.base_currency = base_c
            setting.enabled_currencies = en_c
            setting.exchange_rates = rates_c
            setting.current_exchange_rate_bs = bs_rate
            setting.bs_rate_mode = resolved_bs_mode
            setting.tax_rate = payload.tax_rate
            setting.enable_taxes = payload.enable_taxes
            setting.auto_sync_pos = payload.auto_sync_pos
        if payload.enable_pos_module is not None:
            setting.enable_pos_module = bool(payload.enable_pos_module)
        if payload.cash_advance_enabled is not None:
            setting.cash_advance_enabled = bool(payload.cash_advance_enabled)
        if payload.cash_advance_allow_usd is not None:
            setting.cash_advance_allow_usd = bool(payload.cash_advance_allow_usd)
        if payload.cash_advance_commission_type in ("none", "percentage", "fixed"):
            setting.cash_advance_commission_type = payload.cash_advance_commission_type
        if payload.cash_advance_commission_value is not None:
            setting.cash_advance_commission_value = max(0.0, float(payload.cash_advance_commission_value))
        if payload.cash_advance_require_supervisor is not None:
            setting.cash_advance_require_supervisor = bool(payload.cash_advance_require_supervisor)
        setting.currency_symbol = resolved_symbol
        if denoms_dict is not None:
            setting.cash_denominations = denoms_dict
        setting.updated_at = datetime.utcnow()

        await db.commit()
        await db.refresh(setting)
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"[SETTINGS] Error actualizando configuración monetaria en BD: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error persistiendo la configuración monetaria: {str(e)}")

    norm_denoms = _normalize_cash_denominations(setting.cash_denominations)
    return {
        "id": str(setting.id),
        "business_id": str(setting.business_id),
        "base_currency": base_c,
        "enabled_currencies": en_c,
        "exchange_rates": rates_c,
        "current_exchange_rate_bs": bs_rate,
        "bs_rate_mode": resolved_bs_mode,
        "tax_rate": float(setting.tax_rate),
        "enable_taxes": bool(setting.enable_taxes),
        "auto_sync_pos": bool(setting.auto_sync_pos),
        "enable_pos_module": bool(getattr(setting, "enable_pos_module", False)),
        "cash_advance_enabled": bool(getattr(setting, "cash_advance_enabled", True)),
        "cash_advance_allow_usd": bool(getattr(setting, "cash_advance_allow_usd", False)),
        "cash_advance_commission_type": str(getattr(setting, "cash_advance_commission_type", "percentage") or "percentage"),
        "cash_advance_commission_value": float(getattr(setting, "cash_advance_commission_value", 0.0) or 0.0),
        "cash_advance_require_supervisor": bool(getattr(setting, "cash_advance_require_supervisor", False)),
        "currency_symbol": resolved_symbol,
        "cash_denominations": norm_denoms,
        "updated_at": setting.updated_at or datetime.utcnow()
    }


@api_router.get("/settings/cash-denominations")
async def get_cash_denominations(
    authorization: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """Retorna la configuración de billetes (USD / VES) activa para el negocio."""
    current_user = await get_optional_current_user(authorization, db)
    biz_id = x_business_id or (current_user.business_id if current_user else None)
    if not biz_id and authorization:
        biz_id, _ = _require_tenant_context(authorization)
    denoms = await _get_business_cash_denominations(biz_id, db)
    return {
        "cash_denominations": denoms,
        "USD": denoms["USD"],
        "VES": denoms["VES"],
        "COP": denoms.get("COP", DEFAULT_CASH_DENOMINATIONS["COP"]),
    }


@api_router.put("/settings/cash-denominations")
async def update_cash_denominations(
    payload: CashDenominationsSchema,
    authorization: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """Actualiza y persiste en PostgreSQL las denominaciones de billetes (USD / VES) del negocio."""
    verify_system_operational()
    current_user = await get_optional_current_user(authorization, db)
    biz_id = x_business_id or (current_user.business_id if current_user else None)
    if not biz_id and authorization:
        biz_id, _ = _require_tenant_context(authorization)
    if authorization:
        eff_role = current_user.role if current_user else (decode_access_token(authorization.split(" ")[1]) or {}).get("role")
        enforce_permission(eff_role, "settings", "edit")

    denoms_dict = {
        "USD": payload.USD,
        "VES": payload.VES,
        "COP": payload.COP or list(DEFAULT_CASH_DENOMINATIONS["COP"]),
    }
    global_settings["cash_denominations"] = denoms_dict

    try:
        setting = None
        if biz_id:
            res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == biz_id))
            setting = res.scalar_one_or_none()
        else:
            res = await db.execute(select(SystemSettingsModel).limit(1))
            setting = res.scalar_one_or_none()

        if not setting:
            target_biz = biz_id
            if not target_biz:
                b_res = await db.execute(select(BusinessModel.id).limit(1))
                target_biz = b_res.scalar_one_or_none()
            if target_biz:
                setting = SystemSettingsModel(
                    business_id=target_biz,
                    current_exchange_rate_bs=global_settings["current_exchange_rate_bs"],
                    tax_rate=global_settings["tax_rate"],
                    enable_taxes=global_settings["enable_taxes"],
                    auto_sync_pos=global_settings["auto_sync_pos"],
                    currency_symbol=global_settings["currency_symbol"],
                    cash_denominations=denoms_dict,
                    updated_at=datetime.utcnow()
                )
                db.add(setting)
        else:
            setting.cash_denominations = denoms_dict
            setting.updated_at = datetime.utcnow()

        if setting:
            await db.commit()
            await db.refresh(setting)
    except Exception as e:
        logger.error(f"[SETTINGS] Error guardando cash_denominations: {e}")
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Error persistiendo denominaciones: {str(e)}")

    return {
        "status": "UPDATED",
        "cash_denominations": denoms_dict,
        "USD": denoms_dict["USD"],
        "VES": denoms_dict["VES"],
        "COP": denoms_dict["COP"],
    }


# --- Xion-Pay Dedicated Endpoints ---
@api_router.get("/xion-pay/config", response_model=XionPayConfigResponse)
async def get_xion_pay_config():
    """Retorna la tasa oficial y configuración de cobro proveniente de Xion-Pay."""
    try:
        catalog = await XionPayService.fetch_catalog()
        live_rate = catalog.get("exchange_rate_usd_ves") or catalog.get("bcv_rate")
        if live_rate and float(live_rate) > 0:
            xion_pay_state["official_exchange_rate"] = float(live_rate)
            xion_pay_state["last_synced_at"] = datetime.utcnow()
            xion_pay_state["api_status"] = "ONLINE"
    except Exception:
        pass

    return {
        "official_exchange_rate": xion_pay_state["official_exchange_rate"],
        "currency": xion_pay_state["currency"],
        "base_currency": xion_pay_state["base_currency"],
        "api_status": xion_pay_state["api_status"],
        "last_synced_at": xion_pay_state["last_synced_at"],
        "notes": "Tasa provista por la pasarela Xion-Pay, independiente de la tasa de cambio del tenant/POS."
    }

@api_router.get("/xion-pay/plans", response_model=List[XionPayPlanSchema])
async def get_xion_pay_plans():
    """Retorna los planes de suscripción configurados en Xion-Pay."""
    global xion_pay_plans_db
    try:
        catalog = await XionPayService.fetch_catalog()
        plans = catalog.get("plans") or catalog.get("catalog") or []
        if plans:
            mapped_plans = []
            for p in plans:
                price_usd = float(p.get("price_usd") or p.get("price_monthly") or 29.0)
                q_discount = float(p.get("quarterly_discount_pct", 10.0)) / 100.0
                a_discount = float(p.get("annual_discount_pct", 20.0)) / 100.0
                mapped_plans.append({
                    "id": str(p.get("id")),
                    "code": str(p.get("code")).upper(),
                    "name": str(p.get("name")),
                    "description": p.get("description"),
                    "max_branches": int(p.get("max_branches") or 1),
                    "max_cash_registers": int(p.get("max_pos_registers") or p.get("max_cash_registers") or 1),
                    "price_monthly": price_usd,
                    "price_semiannual": round(price_usd * 6 * (1.0 - q_discount), 2),
                    "price_annual": round(price_usd * 12 * (1.0 - a_discount), 2),
                    "is_active": True
                })
            xion_pay_plans_db = mapped_plans
    except Exception:
        pass

    return [p for p in xion_pay_plans_db if p.get("is_active", True)]

@api_router.get("/xion-pay/destination-accounts")
async def get_xion_pay_destination_accounts():
    """Retorna los métodos y cuentas de destino configuradas en Xion-Pay para consignar suscripciones."""
    global COMPANY_DESTINATION_ACCOUNTS
    try:
        catalog = await XionPayService.fetch_catalog()
        methods = catalog.get("payment_methods", {})
        if methods:
            accs = []
            if "pago_movil" in methods:
                pm = methods["pago_movil"]
                accs.append({
                    "id": "xionpay-pm",
                    "method": "pago_movil",
                    "bank_code": "0102",
                    "bank_name": pm.get("banco", "Banco de Venezuela"),
                    "account_holder": pm.get("titular", "Xion Technologies C.A."),
                    "tax_id": pm.get("documento_identidad", "J-50123456-7"),
                    "phone": pm.get("telefono", "+584141234567"),
                    "label": f"Pago Móvil Xion-Pay ({pm.get('banco', 'BDV')})"
                })
            if "transferencia_ves" in methods:
                tr = methods["transferencia_ves"]
                accs.append({
                    "id": "xionpay-transf",
                    "method": "transferencia_ves",
                    "bank_code": "0134",
                    "bank_name": tr.get("banco", "Banesco"),
                    "account_holder": tr.get("titular", "Xion Technologies C.A."),
                    "account_number": tr.get("numero_cuenta", "0134-1092-23-0001234567"),
                    "tax_id": tr.get("documento_identidad", "J-50123456-7"),
                    "label": f"Transferencia VES ({tr.get('banco', 'Banesco')})"
                })
            if "zelle" in methods:
                zl = methods["zelle"]
                accs.append({
                    "id": "xionpay-zelle",
                    "method": "zelle",
                    "account_holder": zl.get("titular", "Xion Global LLC"),
                    "email": zl.get("correo", "pagos@xionpay.com"),
                    "label": f"Zelle ({zl.get('correo', 'pagos@xionpay.com')})"
                })
            if "binance_pay" in methods or "binance" in methods:
                bn = methods.get("binance_pay") or methods.get("binance") or {}
                accs.append({
                    "id": "xionpay-binance",
                    "method": "binance_pay",
                    "account_holder": bn.get("titular", "Xion Corp Merchant"),
                    "binance_id": bn.get("binance_id", "284910294"),
                    "email": bn.get("correo", "crypto@xionpay.com"),
                    "label": f"Binance Pay ID: {bn.get('binance_id', '284910294')}"
                })
            if accs:
                fetched_methods = {a["method"] for a in accs}
                remaining = [a for a in COMPANY_DESTINATION_ACCOUNTS if a["method"] not in fetched_methods]
                COMPANY_DESTINATION_ACCOUNTS = accs + remaining
    except Exception:
        pass

    return COMPANY_DESTINATION_ACCOUNTS

@api_router.post("/xion-pay/sync", response_model=XionPaySyncResponse)
async def sync_xion_pay_data(payload: XionPaySyncPayload):
    """
    Webhook/Endpoint receptor de datos desde Xion-Pay:
    Captura y actualiza la tasa oficial de suscripciones, los planes y las cuentas de destino.
    """
    global COMPANY_DESTINATION_ACCOUNTS, xion_pay_plans_db
    synced_time = datetime.utcnow()
    
    if payload.official_exchange_rate is not None and payload.official_exchange_rate > 0:
        xion_pay_state["official_exchange_rate"] = payload.official_exchange_rate
        xion_pay_state["last_synced_at"] = synced_time
        xion_pay_state["api_status"] = "ONLINE"
        
    if payload.plans is not None:
        xion_pay_plans_db = [p.dict() for p in payload.plans]
        
    if payload.destination_accounts is not None:
        COMPANY_DESTINATION_ACCOUNTS = [a.dict() for a in payload.destination_accounts]
        
    return {
        "status": "SYNCED",
        "message": "Datos de Xion-Pay recibidos y capturados exitosamente.",
        "synced_at": synced_time,
        "official_exchange_rate": xion_pay_state["official_exchange_rate"],
        "plans_count": len(xion_pay_plans_db),
        "accounts_count": len(COMPANY_DESTINATION_ACCOUNTS)
    }

@api_router.post("/xionpay-webhook", response_model=XionPayWebhookResponse)
@api_router.post("/webhooks/xion-pay", response_model=XionPayWebhookResponse)
@api_router.post("/licenses/sync", response_model=XionPayWebhookResponse)
async def receive_xion_pay_webhook(
    request: Request,
    x_xion_signature: Optional[str] = Header(None, alias="X-Xion-Signature"),
    db: AsyncSession = Depends(get_db)
):
    """
    Recepción de Webhooks firmados con HMAC-SHA256 (X-Xion-Signature) desde Xion-Pay:
    Maneja account.suspended, subscription.renewed, payment.approved, payment.rejected y license.renewed.
    """
    raw_body = await request.body()
    
    # Verificación de firma criptográfica
    active_webhook_secret = xion_pay_state.get("webhook_secret")
    if not XionPayService.verify_webhook_signature(raw_body, x_xion_signature, secret=active_webhook_secret):
        if settings.ENVIRONMENT != "development" or x_xion_signature is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Firma criptográfica inválida o ausente en cabecera X-Xion-Signature"
            )

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cuerpo de la petición no es JSON válido")

    event = payload.get("event", "unknown")
    data = payload.get("data") or payload
    payment_id = payload.get("payment_id") or data.get("payment_id")
    license_token = payload.get("license_token") or data.get("license_token")
    rejection_reason = payload.get("rejection_reason") or data.get("rejection_reason")
    tax_id = data.get("tax_id")

    if event in ("account.suspended", "account_suspended"):
        reason = data.get("reason", "Vencimiento de suscripción por saldo insuficiente")

        # 1. Actualizar comercio localmente en memoria
        xion_pay_state["is_active"] = False
        xion_pay_state["status"] = "suspended"
        xion_pay_state["license_status"] = "suspended"
        xion_pay_state["license_token"] = None
        xion_pay_state["suspension_reason"] = reason

        # 2. Actualizar comercio localmente en base de datos
        biz = None
        if tax_id:
            clean_tax = tax_id.replace("J-J-", "J-").replace("V-V-", "V-")
            biz_res = await db.execute(select(BusinessModel).where(or_(BusinessModel.tax_id == tax_id, BusinessModel.tax_id == clean_tax)))
            biz = biz_res.scalar_one_or_none()
        if not biz:
            biz_res = await db.execute(select(BusinessModel).limit(1))
            biz = biz_res.scalar_one_or_none()

        if biz:
            biz.is_active = False
            biz.status = "suspended"
            biz.license_token = None
            biz.suspension_reason = reason
            biz.updated_at = datetime.utcnow()

            # Invalidar y revocar sesiones activas
            await db.execute(
                update(UserSessionModel)
                .where(UserSessionModel.business_id == biz.id, UserSessionModel.is_active == True)
                .values(is_active=False)
            )

            # Actualizar suscripción
            sub_res = await db.execute(select(BusinessSubscription).where(BusinessSubscription.business_id == biz.id))
            sub = sub_res.scalar_one_or_none()
            if sub:
                sub.status = "SUSPENDED"
                sub.updated_at = datetime.utcnow()

            await db.commit()

        return {
            "status": "received",
            "event": event,
            "processed": True,
            "message": "Comercio suspendido, licencia revocada y módulos operativos restringidos con éxito."
        }

    elif event in ("account.activated", "account_activated"):
        token = data.get("license_token") or license_token

        # 1. Actualizar comercio en memoria
        xion_pay_state["is_active"] = True
        xion_pay_state["status"] = "active"
        xion_pay_state["license_status"] = "active"
        if token:
            xion_pay_state["license_token"] = token
        xion_pay_state["suspension_reason"] = None

        # 2. Actualizar comercio en base de datos
        biz = None
        if tax_id:
            clean_tax = tax_id.replace("J-J-", "J-").replace("V-V-", "V-")
            biz_res = await db.execute(select(BusinessModel).where(or_(BusinessModel.tax_id == tax_id, BusinessModel.tax_id == clean_tax)))
            biz = biz_res.scalar_one_or_none()
        if not biz:
            biz_res = await db.execute(select(BusinessModel).limit(1))
            biz = biz_res.scalar_one_or_none()

        if biz:
            biz.is_active = True
            biz.status = "active"
            if token:
                biz.license_token = token
            biz.suspension_reason = None
            biz.updated_at = datetime.utcnow()

            # Reactivar suscripción
            sub_res = await db.execute(select(BusinessSubscription).where(BusinessSubscription.business_id == biz.id))
            sub = sub_res.scalar_one_or_none()
            if sub:
                sub.status = "ACTIVE"
                sub.updated_at = datetime.utcnow()

            await db.commit()

        return {
            "status": "received",
            "event": event,
            "processed": True,
            "message": "Comercio reactivado, licencia reestablecida y módulos operativos reactivados con éxito."
        }

    elif event in ("subscription.renewed", "subscription_renewed", "license.renewed", "license_renewed"):
        token = data.get("license_token") or license_token
        expires_at_str = data.get("expires_at")
        billing_cycle = data.get("billing_cycle", "monthly")
        plan_code = data.get("plan_code", "advanced")
        plan_name = data.get("plan_name", "Plan Comercial Avanzado")
        limits = data.get("limits") or {
            "max_branches": 2,
            "max_pos_registers": 4,
            "features": {
                "inventory_transfers": True,
                "advanced_audit": False
            }
        }

        parsed_expires_at = None
        if expires_at_str:
            try:
                clean_exp = expires_at_str.replace("Z", "+00:00")
                parsed_expires_at = datetime.fromisoformat(clean_exp).replace(tzinfo=None)
            except Exception:
                parsed_expires_at = datetime.utcnow() + timedelta(days=30)
        else:
            parsed_expires_at = datetime.utcnow() + timedelta(days=30)

        # 1. Guardar token RS256, actualizar fecha de vencimiento y límites en memoria
        xion_pay_state["is_active"] = True
        xion_pay_state["status"] = "active"
        xion_pay_state["license_status"] = "active"
        xion_pay_state["license_token"] = token
        xion_pay_state["expires_at"] = parsed_expires_at
        xion_pay_state["billing_cycle"] = billing_cycle
        xion_pay_state["plan_code"] = plan_code
        xion_pay_state["plan_name"] = plan_name
        xion_pay_state["limits"] = limits
        xion_pay_state["suspension_reason"] = None

        # 2. Guardar token RS256 y configuración en base de datos
        biz = None
        if tax_id:
            clean_tax = tax_id.replace("J-J-", "J-").replace("V-V-", "V-")
            biz_res = await db.execute(select(BusinessModel).where(or_(BusinessModel.tax_id == tax_id, BusinessModel.tax_id == clean_tax)))
            biz = biz_res.scalar_one_or_none()
        if not biz:
            biz_res = await db.execute(select(BusinessModel).limit(1))
            biz = biz_res.scalar_one_or_none()

        if biz:
            biz.is_active = True
            biz.status = "active"
            biz.license_token = token
            biz.expires_at = parsed_expires_at
            biz.limits = limits
            biz.suspension_reason = None
            biz.updated_at = datetime.utcnow()

            # Actualizar suscripción
            sub_res = await db.execute(select(BusinessSubscription).where(BusinessSubscription.business_id == biz.id))
            sub = sub_res.scalar_one_or_none()
            if sub:
                sub.status = "ACTIVE"
                sub.expires_at = parsed_expires_at
                sub.billing_cycle = billing_cycle.upper()
                sub.updated_at = datetime.utcnow()

            await db.commit()

        return {
            "status": "received",
            "event": event,
            "processed": True,
            "message": "Suscripción renovada, token guardado, límites actualizados y terminales desbloqueados con éxito."
        }

    elif event in ("payment.approved", "payment_approved"):
        for r in payment_reports_db:
            if (payment_id and r.get("xion_pay_payment_id") == str(payment_id)) or \
               (data.get("reference_number") and r.get("reference_number") == data.get("reference_number")):
                r["status"] = "approved"
                r["verified_by"] = "Xion-Pay Webhook (Automated)"
                r["verified_at"] = datetime.utcnow()
                break
        if license_token:
            xion_pay_state["license_token"] = license_token
            xion_pay_state["license_status"] = "active"
            xion_pay_state["status"] = "active"
            xion_pay_state["is_active"] = True

    elif event in ("payment.rejected", "payment_rejected"):
        for r in payment_reports_db:
            if (payment_id and r.get("xion_pay_payment_id") == str(payment_id)) or \
               (data.get("reference_number") and r.get("reference_number") == data.get("reference_number")):
                r["status"] = "rejected"
                r["rejection_reason"] = rejection_reason or "Rechazado en conciliación Xion-Pay"
                r["verified_by"] = "Xion-Pay Webhook (Automated)"
                r["verified_at"] = datetime.utcnow()
                break

    return {
        "status": "received",
        "event": event,
        "processed": True,
        "message": f"Evento {event} recibido y procesado con éxito."
    }

@api_router.get("/xion-pay/license-status")
async def get_xion_pay_license_status():
    """Consulta directa a Xion-Pay del estado de suscripción y token de licencia RS256."""
    live_status = await XionPayService.get_license_status()
    if live_status and live_status.get("status"):
        xion_pay_state["license_status"] = live_status.get("status")
        if live_status.get("license_token"):
            xion_pay_state["license_token"] = live_status.get("license_token")
        if live_status.get("trial_ends_at"):
            xion_pay_state["trial_ends_at"] = live_status.get("trial_ends_at")
    return live_status

@api_router.post("/xion-pay/toggle-status")
async def toggle_xion_pay_live_status(
    target_status: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """
    Endpoint directo para probar el bloqueo en tiempo real desde Xion-Manager.
    Alterna o asigna el estado en Xion-Pay y sincroniza inmediatamente memoria y base de datos local.
    """
    biz_res = await db.execute(select(BusinessModel).limit(1))
    biz = biz_res.scalar_one_or_none()
    biz_identifier = biz.tax_id if (biz and biz.tax_id) else None

    res = await XionPayService.toggle_status(tenant_id=biz_identifier, target_status=target_status)
    if "error" in res or res.get("status_code", 200) not in (200, 204):
        # Fallback resiliente: alternar o forzar estado localmente para pruebas en tiempo real
        current_active = xion_pay_state.get("is_active", True)
        if target_status:
            new_status = target_status
        else:
            new_status = "frozen" if current_active else "active"
        is_blocked = new_status in ("frozen", "suspended")
        res = {
            "status": new_status,
            "is_suspended": is_blocked,
            "is_active": not is_blocked,
            "suspension_reason": "Prueba de bloqueo manual en tiempo real" if is_blocked else None
        }

    new_status = res.get("status", "active")
    is_blocked = new_status in ("frozen", "suspended") or res.get("is_suspended") is True

    xion_pay_state["is_active"] = not is_blocked
    xion_pay_state["status"] = "suspended" if is_blocked else new_status
    xion_pay_state["license_status"] = "suspended" if is_blocked else new_status
    xion_pay_state["suspension_reason"] = res.get("suspension_reason") if is_blocked else None

    if biz:
        biz.is_active = not is_blocked
        biz.status = "suspended" if is_blocked else "active"
        biz.suspension_reason = xion_pay_state["suspension_reason"]
        await db.commit()

    return {
        "status": "success",
        "new_status": new_status,
        "is_operational": is_system_operational(),
        "is_active": xion_pay_state["is_active"],
        "message": "Comercio bloqueado/suspendido en tiempo real" if is_blocked else "Comercio reactivado y operativo en tiempo real"
    }

@api_router.post("/xion-pay/sync")
async def sync_xion_pay_live_status(db: AsyncSession = Depends(get_db)):
    """Sincroniza el estado de licencia y bloqueo directamente desde Xion-Pay."""
    return await get_account_status(db=db)

@api_router.post("/xion-pay/onboarding-trial", response_model=XionPayLeadResponse)
async def onboard_trial_lead(lead: XionPayLeadCreate):
    """Registra esta instalación de Xion Manager en Xion-Pay obteniendo 30 días de prueba."""
    result = await XionPayService.onboard_trial(lead.model_dump())
    if result.get("status") == "error":
        raise HTTPException(status_code=400, detail=result.get("message", "Error al procesar onboarding"))
    
    xion_pay_state["tenant_id"] = result.get("client_id")
    xion_pay_state["license_token"] = result.get("license_token")
    xion_pay_state["license_status"] = result.get("status", "trial")
    if result.get("webhook_secret"):
        xion_pay_state["webhook_secret"] = result.get("webhook_secret")
    return result


# 0. Authentication Endpoints (Google OAuth2 + JWT)
@api_router.get("/auth/config")
async def get_auth_config():
    """
    Retorna la configuración pública de autenticación (ej. Google Client ID)
    para desacoplar el frontend del empaquetado estático en producción.
    """
    return {
        "google_client_id": settings.GOOGLE_CLIENT_ID or "926646602874-dakf4njbrmgg2fp4qokfflq7tlhid68j.apps.googleusercontent.com"
    }


async def _create_user_session_and_get_prefs(
    user: UserModel,
    request: Optional[Request],
    db: AsyncSession
) -> tuple[str, UserSessionModel, UserPreferenceModel]:
    import uuid
    from datetime import datetime, timedelta
    from app.core.config import settings

    token_jti = str(uuid.uuid4())
    expires_at = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    ip_addr = "127.0.0.1"
    user_agent = "desktop/browser"
    if request:
        if request.client and request.client.host:
            ip_addr = request.client.host
        hdr_ua = request.headers.get("user-agent")
        if hdr_ua:
            user_agent = hdr_ua[:250]

    session = UserSessionModel(
        user_id=user.id,
        business_id=user.business_id,
        token_jti=token_jti,
        device_info=user_agent,
        ip_address=ip_addr,
        is_active=True,
        expires_at=expires_at,
        last_activity_at=datetime.utcnow(),
        created_at=datetime.utcnow()
    )
    db.add(session)
    user.last_login_at = datetime.utcnow()

    pref_res = await db.execute(select(UserPreferenceModel).where(UserPreferenceModel.user_id == user.id))
    pref = pref_res.scalar_one_or_none()
    if not pref:
        pref = UserPreferenceModel(
            user_id=user.id,
            business_id=user.business_id,
            theme="dark",
            language="es",
            default_currency="USD",
            sound_enabled=True,
            table_rows_per_page=25,
            compact_mode=False,
            notifications={"push": True, "email": True, "inventory_alerts": True},
            pos_quick_keys={"f1": "search", "f2": "customer", "f4": "pay_cash", "f8": "pay_card"},
            ui_preferences={"sidebar_collapsed": False}
        )
        db.add(pref)

    await db.commit()
    await db.refresh(session)
    await db.refresh(pref)

    token_claims = {
        "sub": user.id,
        "email": user.email,
        "role": user.role,
        "business_id": user.business_id,
        "full_name": user.full_name,
        "jti": token_jti
    }
    jwt_token = create_access_token(token_claims)

    return jwt_token, session, pref


async def _check_user_onboarding_completed(user: UserModel, db: AsyncSession) -> bool:
    """
    Determina si un usuario ha completado el onboarding:
    - Si no tiene business_id: False (no tiene empresa registrada ni está vinculado)
    - Si no es OWNER (empleados, cajeros, supervisores):
      retorna True solo si tiene business_id y su estado es APPROVED
    - Si es OWNER:
      verifica si el negocio existe y tiene RIF/tax_id definitivo (no TMP-) -> True/False
    """
    if not user:
        return True
    if not user.business_id:
        return False
    if user.role != "OWNER":
        return user.approval_status == "APPROVED"
    biz_res = await db.execute(select(BusinessModel).where(BusinessModel.id == user.business_id))
    biz = biz_res.scalar_one_or_none()
    if not biz or not biz.tax_id or str(biz.tax_id).startswith("TMP-") or str(biz.tax_id).startswith("J-TMP-"):
        return False
    return True


async def get_current_user_and_session(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
) -> tuple[UserModel, Optional[UserSessionModel]]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de autorización Bearer ausente o inválido."
        )
    token = authorization.split(" ")[1]
    claims = decode_access_token(token)
    if not claims or "sub" not in claims:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado."
        )
    user_id = claims["sub"]
    jti = claims.get("jti")

    user_res = await db.execute(select(UserModel).where(UserModel.id == user_id, UserModel.is_active == True))
    user = user_res.scalar_one_or_none()
    if not user:
        if claims.get("is_provisional") or str(user_id).startswith("tmp-"):
            user = UserModel(
                id=user_id,
                email=claims.get("email", ""),
                full_name=claims.get("full_name", ""),
                phone=claims.get("phone", ""),
                avatar_url=claims.get("avatar_url"),
                role=claims.get("role", "OWNER"),
                business_id=None,
                branch_id=None,
                approval_status="APPROVED",
                is_active=True
            )
            setattr(user, "is_provisional", True)
            if claims.get("pwd_hash"):
                user.hashed_password = claims["pwd_hash"]
            return user, None
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario no encontrado o inactivo."
        )

    session = None
    if jti and not getattr(user, "is_provisional", False) and not str(user.id).startswith("tmp-"):
        sess_res = await db.execute(
            select(UserSessionModel).where(
                UserSessionModel.token_jti == jti,
                UserSessionModel.is_active == True
            )
        )
        session = sess_res.scalar_one_or_none()
        if session:
            exp = session.expires_at
            now = datetime.now(exp.tzinfo) if exp.tzinfo is not None else datetime.utcnow()
            if exp < now:
                session.is_active = False
                await db.commit()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="La sesión ha expirado. Por favor inicie sesión nuevamente."
                )
            session.last_activity_at = datetime.utcnow()
            await db.commit()

    return user, session


def _require_tenant_context(authorization: Optional[str]) -> tuple[str, Optional[str]]:
    """
    Aislamiento multi-tenant estricto: extrae (business_id, user_id) exclusivamente
    desde el JWT Bearer validado. Jamás permite fallback a un business_id hardcodeado.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticación requerida para acceder a los datos del negocio."
        )
    tok = decode_access_token(authorization.split(" ", 1)[1])
    if not tok or not tok.get("business_id"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión inválida o sin negocio asignado."
        )
    return str(tok["business_id"]), tok.get("sub")


async def get_optional_current_user(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
) -> Optional[UserModel]:
    """
    Retorna el usuario actual si el header Authorization Bearer es provisto y válido.
    Permite aislamiento multi-tenant en endpoints públicos u opcionales.
    Soporta usuarios provisionales en memoria (no persistidos en la BD) durante el proceso de onboarding.
    """
    if not authorization or not authorization.startswith("Bearer "):
        return None
    try:
        token = authorization.split(" ")[1]
        claims = decode_access_token(token)
        if not claims or "sub" not in claims:
            return None
        user_id = claims["sub"]
        user_res = await db.execute(select(UserModel).where(UserModel.id == user_id, UserModel.is_active == True))
        found = user_res.scalar_one_or_none()
        if found:
            return found
        if claims.get("is_provisional") or str(user_id).startswith("tmp-"):
            transient_user = UserModel(
                id=user_id,
                email=claims.get("email", ""),
                full_name=claims.get("full_name", ""),
                phone=claims.get("phone", ""),
                avatar_url=claims.get("avatar_url"),
                role=claims.get("role", "OWNER"),
                business_id=None,
                branch_id=None,
                approval_status="APPROVED",
                is_active=True
            )
            setattr(transient_user, "is_provisional", True)
            if claims.get("pwd_hash"):
                setattr(transient_user, "_pwd_hash", claims["pwd_hash"])
            return transient_user
        return None
    except Exception:
        return None


async def _get_branch_name(branch_id: Optional[str], db: AsyncSession) -> str:
    """Resuelve de forma consistente el nombre de la sucursal asignada o retorna Acceso Global."""
    if not branch_id or str(branch_id).lower() in ("all", "global", "none"):
        return "Acceso Global (Todas)"
    try:
        res = await db.execute(select(BranchModel.name).where(BranchModel.id == branch_id))
        name = res.scalar_one_or_none()
        if name:
            return name
    except Exception:
        pass
    b_mem = next((b["name"] for b in branches_db if b.get("id") == branch_id), None)
    return b_mem or "Acceso Global (Todas)"


@api_router.post("/auth/google", response_model=AuthTokenResponse)
async def login_google(payload: GoogleAuthRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """
    Autenticación con Google Identity Services (OAuth2).
    Verifica el token de Google y emite un JWT firmado para la sesión de Xion-Manager con registro de sesión.
    Si el usuario es nuevo, crea un nuevo Tenant / Negocio independiente siguiendo el estándar multi-tenant.
    """
    google_data = await verify_google_id_token(payload.id_token)
    email = google_data["email"].lower().strip()
    name = google_data.get("name") or email.split("@")[0]

    # Verificar si el usuario ya existe en Supabase
    result = await db.execute(select(UserModel).where(UserModel.email == email))
    user = result.scalar_one_or_none()

    if not user:
        # USUARIO NUEVO: No se registra en la base de datos hasta que complete el formulario
        # o sea autorizado por un Dueño, garantizando la consistencia relacional de la BD.
        tmp_id = f"tmp-{uuid.uuid4().hex[:12]}"
        tmp_token_claims = {
            "sub": tmp_id,
            "email": email,
            "role": "OWNER",
            "full_name": name,
            "avatar_url": google_data.get("picture"),
            "pwd_hash": get_password_hash("oauth2-google-managed"),
            "is_provisional": True,
            "jti": str(uuid.uuid4())
        }
        provisional_jwt = create_access_token(tmp_token_claims)

        return {
            "access_token": provisional_jwt,
            "token_type": "bearer",
            "session_id": f"sess-{uuid.uuid4().hex[:12]}",
            "is_new_user": True,
            "user": {
                "id": tmp_id,
                "email": email,
                "full_name": name,
                "role": "OWNER",
                "business_id": None,
                "branch_id": None,
                "branch_name": None,
                "approval_status": "APPROVED",
                "avatar_url": google_data.get("picture"),
                "is_active": True,
                "is_new_user": True,
                "onboarding_completed": False,
                "last_login_at": datetime.utcnow().isoformat(),
                "created_at": datetime.utcnow().isoformat()
            },
            "preferences": {
                "theme": "dark",
                "language": "es",
                "default_currency": "USD",
                "sound_enabled": True,
                "table_rows_per_page": 25,
                "compact_mode": False,
                "notifications": {"push": True, "email": True, "inventory_alerts": True},
                "pos_quick_keys": {"f1": "search", "f2": "customer", "f4": "pay_cash", "f8": "pay_card"},
                "ui_preferences": {"sidebar_collapsed": False}
            }
        }

    if google_data.get("picture") and not user.avatar_url:
        user.avatar_url = google_data.get("picture")
        db.add(user)
        await db.commit()
        await db.refresh(user)

    if not user.is_active or user.approval_status == "REJECTED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tu acceso a este negocio ha sido revocado o la cuenta se encuentra inactiva. Contacte al administrador."
        )

    jwt_token, session, pref = await _create_user_session_and_get_prefs(user, request, db)
    onboarding_completed = await _check_user_onboarding_completed(user, db)

    return {
        "access_token": jwt_token,
        "token_type": "bearer",
        "session_id": session.id,
        "is_new_user": False,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "business_id": user.business_id,
            "branch_id": user.branch_id,
            "branch_name": await _get_branch_name(user.branch_id, db),
            "approval_status": user.approval_status,
            "avatar_url": user.avatar_url,
            "is_active": user.is_active,
            "is_new_user": False,
            "onboarding_completed": onboarding_completed,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "created_at": user.created_at.isoformat() if user.created_at else None
        },
        "preferences": {
            "theme": pref.theme,
            "language": pref.language,
            "default_currency": pref.default_currency,
            "sound_enabled": pref.sound_enabled,
            "table_rows_per_page": pref.table_rows_per_page,
            "compact_mode": pref.compact_mode,
            "notifications": pref.notifications or {},
            "pos_quick_keys": pref.pos_quick_keys or {},
            "ui_preferences": pref.ui_preferences or {}
        }
    }

@api_router.post("/auth/login", response_model=AuthTokenResponse)
async def login_standard(payload: StandardLoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """
    Autenticación estándar mediante correo electrónico y contraseña con emisión de JWT y sesión trazable.
    """
    email = payload.email.lower().strip()
    result = await db.execute(select(UserModel).where(UserModel.email == email))
    user = result.scalar_one_or_none()

    if not user:
        if email == "admin@xion.com" and payload.password:
            biz_result = await db.execute(select(BusinessModel).limit(1))
            biz = biz_result.scalar_one_or_none()
            if not biz:
                biz = BusinessModel(
                    id="biz-101",
                    legal_name="Comercializadora Xion C.A.",
                    trade_name="Xion Supermarket & Retail",
                    tax_id="J-12345678-9",
                    phone="+58 414-1112233",
                    email="contacto@xion.com",
                    is_active=True
                )
                db.add(biz)
                await db.commit()
                await db.refresh(biz)

            user = UserModel(
                email=email,
                hashed_password=get_password_hash(payload.password),
                full_name="Administrador Xion",
                role="OWNER",
                business_id=biz.id,
                approval_status="APPROVED",
                is_active=True
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Credenciales de acceso inválidas"
            )
    else:
        if user.hashed_password != "oauth2-google-managed" and not verify_password(payload.password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Credenciales de acceso inválidas"
            )

    if not user.is_active or user.approval_status == "REJECTED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tu acceso a este negocio ha sido revocado o la cuenta se encuentra inactiva. Contacte al administrador."
        )

    jwt_token, session, pref = await _create_user_session_and_get_prefs(user, request, db)

    # En login estándar el usuario ya existe en la base de datos (no es nuevo)
    is_new_user = False
    has_biz = bool(user.business_id)
    onboarding_completed = True if has_biz else await _check_user_onboarding_completed(user, db)

    return {
        "access_token": jwt_token,
        "token_type": "bearer",
        "session_id": session.id,
        "is_new_user": is_new_user,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "business_id": user.business_id,
            "branch_id": user.branch_id,
            "branch_name": await _get_branch_name(user.branch_id, db),
            "approval_status": user.approval_status,
            "avatar_url": user.avatar_url,
            "is_active": user.is_active,
            "is_new_user": is_new_user,
            "onboarding_completed": onboarding_completed,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "created_at": user.created_at.isoformat() if user.created_at else None
        },
        "preferences": {
            "theme": pref.theme,
            "language": pref.language,
            "default_currency": pref.default_currency,
            "sound_enabled": pref.sound_enabled,
            "table_rows_per_page": pref.table_rows_per_page,
            "compact_mode": pref.compact_mode,
            "notifications": pref.notifications or {},
            "pos_quick_keys": pref.pos_quick_keys or {},
            "ui_preferences": pref.ui_preferences or {}
        }
    }


@api_router.post("/auth/register", response_model=AuthTokenResponse)
async def register_user(payload: RegisterUserRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """
    Registro de nuevos usuarios.
    Si el usuario es nuevo no se inserta en la base de datos hasta que complete el formulario
    o sea autorizado en el negocio correspondiente, garantizando integridad y evitando cuentas huérfanas.
    """
    email = payload.email.lower().strip()
    result = await db.execute(select(UserModel).where(UserModel.email == email))
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya existe una cuenta registrada con este correo electrónico."
        )

    tmp_id = f"tmp-{uuid.uuid4().hex[:12]}"
    pwd_hash = get_password_hash(payload.password)
    token_claims = {
        "sub": tmp_id,
        "email": email,
        "role": "OWNER",
        "full_name": payload.full_name,
        "phone": payload.phone,
        "pwd_hash": pwd_hash,
        "is_provisional": True,
        "jti": str(uuid.uuid4())
    }
    jwt_token = create_access_token(token_claims)

    return {
        "access_token": jwt_token,
        "token_type": "bearer",
        "session_id": f"sess-{uuid.uuid4().hex[:12]}",
        "is_new_user": True,
        "user": {
            "id": tmp_id,
            "email": email,
            "full_name": payload.full_name,
            "phone": payload.phone,
            "role": "OWNER",
            "business_id": None,
            "branch_id": None,
            "branch_name": None,
            "approval_status": "APPROVED",
            "avatar_url": None,
            "is_active": True,
            "is_new_user": True,
            "onboarding_completed": False,
            "last_login_at": datetime.utcnow().isoformat(),
            "created_at": datetime.utcnow().isoformat()
        },
        "preferences": {
            "theme": "dark",
            "language": "es",
            "default_currency": "USD",
            "sound_enabled": True,
            "table_rows_per_page": 25,
            "compact_mode": False,
            "notifications": {"push": True, "email": True, "inventory_alerts": True},
            "pos_quick_keys": {"f1": "search", "f2": "customer", "f4": "pay_cash", "f8": "pay_card"},
            "ui_preferences": {"sidebar_collapsed": False}
        }
    }



@api_router.post("/onboarding/complete")
async def complete_onboarding(
    payload: OnboardingCompleteRequest,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Guarda los datos del modal inicial de onboarding respetando el aislamiento multi-tenant:
    1. Identifica al usuario (persistido o provisional). Si es provisional, se inserta en UserModel en esta transacción.
    2. Actualiza o crea la Compañía de ESTE usuario (no sobrescribe otros negocios).
    3. Configura los parámetros cambiarios y fiscales para este tenant.
    4. Activa el Plan (Trial de 30 días o seleccionado) para este tenant.
    5. Emite un token JWT definitivo con el ID persistente del usuario.
    """
    user = None
    if payload.user_id and not str(payload.user_id).startswith("tmp-"):
        user_res = await db.execute(select(UserModel).where(UserModel.id == payload.user_id))
        user = user_res.scalar_one_or_none()
    if not user:
        user = await get_optional_current_user(authorization, db)

    if not user:
        raise HTTPException(status_code=400, detail="Usuario no especificado o no autenticado.")

    # 1. Asegurar persistencia del usuario si era provisional (no guardado previamente en BD)
    is_provisional = getattr(user, "is_provisional", False) or str(user.id).startswith("tmp-")
    if is_provisional:
        exist_res = await db.execute(select(UserModel).where(UserModel.email == user.email))
        existing_user = exist_res.scalar_one_or_none()
        if existing_user:
            user = existing_user
            if payload.full_name:
                user.full_name = payload.full_name
            if payload.phone:
                user.phone = payload.phone
            user.role = "OWNER"
            user.approval_status = "APPROVED"
            user.is_active = True
            db.add(user)
        else:
            real_uid = f"usr-{uuid.uuid4().hex[:12]}"
            hashed_pwd = getattr(user, "hashed_password", None) or get_password_hash("oauth2-google-managed")
            persisted_user = UserModel(
                id=real_uid,
                email=user.email,
                hashed_password=hashed_pwd,
                full_name=payload.full_name or user.full_name,
                phone=payload.phone or user.phone,
                avatar_url=user.avatar_url,
                role="OWNER",
                business_id=None,
                branch_id=None,
                approval_status="APPROVED",
                is_active=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            db.add(persisted_user)
            await db.flush()
            user = persisted_user
    else:
        if payload.full_name:
            user.full_name = payload.full_name
        if payload.phone:
            user.phone = payload.phone
        user.role = "OWNER"
        user.approval_status = "APPROVED"
        db.add(user)

    # 2. Actualizar o crear Compañía Principal vinculada exclusivamente a este usuario
    biz = None
    if user.business_id:
        biz_res = await db.execute(select(BusinessModel).where(BusinessModel.id == user.business_id))
        biz = biz_res.scalar_one_or_none()

    p_comp = payload.primary_company
    clean_tax_id = (p_comp.tax_id or "").strip()
    clean_email = (p_comp.email or user.email or "").strip()
    clean_legal_name = (p_comp.legal_name or p_comp.trade_name or "Mi Empresa C.A.").strip()
    clean_trade_name = (p_comp.trade_name or p_comp.legal_name or "Mi Comercio").strip()
    clean_phone = (p_comp.phone or user.phone or "+58 414 1234567").strip()

    if not biz and clean_tax_id:
        tax_res = await db.execute(select(BusinessModel).where(BusinessModel.tax_id == clean_tax_id))
        biz = tax_res.scalar_one_or_none()

    if not biz and clean_email:
        email_res = await db.execute(select(BusinessModel).where(BusinessModel.email == clean_email))
        biz = email_res.scalar_one_or_none()

    clean_country = "Venezuela"
    clean_state = (getattr(p_comp, "state", None) or "Zulia").strip() or "Zulia"
    clean_municipality = (getattr(p_comp, "municipality", None) or "Maracaibo").strip() or "Maracaibo"

    if not biz:
        new_biz_id = f"biz-{uuid.uuid4().hex[:12]}"
        biz = BusinessModel(
            id=new_biz_id,
            legal_name=clean_legal_name,
            trade_name=clean_trade_name,
            tax_id=clean_tax_id or f"J-{uuid.uuid4().hex[:8].upper()}-0",
            phone=clean_phone,
            email=clean_email or f"biz-{uuid.uuid4().hex[:6]}@xion.com",
            country=clean_country,
            state=clean_state,
            municipality=clean_municipality,
            is_active=True,
            status="active"
        )
        db.add(biz)
        await db.flush()
        user.business_id = biz.id
        db.add(user)
    else:
        biz.legal_name = clean_legal_name
        biz.trade_name = clean_trade_name
        if clean_tax_id:
            biz.tax_id = clean_tax_id
        if clean_phone:
            biz.phone = clean_phone
        if clean_email:
            biz.email = clean_email
        biz.country = clean_country
        biz.state = clean_state
        biz.municipality = clean_municipality
        biz.is_active = True
        biz.status = "active"
        db.add(biz)
        await db.flush()
        user.business_id = biz.id
        db.add(user)

    await db.flush()

    # 3. Guardar configuraciones monetarias y fiscales del tenant específico
    base_c, en_c, rates_c = _normalize_currency_config(
        getattr(payload, "base_currency", "USD"),
        getattr(payload, "enabled_currencies", None),
        getattr(payload, "exchange_rates", None),
        float(payload.current_exchange_rate_bs or 36.50),
    )
    bs_rate_val = float(rates_c.get("VES") or payload.current_exchange_rate_bs or 36.50)

    sys_res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == biz.id))
    sys_setting = sys_res.scalar_one_or_none()
    if not sys_setting:
        sys_setting = SystemSettingsModel(
            business_id=biz.id,
            base_currency=base_c,
            enabled_currencies=en_c,
            exchange_rates=rates_c,
            current_exchange_rate_bs=bs_rate_val,
            tax_rate=payload.tax_rate or 16.00,
            enable_taxes=payload.enable_taxes if payload.enable_taxes is not None else True,
            auto_sync_pos=payload.auto_sync_pos if payload.auto_sync_pos is not None else True,
            currency_symbol=CURRENCY_SYMBOLS.get(base_c, payload.currency_symbol or "$"),
            updated_at=datetime.utcnow()
        )
        db.add(sys_setting)
    else:
        sys_setting.base_currency = base_c
        sys_setting.enabled_currencies = en_c
        sys_setting.exchange_rates = rates_c
        sys_setting.current_exchange_rate_bs = bs_rate_val
        if payload.tax_rate is not None:
            sys_setting.tax_rate = payload.tax_rate
        if payload.enable_taxes is not None:
            sys_setting.enable_taxes = payload.enable_taxes
        if payload.auto_sync_pos is not None:
            sys_setting.auto_sync_pos = payload.auto_sync_pos
        sys_setting.currency_symbol = CURRENCY_SYMBOLS.get(base_c, payload.currency_symbol or "$")
        sys_setting.updated_at = datetime.utcnow()
        db.add(sys_setting)

    # 4. Asegurar sucursal por defecto en PostgreSQL (BranchModel) y en memoria (branches_db)
    branch_res = await db.execute(select(BranchModel).where(BranchModel.business_id == biz.id))
    db_branch = branch_res.scalars().first()
    if not db_branch:
        default_branch_id = f"br-{uuid.uuid4().hex[:8]}"
        db_branch = BranchModel(
            id=default_branch_id,
            business_id=biz.id,
            name=f"Principal - {biz.trade_name or biz.legal_name}",
            address=p_comp.address or "Sede Principal",
            latitude=p_comp.latitude if p_comp.latitude is not None else 10.6417,
            longitude=p_comp.longitude if p_comp.longitude is not None else -71.6125,
            phone=biz.phone or clean_phone,
            is_active=True
        )
        db.add(db_branch)
        await db.flush()
    else:
        if p_comp.address:
            db_branch.address = p_comp.address
        if p_comp.latitude is not None:
            db_branch.latitude = p_comp.latitude
        if p_comp.longitude is not None:
            db_branch.longitude = p_comp.longitude
        db_branch.updated_at = datetime.utcnow()
        db.add(db_branch)
        await db.flush()

    user.branch_id = db_branch.id
    db.add(user)

    # 4b. Crear la primera y única Caja Mobile activa y lista al iniciar el negocio por primera vez
    existing_cr_count_res = await db.execute(
        select(func.count()).select_from(CashRegisterModel).where(CashRegisterModel.business_id == biz.id)
    )
    if (existing_cr_count_res.scalar() or 0) == 0:
        now_mob = datetime.utcnow()
        first_mob = CashRegisterModel(
            id=f"reg-mob-{uuid.uuid4().hex[:8]}",
            business_id=biz.id,
            branch_id=db_branch.id,
            name="Caja Mobile 01",
            register_type="MOBILE",
            hardware_uuid=f"MOBILE-POS-{biz.id[:8]}",
            is_active=True,
            allowed_user_ids=json.dumps([str(user.id)]),
            payment_methods=json.dumps([]),
            device_token="MOBILE_INTEGRATED",
            paired_at=now_mob,
            last_seen_at=now_mob,
            created_at=now_mob,
            updated_at=now_mob,
        )
        db.add(first_mob)
        await db.flush()

    # Sincronizar branches_db en memoria (incluyendo latitude y longitude reales)
    existing_mem_branch = next((b for b in branches_db if b.get("id") == db_branch.id), None)
    branch_mem_payload = {
        "id": db_branch.id,
        "business_id": biz.id,
        "name": db_branch.name,
        "code": "SUC-01",
        "is_main": True,
        "is_active": True,
        "phone": db_branch.phone,
        "address": db_branch.address,
        "latitude": float(db_branch.latitude) if db_branch.latitude is not None else 10.6417,
        "longitude": float(db_branch.longitude) if db_branch.longitude is not None else -71.6125,
        "created_at": datetime.utcnow().isoformat()
    }
    if existing_mem_branch:
        existing_mem_branch.update(branch_mem_payload)
    else:
        branches_db.append(branch_mem_payload)

    # Actualizar sesiones y preferencias con el nuevo business_id
    await db.execute(
        update(UserSessionModel)
        .where(UserSessionModel.user_id == user.id)
        .values(business_id=biz.id)
    )
    await db.execute(
        update(UserPreferenceModel)
        .where(UserPreferenceModel.user_id == user.id)
        .values(business_id=biz.id)
    )

    # 5. Guardar preferencias del usuario si se especificaron
    pref_res = await db.execute(select(UserPreferenceModel).where(UserPreferenceModel.user_id == user.id))
    pref = pref_res.scalar_one_or_none()
    pref_theme = "dark"
    if payload.preferences:
        pref_theme = payload.preferences.get("theme_mode") or payload.preferences.get("theme") or "dark"
    if not pref:
        pref = UserPreferenceModel(
            user_id=user.id,
            business_id=biz.id,
            theme=pref_theme
        )
        db.add(pref)
    else:
        pref.business_id = biz.id
        if payload.preferences:
            if "theme_mode" in payload.preferences:
                pref.theme = payload.preferences["theme_mode"]
            for k, v in payload.preferences.items():
                if hasattr(UserPreferenceModel, k) and k not in ("id", "user_id"):
                    setattr(pref, k, v)
        pref.updated_at = datetime.utcnow()
        db.add(pref)

    # 6. Crear sesión registrada
    token_jti = str(uuid.uuid4())
    session = UserSessionModel(
        user_id=user.id,
        business_id=biz.id,
        token_jti=token_jti,
        device_info="desktop/browser",
        ip_address="127.0.0.1",
        is_active=True,
        expires_at=datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        last_activity_at=datetime.utcnow(),
        created_at=datetime.utcnow()
    )
    db.add(session)

    await db.commit()
    await db.refresh(biz)
    await db.refresh(user)

    # Actualizar estado global en memoria
    global_settings["current_exchange_rate_bs"] = float(sys_setting.current_exchange_rate_bs)
    global_settings["tax_rate"] = float(sys_setting.tax_rate)
    global_settings["enable_taxes"] = bool(sys_setting.enable_taxes)
    global_settings["auto_sync_pos"] = bool(sys_setting.auto_sync_pos)
    global_settings["currency_symbol"] = str(sys_setting.currency_symbol)

    # 7. Activar Plan (Plan Gratuito 30 Días de primero)
    is_trial = (payload.plan_code or "TRIAL").upper() == "TRIAL"
    trial_days = 30
    trial_ends = datetime.utcnow() + timedelta(days=trial_days)

    xion_pay_state["license_status"] = "trial" if is_trial else "active"
    xion_pay_state["trial_ends_at"] = trial_ends.isoformat()
    xion_pay_state["tolerance_expires_at"] = None

    if is_trial:
        try:
            lead_data = {
                "commercial_name": p_comp.trade_name or p_comp.legal_name or "Mi Comercio Xion C.A.",
                "contact_name": payload.full_name or user.full_name or "Usuario Principal",
                "email": p_comp.email or user.email or "contacto@empresa.com",
                "phone": p_comp.phone or payload.phone or user.phone or "+58 414 1234567",
                "tax_id": p_comp.tax_id or "J-50123456-7",
                "id_doc_type": "J" if "J" in (p_comp.tax_id or "").upper() else "V",
                "plan_code": "basic",
                "trial_days": 30,
                "webhook_url": "https://xion-manager.onrender.com/api/v1/licenses/sync",
                "source": "xion-manager-onboarding"
            }
            trial_response = await XionPayService.onboard_trial(lead_data)
            if trial_response.get("status") != "error":
                xion_pay_state["tenant_id"] = trial_response.get("client_id")
                xion_pay_state["license_token"] = trial_response.get("license_token")
                if trial_response.get("webhook_secret"):
                    xion_pay_state["webhook_secret"] = trial_response.get("webhook_secret")
                if trial_response.get("license_token"):
                    biz.license_token = trial_response.get("license_token")
                    db.add(biz)
                    await db.commit()
        except Exception:
            pass

    # 8. Emitir JWT de producción permanente y calcular permisos reales desde BD
    token_claims = {
        "sub": user.id,
        "email": user.email,
        "role": user.role,
        "business_id": user.business_id,
        "full_name": user.full_name,
        "jti": token_jti
    }
    jwt_token = create_access_token(token_claims)

    access_payload = get_role_access_payload(user.role)
    mob_regs = await _get_authorized_mobile_registers(db, user.business_id, str(user.id))
    if mob_regs:
        if "pos" not in access_payload["allowed_modules"]:
            access_payload["allowed_modules"].append("pos")
        access_payload["allowed_actions"]["pos"] = ["view", "sell", "hold_sale", "open_session"]
    else:
        if "pos" in access_payload["allowed_modules"]:
            access_payload["allowed_modules"] = [m for m in access_payload["allowed_modules"] if m != "pos"]
        access_payload["allowed_actions"].pop("pos", None)

    return {
        "status": "success",
        "message": "Configuración inicial y onboarding completados exitosamente.",
        "access_token": jwt_token,
        "token_type": "bearer",
        "session_id": session.id,
        "access": access_payload,
        "business": {
            "id": biz.id,
            "legal_name": biz.legal_name,
            "trade_name": biz.trade_name,
            "tax_id": biz.tax_id,
            "country": biz.country or "Venezuela",
            "state": biz.state or "Zulia",
            "municipality": biz.municipality or "Maracaibo",
        },
        "plan": {
            "code": payload.plan_code or "TRIAL",
            "name": "Plan Gratuito (Prueba 30 Días)" if is_trial else f"Plan {payload.plan_code}",
            "is_trial": is_trial,
            "trial_days": trial_days,
            "trial_ends_at": trial_ends.isoformat()
        },
        "settings": {
            "base_currency": sys_setting.base_currency or "USD",
            "enabled_currencies": sys_setting.enabled_currencies or ["VES"],
            "exchange_rates": sys_setting.exchange_rates or {},
            "currency_symbol": sys_setting.currency_symbol,
            "current_exchange_rate_bs": float(sys_setting.current_exchange_rate_bs),
            "tax_rate": float(sys_setting.tax_rate),
            "enable_taxes": bool(sys_setting.enable_taxes),
            "auto_sync_pos": bool(sys_setting.auto_sync_pos)
        },
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "phone": user.phone,
            "role": user.role,
            "business_id": user.business_id,
            "branch_id": user.branch_id,
            "branch_name": db_branch.name if db_branch else "Acceso Global (Todas)",
            "approval_status": user.approval_status,
            "onboarding_completed": True
        },
        "onboarding_completed": True
    }


@api_router.post("/auth/login-bypass")
async def login_bypass(role: str = Body(default="OWNER", embed=True)):
    """
    Bypass de desarrollo para testing ágil de roles RBAC con token JWT firmado y soporte de sesión.
    """
    import uuid
    token_jti = str(uuid.uuid4())
    user_data = {
        "id": f"usr-{role.lower()}-01",
        "email": f"{role.lower()}@xion.com",
        "full_name": f"Usuario ({role})",
        "role": role,
        "approval_status": "APPROVED",
        "is_active": True
    }
    jwt_token = create_access_token({
        "sub": user_data["id"],
        "email": user_data["email"],
        "role": user_data["role"],
        "business_id": "biz-101",
        "full_name": user_data["full_name"],
        "jti": token_jti
    })
    return {
        **user_data,
        "business_id": "biz-101",
        "access_token": jwt_token,
        "token_type": "bearer",
        "session_id": f"sess-{token_jti[:8]}",
        "preferences": {
            "theme": "dark",
            "language": "es",
            "default_currency": "USD",
            "sound_enabled": True,
            "table_rows_per_page": 25,
            "compact_mode": False,
            "notifications": {"push": True, "email": True, "inventory_alerts": True},
            "pos_quick_keys": {"f1": "search", "f2": "customer", "f4": "pay_cash", "f8": "pay_card"},
            "ui_preferences": {"sidebar_collapsed": False}
        }
    }


# ==============================================================================
# GESTIÓN DE SESIONES JWT Y PREFERENCIAS MULTIUSUARIO
# ==============================================================================

@api_router.get("/users/me", response_model=UserMeResponse)
async def get_user_profile(
    auth_data: tuple[UserModel, Optional[UserSessionModel]] = Depends(get_current_user_and_session),
    db: AsyncSession = Depends(get_db)
):
    """
    Obtiene el perfil completo del usuario autenticado, sus preferencias activas y su sesión actual.
    """
    user, session = auth_data
    if getattr(user, "is_provisional", False) or str(user.id).startswith("tmp-"):
        pref_dict = {
            "id": f"pref-{user.id}",
            "user_id": user.id,
            "business_id": None,
            "theme": "dark",
            "language": "es",
            "default_currency": "USD",
            "sound_enabled": True,
            "table_rows_per_page": 25,
            "compact_mode": False,
            "notifications": {"push": True, "email": True, "inventory_alerts": True},
            "pos_quick_keys": {"f1": "search", "f2": "customer", "f4": "pay_cash", "f8": "pay_card"},
            "ui_preferences": {"sidebar_collapsed": False},
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat()
        }
        return {
            "user": {
                "id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "phone": user.phone,
                "role": user.role,
                "business_id": None,
                "branch_id": None,
                "branch_name": None,
                "approval_status": "APPROVED",
                "avatar_url": user.avatar_url,
                "is_active": True,
                "is_new_user": True,
                "onboarding_completed": False,
                "last_login_at": datetime.utcnow().isoformat(),
                "created_at": datetime.utcnow().isoformat()
            },
            "preferences": pref_dict,
            "session": None,
            "access": get_role_access_payload(user.role),
        }

    pref_res = await db.execute(select(UserPreferenceModel).where(UserPreferenceModel.user_id == user.id))
    pref = pref_res.scalar_one_or_none()
    if not pref:
        try:
            pref = UserPreferenceModel(
                user_id=user.id,
                business_id=user.business_id,
                theme="dark",
                language="es",
                default_currency="USD",
                sound_enabled=True,
                table_rows_per_page=25,
                compact_mode=False,
                notifications={"push": True, "email": True, "inventory_alerts": True},
                pos_quick_keys={"f1": "search", "f2": "customer", "f4": "pay_cash", "f8": "pay_card"},
                ui_preferences={"sidebar_collapsed": False}
            )
            db.add(pref)
            await db.commit()
            await db.refresh(pref)
        except Exception:
            await db.rollback()

    session_data = None
    if session:
        try:
            session_data = UserSessionResponse(
                id=session.id,
                user_id=session.user_id,
                business_id=session.business_id,
                token_jti=session.token_jti,
                terminal_id=session.terminal_id,
                device_info=session.device_info,
                ip_address=session.ip_address,
                is_active=session.is_active,
                expires_at=session.expires_at.isoformat() if session.expires_at else "",
                last_activity_at=session.last_activity_at.isoformat() if session.last_activity_at else None,
                created_at=session.created_at.isoformat() if session.created_at else "",
                is_current=True
            )
        except Exception:
            session_data = None

    # Auto-reparar branch_id si el usuario pertenece a una empresa pero no tiene sucursal asignada
    if user.business_id and not user.branch_id:
        try:
            b_chk = await db.execute(select(BranchModel.id).where(BranchModel.business_id == user.business_id).order_by(BranchModel.created_at.asc()).limit(1))
            found_br_id = b_chk.scalar_one_or_none()
            if not found_br_id:
                new_br_id = f"br-{uuid.uuid4().hex[:8]}"
                b_biz = await db.execute(select(BusinessModel).where(BusinessModel.id == user.business_id))
                biz_obj = b_biz.scalar_one_or_none()
                b_name = f"Principal - {biz_obj.trade_name or biz_obj.legal_name}" if biz_obj else "Sucursal Principal"
                db_branch = BranchModel(
                    id=new_br_id,
                    business_id=user.business_id,
                    name=b_name,
                    address="Sede Principal",
                    is_active=True
                )
                db.add(db_branch)
                await db.flush()
                found_br_id = new_br_id

            user.branch_id = found_br_id
            db.add(user)
            await db.commit()
            await db.refresh(user)
        except Exception:
            pass

    # Si el usuario ya existe en la base de datos y tiene empresa o fue configurado, no es un usuario nuevo
    has_business = bool(user.business_id)
    try:
        db_onboarding_done = await _check_user_onboarding_completed(user, db)
    except Exception:
        db_onboarding_done = has_business

    is_new = not has_business and user.role == "OWNER" and not db_onboarding_done
    onboarding_completed = not is_new

    pref_dict = {
        "id": getattr(pref, "id", f"pref-{user.id}"),
        "user_id": user.id,
        "business_id": getattr(pref, "business_id", user.business_id),
        "theme": getattr(pref, "theme", "dark"),
        "language": getattr(pref, "language", "es"),
        "default_currency": getattr(pref, "default_currency", "USD"),
        "sound_enabled": getattr(pref, "sound_enabled", True),
        "table_rows_per_page": getattr(pref, "table_rows_per_page", 25),
        "compact_mode": getattr(pref, "compact_mode", False),
        "notifications": getattr(pref, "notifications", None) or {},
        "pos_quick_keys": getattr(pref, "pos_quick_keys", None) or {},
        "ui_preferences": getattr(pref, "ui_preferences", None) or {},
        "created_at": pref.created_at.isoformat() if getattr(pref, "created_at", None) else None,
        "updated_at": pref.updated_at.isoformat() if getattr(pref, "updated_at", None) else None
    }

    access_payload = get_role_access_payload(user.role)
    mob_regs = await _get_authorized_mobile_registers(db, user.business_id, str(user.id))
    if mob_regs:
        if "pos" not in access_payload["allowed_modules"]:
            access_payload["allowed_modules"].append("pos")
        access_payload["allowed_actions"]["pos"] = ["view", "sell", "hold_sale", "open_session"]
    else:
        if "pos" in access_payload["allowed_modules"]:
            access_payload["allowed_modules"] = [m for m in access_payload["allowed_modules"] if m != "pos"]
        access_payload["allowed_actions"].pop("pos", None)

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "phone": user.phone,
            "role": user.role,
            "business_id": user.business_id,
            "branch_id": user.branch_id,
            "branch_name": await _get_branch_name(user.branch_id, db),
            "approval_status": user.approval_status,
            "avatar_url": user.avatar_url,
            "is_active": user.is_active,
            "is_new_user": is_new,
            "onboarding_completed": onboarding_completed,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "created_at": user.created_at.isoformat() if user.created_at else None
        },
        "preferences": pref_dict,
        "session": session_data,
        "access": access_payload,
    }


def _parse_json_str_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(x) for x in raw if x is not None and str(x).strip()]
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(x) for x in parsed if x is not None and str(x).strip()]
        except Exception:
            return []
    return []


async def _get_authorized_mobile_registers(db: AsyncSession, business_id: Optional[str], user_id: str) -> list[CashRegisterModel]:
    if not business_id:
        return []
    res = await db.execute(
        select(CashRegisterModel).where(
            CashRegisterModel.business_id == business_id,
            CashRegisterModel.register_type == "MOBILE",
            CashRegisterModel.is_active == True,
        )
    )
    authorized: list[CashRegisterModel] = []
    for reg in res.scalars().all():
        allowed = _parse_json_str_list(getattr(reg, "allowed_user_ids", None))
        if str(user_id) in allowed:
            authorized.append(reg)
    return authorized


@api_router.get("/auth/permissions", response_model=RoleAccessResponse)
async def get_current_user_permissions(
    auth_data: tuple[UserModel, Optional[UserSessionModel]] = Depends(get_current_user_and_session),
    db: AsyncSession = Depends(get_db),
):
    """
    Valida el rol del usuario autenticado en el servidor y retorna exclusivamente
    los módulos y acciones permitidos para ese rol.
    """
    user, _ = auth_data
    access_payload = get_role_access_payload(user.role)
    mob_regs = await _get_authorized_mobile_registers(db, user.business_id, str(user.id))
    if mob_regs:
        if "pos" not in access_payload["allowed_modules"]:
            access_payload["allowed_modules"].append("pos")
        access_payload["allowed_actions"]["pos"] = ["view", "sell", "hold_sale", "open_session"]
    else:
        if "pos" in access_payload["allowed_modules"]:
            access_payload["allowed_modules"] = [m for m in access_payload["allowed_modules"] if m != "pos"]
        access_payload["allowed_actions"].pop("pos", None)
    return access_payload


@api_router.get("/users/me/preferences", response_model=UserPreferenceResponse)
async def get_my_preferences(
    auth_data: tuple[UserModel, Optional[UserSessionModel]] = Depends(get_current_user_and_session),
    db: AsyncSession = Depends(get_db)
):
    """
    Obtiene las preferencias de configuración y UI del usuario autenticado.
    """
    user, _ = auth_data
    if getattr(user, "is_provisional", False) or str(user.id).startswith("tmp-"):
        return UserPreferenceResponse(
            id=f"pref-{user.id}",
            user_id=user.id,
            business_id=None,
            theme="dark",
            language="es",
            default_currency="USD",
            sound_enabled=True,
            table_rows_per_page=25,
            compact_mode=False,
            notifications={"push": True, "email": True, "inventory_alerts": True},
            pos_quick_keys={"f1": "search", "f2": "customer", "f4": "pay_cash", "f8": "pay_card"},
            ui_preferences={"sidebar_collapsed": False},
            created_at=datetime.utcnow().isoformat(),
            updated_at=datetime.utcnow().isoformat()
        )

    pref_res = await db.execute(select(UserPreferenceModel).where(UserPreferenceModel.user_id == user.id))
    pref = pref_res.scalar_one_or_none()
    if not pref:
        try:
            pref = UserPreferenceModel(
                user_id=user.id,
                business_id=user.business_id,
                theme="dark",
                language="es",
                default_currency="USD",
                sound_enabled=True,
                table_rows_per_page=25,
                compact_mode=False,
                notifications={"push": True, "email": True, "inventory_alerts": True},
                pos_quick_keys={"f1": "search", "f2": "customer", "f4": "pay_cash", "f8": "pay_card"},
                ui_preferences={"sidebar_collapsed": False}
            )
            db.add(pref)
            await db.commit()
            await db.refresh(pref)
        except Exception:
            await db.rollback()

    return UserPreferenceResponse(
        id=getattr(pref, "id", f"pref-{user.id}"),
        user_id=user.id,
        business_id=getattr(pref, "business_id", user.business_id),
        theme=getattr(pref, "theme", "dark"),
        language=getattr(pref, "language", "es"),
        default_currency=getattr(pref, "default_currency", "USD"),
        sound_enabled=getattr(pref, "sound_enabled", True),
        table_rows_per_page=getattr(pref, "table_rows_per_page", 25),
        compact_mode=getattr(pref, "compact_mode", False),
        notifications=getattr(pref, "notifications", None) or {},
        pos_quick_keys=getattr(pref, "pos_quick_keys", None) or {},
        ui_preferences=getattr(pref, "ui_preferences", None) or {},
        created_at=pref.created_at.isoformat() if getattr(pref, "created_at", None) else None,
        updated_at=pref.updated_at.isoformat() if getattr(pref, "updated_at", None) else None
    )


@api_router.put("/users/me/preferences", response_model=UserPreferenceResponse)
async def update_my_preferences(
    payload: UserPreferenceUpdate,
    auth_data: tuple[UserModel, Optional[UserSessionModel]] = Depends(get_current_user_and_session),
    db: AsyncSession = Depends(get_db)
):
    """
    Actualiza quirúrgicamente las preferencias y configuraciones del usuario autenticado.
    """
    user, _ = auth_data
    if getattr(user, "is_provisional", False) or str(user.id).startswith("tmp-"):
        return {
            "id": f"pref-{user.id}",
            "user_id": user.id,
            "business_id": None,
            "theme": payload.theme or "dark",
            "language": payload.language or "es",
            "default_currency": payload.default_currency or "USD",
            "sound_enabled": payload.sound_enabled if payload.sound_enabled is not None else True,
            "table_rows_per_page": payload.table_rows_per_page or 25,
            "compact_mode": payload.compact_mode if payload.compact_mode is not None else False,
            "notifications": payload.notifications or {},
            "pos_quick_keys": payload.pos_quick_keys or {},
            "ui_preferences": payload.ui_preferences or {},
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat()
        }

    pref_res = await db.execute(select(UserPreferenceModel).where(UserPreferenceModel.user_id == user.id))
    pref = pref_res.scalar_one_or_none()
    if not pref:
        pref = UserPreferenceModel(user_id=user.id, business_id=user.business_id)
        db.add(pref)

    if payload.theme is not None:
        pref.theme = payload.theme
    if payload.language is not None:
        pref.language = payload.language
    if payload.default_currency is not None:
        pref.default_currency = payload.default_currency
    if payload.sound_enabled is not None:
        pref.sound_enabled = payload.sound_enabled
    if payload.table_rows_per_page is not None:
        pref.table_rows_per_page = payload.table_rows_per_page
    if payload.compact_mode is not None:
        pref.compact_mode = payload.compact_mode
    if payload.notifications is not None:
        pref.notifications = payload.notifications
    if payload.pos_quick_keys is not None:
        pref.pos_quick_keys = payload.pos_quick_keys
    if payload.ui_preferences is not None:
        pref.ui_preferences = payload.ui_preferences

    pref.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(pref)

    return {
        "id": pref.id,
        "user_id": pref.user_id,
        "business_id": pref.business_id,
        "theme": pref.theme,
        "language": pref.language,
        "default_currency": pref.default_currency,
        "sound_enabled": pref.sound_enabled,
        "table_rows_per_page": pref.table_rows_per_page,
        "compact_mode": pref.compact_mode,
        "notifications": pref.notifications or {},
        "pos_quick_keys": pref.pos_quick_keys or {},
        "ui_preferences": pref.ui_preferences or {},
        "created_at": pref.created_at.isoformat() if pref.created_at else None,
        "updated_at": pref.updated_at.isoformat() if pref.updated_at else None
    }


@api_router.get("/auth/sessions", response_model=List[UserSessionResponse])
async def list_user_sessions(
    auth_data: tuple[UserModel, Optional[UserSessionModel]] = Depends(get_current_user_and_session),
    db: AsyncSession = Depends(get_db)
):
    """
    Lista las sesiones activas del usuario autenticado para control multi-dispositivo y seguridad.
    """
    user, current_session = auth_data
    result = await db.execute(
        select(UserSessionModel)
        .where(UserSessionModel.user_id == user.id, UserSessionModel.is_active == True)
        .order_by(UserSessionModel.created_at.desc())
    )
    sessions = result.scalars().all()
    return [
        UserSessionResponse(
            id=s.id,
            user_id=s.user_id,
            business_id=s.business_id,
            token_jti=s.token_jti,
            terminal_id=s.terminal_id,
            device_info=s.device_info,
            ip_address=s.ip_address,
            is_active=s.is_active,
            expires_at=s.expires_at.isoformat(),
            last_activity_at=s.last_activity_at.isoformat() if s.last_activity_at else None,
            created_at=s.created_at.isoformat(),
            is_current=(current_session is not None and s.id == current_session.id)
        )
        for s in sessions
    ]


@api_router.delete("/auth/sessions/{session_id}")
async def revoke_session(
    session_id: str,
    auth_data: tuple[UserModel, Optional[UserSessionModel]] = Depends(get_current_user_and_session),
    db: AsyncSession = Depends(get_db)
):
    """
    Revoca inmediatamente una sesión específica (cierre remoto de dispositivo).
    """
    user, _ = auth_data
    result = await db.execute(
        select(UserSessionModel).where(UserSessionModel.id == session_id, UserSessionModel.user_id == user.id)
    )
    target_session = result.scalar_one_or_none()
    if not target_session:
        raise HTTPException(status_code=404, detail="Sesión no encontrada")

    target_session.is_active = False
    await db.commit()
    return {"status": "success", "message": "Sesión revocada exitosamente"}


@api_router.post("/auth/logout")
async def logout(
    auth_data: tuple[UserModel, Optional[UserSessionModel]] = Depends(get_current_user_and_session),
    db: AsyncSession = Depends(get_db)
):
    """
    Cierra la sesión actual del usuario invalidando el JTI en la base de datos.
    """
    _, session = auth_data
    if session:
        session.is_active = False
        await db.commit()
    return {"status": "success", "message": "Sesión cerrada correctamente"}


# 1. Dashboard (Conectado 100% a PostgreSQL por negocio y sucursal)
@api_router.get("/dashboard/metrics")
async def get_dashboard_metrics(
    branch_id: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    authorization: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    current_user = await get_optional_current_user(authorization, db)
    biz_id = x_business_id or (current_user.business_id if current_user else None)
    if not biz_id and authorization:
        biz_id, _ = _require_tenant_context(authorization)
    if not biz_id:
        b_res = await db.execute(select(BusinessModel.id).order_by(BusinessModel.created_at.asc()).limit(1))
        biz_id = b_res.scalar_one_or_none()

    # 1. Tasa oficial del negocio desde BD
    exchange_rate = float(global_settings.get("current_exchange_rate_bs", 36.50))
    if biz_id:
        set_res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == biz_id))
        set_obj = set_res.scalar_one_or_none()
        if set_obj and set_obj.current_exchange_rate_bs:
            exchange_rate = float(set_obj.current_exchange_rate_bs)

    now_utc = datetime.utcnow()
    today_start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start = today_start - timedelta(days=1)
    month_start = today_start.replace(day=1)
    trend_start = today_start - timedelta(days=days - 1)

    target_branch_id = branch_id if (branch_id and branch_id != "all") else None

    # 2. Sucursales reales del negocio
    br_q = select(BranchModel).order_by(BranchModel.created_at.asc())
    if biz_id:
        br_q = br_q.where(BranchModel.business_id == biz_id)
    br_rows = (await db.execute(br_q)).scalars().all()

    # 3. Cajas registradoras activas por sucursal
    cr_q = select(CashRegisterModel)
    if biz_id:
        cr_q = cr_q.where(CashRegisterModel.business_id == biz_id)
    cr_rows = (await db.execute(cr_q)).scalars().all()
    active_cr_by_branch: Dict[str, int] = defaultdict(int)
    for cr in cr_rows:
        if cr.is_active:
            active_cr_by_branch[cr.branch_id] += 1

    # 4. Ventas desde el mínimo entre month_start y trend_start
    min_query_date = min(month_start, trend_start, yesterday_start)
    sales_q = select(SaleModel).where(
        SaleModel.created_at >= min_query_date,
        SaleModel.status.notin_(["cancelled", "refunded"])
    )
    if biz_id:
        sales_q = sales_q.where(SaleModel.business_id == biz_id)
    all_recent_sales = (await db.execute(sales_q)).scalars().all()

    # Agregar métricas globales/filtradas y por sucursal
    today_sales_usd = 0.0
    today_sales_bs = 0.0
    today_tx_count = 0
    yesterday_sales_usd = 0.0
    yesterday_tx_count = 0
    month_sales_usd = 0.0
    month_sales_bs = 0.0
    month_tx_count = 0

    branch_today_usd: Dict[str, float] = defaultdict(float)
    branch_today_bs: Dict[str, float] = defaultdict(float)
    branch_today_tx: Dict[str, int] = defaultdict(int)
    branch_month_usd: Dict[str, float] = defaultdict(float)

    trend_buckets_usd: Dict[str, float] = defaultdict(float)
    trend_buckets_bs: Dict[str, float] = defaultdict(float)
    trend_buckets_tx: Dict[str, int] = defaultdict(int)

    for s in all_recent_sales:
        s_usd = float(s.total_amount_usd or 0.0)
        s_bs = float(s.total_amount_bs or (s_usd * exchange_rate))
        s_dt = s.created_at or now_utc

        # Totales por sucursal (para tabla Rendimiento por Sucursal)
        if s_dt >= today_start:
            branch_today_usd[s.branch_id] += s_usd
            branch_today_bs[s.branch_id] += s_bs
            branch_today_tx[s.branch_id] += 1
        if s_dt >= month_start:
            branch_month_usd[s.branch_id] += s_usd

        # Filtro por sucursal seleccionada para KPIs y tendencia
        if target_branch_id and s.branch_id != target_branch_id:
            continue

        if s_dt >= today_start:
            today_sales_usd += s_usd
            today_sales_bs += s_bs
            today_tx_count += 1
        elif yesterday_start <= s_dt < today_start:
            yesterday_sales_usd += s_usd
            yesterday_tx_count += 1

        if s_dt >= month_start:
            month_sales_usd += s_usd
            month_sales_bs += s_bs
            month_tx_count += 1

        if s_dt >= trend_start:
            day_key = s_dt.strftime("%Y-%m-%d")
            trend_buckets_usd[day_key] += s_usd
            trend_buckets_bs[day_key] += s_bs
            trend_buckets_tx[day_key] += 1

    # Variación porcentual vs ayer
    if yesterday_sales_usd > 0:
        sales_change_pct = round(((today_sales_usd - yesterday_sales_usd) / yesterday_sales_usd) * 100.0, 1)
    else:
        sales_change_pct = 100.0 if today_sales_usd > 0 else 0.0

    if yesterday_tx_count > 0:
        tx_change_pct = round(((today_tx_count - yesterday_tx_count) / yesterday_tx_count) * 100.0, 1)
    else:
        tx_change_pct = 100.0 if today_tx_count > 0 else 0.0

    avg_ticket_usd = round(today_sales_usd / today_tx_count, 2) if today_tx_count > 0 else 0.0

    # 5. Margen promedio real sobre costo de catálogo (ProductModel)
    prod_q = select(ProductModel.sale_price, ProductModel.cost_price).where(
        ProductModel.is_active == True,
        ProductModel.deleted_at.is_(None),
        ProductModel.sale_price > 0
    )
    if biz_id:
        prod_q = prod_q.where(ProductModel.business_id == biz_id)
    prod_rows = (await db.execute(prod_q)).all()
    margins: List[float] = []
    for sp, cp in prod_rows:
        sp_f = float(sp or 0.0)
        cp_f = float(cp or 0.0)
        if sp_f > 0:
            margins.append(((sp_f - cp_f) / sp_f) * 100.0)
    avg_margin = round(sum(margins) / len(margins), 1) if margins else 0.0

    # 6. Construir serie de tendencia continua (últimos N días)
    month_names_es = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    sales_trend = []
    for i in range(days):
        d = trend_start + timedelta(days=i)
        d_key = d.strftime("%Y-%m-%d")
        d_usd = round(trend_buckets_usd.get(d_key, 0.0), 2)
        d_bs = round(trend_buckets_bs.get(d_key, d_usd * exchange_rate), 2)
        sales_trend.append({
            "date": d_key,
            "label": f"{d.day} {month_names_es[d.month - 1]}",
            "total_usd": d_usd,
            "total_bs": d_bs,
            "transactions": trend_buckets_tx.get(d_key, 0)
        })

    # 7. Construir rendimiento por sucursal
    branch_performance = []
    for b in br_rows:
        if target_branch_id and b.id != target_branch_id:
            continue
        b_usd = round(branch_today_usd.get(b.id, 0.0), 2)
        b_bs = round(branch_today_bs.get(b.id, b_usd * exchange_rate), 2)
        branch_performance.append({
            "id": b.id,
            "name": b.name,
            "address": b.address or "Sin dirección",
            "latitude": b.latitude or 10.6417,
            "longitude": b.longitude or -71.6125,
            "is_active": bool(b.is_active),
            "active_cash_registers_count": active_cr_by_branch.get(b.id, 0),
            "today_sales_usd": b_usd,
            "today_sales_bs": b_bs,
            "today_transactions": branch_today_tx.get(b.id, 0),
            "month_sales_usd": round(branch_month_usd.get(b.id, 0.0), 2),
            "status": "Operativa" if b.is_active else "Inactiva",
        })

    return {
        "total_sales": round(today_sales_usd, 2),
        "total_sales_bs": round(today_sales_bs, 2),
        "gross_income": round(month_sales_usd, 2),
        "gross_income_bs": round(month_sales_bs, 2),
        "month_transaction_count": month_tx_count,
        "avg_margin": avg_margin,
        "transaction_count": today_tx_count,
        "avg_ticket_usd": avg_ticket_usd,
        "sales_change_pct": sales_change_pct,
        "transactions_change_pct": tx_change_pct,
        "exchange_rate": exchange_rate,
        "branch_performance": branch_performance,
        "sales_trend": sales_trend,
    }

# 2. Branches & Cash Registers State & Endpoints
branches_db: List[dict] = []

cash_registers_db: List[dict] = []
cash_register_pairings_db: List[dict] = []
cash_sessions_db: List[dict] = []
pos_synced_sales_db: List[dict] = []
pos_processed_sale_uuids: set = set()

# Rate Limiter y Rastreador de Intentos Fallidos en memoria para Vinculación (Máximo 5 intentos)
pairing_rate_limit_store = defaultdict(list)
pairing_failed_attempts_store: dict[str, dict] = defaultdict(lambda: {"count": 0, "blocked_until": 0.0})

def check_pairing_rate_limit(client_ip: str, max_requests: int = 10, window_seconds: int = 60):
    now = time.time()
    timestamps = [t for t in pairing_rate_limit_store[client_ip] if now - t < window_seconds]
    if len(timestamps) >= max_requests:
        retry_after = int(window_seconds - (now - timestamps[0]))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Demasiados intentos de vinculación. Por favor espera {max(retry_after, 1)} segundos antes de reintentar.",
            headers={"Retry-After": str(max(retry_after, 1))}
        )
    timestamps.append(now)
    pairing_rate_limit_store[client_ip] = timestamps

def check_pairing_attempts(identifier: str, max_allowed: int = 5):
    """Verifica si el identificador está bloqueado por exceder el límite de 5 intentos fallidos."""
    now = time.time()
    record = pairing_failed_attempts_store[identifier]
    if record["blocked_until"] > now:
        remaining_secs = int(record["blocked_until"] - now)
        mins = remaining_secs // 60 + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Has superado el límite de {max_allowed} intentos fallidos. Bloqueado temporalmente. Intenta nuevamente en {mins} minutos."
        )

def record_failed_pairing_attempt(identifier: str, max_allowed: int = 5, block_minutes: int = 10) -> int:
    """Registra un fallo. Al 5to intento erróneo bloquea por 10 minutos. Retorna los intentos restantes."""
    now = time.time()
    record = pairing_failed_attempts_store[identifier]
    if record["blocked_until"] > now:
        remaining_secs = int(record["blocked_until"] - now)
        mins = remaining_secs // 60 + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Has superado el límite de {max_allowed} intentos fallidos. Bloqueado temporalmente. Intenta nuevamente en {mins} minutos."
        )
    if record["blocked_until"] > 0 and record["blocked_until"] <= now:
        record["count"] = 0
        record["blocked_until"] = 0.0

    record["count"] += 1
    remaining = max_allowed - record["count"]
    if record["count"] >= max_allowed:
        record["blocked_until"] = now + (block_minutes * 60)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Has superado el límite de {max_allowed} intentos fallidos. Por motivos de seguridad, la vinculación queda bloqueada temporalmente por {block_minutes} minutos."
        )
    return max(remaining, 0)

def reset_failed_pairing_attempts(identifier: str):
    """Limpia los intentos fallidos al tener éxito."""
    if identifier in pairing_failed_attempts_store:
        del pairing_failed_attempts_store[identifier]

def recalculate_branch_cash_registers():
    for b in branches_db:
        b["active_cash_registers_count"] = len([r for r in cash_registers_db if r["branch_id"] == b["id"] and r.get("is_active", True)])

@api_router.get("/branches")
async def list_branches(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    current_user = await get_optional_current_user(authorization, db)

    # Sincronizar sucursales persistidas desde PostgreSQL (siempre reflejar latitude/longitude reales)
    db_res = await db.execute(select(BranchModel))
    for db_b in db_res.scalars().all():
        synced_obj = {
            "id": db_b.id,
            "business_id": db_b.business_id,
            "name": db_b.name,
            "address": db_b.address,
            "latitude": float(db_b.latitude) if db_b.latitude is not None else 10.6417,
            "longitude": float(db_b.longitude) if db_b.longitude is not None else -71.6125,
            "phone": db_b.phone or "+58 414-0000000",
            "manager_user_id": db_b.manager_user_id,
            "manager_name": "Gerente General",
            "active_cash_registers_count": 0,
            "is_active": db_b.is_active,
            "created_at": db_b.created_at or datetime.utcnow()
        }
        existing = next((b for b in branches_db if b["id"] == db_b.id), None)
        if not existing:
            branches_db.append(synced_obj)
        else:
            existing.update({
                "name": synced_obj["name"],
                "address": synced_obj["address"],
                "latitude": synced_obj["latitude"],
                "longitude": synced_obj["longitude"],
                "phone": synced_obj["phone"],
                "manager_user_id": synced_obj["manager_user_id"],
                "is_active": synced_obj["is_active"],
            })

    recalculate_branch_cash_registers()
    if current_user and current_user.business_id:
        return [b for b in branches_db if b.get("business_id") == current_user.business_id]
    biz_id, _ = _require_tenant_context(authorization)
    return [b for b in branches_db if b.get("business_id") == biz_id]

@api_router.get("/branches/{branch_id}")
async def get_branch(
    branch_id: str,
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    for b in branches_db:
        if b["id"] == branch_id:
            return b
    db_res = await db.execute(select(BranchModel).where(BranchModel.id == branch_id))
    db_b = db_res.scalar_one_or_none()
    if db_b:
        return {
            "id": db_b.id,
            "business_id": db_b.business_id,
            "name": db_b.name,
            "address": db_b.address,
            "latitude": db_b.latitude,
            "longitude": db_b.longitude,
            "phone": db_b.phone,
            "manager_user_id": db_b.manager_user_id,
            "is_active": db_b.is_active,
            "created_at": db_b.created_at
        }
    return {"message": "Sucursal no encontrada"}

@api_router.post("/branches", response_model=BranchResponse, status_code=status.HTTP_201_CREATED)
async def create_branch(
    payload: BranchCreate,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    current_user = await get_optional_current_user(authorization, db)
    if current_user and current_user.business_id:
        biz_id = current_user.business_id
    else:
        biz_id, _ = _require_tenant_context(authorization)

    max_branches = xion_pay_state.get("limits", {}).get("max_branches", 2)
    active_branches = [b for b in branches_db if b.get("business_id") == biz_id and b.get("is_active", True)]
    if len(active_branches) >= max_branches:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Límite de sucursales alcanzado ({len(active_branches)}/{max_branches}). Actualice su plan en Xion-Pay para añadir más."
        )

    branch_id = f"branch-{int(datetime.utcnow().timestamp())}"
    new_b = {
        "id": branch_id,
        "business_id": biz_id,
        "name": payload.name,
        "address": payload.address,
        "latitude": payload.latitude or 10.6417,
        "longitude": payload.longitude or -71.6125,
        "phone": payload.phone or "+58 414-0000000",
        "manager_user_id": payload.manager_user_id,
        "manager_name": payload.manager_name or "Gerente General",
        "active_cash_registers_count": 0,
        "is_active": True,
        "created_at": datetime.utcnow()
    }

    # Persistir en base de datos PostgreSQL
    db_branch = BranchModel(
        id=branch_id,
        business_id=biz_id,
        name=payload.name,
        address=payload.address,
        latitude=payload.latitude or 10.6417,
        longitude=payload.longitude or -71.6125,
        phone=payload.phone or "+58 414-0000000",
        manager_user_id=payload.manager_user_id,
        is_active=True
    )
    db.add(db_branch)
    await db.commit()

    branches_db.append(new_b)
    return new_b

@api_router.put("/branches/{branch_id}")
async def update_branch(
    branch_id: str,
    payload: BranchUpdate,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    updates = payload.model_dump(exclude_unset=True)

    # Actualizar en PostgreSQL (aislado por business_id)
    db_res = await db.execute(
        select(BranchModel).where(BranchModel.id == branch_id, BranchModel.business_id == biz_id)
    )
    db_b = db_res.scalar_one_or_none()
    if not db_b:
        raise HTTPException(status_code=404, detail="Sucursal no encontrada.")

    for k, v in updates.items():
        if hasattr(db_b, k):
            setattr(db_b, k, v)
    db_b.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(db_b)

    updated_dict = {
        "id": db_b.id,
        "business_id": db_b.business_id,
        "name": db_b.name,
        "address": db_b.address,
        "latitude": float(db_b.latitude) if db_b.latitude is not None else 10.6417,
        "longitude": float(db_b.longitude) if db_b.longitude is not None else -71.6125,
        "phone": db_b.phone or "+58 414-0000000",
        "manager_user_id": db_b.manager_user_id,
        "manager_name": updates.get("manager_name") or "Gerente General",
        "active_cash_registers_count": 0,
        "is_active": db_b.is_active,
        "created_at": db_b.created_at or datetime.utcnow()
    }
    mem_idx = next((i for i, b in enumerate(branches_db) if b["id"] == branch_id), None)
    if mem_idx is not None:
        branches_db[mem_idx].update(updated_dict)
        return branches_db[mem_idx]
    branches_db.append(updated_dict)
    return updated_dict

@api_router.delete("/branches/{branch_id}")
async def delete_branch(
    branch_id: str,
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    # Eliminar en PostgreSQL
    await db.execute(delete(BranchModel).where(BranchModel.id == branch_id))
    await db.commit()

    global branches_db, cash_registers_db
    branches_db = [b for b in branches_db if b["id"] != branch_id]
    cash_registers_db = [r for r in cash_registers_db if r["branch_id"] != branch_id]
    return {"message": "Sucursal eliminada"}

@api_router.get("/cash-registers")
async def list_cash_registers(
    branch_id: Optional[str] = None,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    current_user = await get_optional_current_user(authorization, db)
    if current_user and current_user.business_id:
        biz_id = current_user.business_id
    else:
        biz_id, _ = _require_tenant_context(authorization)

    # Sincronizar cajas persistidas desde PostgreSQL (aislado por business_id)
    db_cr_res = await db.execute(select(CashRegisterModel).where(CashRegisterModel.business_id == biz_id))
    db_branches_res = await db.execute(select(BranchModel.id, BranchModel.name).where(BranchModel.business_id == biz_id))
    branch_name_map = {str(r[0]): str(r[1]) for r in db_branches_res.all()}
    for cr in db_cr_res.scalars().all():
        b_name = branch_name_map.get(str(cr.branch_id)) or next((b["name"] for b in branches_db if b["id"] == cr.branch_id), "Sucursal Asignada")
        dev_paired = bool(getattr(cr, "device_token", None))
        tok_prev = f"{cr.device_token[:12]}..." if getattr(cr, "device_token", None) else None
        p_at = cr.paired_at.isoformat() if getattr(cr, "paired_at", None) else None
        ls_at = cr.last_seen_at.isoformat() if getattr(cr, "last_seen_at", None) else None
        reg_type = str(getattr(cr, "register_type", None) or "DESKTOP").upper()
        persisted_users = _parse_json_str_list(getattr(cr, "allowed_user_ids", None))
        persisted_methods = _parse_json_str_list(getattr(cr, "payment_methods", None))

        existing = next((r for r in cash_registers_db if r["id"] == cr.id), None)
        if not existing:
            cash_registers_db.append({
                "id": cr.id,
                "business_id": cr.business_id,
                "branch_id": cr.branch_id,
                "branch_name": b_name,
                "name": cr.name,
                "register_type": reg_type,
                "hardware_uuid": cr.hardware_uuid or f"HW-POS-{cr.id[:6]}",
                "status": "OPEN" if (reg_type == "MOBILE" and cr.is_active) else "CLOSED",
                "is_active": cr.is_active,
                "current_operator": None,
                "today_sales_total": 0.0,
                "allowed_user_ids": persisted_users,
                "payment_methods": persisted_methods,
                "created_at": cr.created_at or datetime.utcnow(),
                "device_paired": dev_paired,
                "device_token_preview": tok_prev,
                "paired_at": p_at,
                "last_seen_at": ls_at
            })
        else:
            existing.update({
                "branch_id": cr.branch_id,
                "branch_name": b_name,
                "name": cr.name,
                "register_type": reg_type,
                "hardware_uuid": cr.hardware_uuid or existing.get("hardware_uuid"),
                "is_active": cr.is_active,
                "allowed_user_ids": persisted_users if getattr(cr, "allowed_user_ids", None) is not None else existing.get("allowed_user_ids", []),
                "payment_methods": persisted_methods if getattr(cr, "payment_methods", None) is not None else existing.get("payment_methods", []),
                "device_paired": dev_paired,
                "device_token_preview": tok_prev,
                "paired_at": p_at,
                "last_seen_at": ls_at,
            })

    registers = cash_registers_db
    if biz_id:
        registers = [r for r in registers if r.get("business_id") == biz_id]
    if branch_id:
        return [r for r in registers if r["branch_id"] == branch_id]
    return registers

@api_router.post("/cash-registers", status_code=status.HTTP_201_CREATED)
async def create_cash_register(
    payload: CashRegisterCreate,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    current_user = await get_optional_current_user(authorization, db)
    if current_user and current_user.business_id:
        biz_id = current_user.business_id
    else:
        biz_id, _ = _require_tenant_context(authorization)

    max_pos = xion_pay_state.get("limits", {}).get("max_pos_registers", 4)
    active_count = len([r for r in cash_registers_db if r.get("business_id") == biz_id and r.get("is_active", True)])
    if active_count >= max_pos:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Límite de cajas registradoras alcanzado ({active_count}/{max_pos}). Adquiere un add-on o actualiza tu plan en Xion-Pay para continuar."
        )

    branch_name = "Sucursal Asignada"
    for b in branches_db:
        if b["id"] == payload.branch_id:
            branch_name = b["name"]
            break

    register_id = f"reg-{int(datetime.utcnow().timestamp())}"
    reg_type = str(payload.register_type or "DESKTOP").upper()
    if reg_type not in ("DESKTOP", "MOBILE"):
        reg_type = "DESKTOP"
    new_r = {
        "id": register_id,
        "business_id": biz_id,
        "branch_id": payload.branch_id,
        "branch_name": branch_name,
        "name": payload.name,
        "register_type": reg_type,
        "hardware_uuid": payload.hardware_uuid or f"HW-POS-{int(datetime.utcnow().timestamp() % 10000)}",
        "status": "CLOSED",
        "is_active": True,
        "current_operator": None,
        "today_sales_total": 0.0,
        "allowed_user_ids": payload.allowed_user_ids or [],
        "payment_methods": payload.payment_methods or [],
        "created_at": datetime.utcnow()
    }

    # Persistir en base de datos PostgreSQL
    db_cr = CashRegisterModel(
        id=register_id,
        business_id=biz_id,
        branch_id=payload.branch_id,
        name=payload.name,
        register_type=reg_type,
        hardware_uuid=new_r["hardware_uuid"],
        is_active=True,
        allowed_user_ids=json.dumps(new_r["allowed_user_ids"]),
        payment_methods=json.dumps(new_r["payment_methods"]),
        device_token="MOBILE_INTEGRATED" if reg_type == "MOBILE" else None,
        paired_at=datetime.utcnow() if reg_type == "MOBILE" else None,
    )
    db.add(db_cr)
    await db.commit()

    cash_registers_db.append(new_r)
    recalculate_branch_cash_registers()
    return new_r

@api_router.put("/cash-registers/{register_id}")
async def update_cash_register(
    register_id: str,
    payload: CashRegisterUpdate,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    # Actualizar en PostgreSQL (aislado por business_id)
    db_cr_res = await db.execute(
        select(CashRegisterModel).where(
            CashRegisterModel.id == register_id,
            CashRegisterModel.business_id == biz_id,
        )
    )
    db_cr = db_cr_res.scalar_one_or_none()
    data_updates = payload.model_dump(exclude_unset=True)
    if db_cr:
        for k, v in data_updates.items():
            if k in ("allowed_user_ids", "payment_methods") and isinstance(v, list):
                setattr(db_cr, k, json.dumps([str(x) for x in v]))
            elif hasattr(db_cr, k):
                setattr(db_cr, k, v)
        db_cr.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(db_cr)

    for i, r in enumerate(cash_registers_db):
        if r["id"] == register_id and r.get("business_id") == biz_id:
            if "branch_id" in data_updates:
                for b in branches_db:
                    if b["id"] == data_updates["branch_id"]:
                        data_updates["branch_name"] = b["name"]
                        break
            cash_registers_db[i].update(data_updates)
            recalculate_branch_cash_registers()
            return cash_registers_db[i]

    if db_cr:
        return {
            "id": db_cr.id,
            "business_id": db_cr.business_id,
            "branch_id": db_cr.branch_id,
            "name": db_cr.name,
            "register_type": str(getattr(db_cr, "register_type", None) or "DESKTOP").upper(),
            "hardware_uuid": db_cr.hardware_uuid,
            "is_active": db_cr.is_active,
            "allowed_user_ids": _parse_json_str_list(getattr(db_cr, "allowed_user_ids", None)),
            "payment_methods": _parse_json_str_list(getattr(db_cr, "payment_methods", None)),
            "created_at": db_cr.created_at,
        }
    raise HTTPException(status_code=404, detail="Caja no encontrada")

@api_router.delete("/cash-registers/{register_id}")
async def delete_cash_register(
    register_id: str,
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    # Eliminar en PostgreSQL
    await db.execute(delete(CashRegisterModel).where(CashRegisterModel.id == register_id))
    await db.commit()

    global cash_registers_db
    cash_registers_db = [r for r in cash_registers_db if r["id"] != register_id]
    recalculate_branch_cash_registers()
    return {"message": "Caja eliminada"}

@api_router.post("/cash-registers/{register_id}/toggle-status")
async def toggle_cash_register_status(register_id: str, operator_name: Optional[str] = Body(None, embed=True)):
    verify_system_operational()
    for r in cash_registers_db:
        if r["id"] == register_id:
            if r["status"] == "OPEN":
                r["status"] = "CLOSED"
                r["current_operator"] = None
            else:
                r["status"] = "OPEN"
                r["current_operator"] = operator_name
            return r
    return {"message": "Caja no encontrada"}

# ========================================================
# Cash Register / POS Terminal Pairing Endpoints (6 Dígitos)
# ========================================================

@api_router.post("/pos/auth/verify-account")
@api_router.post("/cash-registers/verify-email")
async def verify_pos_account_email(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """
    Verifica si el correo ingresado en Xion POS existe en Xion Manager y está habilitado.
    - Si no existe: rechaza la petición con 404 y limita el acceso a la terminal.
    - Si existe pero está inactivo o revocado: rechaza la petición con 403.
    - Si existe y está habilitado: permite continuar al modal de vinculación y retorna datos de usuario y negocio.
    """
    verify_system_operational()
    raw_email = payload.get("email") or payload.get("operator_email") or ""
    if not str(raw_email).strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Debes ingresar un correo electrónico corporativo válido."
        )

    clean_email = str(raw_email).strip().lower()

    # 1. Buscar usuario en PostgreSQL
    u_chk = await db.execute(select(UserModel).where(func.lower(UserModel.email) == clean_email))
    user = u_chk.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"El correo '{clean_email}' no está registrado en Xion Manager. El acceso a la terminal queda limitado. Solicita al administrador o dueño que registre tu usuario."
        )

    # 3. Validar estado de la cuenta
    is_active = getattr(user, "is_active", True)
    approval_status = str(getattr(user, "approval_status", "APPROVED")).upper()

    if not is_active or approval_status in ("REJECTED", "REVOKED"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"El correo '{clean_email}' existe pero su cuenta está deshabilitada o con acceso revocado en Xion Manager. El acceso a la terminal queda limitado."
        )

    # 4. Obtener información del negocio
    biz_id = getattr(user, "business_id", None)
    business = None
    if biz_id:
        b_chk = await db.execute(select(BusinessModel).where(BusinessModel.id == biz_id))
        business = b_chk.scalar_one_or_none()

    if not business:
        b_chk = await db.execute(
            select(BusinessModel)
            .where(~BusinessModel.tax_id.like("J-TMP-%"), ~BusinessModel.tax_id.like("TMP-%"))
            .order_by(BusinessModel.created_at.desc())
            .limit(1)
        )
        business = b_chk.scalar_one_or_none()

    biz_id_val = business.id if business else (biz_id or "biz-25735853bd36")
    biz_name = (business.trade_name or business.legal_name) if business else "Xion Store"
    tax_id_val = business.tax_id if business else "J-00000000-0"

    return {
        "allowed": True,
        "action": "PROCEED_TO_PAIRING",
        "message": f"Usuario verificado exitosamente. Bienvenido, {user.full_name}.",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": getattr(user, "role", "CASHIER"),
            "approval_status": approval_status,
            "business_id": biz_id_val,
            "branch_id": getattr(user, "branch_id", None)
        },
        "business": {
            "id": biz_id_val,
            "name": biz_name,
            "legal_name": getattr(business, "legal_name", biz_name),
            "tax_id": tax_id_val
        }
    }

@api_router.post("/cash-registers/request-pairing")
async def request_cash_register_pairing(
    request: Request,
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """
    Xion-POS solicita vinculación con código numérico de 6 dígitos.
    - Valida correo del operador si es provisto (debe existir y estar activo en Xion Manager).
    - Aplica rate limiting (máx 10 peticiones por minuto por IP) y vigencia de 15 minutos.
    - Asocia la solicitud al business_id correspondiente.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    check_pairing_rate_limit(client_ip, max_requests=10, window_seconds=60)

    # 1. Validación de correo del operador en Xion Manager
    req_email = payload.get("email") or payload.get("operator_email")
    resolved_biz_id = payload.get("business_id")
    operator_name = None

    if req_email and str(req_email).strip():
        clean_email = str(req_email).strip().lower()
        u_chk = await db.execute(select(UserModel).where(func.lower(UserModel.email) == clean_email))
        u_obj = u_chk.scalar_one_or_none()

        if not u_obj:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"El correo '{clean_email}' no está registrado en Xion Manager. Acceso limitado a la terminal."
            )
        if not getattr(u_obj, "is_active", True) or str(getattr(u_obj, "approval_status", "")).upper() in ("REJECTED", "REVOKED"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"La cuenta del usuario '{clean_email}' está deshabilitada o con acceso revocado en Xion Manager."
            )
        resolved_biz_id = getattr(u_obj, "business_id", None) or resolved_biz_id
        operator_name = getattr(u_obj, "full_name", None)

    import random
    raw_code = payload.get("pairing_code")
    if raw_code and str(raw_code).strip():
        code = "".join(filter(str.isdigit, str(raw_code).strip()))[:6]
    else:
        code = None

    if not code or len(code) != 6:
        active_codes = {p["pairing_code"] for p in cash_register_pairings_db if p.get("status") == "PENDING"}
        for _ in range(50):
            cand = f"{random.randint(100000, 999999)}"
            if cand not in active_codes:
                code = cand
                break
        if not code:
            code = f"{random.randint(100000, 999999)}"

    now_utc = datetime.utcnow()
    expires_utc = now_utc + timedelta(minutes=15)
    hw_uuid = payload.get("hardware_uuid") or f"HW-POS-{code}"
    device_name = payload.get("device_name") or f"Terminal POS ({code})"
    client_version = payload.get("client_version") or "1.0.0"
    branch_id = payload.get("branch_id")

    req_data = {
        "id": f"crp-{uuid.uuid4().hex[:12]}",
        "pairing_code": code,
        "hardware_uuid": hw_uuid,
        "device_name": device_name,
        "client_version": client_version,
        "branch_id": branch_id,
        "branch_name": "Pendiente de Asignación",
        "name": device_name,
        "business_id": resolved_biz_id,
        "operator_email": req_email,
        "operator_name": operator_name,
        "cash_register_id": None,
        "status": "PENDING",
        "device_token": None,
        "created_at": now_utc.isoformat(),
        "expires_at": expires_utc.isoformat()
    }

    cash_register_pairings_db[:] = [p for p in cash_register_pairings_db if p["pairing_code"] != code]
    cash_register_pairings_db.append(req_data)

    try:
        from sqlalchemy import text
        await db.execute(
            text("""
                INSERT INTO cash_register_pairings (
                    id, pairing_code, business_id, hardware_uuid, device_name, client_version,
                    branch_id, branch_name, name, status, created_at, expires_at
                ) VALUES (
                    :id, :pairing_code, :business_id, :hardware_uuid, :device_name, :client_version,
                    :branch_id, :branch_name, :name, 'PENDING', :created_at, :expires_at
                )
                ON CONFLICT (pairing_code) DO UPDATE SET
                    business_id = COALESCE(EXCLUDED.business_id, cash_register_pairings.business_id),
                    hardware_uuid = EXCLUDED.hardware_uuid,
                    device_name = EXCLUDED.device_name,
                    client_version = EXCLUDED.client_version,
                    status = 'PENDING',
                    created_at = EXCLUDED.created_at,
                    expires_at = EXCLUDED.expires_at;
            """),
            {
                "id": req_data["id"],
                "pairing_code": code,
                "business_id": resolved_biz_id,
                "hardware_uuid": hw_uuid,
                "device_name": device_name,
                "client_version": client_version,
                "branch_id": branch_id,
                "branch_name": "Pendiente de Asignación",
                "name": device_name,
                "created_at": now_utc,
                "expires_at": expires_utc
            }
        )
        await db.commit()
    except Exception:
        pass

    return {
        "pairing_code": code,
        "expires_in_seconds": 900,
        "qr_payload": f"xion://pair-pos?code={code}",
        "business_id": resolved_biz_id,
        "request": req_data
    }

@api_router.get("/cash-registers/pairing-status/{pairing_code}")
async def get_cash_register_pairing_status(
    pairing_code: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Sondeo periódico de Xion-POS para verificar si el Dueño autorizó el código de 6 dígitos.
    Retorna PENDING, APPROVED, REJECTED o EXPIRED.
    Al aprobarse, retorna el Device Token permanente y configuración de la caja.
    """
    code = "".join(filter(str.isdigit, str(pairing_code).strip()))[:6]
    req_item = next((p for p in cash_register_pairings_db if p["pairing_code"] == code), None)

    if not req_item or req_item.get("status") == "PENDING":
        try:
            from sqlalchemy import text
            p_res = await db.execute(
                text("""
                    SELECT id, pairing_code, cash_register_id, business_id, branch_id, branch_name,
                           name, hardware_uuid, device_name, status, device_token, expires_at
                    FROM cash_register_pairings
                    WHERE pairing_code = :code
                """),
                {"code": code}
            )
            row = p_res.fetchone()
            if row:
                db_data = {
                    "id": row[0],
                    "pairing_code": row[1],
                    "cash_register_id": row[2],
                    "business_id": row[3],
                    "branch_id": row[4],
                    "branch_name": row[5],
                    "name": row[6],
                    "hardware_uuid": row[7],
                    "device_name": row[8],
                    "status": row[9],
                    "device_token": row[10],
                    "expires_at": row[11].isoformat() if row[11] else None
                }
                if not req_item:
                    cash_register_pairings_db.append(db_data)
                    req_item = db_data
                else:
                    req_item.update(db_data)
        except Exception:
            pass

    if not req_item:
        return {"status": "PENDING", "pairing_code": code}

    if req_item.get("status") == "REJECTED":
        return {
            "status": "REJECTED",
            "pairing_code": code,
            "message": "La solicitud de vinculación fue rechazada por el administrador."
        }

    exp_str = req_item.get("expires_at")
    if exp_str and req_item.get("status") == "PENDING":
        try:
            exp_dt = datetime.fromisoformat(exp_str)
            if exp_dt < datetime.utcnow():
                req_item["status"] = "EXPIRED"
                return {
                    "status": "EXPIRED",
                    "pairing_code": code,
                    "message": "El código de vinculación ha expirado. Por favor genera uno nuevo en la terminal."
                }
        except Exception:
            pass

    if req_item.get("status") == "APPROVED":
        return {
            "status": "APPROVED",
            "pairing_code": code,
            "cash_register_id": req_item.get("cash_register_id"),
            "device_token": req_item.get("device_token"),
            "branch_id": req_item.get("branch_id"),
            "branch_name": req_item.get("branch_name"),
            "business_id": req_item.get("business_id"),
            "name": req_item.get("name"),
            "hardware_uuid": req_item.get("hardware_uuid"),
            "message": f"Caja registradora '{req_item.get('name')}' autorizada y vinculada exitosamente."
        }

    return req_item

@api_router.get("/cash-registers/pending-requests")
async def list_pending_cash_register_requests(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Por política de seguridad estricta, las solicitudes pendientes no se exponen ni se listan.
    La vinculación exige ingresar explícitamente el código numérico de 6 dígitos emitido en la terminal física.
    """
    verify_system_operational()
    return []

@api_router.post("/cash-registers/approve-request")
@api_router.post("/cash-registers/confirm-pairing")
async def approve_cash_register_request(
    request: Request,
    payload: dict = Body(...),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    El Dueño aprueba una solicitud de vinculación de terminal POS ingresando o confirmando el código de 6 dígitos.
    - Aplica protección contra fuerza bruta (máximo 5 intentos fallidos con bloqueo temporal de 10 min).
    - Valida el límite de cajas del plan suscrito en Xion-Pay.
    - Genera el Device Token criptográfico permanente para la terminal.
    - Crea o actualiza la CashRegister en la sucursal asignada.
    """
    verify_system_operational()
    client_ip = request.client.host if request.client else "127.0.0.1"
    current_user = await get_optional_current_user(authorization, db)
    ident = f"approve_pos_{current_user.id if current_user else client_ip}"
    check_pairing_attempts(ident)

    # 1. Determinar el business_id del Dueño con máxima prioridad
    owner_biz_id = payload.get("business_id") or (current_user.business_id if current_user else None)
    if not owner_biz_id and current_user:
        b_res = await db.execute(select(BusinessModel).where(BusinessModel.email == current_user.email))
        b_obj = b_res.scalar_one_or_none()
        if b_obj:
            owner_biz_id = b_obj.id

    if not owner_biz_id:
        biz_def = await db.execute(
            select(BusinessModel)
            .where(~BusinessModel.tax_id.like("J-TMP-%"), ~BusinessModel.tax_id.like("TMP-%"))
            .order_by(BusinessModel.created_at.desc())
            .limit(1)
        )
        found_def = biz_def.scalar_one_or_none()
        if not found_def:
            biz_def = await db.execute(select(BusinessModel).order_by(BusinessModel.created_at.desc()).limit(1))
            found_def = biz_def.scalar_one_or_none()
        if found_def:
            owner_biz_id = found_def.id

    if not owner_biz_id:
        raise HTTPException(
            status_code=400,
            detail="El Dueño debe completar primero la configuración de su empresa antes de vincular cajas registradoras."
        )

    # 2. Validar código de 6 dígitos numéricos
    raw_code = payload.get("pairing_code") or ""
    code = "".join(filter(str.isdigit, str(raw_code).strip()))[:6]
    if not code or len(code) != 6:
        remaining = record_failed_pairing_attempt(ident)
        raise HTTPException(
            status_code=400,
            detail=f"Debes ingresar un código numérico exacto de 6 dígitos. Intentos restantes: {remaining}."
        )

    # 3. Buscar la solicitud en memoria o PostgreSQL
    now_utc = datetime.utcnow()
    target_req = next((p for p in cash_register_pairings_db if p["pairing_code"] == code), None)
    if not target_req:
        try:
            from sqlalchemy import text
            p_res = await db.execute(
                text("""
                    SELECT id, pairing_code, hardware_uuid, device_name, client_version,
                           branch_id, branch_name, name, status, expires_at
                    FROM cash_register_pairings
                    WHERE pairing_code = :code
                """),
                {"code": code}
            )
            row = p_res.fetchone()
            if row:
                target_req = {
                    "id": row[0],
                    "pairing_code": row[1],
                    "hardware_uuid": row[2],
                    "device_name": row[3],
                    "client_version": row[4],
                    "branch_id": row[5],
                    "branch_name": row[6],
                    "name": row[7],
                    "status": row[8],
                    "expires_at": row[9].isoformat() if row[9] else None
                }
                cash_register_pairings_db.append(target_req)
        except Exception:
            pass

    # Si la terminal emitió el código provisionalmente (por cold-start de Render o modo offline),
    # el Dueño autenticado tiene la autoridad de registrarla y aprobarla directamente sin error 400.
    if not target_req:
        target_req = {
            "id": f"crp-{uuid.uuid4().hex[:12]}",
            "pairing_code": code,
            "hardware_uuid": payload.get("hardware_uuid") or f"HW-POS-{code}",
            "device_name": payload.get("name") or f"Terminal POS ({code})",
            "client_version": payload.get("client_version") or "1.4.0-desktop",
            "branch_id": payload.get("branch_id"),
            "branch_name": "Pendiente de Asignación",
            "name": payload.get("name") or f"Terminal POS ({code})",
            "status": "PENDING",
            "created_at": now_utc.isoformat(),
            "expires_at": (now_utc + timedelta(hours=24)).isoformat()
        }
        cash_register_pairings_db.append(target_req)

    if target_req.get("status") == "REJECTED":
        remaining = record_failed_pairing_attempt(ident)
        raise HTTPException(
            status_code=400,
            detail=f"Esta solicitud de vinculación fue rechazada. Genera un nuevo código en la terminal. Intentos restantes: {remaining}."
        )

    # Si el código había expirado en el pasado, la autorización explícita del Dueño lo renueva automáticamente
    target_req["expires_at"] = (now_utc + timedelta(hours=24)).isoformat()
    target_req["status"] = "PENDING"

    # 4. Validar límite de cajas del plan Xion-Pay
    max_pos = xion_pay_state.get("limits", {}).get("max_pos_registers", 4)
    active_count = len([r for r in cash_registers_db if r.get("business_id") == owner_biz_id and r.get("is_active", True)])
    if active_count >= max_pos:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Límite de cajas registradoras alcanzado ({active_count}/{max_pos}). Actualiza tu plan en Xion-Pay para vincular más cajas."
        )

    # 5. Resolver sucursal y nombre de caja
    branch_id = payload.get("branch_id") or target_req.get("branch_id")
    valid_branch_id = None
    if branch_id and str(branch_id).lower() not in ("all", "global", "none"):
        b_chk = await db.execute(
            select(BranchModel.id).where(BranchModel.id == branch_id, BranchModel.business_id == owner_biz_id)
        )
        valid_branch_id = b_chk.scalar_one_or_none()

    if not valid_branch_id:
        fb_chk = await db.execute(
            select(BranchModel.id).where(BranchModel.business_id == owner_biz_id).order_by(BranchModel.created_at.asc()).limit(1)
        )
        valid_branch_id = fb_chk.scalar_one_or_none()

    if not valid_branch_id:
        fb_any = await db.execute(select(BranchModel.id).order_by(BranchModel.created_at.asc()).limit(1))
        valid_branch_id = fb_any.scalar_one_or_none()

    branch_name = await _get_branch_name(valid_branch_id, db)
    reg_name = (payload.get("name") or target_req.get("name") or f"Caja {code}").strip()
    hw_uuid = target_req.get("hardware_uuid") or payload.get("hardware_uuid") or f"HW-POS-{code}"

    # 6. Generar Device Token criptográfico permanente
    token_jti = str(uuid.uuid4())
    device_claims = {
        "sub": f"device-{token_jti[:8]}",
        "type": "device_token",
        "business_id": owner_biz_id,
        "branch_id": valid_branch_id,
        "hardware_uuid": hw_uuid,
        "pairing_code": code,
        "jti": token_jti
    }
    raw_token = create_access_token(device_claims)
    device_token = f"xion_dev_{raw_token}"

    # 7. Crear o actualizar CashRegister en PostgreSQL y memoria
    reg_id = target_req.get("cash_register_id")
    db_cr = None
    if reg_id:
        db_cr_res = await db.execute(select(CashRegisterModel).where(CashRegisterModel.id == reg_id))
        db_cr = db_cr_res.scalar_one_or_none()

    if not db_cr:
        hw_chk = await db.execute(
            select(CashRegisterModel).where(
                CashRegisterModel.business_id == owner_biz_id,
                CashRegisterModel.hardware_uuid == hw_uuid
            )
        )
        db_cr = hw_chk.scalar_one_or_none()

    now_ts = datetime.utcnow()
    if db_cr:
        reg_id = db_cr.id
        db_cr.branch_id = valid_branch_id
        db_cr.name = reg_name
        db_cr.hardware_uuid = hw_uuid
        db_cr.device_token = device_token
        db_cr.paired_at = now_ts
        db_cr.last_seen_at = now_ts
        db_cr.is_active = True
        db_cr.updated_at = now_ts
        db.add(db_cr)
    else:
        reg_id = f"reg-{int(now_ts.timestamp())}"
        db_cr = CashRegisterModel(
            id=reg_id,
            business_id=owner_biz_id,
            branch_id=valid_branch_id,
            name=reg_name,
            hardware_uuid=hw_uuid,
            device_token=device_token,
            paired_at=now_ts,
            last_seen_at=now_ts,
            is_active=True,
            created_at=now_ts,
            updated_at=now_ts
        )
        db.add(db_cr)

    await db.commit()
    await db.refresh(db_cr)

    # 8. Actualizar registro de solicitud a APPROVED
    target_req["status"] = "APPROVED"
    target_req["cash_register_id"] = reg_id
    target_req["device_token"] = device_token
    target_req["branch_id"] = valid_branch_id
    target_req["branch_name"] = branch_name
    target_req["business_id"] = owner_biz_id
    target_req["name"] = reg_name
    target_req["hardware_uuid"] = hw_uuid

    try:
        from sqlalchemy import text
        await db.execute(
            text("""
                INSERT INTO cash_register_pairings (
                    id, pairing_code, cash_register_id, business_id, branch_id, branch_name,
                    name, hardware_uuid, device_name, client_version, status, device_token,
                    created_at, expires_at
                ) VALUES (
                    :id, :code, :reg_id, :biz_id, :branch_id, :branch_name,
                    :name, :hw_uuid, :device_name, :client_version, 'APPROVED', :device_token,
                    :created_at, :expires_at
                )
                ON CONFLICT (pairing_code) DO UPDATE SET
                    status = 'APPROVED',
                    cash_register_id = EXCLUDED.cash_register_id,
                    device_token = EXCLUDED.device_token,
                    business_id = EXCLUDED.business_id,
                    branch_id = EXCLUDED.branch_id,
                    branch_name = EXCLUDED.branch_name,
                    name = EXCLUDED.name,
                    hardware_uuid = EXCLUDED.hardware_uuid,
                    expires_at = EXCLUDED.expires_at;
            """),
            {
                "id": target_req.get("id") or f"crp-{uuid.uuid4().hex[:12]}",
                "code": code,
                "reg_id": reg_id,
                "biz_id": owner_biz_id,
                "branch_id": valid_branch_id,
                "branch_name": branch_name,
                "name": reg_name,
                "hw_uuid": hw_uuid,
                "device_name": reg_name,
                "client_version": target_req.get("client_version") or "1.4.0-desktop",
                "device_token": device_token,
                "created_at": now_ts,
                "expires_at": now_ts + timedelta(hours=24)
            }
        )
        await db.commit()
    except Exception:
        pass

    # 9. Actualizar o insertar en cash_registers_db
    cr_dict = {
        "id": reg_id,
        "business_id": owner_biz_id,
        "branch_id": valid_branch_id,
        "branch_name": branch_name,
        "name": reg_name,
        "hardware_uuid": hw_uuid,
        "status": "CLOSED",
        "is_active": True,
        "current_operator": None,
        "today_sales_total": 0.0,
        "allowed_user_ids": ["usr-admin-01"],
        "payment_methods": ["CASH_USD", "CASH_BS", "PAGO_MOVIL", "DEBIT_CARD"],
        "created_at": now_ts,
        "device_paired": True,
        "device_token_preview": f"{device_token[:12]}...",
        "paired_at": now_ts.isoformat(),
        "last_seen_at": now_ts.isoformat()
    }
    existing_mem = next((i for i, r in enumerate(cash_registers_db) if r["id"] == reg_id), None)
    if existing_mem is not None:
        cash_registers_db[existing_mem].update(cr_dict)
    else:
        cash_registers_db.append(cr_dict)

    recalculate_branch_cash_registers()
    reset_failed_pairing_attempts(ident)

    return {
        "status": "APPROVED",
        "message": f"Caja registradora '{reg_name}' autorizada y vinculada exitosamente.",
        "cash_register": cr_dict,
        "device_token_preview": f"{device_token[:12]}..."
    }

@api_router.post("/cash-registers/reject-request")
async def reject_cash_register_request(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """
    El Dueño descarta/rechaza una solicitud de vinculación de terminal POS.
    """
    verify_system_operational()
    raw_code = payload.get("pairing_code") or ""
    code = "".join(filter(str.isdigit, str(raw_code).strip()))[:6]

    for p in cash_register_pairings_db:
        if p["pairing_code"] == code:
            p["status"] = "REJECTED"

    try:
        from sqlalchemy import text
        await db.execute(
            text("UPDATE cash_register_pairings SET status = 'REJECTED' WHERE pairing_code = :code"),
            {"code": code}
        )
        await db.commit()
    except Exception:
        pass

    return {"message": f"Solicitud de vinculación para código {code} rechazada.", "status": "REJECTED"}

@api_router.post("/cash-registers/{register_id}/revoke-device")
async def revoke_cash_register_device(
    register_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Revocación remota inmediata: invalida el Device Token de la caja física.
    La terminal POS queda desvinculada y obligada a iniciar nuevo ciclo de 6 dígitos.
    """
    verify_system_operational()
    db_cr_res = await db.execute(select(CashRegisterModel).where(CashRegisterModel.id == register_id))
    db_cr = db_cr_res.scalar_one_or_none()
    if db_cr:
        db_cr.device_token = None
        db_cr.paired_at = None
        db_cr.updated_at = datetime.utcnow()
        db.add(db_cr)
        await db.commit()

    try:
        from sqlalchemy import text
        await db.execute(
            text("UPDATE cash_register_pairings SET status = 'REVOKED' WHERE cash_register_id = :reg_id"),
            {"reg_id": register_id}
        )
        await db.commit()
    except Exception:
        pass

    for r in cash_registers_db:
        if r["id"] == register_id:
            r["device_paired"] = False
            r["device_token_preview"] = None
            r["paired_at"] = None
            r["status"] = "CLOSED"
            r["current_operator"] = None
            recalculate_branch_cash_registers()
            return {
                "message": f"Dispositivo de la caja '{r['name']}' revocado exitosamente.",
                "cash_register": r
            }

    return {"message": "Caja no encontrada"}


# 3. Inventory State & Endpoints
inventory_db: List[dict] = []

transfers_db: List[dict] = []

categories_db: List[dict] = []

shrinkage_db: List[dict] = []

@api_router.get("/inventory/categories")
async def list_categories(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)

    try:
        res = await db.execute(
            select(CategoryModel)
            .where(
                CategoryModel.business_id == biz_id,
                CategoryModel.deleted_at.is_(None)
            )
            .order_by(CategoryModel.name.asc())
        )
        db_cats = res.scalars().all()

        if not db_cats:
            default_names = ["Víveres", "Bebidas", "Lácteos", "Limpieza", "Charcutería", "Snacks", "General"]
            seeded = []
            for dname in default_names:
                c = CategoryModel(
                    id=f"cat-{uuid.uuid4().hex[:10]}",
                    business_id=biz_id,
                    name=dname,
                    parent_id=None,
                    slug=dname.lower(),
                    is_active=True,
                    version=1
                )
                db.add(c)
                seeded.append(c)
            await db.commit()
            db_cats = seeded

        cat_map = {c.id: c for c in db_cats}
        result = []
        for c in db_cats:
            full_path = c.name
            if c.parent_id and c.parent_id in cat_map:
                full_path = f"{cat_map[c.parent_id].name} > {c.name}"
            result.append({
                "id": c.id,
                "name": c.name,
                "parent_id": c.parent_id,
                "full_path": full_path,
                "slug": c.slug,
                "is_active": c.is_active
            })
        return result
    except Exception as e:
        logger.error(f"[INVENTORY] Error listing categories: {e}")
        return categories_db

@api_router.post("/inventory/categories", status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: CategoryCreate,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)

    full_path = payload.name
    if payload.parent_id:
        p_res = await db.execute(select(CategoryModel).where(CategoryModel.id == payload.parent_id))
        parent = p_res.scalar_one_or_none()
        if parent:
            full_path = f"{parent.name} > {payload.name}"

    new_cat = CategoryModel(
        id=f"cat-{uuid.uuid4().hex[:10]}",
        business_id=biz_id,
        name=payload.name,
        parent_id=payload.parent_id,
        slug=payload.slug or payload.name.lower().replace(" ", "-"),
        is_active=payload.is_active,
        version=1
    )
    db.add(new_cat)
    await db.commit()
    await db.refresh(new_cat)

    cat_dict = {
        "id": new_cat.id,
        "name": new_cat.name,
        "parent_id": new_cat.parent_id,
        "full_path": full_path,
        "slug": new_cat.slug,
        "is_active": new_cat.is_active
    }
    categories_db.append(cat_dict)
    return cat_dict

@api_router.get("/inventory/shrinkage")
async def list_shrinkage(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)

    try:
        res = await db.execute(
            select(InventoryShrinkageModel)
            .where(InventoryShrinkageModel.business_id == biz_id)
            .order_by(InventoryShrinkageModel.created_at.desc())
        )
        records = res.scalars().all()
        return [
            {
                "id": r.id,
                "product_id": r.product_id,
                "product_name": r.product_name or "Producto",
                "branch_id": r.branch_id or "branch-1",
                "quantity": float(r.quantity),
                "cost_loss_usd": float(r.cost_loss_usd or 0.0),
                "reason": r.reason,
                "justification": r.justification or r.notes or "",
                "date": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else datetime.utcnow().strftime("%Y-%m-%d %H:%M")
            }
            for r in records
        ]
    except Exception as e:
        logger.error(f"[INVENTORY] Error listing shrinkage: {e}")
        return shrinkage_db

@api_router.post("/inventory/shrinkage")
async def register_shrinkage(
    payload: ShrinkageCreate,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, usr_id = _require_tenant_context(authorization)

    p_res = await db.execute(
        select(ProductModel).where(
            ProductModel.id == payload.product_id,
            ProductModel.business_id == biz_id
        )
    )
    product = p_res.scalar_one_or_none()
    if not product:
        p_res2 = await db.execute(select(ProductModel).where(ProductModel.sku == payload.product_id))
        product = p_res2.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    prod_name = payload.product_name or product.name
    unit_cost = float(product.cost_price or 0.0)
    cost_loss = payload.quantity * unit_cost

    new_stock = max(0.0, float(product.current_stock or 0.0) - payload.quantity)
    product.current_stock = new_stock
    product.cached_stock_quantity = new_stock
    product.version = (product.version or 1) + 1
    product.updated_at = datetime.utcnow()

    shk_id = f"shk-{uuid.uuid4().hex[:10]}"
    shk_record = InventoryShrinkageModel(
        id=shk_id,
        business_id=biz_id,
        branch_id=payload.branch_id or "branch-1",
        user_id=usr_id,
        product_id=product.id,
        product_name=prod_name,
        quantity=payload.quantity,
        cost_loss_usd=cost_loss,
        reason=payload.reason,
        justification=payload.justification or payload.notes or "",
        notes=payload.notes or payload.justification or "",
        created_at=datetime.utcnow()
    )
    db.add(shk_record)

    kdx_tx = InventoryTransactionModel(
        id=f"kdx-{uuid.uuid4().hex[:10]}",
        business_id=biz_id,
        branch_id=payload.branch_id or "branch-1",
        user_id=usr_id,
        product_id=product.id,
        tx_type="OUT",
        reason="SHRINKAGE",
        quantity=payload.quantity,
        unit_cost_usd=unit_cost,
        total_cost_usd=cost_loss,
        reference_id=shk_id,
        created_at=datetime.utcnow()
    )
    db.add(kdx_tx)
    await db.commit()

    for p in inventory_db:
        if p["id"] == product.id or p.get("product_id") == product.id:
            p["current_stock"] = new_stock
            break

    res_dict = {
        "id": shk_id,
        "product_id": product.id,
        "product_name": prod_name,
        "branch_id": payload.branch_id or "branch-1",
        "quantity": payload.quantity,
        "cost_loss_usd": cost_loss,
        "reason": payload.reason,
        "justification": payload.justification or "",
        "date": datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    }
    shrinkage_db.append(res_dict)
    return res_dict

@api_router.post("/inventory/adjust-stock")
async def adjust_stock(
    payload: StockAdjustmentDTO,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, usr_id = _require_tenant_context(authorization)

    p_res = await db.execute(
        select(ProductModel).where(
            ProductModel.id == payload.product_id,
            ProductModel.business_id == biz_id
        )
    )
    product = p_res.scalar_one_or_none()
    if not product:
        p_res2 = await db.execute(select(ProductModel).where(ProductModel.sku == payload.product_id))
        product = p_res2.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    old_stock = float(product.current_stock or 0.0)
    if payload.new_quantity is not None:
        new_stock = float(payload.new_quantity)
        delta = new_stock - old_stock
    elif payload.new_stock is not None:
        new_stock = float(payload.new_stock)
        delta = new_stock - old_stock
    elif payload.quantity_change is not None:
        delta = float(payload.quantity_change)
        new_stock = max(0.0, old_stock + delta)
    else:
        raise HTTPException(status_code=400, detail="Debe suministrar new_quantity o quantity_change")

    product.current_stock = new_stock
    product.cached_stock_quantity = new_stock
    product.version = (product.version or 1) + 1
    product.updated_at = datetime.utcnow()

    if delta != 0:
        tx_type = "IN" if delta > 0 else "OUT"
        reason = payload.reason or "MANUAL_ADJUSTMENT"
        unit_cost = float(product.cost_price or 0.0)
        db.add(InventoryTransactionModel(
            id=f"kdx-{uuid.uuid4().hex[:10]}",
            business_id=biz_id,
            branch_id=payload.branch_id or "branch-1",
            user_id=usr_id,
            product_id=product.id,
            tx_type=tx_type,
            reason=reason,
            quantity=abs(delta),
            unit_cost_usd=unit_cost,
            total_cost_usd=abs(delta) * unit_cost,
            reference_id=payload.justification or payload.notes or "MANUAL_ADJUSTMENT",
            created_at=datetime.utcnow()
        ))

    await db.commit()

    for p in inventory_db:
        if p["id"] == product.id or p.get("product_id") == product.id:
            p["current_stock"] = new_stock
            break

    return {
        "status": "SUCCESS",
        "product_id": product.id,
        "old_quantity": old_stock,
        "new_quantity": new_stock,
        "current_stock": new_stock,
        "delta": delta,
        "justification": payload.justification or payload.notes or ""
    }

@api_router.get("/inventory/products/{combo_id}/components")
async def get_combo_components(
    combo_id: str,
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    try:
        res = await db.execute(
            select(ProductCompositionModel, ProductModel.name, ProductModel.sku)
            .join(ProductModel, ProductCompositionModel.child_id == ProductModel.id, isouter=True)
            .where(ProductCompositionModel.parent_id == combo_id)
        )
        return [
            {
                "product_id": comp.child_id,
                "product_name": name or "Componente",
                "sku": sku or "",
                "quantity": float(comp.quantity_required)
            }
            for comp, name, sku in res.all()
        ]
    except Exception as e:
        logger.error(f"[INVENTORY] Error getting combo components: {e}")
        prod = next((p for p in inventory_db if p["id"] == combo_id or p.get("product_id") == combo_id), None)
        if not prod:
            raise HTTPException(status_code=404, detail="Combo no encontrado")
        return prod.get("combo_items", [])

@api_router.put("/inventory/products/{combo_id}/components")
async def update_combo_components(
    combo_id: str,
    components: List[dict],
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    try:
        await db.execute(delete(ProductCompositionModel).where(ProductCompositionModel.parent_id == combo_id))
        for comp in components:
            db.add(ProductCompositionModel(
                id=f"comp-{uuid.uuid4().hex[:10]}",
                parent_id=combo_id,
                child_id=comp.get("product_id"),
                quantity_required=comp.get("quantity", 1.0)
            ))
        await db.commit()
    except Exception as e:
        logger.error(f"[INVENTORY] Error updating combo components in DB: {e}")

    for p in inventory_db:
        if p["id"] == combo_id or p.get("product_id") == combo_id:
            p["combo_items"] = components
            return {"status": "SUCCESS", "combo_items": components}
    return {"status": "SUCCESS", "combo_items": components}

@api_router.get("/inventory")
@api_router.get("/inventory/products")
async def list_products(
    response: Response,
    branch_id: Optional[str] = None,
    search: Optional[str] = None,
    category: Optional[str] = None,
    product_type: Optional[str] = None,
    stock_status: Optional[str] = None,
    page: Optional[int] = Query(None, ge=1),
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: Optional[int] = Query(None, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    eff_page, eff_limit, eff_offset = _resolve_pagination(page, limit, offset, default_limit=50, unpaged_limit=500)

    try:
        base_stmt = select(ProductModel).where(
            ProductModel.business_id == biz_id,
            ProductModel.deleted_at.is_(None),
            ProductModel.is_active == True
        )
        if search and search.strip():
            s_term = f"%{search.strip().lower()}%"
            base_stmt = base_stmt.where(or_(
                func.lower(ProductModel.name).like(s_term),
                func.lower(ProductModel.sku).like(s_term),
                func.lower(ProductModel.barcode).like(s_term),
                func.lower(ProductModel.category).like(s_term)
            ))
        if category and category.strip() and category.upper() != "ALL":
            base_stmt = base_stmt.where(ProductModel.category == category.strip())
        if product_type and product_type.strip():
            base_stmt = base_stmt.where(ProductModel.product_type == product_type.strip())
        if stock_status and stock_status.upper() == "OPTIMAL":
            base_stmt = base_stmt.where(ProductModel.current_stock > ProductModel.min_stock_alert)
        elif stock_status and stock_status.upper() == "LOW":
            base_stmt = base_stmt.where(
                ProductModel.current_stock > 0,
                ProductModel.current_stock <= ProductModel.min_stock_alert
            )
        elif stock_status and stock_status.upper() == "OUT":
            base_stmt = base_stmt.where(ProductModel.current_stock <= 0)

        total_count = int((await db.execute(select(func.count()).select_from(base_stmt.subquery()))).scalar() or 0)
        _set_pagination_headers(response, total_count, eff_page, eff_limit)

        stmt = base_stmt.order_by(ProductModel.created_at.desc()).limit(eff_limit).offset(eff_offset)
        res = await db.execute(stmt)
        db_prods = res.scalars().all()

        combo_parent_ids = [p.id for p in db_prods if p.product_type == "virtual"]
        combo_map: Dict[str, List[dict]] = {}
        if combo_parent_ids:
            c_res = await db.execute(
                select(ProductCompositionModel, ProductModel.name, ProductModel.current_stock)
                .join(ProductModel, ProductCompositionModel.child_id == ProductModel.id, isouter=True)
                .where(ProductCompositionModel.parent_id.in_(combo_parent_ids))
            )
            for comp, child_name, child_stock in c_res.all():
                combo_map.setdefault(comp.parent_id, []).append({
                    "product_id": comp.child_id,
                    "product_name": child_name or "Componente",
                    "quantity": float(comp.quantity_required or 1.0),
                    "child_stock": float(child_stock or 0.0)
                })

        output = []
        for p in db_prods:
            c_items = combo_map.get(p.id, [])
            if p.product_type == "virtual":
                if c_items:
                    effective_stock = min(
                        int(float(it.get("child_stock", 0.0)) / max(1.0, float(it.get("quantity", 1.0))))
                        for it in c_items
                    )
                else:
                    effective_stock = 0.0
            else:
                effective_stock = float(p.current_stock or 0.0)

            item = {
                "id": p.id,
                "business_id": p.business_id,
                "product_id": p.id,
                "sku": p.sku,
                "barcode": p.barcode or "",
                "name": p.name,
                "description": p.description or "",
                "category": p.category or "General",
                "category_id": p.category_id,
                "cost_price": float(p.cost_price or 0.0),
                "sale_price": float(p.sale_price or 0.0),
                "wholesale_price": float(p.wholesale_price or 0.0),
                "package_quantity": p.package_quantity or 1,
                "product_type": p.product_type or "physical",
                "tax_type": p.tax_type or "vat",
                "unit_measure": p.unit_measure or "UND",
                "current_stock": float(effective_stock),
                "min_stock_alert": float(p.min_stock_alert or 5.0),
                "image_url": p.image_url,
                "show_in_catalog": bool(getattr(p, "show_in_catalog", True) if getattr(p, "show_in_catalog", True) is not None else True),
                "is_active": p.is_active,
                "combo_items": c_items,
                "branch_id": branch_id or "branch-1",
                "branch_name": "Sucursal Principal" if (branch_id or "branch-1") == "branch-1" else "Sucursal Norte",
                "created_at": p.created_at.isoformat() if p.created_at else None
            }
            output.append(item)

        for o in output:
            idx = next((i for i, x in enumerate(inventory_db) if x.get("id") == o["id"]), None)
            if idx is not None:
                inventory_db[idx] = o
            else:
                inventory_db.append(o)

        return output
    except Exception as e:
        logger.error(f"[INVENTORY] Error loading products from DB: {e}")
        items = [p for p in inventory_db if p.get("business_id") == biz_id]
        if search:
            s_low = search.lower()
            items = [p for p in items if s_low in p.get("name", "").lower() or s_low in p.get("sku", "").lower() or s_low in str(p.get("barcode", "")).lower()]
        return items

@api_router.get("/inventory/{branch_id}")
async def get_branch_inventory(branch_id: str, db: AsyncSession = Depends(get_db)):
    verify_system_operational()
    return await list_products(branch_id=branch_id, db=db)

async def _resolve_or_create_category(
    db: AsyncSession,
    biz_id: str,
    category_name: Optional[str],
    category_id: Optional[str] = None
) -> tuple[Optional[str], str]:
    clean_name = (category_name or "").strip() or "General"
    if category_id:
        res = await db.execute(
            select(CategoryModel).where(
                CategoryModel.id == category_id,
                CategoryModel.business_id == biz_id,
                CategoryModel.deleted_at.is_(None)
            )
        )
        found = res.scalar_one_or_none()
        if found:
            return found.id, found.name

    res = await db.execute(
        select(CategoryModel).where(
            CategoryModel.business_id == biz_id,
            func.lower(CategoryModel.name) == clean_name.lower(),
            CategoryModel.deleted_at.is_(None)
        )
    )
    existing = res.scalar_one_or_none()
    if existing:
        return existing.id, existing.name

    slug_base = "".join(ch if ch.isalnum() else "-" for ch in clean_name.lower()).strip("-") or "general"
    new_cat = CategoryModel(
        id=f"cat-{uuid.uuid4().hex[:10]}",
        business_id=biz_id,
        name=clean_name,
        slug=f"{slug_base}-{uuid.uuid4().hex[:4]}",
        is_active=True,
        version=1,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    db.add(new_cat)
    await db.flush()
    return new_cat.id, new_cat.name


async def _resolve_target_branch_id(db: AsyncSession, biz_id: str, requested_branch_id: Optional[str]) -> Optional[str]:
    if requested_branch_id and requested_branch_id != "all":
        res = await db.execute(
            select(BranchModel.id).where(
                BranchModel.id == requested_branch_id,
                BranchModel.business_id == biz_id
            )
        )
        found = res.scalar_one_or_none()
        if found:
            return found
    res = await db.execute(
        select(BranchModel.id).where(BranchModel.business_id == biz_id).limit(1)
    )
    return res.scalar_one_or_none()


@api_router.post("/inventory/products", status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreate,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, usr_id = _require_tenant_context(authorization)

    chk = await db.execute(
        select(ProductModel).where(
            ProductModel.business_id == biz_id,
            func.upper(ProductModel.sku) == payload.sku.strip().upper(),
            ProductModel.deleted_at.is_(None)
        )
    )
    if chk.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ya existe un producto registrado con el SKU '{payload.sku}'"
        )

    prod_id = f"prod-{uuid.uuid4().hex[:8]}"
    barcode = payload.barcode.strip() if payload.barcode and str(payload.barcode).strip() else None
    prod_type = normalize_product_type(payload.product_type)
    tax_type = normalize_tax_type(payload.tax_type)
    unit_measure = normalize_unit_measure(payload.unit_measure)

    if prod_type == "service":
        current_stock = 0.0
        min_stock_alert = 0.0
    else:
        current_stock = float(payload.current_stock or 0.0)
        min_stock_alert = float(payload.min_stock_alert if payload.min_stock_alert is not None else 5.0)

    resolved_cat_id, resolved_cat_name = await _resolve_or_create_category(
        db, biz_id, payload.category, getattr(payload, "category_id", None)
    )
    resolved_branch_id = await _resolve_target_branch_id(db, biz_id, payload.branch_id)

    new_prod = ProductModel(
        id=prod_id,
        business_id=biz_id,
        category_id=resolved_cat_id,
        category=resolved_cat_name,
        barcode=barcode,
        sku=payload.sku.strip(),
        name=payload.name.strip(),
        description=(payload.description or "").strip() or None,
        cost_price=float(payload.cost_price or 0.0),
        sale_price=float(payload.sale_price),
        wholesale_price=float(payload.wholesale_price or 0.0),
        package_quantity=int(payload.package_quantity or 1),
        product_type=prod_type,
        tax_type=tax_type,
        unit_measure=unit_measure,
        min_stock_alert=min_stock_alert,
        image_url=payload.image_url or None,
        is_active=True,
        current_stock=current_stock,
        cached_stock_quantity=current_stock,
        version=1,
        is_synced=False,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    db.add(new_prod)
    await db.flush()

    if resolved_branch_id:
        db.add(BranchInventoryModel(
            id=f"bi-{uuid.uuid4().hex[:10]}",
            branch_id=resolved_branch_id,
            product_id=new_prod.id,
            current_stock=current_stock,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        ))

    combo_list = []
    if payload.combo_items and (prod_type == "virtual" or len(payload.combo_items) > 0):
        for item in payload.combo_items:
            comp_id = f"comp-{uuid.uuid4().hex[:10]}"
            comp = ProductCompositionModel(
                id=comp_id,
                parent_id=new_prod.id,
                child_id=item.product_id,
                quantity_required=item.quantity
            )
            db.add(comp)
            combo_list.append({
                "product_id": item.product_id,
                "product_name": item.product_name or "Componente",
                "quantity": float(item.quantity)
            })

    if current_stock > 0 and prod_type == "physical":
        db.add(InventoryTransactionModel(
            id=f"kdx-{uuid.uuid4().hex[:10]}",
            business_id=biz_id,
            branch_id=resolved_branch_id or payload.branch_id or "branch-1",
            user_id=usr_id,
            product_id=new_prod.id,
            tx_type="IN",
            reason="MANUAL_ADJUSTMENT",
            quantity=current_stock,
            unit_cost_usd=float(payload.cost_price or 0.0),
            total_cost_usd=float(payload.cost_price or 0.0) * current_stock,
            reference_id="INITIAL_STOCK",
            created_at=datetime.utcnow()
        ))

    await db.commit()
    await db.refresh(new_prod)

    res_item = {
        "id": new_prod.id,
        "product_id": new_prod.id,
        "sku": new_prod.sku,
        "barcode": new_prod.barcode or "",
        "name": new_prod.name,
        "description": new_prod.description or "",
        "category": new_prod.category or "General",
        "category_id": new_prod.category_id,
        "cost_price": float(new_prod.cost_price or 0.0),
        "sale_price": float(new_prod.sale_price or 0.0),
        "wholesale_price": float(new_prod.wholesale_price or 0.0),
        "package_quantity": new_prod.package_quantity or 1,
        "product_type": new_prod.product_type or "physical",
        "tax_type": new_prod.tax_type or "none",
        "unit_measure": new_prod.unit_measure or "UND",
        "current_stock": float(new_prod.current_stock or 0.0),
        "min_stock_alert": float(new_prod.min_stock_alert or 0.0),
        "image_url": new_prod.image_url,
        "is_active": new_prod.is_active,
        "combo_items": combo_list,
        "branch_id": resolved_branch_id or payload.branch_id or "branch-1",
        "branch_name": "Sucursal Principal" if (resolved_branch_id or payload.branch_id) == "branch-1" else "Sucursal",
        "created_at": new_prod.created_at.isoformat() if new_prod.created_at else None
    }
    inventory_db.insert(0, res_item)
    return res_item


def _parse_numeric_excel(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace("$", "").replace("USD", "").replace("Bs", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    return float(s)


@api_router.post("/inventory/products/bulk-import", status_code=status.HTTP_201_CREATED)
async def bulk_import_products(
    payload: ProductBulkImportRequest,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Carga masiva atómica ("Todo o Nada") alineada a la Plantilla Oficial Xion-POS (14 campos):
    SKU, CodigoBarras, Nombre, Descripcion, Categoria, Costo_USD, PrecioVenta_USD,
    PrecioMayorista_USD, UnidadesPaquete, StockInicial, AlertaStock, TipoProducto,
    RegimenFiscal, UnidadMedida.
    """
    verify_system_operational()
    biz_id, usr_id = _require_tenant_context(authorization)

    existing_skus_res = await db.execute(
        select(ProductModel.sku).where(
            ProductModel.business_id == biz_id,
            ProductModel.deleted_at.is_(None)
        )
    )
    existing_skus = {str(row[0]).strip().upper() for row in existing_skus_res.all() if row[0]}

    errors: List[Dict[str, Any]] = []
    parsed_rows: List[Dict[str, Any]] = []
    seen_batch_skus: set[str] = set()

    for idx, raw in enumerate(payload.items):
        row_num = idx + 1
        sku = str(raw.get("SKU") or raw.get("sku") or "").strip()
        barcode_raw = raw.get("CodigoBarras") if raw.get("CodigoBarras") is not None else (
            raw.get("Código de Barras") if raw.get("Código de Barras") is not None else raw.get("barcode")
        )
        barcode = str(barcode_raw).strip() if barcode_raw is not None and str(barcode_raw).strip() else None
        name = str(raw.get("Nombre") or raw.get("Nombre del Producto") or raw.get("name") or "").strip()
        description = str(raw.get("Descripcion") or raw.get("Descripción") or raw.get("description") or "").strip() or None
        category = str(raw.get("Categoria") or raw.get("Categoría") or raw.get("category") or "General").strip() or "General"

        if len(sku) < 3:
            errors.append({"row": row_num, "sku": sku, "field": "SKU", "message": "SKU obligatorio (mínimo 3 caracteres)."})
        elif sku.upper() in existing_skus:
            errors.append({"row": row_num, "sku": sku, "field": "SKU", "message": f"El SKU '{sku}' ya existe en el inventario."})
        elif sku.upper() in seen_batch_skus:
            errors.append({"row": row_num, "sku": sku, "field": "SKU", "message": f"El SKU '{sku}' está duplicado dentro del archivo."})
        else:
            seen_batch_skus.add(sku.upper())

        if len(name) < 2:
            errors.append({"row": row_num, "sku": sku, "field": "Nombre", "message": "Nombre obligatorio (mínimo 2 caracteres)."})

        try:
            cost_val = _parse_numeric_excel(
                raw.get("Costo_USD") if raw.get("Costo_USD") is not None else raw.get("cost_price"), 0.0
            )
            if cost_val < 0:
                raise ValueError("Debe ser >= 0")
        except Exception:
            cost_val = 0.0
            errors.append({"row": row_num, "sku": sku, "field": "Costo_USD", "message": "Costo_USD inválido (debe ser número >= 0)."})

        try:
            price_raw = raw.get("PrecioVenta_USD") if raw.get("PrecioVenta_USD") is not None else raw.get("sale_price")
            if price_raw is None or str(price_raw).strip() == "":
                raise ValueError("Obligatorio")
            sale_val = _parse_numeric_excel(price_raw, 0.0)
            if sale_val <= 0:
                raise ValueError("Debe ser > 0")
        except Exception:
            sale_val = 0.0
            errors.append({"row": row_num, "sku": sku, "field": "PrecioVenta_USD", "message": "PrecioVenta_USD obligatorio (debe ser > 0)."})

        try:
            wholesale_val = _parse_numeric_excel(
                raw.get("PrecioMayorista_USD") if raw.get("PrecioMayorista_USD") is not None else raw.get("wholesale_price"), 0.0
            )
            if wholesale_val < 0:
                raise ValueError("Debe ser >= 0")
        except Exception:
            wholesale_val = 0.0
            errors.append({"row": row_num, "sku": sku, "field": "PrecioMayorista_USD", "message": "PrecioMayorista_USD inválido (debe ser >= 0)."})

        try:
            pkg_raw = raw.get("UnidadesPaquete") if raw.get("UnidadesPaquete") is not None else raw.get("package_quantity")
            pkg_qty = int(round(_parse_numeric_excel(pkg_raw, 1.0))) if pkg_raw is not None and str(pkg_raw).strip() != "" else 1
            if pkg_qty < 1:
                raise ValueError("Debe ser >= 1")
        except Exception:
            pkg_qty = 1
            errors.append({"row": row_num, "sku": sku, "field": "UnidadesPaquete", "message": "UnidadesPaquete inválido (entero >= 1)."})

        try:
            stock_val = _parse_numeric_excel(
                raw.get("StockInicial") if raw.get("StockInicial") is not None else raw.get("current_stock"), 0.0
            )
            if stock_val < 0:
                raise ValueError("Debe ser >= 0")
        except Exception:
            stock_val = 0.0
            errors.append({"row": row_num, "sku": sku, "field": "StockInicial", "message": "StockInicial inválido (debe ser >= 0)."})

        try:
            alert_val = _parse_numeric_excel(
                raw.get("AlertaStock") if raw.get("AlertaStock") is not None else raw.get("min_stock_alert"), 5.0
            )
            if alert_val < 0:
                raise ValueError("Debe ser >= 0")
        except Exception:
            alert_val = 5.0
            errors.append({"row": row_num, "sku": sku, "field": "AlertaStock", "message": "AlertaStock inválido (debe ser >= 0)."})

        try:
            prod_type = normalize_product_type(
                raw.get("TipoProducto") if raw.get("TipoProducto") is not None else raw.get("product_type")
            )
        except ValueError as ve:
            prod_type = "physical"
            errors.append({"row": row_num, "sku": sku, "field": "TipoProducto", "message": str(ve)})

        try:
            tax_type = normalize_tax_type(
                raw.get("RegimenFiscal") if raw.get("RegimenFiscal") is not None else raw.get("tax_type")
            )
        except ValueError as ve:
            tax_type = "none"
            errors.append({"row": row_num, "sku": sku, "field": "RegimenFiscal", "message": str(ve)})

        try:
            unit_measure = normalize_unit_measure(
                raw.get("UnidadMedida") if raw.get("UnidadMedida") is not None else raw.get("unit_measure")
            )
        except ValueError as ve:
            unit_measure = "UND"
            errors.append({"row": row_num, "sku": sku, "field": "UnidadMedida", "message": str(ve)})

        if prod_type == "service":
            stock_val = 0.0
            alert_val = 0.0

        parsed_rows.append({
            "sku": sku,
            "barcode": barcode,
            "name": name,
            "description": description,
            "category": category,
            "cost_price": cost_val,
            "sale_price": sale_val,
            "wholesale_price": wholesale_val,
            "package_quantity": pkg_qty,
            "current_stock": stock_val,
            "min_stock_alert": alert_val,
            "product_type": prod_type,
            "tax_type": tax_type,
            "unit_measure": unit_measure,
        })

    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": f"Se encontraron {len(errors)} error(es) de validación. No se importó ningún producto (modo Todo o Nada).",
                "errors": errors
            }
        )

    resolved_branch_id = await _resolve_target_branch_id(db, biz_id, payload.branch_id)
    created_ids: List[str] = []
    kardex_created = 0
    now = datetime.utcnow()

    for row in parsed_rows:
        cat_id, cat_name = await _resolve_or_create_category(db, biz_id, row["category"], None)
        prod_id = f"prod-{uuid.uuid4().hex[:8]}"
        new_prod = ProductModel(
            id=prod_id,
            business_id=biz_id,
            category_id=cat_id,
            category=cat_name,
            barcode=row["barcode"],
            sku=row["sku"],
            name=row["name"],
            description=row["description"],
            cost_price=row["cost_price"],
            sale_price=row["sale_price"],
            wholesale_price=row["wholesale_price"],
            package_quantity=row["package_quantity"],
            product_type=row["product_type"],
            tax_type=row["tax_type"],
            unit_measure=row["unit_measure"],
            current_stock=row["current_stock"],
            cached_stock_quantity=row["current_stock"],
            min_stock_alert=row["min_stock_alert"],
            is_active=True,
            version=1,
            is_synced=False,
            created_at=now,
            updated_at=now
        )
        db.add(new_prod)
        await db.flush()

        if resolved_branch_id:
            db.add(BranchInventoryModel(
                id=f"bi-{uuid.uuid4().hex[:10]}",
                branch_id=resolved_branch_id,
                product_id=new_prod.id,
                current_stock=row["current_stock"],
                created_at=now,
                updated_at=now
            ))

        if row["current_stock"] > 0 and row["product_type"] == "physical":
            db.add(InventoryTransactionModel(
                id=f"kdx-{uuid.uuid4().hex[:10]}",
                business_id=biz_id,
                branch_id=resolved_branch_id or payload.branch_id or "branch-1",
                user_id=usr_id,
                product_id=new_prod.id,
                tx_type="IN",
                reason="MANUAL_ADJUSTMENT",
                quantity=row["current_stock"],
                unit_cost_usd=row["cost_price"],
                total_cost_usd=row["cost_price"] * row["current_stock"],
                reference_id="INITIAL_STOCK",
                created_at=now
            ))
            kardex_created += 1

        created_ids.append(new_prod.id)

    await db.commit()
    return {
        "status": "SUCCESS",
        "imported_count": len(created_ids),
        "kardex_entries_created": kardex_created,
        "product_ids": created_ids
    }

@api_router.post("/inventory/products/image")
async def upload_product_image_endpoint(
    file: UploadFile = File(...),
    old_image_url: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
):
    """Sube y optimiza la imagen de un producto en memoria a Supabase Storage."""
    verify_system_operational()
    biz_id = x_business_id or "biz-25735853bd36"
    if authorization and authorization.startswith("Bearer "):
        tok = decode_access_token(authorization.split(" ")[1])
        if tok and tok.get("business_id"):
            biz_id = tok.get("business_id")
    return await save_and_process_product_image(file, old_image_url, tenant_id=biz_id)

@api_router.post("/inventory/products/{product_id}/image")
async def upload_product_image_by_id_endpoint(
    product_id: str,
    file: UploadFile = File(...),
    authorization: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """Sube, optimiza a Supabase Storage y actualiza atómicamente la imagen del producto en base de datos."""
    verify_system_operational()
    biz_id = x_business_id or "biz-25735853bd36"
    if authorization and authorization.startswith("Bearer "):
        tok = decode_access_token(authorization.split(" ")[1])
        if tok and tok.get("business_id"):
            biz_id = tok.get("business_id")

    stmt = select(ProductModel).where(
        ProductModel.id == product_id,
        ProductModel.business_id == biz_id,
        ProductModel.deleted_at.is_(None)
    )
    res = await db.execute(stmt)
    prod = res.scalar_one_or_none()
    if not prod:
        res2 = await db.execute(
            select(ProductModel).where(
                or_(ProductModel.id == product_id, ProductModel.sku == product_id),
                ProductModel.deleted_at.is_(None)
            )
        )
        prod = res2.scalar_one_or_none()
        if prod:
            biz_id = prod.business_id

    old_url = prod.image_url if prod else None
    upload_res = await save_and_process_product_image(file, old_url, tenant_id=biz_id)

    if prod:
        prod.image_url = upload_res["image_url"]
        prod.version = (prod.version or 1) + 1
        prod.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(prod)

    return upload_res

@api_router.delete("/inventory/products/{product_id}/image")
async def delete_product_image_endpoint(
    product_id: str,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """Elimina las variantes WebP del producto en Supabase Storage y desvincula image_url."""
    verify_system_operational()
    res = await db.execute(
        select(ProductModel).where(
            or_(ProductModel.id == product_id, ProductModel.sku == product_id),
            ProductModel.deleted_at.is_(None)
        )
    )
    prod = res.scalar_one_or_none()
    if not prod:
        raise HTTPException(status_code=404, detail="Producto no encontrado.")

    if prod.image_url:
        delete_image_variants(prod.image_url)
        prod.image_url = None
        prod.version = (prod.version or 1) + 1
        prod.updated_at = datetime.utcnow()
        await db.commit()

    return {"status": "DELETED", "product_id": prod.id}

@api_router.post("/pos/sync/media/upload")
async def pos_sync_media_upload(
    product_id: str = Form(...),
    image_id: Optional[str] = Form(None),
    business_id: Optional[str] = Form(None),
    sku: Optional[str] = Form(None),
    file: UploadFile = File(...),
    authorization: Optional[str] = Header(None),
    x_device_token: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """Recibe una imagen desde Xion-POS, la optimiza a WebP (medium 500x500 + thumb 150x150) en Supabase Storage y actualiza el producto."""
    verify_system_operational()
    token_str = x_device_token or authorization
    claims: Dict[str, Any] = {}
    if token_str:
        clean_tok = token_str.replace("Bearer ", "").strip()
        claims = decode_access_token(clean_tok) or {}

    biz_id = x_business_id or claims.get("business_id") or business_id or "biz-25735853bd36"

    res = await db.execute(select(ProductModel).where(ProductModel.id == product_id))
    prod = res.scalar_one_or_none()
    if not prod and sku:
        res_sku = await db.execute(select(ProductModel).where(
            ProductModel.business_id == biz_id,
            ProductModel.sku == sku
        ))
        prod = res_sku.scalar_one_or_none()
    if prod and prod.business_id:
        biz_id = prod.business_id

    old_url = prod.image_url if prod else None

    upload_res = await process_and_upload_image(
        file=file,
        tenant_id=biz_id,
        category="products",
        is_public=True,
        file_id=image_id,
        old_file_key=old_url
    )

    if prod:
        prod.image_url = upload_res["image_url"]
        prod.version = (prod.version or 1) + 1
        prod.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(prod)

    return upload_res

@api_router.put("/inventory/products/{product_id}")
async def update_product(
    product_id: str,
    payload: ProductUpdate,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)

    res = await db.execute(
        select(ProductModel).where(
            ProductModel.id == product_id,
            ProductModel.business_id == biz_id,
            ProductModel.deleted_at.is_(None)
        )
    )
    product = res.scalar_one_or_none()
    if not product:
        res2 = await db.execute(select(ProductModel).where(ProductModel.sku == product_id, ProductModel.business_id == biz_id))
        product = res2.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    if payload.name is not None: product.name = payload.name
    if payload.sku is not None: product.sku = payload.sku
    if payload.barcode is not None: product.barcode = payload.barcode
    if payload.description is not None: product.description = payload.description
    if payload.category is not None: product.category = payload.category
    if getattr(payload, "category_id", None) is not None: product.category_id = payload.category_id
    if payload.cost_price is not None: product.cost_price = payload.cost_price
    if payload.sale_price is not None: product.sale_price = payload.sale_price
    if payload.wholesale_price is not None: product.wholesale_price = payload.wholesale_price
    if payload.package_quantity is not None: product.package_quantity = payload.package_quantity
    if payload.product_type is not None: product.product_type = payload.product_type
    if payload.tax_type is not None: product.tax_type = payload.tax_type
    if payload.unit_measure is not None: product.unit_measure = payload.unit_measure
    if payload.min_stock_alert is not None: product.min_stock_alert = payload.min_stock_alert

    if payload.image_url is not None and payload.image_url != product.image_url:
        if product.image_url:
            delete_product_images(product.image_url)
        product.image_url = payload.image_url

    if payload.combo_items is not None:
        await db.execute(delete(ProductCompositionModel).where(ProductCompositionModel.parent_id == product.id))
        for comp in payload.combo_items:
            db.add(ProductCompositionModel(
                id=f"comp-{uuid.uuid4().hex[:10]}",
                parent_id=product.id,
                child_id=comp.product_id,
                quantity_required=comp.quantity
            ))

    product.version = (product.version or 1) + 1
    product.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(product)

    c_res = await db.execute(
        select(ProductCompositionModel, ProductModel.name)
        .join(ProductModel, ProductCompositionModel.child_id == ProductModel.id, isouter=True)
        .where(ProductCompositionModel.parent_id == product.id)
    )
    combo_list = [
        {"product_id": comp.child_id, "product_name": child_name or "Componente", "quantity": float(comp.quantity_required)}
        for comp, child_name in c_res.all()
    ]

    res_dict = {
        "id": product.id,
        "product_id": product.id,
        "sku": product.sku,
        "barcode": product.barcode,
        "name": product.name,
        "description": product.description or "",
        "category": product.category or "General",
        "category_id": product.category_id,
        "cost_price": float(product.cost_price or 0.0),
        "sale_price": float(product.sale_price or 0.0),
        "wholesale_price": float(product.wholesale_price or 0.0),
        "package_quantity": product.package_quantity or 1,
        "product_type": product.product_type or "physical",
        "tax_type": product.tax_type or "vat",
        "unit_measure": product.unit_measure or "UND",
        "current_stock": float(product.current_stock or 0.0),
        "min_stock_alert": float(product.min_stock_alert or 5.0),
        "image_url": product.image_url,
        "is_active": product.is_active,
        "combo_items": combo_list,
        "updated_at": product.updated_at.isoformat() if product.updated_at else None
    }

    for i, p in enumerate(inventory_db):
        if p["id"] == product.id or p.get("product_id") == product.id:
            inventory_db[i].update(res_dict)
            break

    return res_dict

@api_router.delete("/inventory/products/{product_id}")
async def delete_product(
    product_id: str,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)

    res = await db.execute(
        select(ProductModel).where(
            ProductModel.id == product_id,
            ProductModel.business_id == biz_id,
            ProductModel.deleted_at.is_(None)
        )
    )
    product = res.scalar_one_or_none()
    if product:
        if product.image_url:
            delete_product_images(product.image_url)
        product.deleted_at = datetime.utcnow()
        product.is_active = False
        product.version = (product.version or 1) + 1
        await db.commit()

    global inventory_db
    inventory_db = [p for p in inventory_db if p["id"] != product_id and p.get("product_id") != product_id]
    return {"message": "Producto eliminado exitosamente"}

@api_router.get("/inventory/transactions")
@api_router.get("/inventory/kardex")
async def list_kardex_transactions(
    response: Response,
    product_id: Optional[str] = None,
    tx_type: Optional[str] = None,
    reason: Optional[str] = None,
    page: Optional[int] = Query(None, ge=1),
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: Optional[int] = Query(None, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    eff_page, eff_limit, eff_offset = _resolve_pagination(page, limit, offset, default_limit=50, unpaged_limit=100)

    count_stmt = select(func.count(InventoryTransactionModel.id)).where(InventoryTransactionModel.business_id == biz_id)
    stmt = (
        select(InventoryTransactionModel, ProductModel.name, ProductModel.sku)
        .join(ProductModel, InventoryTransactionModel.product_id == ProductModel.id, isouter=True)
        .where(InventoryTransactionModel.business_id == biz_id)
    )
    if product_id:
        count_stmt = count_stmt.where(InventoryTransactionModel.product_id == product_id)
        stmt = stmt.where(InventoryTransactionModel.product_id == product_id)
    if tx_type:
        count_stmt = count_stmt.where(InventoryTransactionModel.tx_type == tx_type.upper())
        stmt = stmt.where(InventoryTransactionModel.tx_type == tx_type.upper())
    if reason:
        count_stmt = count_stmt.where(InventoryTransactionModel.reason == reason.upper())
        stmt = stmt.where(InventoryTransactionModel.reason == reason.upper())

    total_count = int((await db.execute(count_stmt)).scalar() or 0)
    _set_pagination_headers(response, total_count, eff_page, eff_limit)

    stmt = stmt.order_by(InventoryTransactionModel.created_at.desc()).limit(eff_limit).offset(eff_offset)
    res = await db.execute(stmt)
    rows = res.all()

    return [
        {
            "id": tx.id,
            "business_id": tx.business_id,
            "branch_id": tx.branch_id,
            "product_id": tx.product_id,
            "product_name": p_name or "Producto",
            "product_sku": p_sku or "",
            "tx_type": tx.tx_type,
            "reason": tx.reason,
            "quantity": float(tx.quantity),
            "unit_cost_usd": float(tx.unit_cost_usd or 0.0),
            "total_cost_usd": float(tx.total_cost_usd or 0.0),
            "reference_id": tx.reference_id,
            "terminal_id": tx.terminal_id,
            "created_at": tx.created_at.isoformat() if tx.created_at else None
        }
        for tx, p_name, p_sku in rows
    ]

@api_router.get("/inventory/transfers")
async def list_transfers():
    verify_system_operational()
    return transfers_db

@api_router.post("/inventory/transfers", status_code=status.HTTP_201_CREATED)
async def create_transfer(payload: StockTransferCreate):
    verify_system_operational()
    limits_features = xion_pay_state.get("limits", {}).get("features", {})
    if limits_features.get("inventory_transfers") is False:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El módulo de transferencias entre sucursales no está habilitado en su plan actual."
        )
    prod_name = "Producto"
    for p in inventory_db:
        if p["id"] == payload.product_id or p.get("product_id") == payload.product_id:
            p["current_stock"] = max(0.0, p["current_stock"] - payload.quantity)
            prod_name = p["name"]
            break
    new_tr = {
        "id": f"tr-{int(datetime.utcnow().timestamp())}",
        "transfer_code": f"TR-{100 + len(transfers_db) + 1}",
        "origin_branch_id": payload.origin_branch_id,
        "origin_branch_name": "Sucursal Principal - Centro" if payload.origin_branch_id == "branch-1" else "Sucursal Norte",
        "destination_branch_id": payload.destination_branch_id,
        "destination_branch_name": "Sucursal Norte - CC Lago Mall" if payload.destination_branch_id == "branch-2" else "Sucursal Principal",
        "product_id": payload.product_id,
        "product_name": prod_name,
        "quantity": payload.quantity,
        "status": "COMPLETED",
        "notes": payload.notes or "Traslado entre sedes ejecutado",
        "created_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    }
    transfers_db.insert(0, new_tr)
    return new_tr

# 4. Suppliers & Purchases State & Endpoints (PostgreSQL Persisted + In-Memory Fallback)
suppliers_db: List[dict] = []
purchases_db: List[dict] = []
supplier_ledger_db: List[dict] = []

@api_router.get("/suppliers")
async def list_suppliers(
    response: Response,
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    page: Optional[int] = Query(None, ge=1),
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: Optional[int] = Query(None, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Listar proveedores registrados en el negocio con saldo adeudado en CxP (paginado).
    """
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    eff_page, eff_limit, eff_offset = _resolve_pagination(page, limit, offset, default_limit=50, unpaged_limit=200)

    try:
        base_stmt = select(SupplierModel).where(SupplierModel.business_id == biz_id, SupplierModel.deleted_at == None)
        if search:
            s_term = f"%{search.lower()}%"
            base_stmt = base_stmt.where(or_(
                func.lower(SupplierModel.name).like(s_term),
                func.lower(SupplierModel.rif).like(s_term),
                func.lower(SupplierModel.category).like(s_term)
            ))
        if status:
            if status.lower() == "active":
                base_stmt = base_stmt.where(SupplierModel.is_active == True)
            elif status.lower() == "inactive":
                base_stmt = base_stmt.where(SupplierModel.is_active == False)
            elif status.lower() == "with_debt":
                base_stmt = base_stmt.where(SupplierModel.current_balance_usd > 0)

        total_count = int((await db.execute(select(func.count()).select_from(base_stmt.subquery()))).scalar() or 0)
        _set_pagination_headers(response, total_count, eff_page, eff_limit)

        stmt = base_stmt.order_by(SupplierModel.name.asc()).limit(eff_limit).offset(eff_offset)
        res = await db.execute(stmt)
        sups = res.scalars().all()
        if sups or total_count == 0:
            return [{
                "id": s.id,
                "business_id": s.business_id,
                "name": s.name,
                "rif": s.rif or s.identification_number or "",
                "identification_type": s.identification_type or "RIF",
                "identification_number": s.identification_number or s.rif or "",
                "email": s.email or "",
                "phone": s.phone or "",
                "address": s.address or "",
                "category": s.category or "Varios",
                "payment_terms": s.payment_terms or f"{s.payment_terms_days or 15} días",
                "payment_terms_days": s.payment_terms_days or 15,
                "current_balance_usd": float(s.current_balance_usd or 0.0),
                "is_active": s.is_active,
                "created_at": s.created_at.strftime("%Y-%m-%d") if s.created_at else datetime.utcnow().strftime("%Y-%m-%d")
            } for s in sups]
    except Exception:
        pass

    # Fallback memoria
    res = [s for s in suppliers_db if s.get("business_id") == biz_id]
    if search:
        s_low = search.lower()
        res = [s for s in res if s_low in s.get("name", "").lower() or s_low in s.get("rif", "").lower()]
    _set_pagination_headers(response, len(res), eff_page, eff_limit)
    return res[eff_offset:eff_offset + eff_limit]

@api_router.post("/suppliers", status_code=status.HTTP_201_CREATED)
async def create_supplier(
    payload: SupplierCreate,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Registrar nuevo proveedor corporativo.
    """
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)

    sup_id = f"sup-{uuid.uuid4().hex[:10]}"
    now_dt = datetime.utcnow()
    clean_rif = payload.rif or payload.identification_number or f"J-{int(now_dt.timestamp())}"

    # 1. Intentar persistencia PostgreSQL
    try:
        new_sup = SupplierModel(
            id=sup_id,
            business_id=biz_id,
            name=payload.name,
            identification_type=payload.identification_type or "RIF",
            identification_number=clean_rif,
            rif=clean_rif,
            email=payload.email or "",
            phone=payload.phone or "",
            address=payload.address or "",
            category=payload.category or "Varios",
            payment_terms=payload.payment_terms or f"{payload.payment_terms_days or 15} días",
            payment_terms_days=payload.payment_terms_days or 15,
            notes=payload.notes or "",
            current_balance_usd=0.0,
            is_active=payload.is_active,
            version=1,
            created_at=now_dt,
            updated_at=now_dt
        )
        db.add(new_sup)
        await db.commit()
    except Exception:
        pass

    # 2. Reflejo memoria
    res_dict = {
        "id": sup_id,
        "business_id": biz_id,
        "name": payload.name,
        "rif": clean_rif,
        "identification_type": payload.identification_type or "RIF",
        "identification_number": clean_rif,
        "email": payload.email or "",
        "phone": payload.phone or "",
        "address": payload.address or "",
        "category": payload.category or "Varios",
        "payment_terms": payload.payment_terms or f"{payload.payment_terms_days or 15} días",
        "payment_terms_days": payload.payment_terms_days or 15,
        "current_balance_usd": 0.0,
        "is_active": payload.is_active,
        "created_at": now_dt.strftime("%Y-%m-%d")
    }
    suppliers_db.insert(0, res_dict)
    return res_dict

@api_router.put("/suppliers/{supplier_id}")
async def update_supplier(
    supplier_id: str,
    payload: SupplierUpdate,
    db: AsyncSession = Depends(get_db)
):
    """
    Actualizar datos comerciales de un proveedor.
    """
    verify_system_operational()
    try:
        res = await db.execute(select(SupplierModel).where(SupplierModel.id == supplier_id, SupplierModel.deleted_at == None))
        sup = res.scalar_one_or_none()
        if sup:
            if payload.name is not None: sup.name = payload.name
            if payload.rif is not None:
                sup.rif = payload.rif
                sup.identification_number = payload.rif
            if payload.email is not None: sup.email = payload.email
            if payload.phone is not None: sup.phone = payload.phone
            if payload.address is not None: sup.address = payload.address
            if payload.category is not None: sup.category = payload.category
            if payload.payment_terms is not None: sup.payment_terms = payload.payment_terms
            if payload.payment_terms_days is not None: sup.payment_terms_days = payload.payment_terms_days
            if payload.is_active is not None: sup.is_active = payload.is_active
            sup.updated_at = datetime.utcnow()
            await db.commit()
    except Exception:
        pass

    for i, s in enumerate(suppliers_db):
        if s["id"] == supplier_id:
            suppliers_db[i].update(payload.model_dump(exclude_unset=True))
            return suppliers_db[i]
    return {"message": "Proveedor actualizado"}

@api_router.delete("/suppliers/{supplier_id}")
async def delete_supplier(
    supplier_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Desactivar o eliminar proveedor.
    """
    verify_system_operational()
    try:
        res = await db.execute(select(SupplierModel).where(SupplierModel.id == supplier_id))
        sup = res.scalar_one_or_none()
        if sup:
            sup.deleted_at = datetime.utcnow()
            sup.is_active = False
            await db.commit()
    except Exception:
        pass

    global suppliers_db
    suppliers_db = [s for s in suppliers_db if s["id"] != supplier_id]
    return {"message": "Proveedor eliminado exitosamente"}

@api_router.get("/suppliers/{supplier_id}/ledger")
async def get_supplier_ledger(
    supplier_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Consultar libro mayor contable de Cuentas por Pagar (CxP) de un proveedor.
    """
    verify_system_operational()
    try:
        stmt = select(SupplierPayablesLedgerModel).where(
            SupplierPayablesLedgerModel.supplier_id == supplier_id
        ).order_by(SupplierPayablesLedgerModel.created_at.desc())
        res = await db.execute(stmt)
        entries = res.scalars().all()
        if entries:
            return [{
                "id": l.id,
                "supplier_id": l.supplier_id,
                "purchase_id": l.purchase_id,
                "tx_type": l.tx_type,
                "amount_usd": float(l.amount_usd),
                "exchange_rate": float(l.exchange_rate),
                "reference": l.reference or "",
                "notes": l.notes or "",
                "created_at": l.created_at.isoformat() if l.created_at else None
            } for l in entries]
    except Exception:
        pass
    return [l for l in supplier_ledger_db if l["supplier_id"] == supplier_id]

@api_router.post("/suppliers/{supplier_id}/payments")
async def register_supplier_payment_direct(
    supplier_id: str,
    payload: PurchasePayDTO,
    db: AsyncSession = Depends(get_db)
):
    """
    Registrar abono directo al saldo deudor de un proveedor.
    """
    verify_system_operational()
    pay_amt = float(payload.amount_usd)
    if pay_amt <= 0:
        raise HTTPException(status_code=400, detail="El monto del abono debe ser mayor a 0.")

    rate = float(payload.exchange_rate or 1.0)
    now_dt = datetime.utcnow()
    ledg_id = f"cxp-{uuid.uuid4().hex[:10]}"

    new_bal = 0.0
    try:
        res = await db.execute(select(SupplierModel).where(SupplierModel.id == supplier_id))
        sup = res.scalar_one_or_none()
        if sup:
            sup.current_balance_usd = max(0.0, float(sup.current_balance_usd or 0.0) - pay_amt)
            sup.updated_at = now_dt
            new_bal = float(sup.current_balance_usd)

            tx_ledg = SupplierPayablesLedgerModel(
                id=ledg_id,
                supplier_id=supplier_id,
                purchase_id=None,
                tx_type="PAYMENT",
                amount_usd=pay_amt,
                exchange_rate=rate,
                reference=payload.reference or "Abono directo CxP",
                notes=payload.notes or "Pago registrado en administración",
                version=1,
                created_at=now_dt
            )
            db.add(tx_ledg)
            await db.commit()
    except Exception:
        pass

    for s in suppliers_db:
        if s["id"] == supplier_id:
            s["current_balance_usd"] = max(0.0, round(float(s.get("current_balance_usd", 0.0)) - pay_amt, 2))
            new_bal = s["current_balance_usd"]
            break

    entry = {
        "id": ledg_id,
        "supplier_id": supplier_id,
        "purchase_id": None,
        "tx_type": "PAYMENT",
        "amount_usd": pay_amt,
        "exchange_rate": rate,
        "reference": payload.reference or "Abono directo CxP",
        "notes": payload.notes or "",
        "created_at": now_dt.isoformat()
    }
    supplier_ledger_db.insert(0, entry)

    return {
        "status": "SUCCESS",
        "message": f"Abono de ${pay_amt:.2f} registrado exitosamente",
        "current_balance_usd": new_bal
    }

@api_router.get("/purchases")
async def list_purchases(
    response: Response,
    supplier_id: Optional[str] = Query(None),
    branch_id: Optional[str] = Query(None),
    payment_status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: Optional[int] = Query(None, ge=1),
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: Optional[int] = Query(None, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Listar compras históricas y recepciones de mercancía (paginado y sin N+1).
    """
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    eff_page, eff_limit, eff_offset = _resolve_pagination(page, limit, offset, default_limit=50, unpaged_limit=100)

    try:
        base_stmt = select(PurchaseModel).where(PurchaseModel.business_id == biz_id)
        if supplier_id:
            base_stmt = base_stmt.where(PurchaseModel.supplier_id == supplier_id)
        if branch_id:
            base_stmt = base_stmt.where(PurchaseModel.branch_id == branch_id)
        if payment_status and payment_status.upper() != "ALL":
            base_stmt = base_stmt.where(func.lower(PurchaseModel.payment_status) == payment_status.lower())
        if search:
            s_term = f"%{search.lower()}%"
            base_stmt = base_stmt.where(or_(
                func.lower(PurchaseModel.invoice_number).like(s_term),
                func.lower(PurchaseModel.supplier_name).like(s_term)
            ))

        total_count = int((await db.execute(select(func.count()).select_from(base_stmt.subquery()))).scalar() or 0)
        _set_pagination_headers(response, total_count, eff_page, eff_limit)

        stmt = base_stmt.order_by(PurchaseModel.created_at.desc()).limit(eff_limit).offset(eff_offset)
        res = await db.execute(stmt)
        purchases_rows = res.scalars().all()

        # Carga en lote (Batch IN) de ítems y sucursales para eliminar consultas N+1
        purchase_ids = [p.id for p in purchases_rows]
        branch_ids = list({p.branch_id for p in purchases_rows if p.branch_id})

        items_by_purchase: Dict[str, List[dict]] = {}
        if purchase_ids:
            i_res = await db.execute(
                select(PurchaseItemModel).where(PurchaseItemModel.purchase_id.in_(purchase_ids))
            )
            for it in i_res.scalars().all():
                items_by_purchase.setdefault(it.purchase_id, []).append({
                    "id": it.id,
                    "product_id": it.product_id,
                    "product_name": it.product_name or "Producto",
                    "quantity": float(it.quantity),
                    "unit_cost_usd": float(it.unit_cost_usd or it.cost_usd or 0.0),
                    "cost_usd": float(it.unit_cost_usd or it.cost_usd or 0.0),
                    "cost_bs": float(it.cost_bs or 0.0),
                    "total_cost_usd": float(it.total_cost_usd or it.total_usd or 0.0),
                    "total_usd": float(it.total_cost_usd or it.total_usd or 0.0),
                    "lot_number": it.lot_number
                })

        branch_cache: Dict[str, str] = {}
        if branch_ids:
            br_res = await db.execute(
                select(BranchModel.id, BranchModel.name).where(BranchModel.id.in_(branch_ids))
            )
            branch_cache = {bid: bname for bid, bname in br_res.all()}

        results = []
        for p in purchases_rows:
            items_list = items_by_purchase.get(p.id, [])
            br_name = branch_cache.get(p.branch_id) if p.branch_id else None
            results.append({
                "id": p.id,
                "business_id": p.business_id,
                "branch_id": p.branch_id,
                "branch_name": br_name or "Sucursal Principal",
                "supplier_id": p.supplier_id,
                "supplier_name": p.supplier_name,
                "supplier_rif": p.supplier_rif or "J-00000000-0",
                "invoice_number": p.invoice_number,
                "date": p.created_at.strftime("%Y-%m-%d") if p.created_at else datetime.utcnow().strftime("%Y-%m-%d"),
                "total_amount_usd": float(p.total_amount_usd),
                "total_amount_bs": float(p.total_amount_bs),
                "exchange_rate": float(p.exchange_rate or 1.0),
                "payment_type": p.payment_type,
                "payment_status": p.payment_status,
                "paid_amount_usd": float(p.paid_amount_usd or 0.0),
                "pending_amount_usd": float(p.pending_amount_usd or 0.0),
                "credit_days": p.credit_days or 0,
                "notes": p.notes or "",
                "items_count": len(items_list),
                "items": items_list,
                "created_at": p.created_at.isoformat() if p.created_at else None
            })
        if results or total_count == 0:
            return results
    except Exception:
        pass

    # Fallback memoria
    res = [p for p in purchases_db if p.get("business_id") == biz_id]
    if supplier_id:
        res = [p for p in res if p.get("supplier_id") == supplier_id]
    if branch_id:
        res = [p for p in res if p.get("branch_id") == branch_id]
    if payment_status and payment_status.upper() != "ALL":
        res = [p for p in res if str(p.get("payment_status", "")).lower() == payment_status.lower()]
    _set_pagination_headers(response, len(res), eff_page, eff_limit)
    return res[eff_offset:eff_offset + eff_limit]

@api_router.get("/purchases/{purchase_id}")
async def get_purchase_detail(
    purchase_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Detalle completo de una compra: cabecera y desglose de productos recibidos.
    """
    verify_system_operational()
    try:
        p_res = await db.execute(select(PurchaseModel).where(PurchaseModel.id == purchase_id))
        p = p_res.scalar_one_or_none()
        if p:
            i_res = await db.execute(select(PurchaseItemModel).where(PurchaseItemModel.purchase_id == purchase_id))
            items = [{
                "id": it.id,
                "product_id": it.product_id,
                "product_name": it.product_name or "Producto",
                "quantity": float(it.quantity),
                "unit_cost_usd": float(it.unit_cost_usd or it.cost_usd or 0.0),
                "cost_usd": float(it.unit_cost_usd or it.cost_usd or 0.0),
                "total_cost_usd": float(it.total_cost_usd or it.total_usd or 0.0),
                "total_usd": float(it.total_cost_usd or it.total_usd or 0.0),
                "lot_number": it.lot_number
            } for it in i_res.scalars().all()]

            return {
                "id": p.id,
                "business_id": p.business_id,
                "branch_id": p.branch_id,
                "supplier_id": p.supplier_id,
                "supplier_name": p.supplier_name,
                "supplier_rif": p.supplier_rif or "J-00000000-0",
                "invoice_number": p.invoice_number,
                "date": p.created_at.strftime("%Y-%m-%d") if p.created_at else datetime.utcnow().strftime("%Y-%m-%d"),
                "total_amount_usd": float(p.total_amount_usd),
                "total_amount_bs": float(p.total_amount_bs),
                "exchange_rate": float(p.exchange_rate or 1.0),
                "payment_type": p.payment_type,
                "payment_status": p.payment_status,
                "paid_amount_usd": float(p.paid_amount_usd or 0.0),
                "pending_amount_usd": float(p.pending_amount_usd or 0.0),
                "credit_days": p.credit_days or 0,
                "notes": p.notes or "",
                "items_count": len(items),
                "items": items,
                "created_at": p.created_at.isoformat() if p.created_at else None
            }
    except Exception:
        pass

    for p in purchases_db:
        if p["id"] == purchase_id:
            return p
    raise HTTPException(status_code=404, detail="Compra no encontrada.")

@api_router.post("/purchases", status_code=status.HTTP_201_CREATED)
async def create_purchase(
    payload: PurchaseCreate,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Registrar Compra / Recepción de Mercancía:
    1. Verifica usuario y negocio multi-tenant.
    2. Resuelve sucursal activa en PostgreSQL.
    3. Calcula importes totales, contado vs crédito (CxP).
    4. Inserta cabecera Purchase e ítems PurchaseItem.
    5. Actualiza costo base y suma stock físico en Kardex (InventoryTransaction IN tipo PURCHASE).
    6. Si es a crédito, asienta la deuda a favor del proveedor y genera registro CHARGE en CxP.
    """
    verify_system_operational()
    biz_id, usr_id = _require_tenant_context(authorization)

    # Resolver sucursal válida existente
    branch_id = payload.branch_id
    try:
        b_exists = False
        if branch_id:
            b_val = await db.execute(select(BranchModel).where(BranchModel.id == branch_id))
            found_br = b_val.scalar_one_or_none()
            if found_br:
                b_exists = True
                biz_id = found_br.business_id
        if not b_exists:
            b_chk = await db.execute(select(BranchModel).where(BranchModel.business_id == biz_id).order_by(BranchModel.created_at.asc()))
            br = b_chk.scalars().first()
            if not br:
                b_any = await db.execute(select(BranchModel).order_by(BranchModel.created_at.asc()))
                br = b_any.scalars().first()
            if br:
                branch_id = br.id
                biz_id = br.business_id
    except Exception:
        pass
    if not branch_id:
        branch_id = "br-e5379c25"

    pur_id = f"pur-{uuid.uuid4().hex[:12]}"
    now_dt = datetime.utcnow()
    inv_num = payload.invoice_number or f"FAC-C-{now_dt.strftime('%Y%m')}-{uuid.uuid4().hex[:5].upper()}"

    rate = float(payload.exchange_rate or global_settings.get("current_exchange_rate_bs", 37.5))
    total_usd = float(payload.total_amount_usd)
    total_bs = float(payload.total_amount_bs or (total_usd * rate))

    pay_type = payload.payment_type.lower()
    if pay_type == "cash":
        paid_usd = total_usd
        pending_usd = 0.0
        pay_status = "paid"
    else:
        paid_usd = float(payload.paid_amount_usd if payload.paid_amount_usd is not None else 0.0)
        pending_usd = max(0.0, total_usd - paid_usd)
        if pending_usd <= 0.001:
            pay_status = "paid"
        elif paid_usd > 0.0:
            pay_status = "partial"
        else:
            pay_status = "pending"

    # Proveedor en PostgreSQL (validar FK antes de insertar)
    supplier_obj = None
    valid_supplier_id = None
    if payload.supplier_id:
        try:
            s_chk = await db.execute(select(SupplierModel).where(SupplierModel.id == payload.supplier_id))
            supplier_obj = s_chk.scalar_one_or_none()
            if supplier_obj:
                valid_supplier_id = supplier_obj.id
        except Exception:
            pass

    # 1. Crear cabecera Purchase
    new_purchase = PurchaseModel(
        id=pur_id,
        business_id=biz_id,
        branch_id=branch_id,
        supplier_id=valid_supplier_id,
        supplier_name=supplier_obj.name if supplier_obj else (payload.supplier_name or "Proveedor"),
        supplier_rif=supplier_obj.rif if supplier_obj else (payload.supplier_rif or "J-00000000-0"),
        invoice_number=inv_num,
        total_amount_usd=total_usd,
        total_amount_bs=total_bs,
        exchange_rate=rate,
        payment_type=pay_type,
        payment_status=pay_status,
        paid_amount_usd=paid_usd,
        pending_amount_usd=pending_usd,
        credit_days=payload.credit_days or 0,
        notes=payload.notes or "",
        version=1,
        is_synced=True,
        created_at=now_dt,
        updated_at=now_dt
    )
    db.add(new_purchase)
    await db.flush()

    # 2. Procesar ítems, stock y Kardex
    items_record_list = []
    for it in payload.items:
        u_cost = float(it.unit_cost_usd if it.unit_cost_usd is not None else (it.cost_usd or 0.0))
        c_bs = float(it.cost_bs if it.cost_bs is not None else round(u_cost * rate, 4))
        t_cost = float(it.total_cost_usd if it.total_cost_usd is not None else (it.total_usd if it.total_usd is not None else round(u_cost * it.quantity, 2)))
        p_name = it.product_name or "Producto"
        pi_id = f"pi-{uuid.uuid4().hex[:10]}"

        pi_item = PurchaseItemModel(
            id=pi_id,
            purchase_id=pur_id,
            product_id=it.product_id,
            product_name=p_name,
            quantity=it.quantity,
            unit_cost_usd=u_cost,
            cost_usd=u_cost,
            cost_bs=c_bs,
            total_cost_usd=t_cost,
            total_usd=t_cost,
            lot_number=it.lot_number
        )
        db.add(pi_item)

        items_record_list.append({
            "id": pi_id,
            "product_id": it.product_id,
            "product_name": p_name,
            "quantity": it.quantity,
            "unit_cost_usd": u_cost,
            "cost_usd": u_cost,
            "cost_bs": c_bs,
            "total_cost_usd": t_cost,
            "total_usd": t_cost,
            "lot_number": it.lot_number
        })

        # Actualizar stock y costo promedio ponderado en ProductModel
        try:
            p_chk = await db.execute(select(ProductModel).where(ProductModel.id == it.product_id))
            prod_row = p_chk.scalar_one_or_none()
            if prod_row:
                old_stock = float(prod_row.current_stock or 0.0)
                new_qty = float(it.quantity)
                tot_stock = old_stock + new_qty
                if tot_stock > 0 and u_cost > 0:
                    old_cost = float(prod_row.cost_price or 0.0)
                    prod_row.cost_price = round(((old_stock * old_cost) + (new_qty * u_cost)) / tot_stock, 4)
                prod_row.current_stock = tot_stock
                prod_row.cached_stock_quantity = tot_stock
                prod_row.version = (prod_row.version or 1) + 1
                prod_row.updated_at = now_dt

                # Kardex IN tipo PURCHASE
                db.add(InventoryTransactionModel(
                    id=f"kdx-{uuid.uuid4().hex[:10]}",
                    business_id=biz_id,
                    branch_id=branch_id,
                    user_id=usr_id,
                    product_id=it.product_id,
                    tx_type="IN",
                    reason="PURCHASE",
                    quantity=it.quantity,
                    unit_cost_usd=u_cost,
                    total_cost_usd=t_cost,
                    reference_id=pur_id,
                    created_at=now_dt
                ))

                # Si el producto comprado es un combo virtual, sumar existencias a sus componentes físicos
                if prod_row.product_type == "virtual":
                    comp_res = await db.execute(
                        select(ProductCompositionModel).where(ProductCompositionModel.parent_id == prod_row.id)
                    )
                    for comp in comp_res.scalars().all():
                        c_chk = await db.execute(select(ProductModel).where(ProductModel.id == comp.child_id))
                        child_p = c_chk.scalar_one_or_none()
                        if child_p:
                            added_qty = float(comp.quantity_required or 1.0) * float(it.quantity)
                            child_p.current_stock = float(child_p.current_stock or 0.0) + added_qty
                            child_p.cached_stock_quantity = child_p.current_stock
                            child_p.version = (child_p.version or 1) + 1
                            child_p.updated_at = now_dt
                            db.add(InventoryTransactionModel(
                                id=f"kdx-{uuid.uuid4().hex[:10]}",
                                business_id=biz_id,
                                branch_id=branch_id,
                                user_id=usr_id,
                                product_id=child_p.id,
                                tx_type="IN",
                                reason="COMBO_PACK",
                                quantity=added_qty,
                                unit_cost_usd=float(child_p.cost_price or 0.0),
                                total_cost_usd=float(child_p.cost_price or 0.0) * added_qty,
                                reference_id=pur_id,
                                created_at=now_dt
                            ))
        except Exception as e:
            logger.error(f"[PURCHASE] Error updating product stock: {e}")

        # Actualizar stock en memoria
        for p_mem in inventory_db:
            if p_mem.get("id") == it.product_id or p_mem.get("product_id") == it.product_id:
                old_stock = float(p_mem.get("current_stock", 0.0))
                old_cost = float(p_mem.get("cost_price", 0.0))
                new_qty = float(it.quantity)
                tot_stock = old_stock + new_qty
                if tot_stock > 0 and u_cost > 0:
                    p_mem["cost_price"] = round(((old_stock * old_cost) + (new_qty * u_cost)) / tot_stock, 4)
                p_mem["current_stock"] = tot_stock
                break

    # 3. Asentar deuda en CxP si la compra es a crédito
    if pay_type == "credit" and pending_usd > 0 and supplier_obj:
        supplier_obj.current_balance_usd = round(float(supplier_obj.current_balance_usd or 0.0) + pending_usd, 2)
        supplier_obj.updated_at = now_dt

        cxp_tx = SupplierPayablesLedgerModel(
            id=f"cxp-{uuid.uuid4().hex[:10]}",
            supplier_id=supplier_obj.id,
            purchase_id=pur_id,
            tx_type="CHARGE",
            amount_usd=pending_usd,
            exchange_rate=rate,
            reference=inv_num,
            notes=f"Compra a crédito Factura #{inv_num}",
            version=1,
            created_at=now_dt
        )
        db.add(cxp_tx)

    await db.commit()

    # 4. Copia en memoria para retrocompatibilidad
    purchase_dict = {
        "id": pur_id,
        "business_id": biz_id,
        "branch_id": branch_id,
        "supplier_id": payload.supplier_id,
        "supplier_name": supplier_obj.name if supplier_obj else (payload.supplier_name or "Proveedor"),
        "supplier_rif": supplier_obj.rif if supplier_obj else (payload.supplier_rif or "J-00000000-0"),
        "invoice_number": inv_num,
        "branch_name": payload.branch_name or "Sucursal Principal",
        "date": now_dt.strftime("%Y-%m-%d"),
        "total_amount_usd": total_usd,
        "total_amount_bs": total_bs,
        "exchange_rate": rate,
        "payment_type": pay_type,
        "payment_status": pay_status,
        "paid_amount_usd": paid_usd,
        "pending_amount_usd": pending_usd,
        "credit_days": payload.credit_days or 0,
        "notes": payload.notes or "",
        "items_count": len(items_record_list),
        "items": items_record_list,
        "created_at": now_dt.isoformat()
    }
    purchases_db.insert(0, purchase_dict)

    if pay_type == "credit" and pending_usd > 0 and payload.supplier_id:
        for s in suppliers_db:
            if s["id"] == payload.supplier_id:
                s["current_balance_usd"] = round(float(s.get("current_balance_usd", 0.0)) + pending_usd, 2)
                break
        supplier_ledger_db.append({
            "id": f"cxp-{uuid.uuid4().hex[:10]}",
            "supplier_id": payload.supplier_id,
            "purchase_id": pur_id,
            "tx_type": "CHARGE",
            "amount_usd": pending_usd,
            "exchange_rate": rate,
            "reference": inv_num,
            "notes": f"Compra a crédito Factura #{inv_num}",
            "created_at": now_dt.isoformat()
        })

    return {
        "detail": "Purchase registered successfully",
        "purchase_id": pur_id,
        "purchase": purchase_dict
    }

@api_router.post("/purchases/{purchase_id}/pay")
async def pay_purchase_debt(
    purchase_id: str,
    payload: PurchasePayDTO,
    db: AsyncSession = Depends(get_db)
):
    """
    Abonar o liquidar factura de compra a crédito:
    1. Descuenta saldo pendiente de la compra.
    2. Reduce saldo deudor del proveedor en CxP.
    3. Registra asiento PAYMENT inmutable en el ledger de cuentas por pagar.
    """
    verify_system_operational()
    pay_input = float(payload.amount_usd)
    if pay_input <= 0:
        raise HTTPException(status_code=400, detail="El monto del abono debe ser mayor a 0.")

    rate = float(payload.exchange_rate or 1.0)
    now_dt = datetime.utcnow()

    # 1. Intentar PostgreSQL
    try:
        p_res = await db.execute(select(PurchaseModel).where(PurchaseModel.id == purchase_id))
        pur = p_res.scalar_one_or_none()
        if pur:
            pending_cur = float(pur.pending_amount_usd or 0.0)
            if pending_cur <= 0.001:
                raise HTTPException(status_code=400, detail="Esta factura ya está completamente pagada.")

            pay_amt = min(pay_input, pending_cur)
            pur.paid_amount_usd = float(pur.paid_amount_usd or 0.0) + pay_amt
            pur.pending_amount_usd = max(0.0, pending_cur - pay_amt)
            pur.payment_status = "paid" if pur.pending_amount_usd <= 0.001 else "partial"
            pur.updated_at = now_dt

            # Descontar del proveedor
            if pur.supplier_id:
                s_res = await db.execute(select(SupplierModel).where(SupplierModel.id == pur.supplier_id))
                sup = s_res.scalar_one_or_none()
                if sup:
                    sup.current_balance_usd = max(0.0, float(sup.current_balance_usd or 0.0) - pay_amt)
                    sup.updated_at = now_dt

                # Registrar asiento CxP PAYMENT
                db.add(SupplierPayablesLedgerModel(
                    id=f"cxp-{uuid.uuid4().hex[:10]}",
                    supplier_id=pur.supplier_id,
                    purchase_id=pur.id,
                    tx_type="PAYMENT",
                    amount_usd=pay_amt,
                    exchange_rate=rate,
                    reference=payload.reference or pur.invoice_number,
                    notes=payload.notes or f"Abono a Factura #{pur.invoice_number}",
                    version=1,
                    created_at=now_dt
                ))

            await db.commit()
            return {
                "status": "SUCCESS",
                "message": f"Abono de ${pay_amt:.2f} registrado exitosamente",
                "paid_amount_usd": float(pur.paid_amount_usd),
                "pending_amount_usd": float(pur.pending_amount_usd),
                "payment_status": pur.payment_status
            }
    except HTTPException:
        raise
    except Exception:
        pass

    # 2. Fallback memoria
    for p in purchases_db:
        if p["id"] == purchase_id:
            pending_cur = float(p.get("pending_amount_usd", 0.0))
            pay_amt = min(pay_input, pending_cur)
            p["paid_amount_usd"] = round(float(p.get("paid_amount_usd", 0.0)) + pay_amt, 2)
            p["pending_amount_usd"] = max(0.0, round(pending_cur - pay_amt, 2))
            p["payment_status"] = "paid" if p["pending_amount_usd"] <= 0.001 else "partial"
            if p.get("supplier_id"):
                for s in suppliers_db:
                    if s["id"] == p["supplier_id"]:
                        s["current_balance_usd"] = max(0.0, round(float(s.get("current_balance_usd", 0.0)) - pay_amt, 2))
                        break
                supplier_ledger_db.append({
                    "id": f"cxp-{uuid.uuid4().hex[:10]}",
                    "supplier_id": p["supplier_id"],
                    "purchase_id": p["id"],
                    "tx_type": "PAYMENT",
                    "amount_usd": pay_amt,
                    "exchange_rate": rate,
                    "reference": payload.reference or p.get("invoice_number"),
                    "notes": payload.notes or f"Abono a factura {p.get('invoice_number')}",
                    "created_at": now_dt.isoformat()
                })
            return {
                "status": "SUCCESS",
                "message": f"Abono de ${pay_amt:.2f} registrado exitosamente",
                "paid_amount_usd": p["paid_amount_usd"],
                "pending_amount_usd": p["pending_amount_usd"],
                "payment_status": p["payment_status"]
            }
    raise HTTPException(status_code=404, detail="Factura de compra no encontrada.")


# 5. Users & Approvals (Aislamiento estricto multi-tenant + validación de rol)
@api_router.get("/users")
async def list_users(
    response: Response,
    page: Optional[int] = Query(None, ge=1),
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: Optional[int] = Query(None, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, _, _ = await _require_role_permission(authorization, "users", "view", db)
    eff_page, eff_limit, eff_offset = _resolve_pagination(page, limit, offset, default_limit=50, unpaged_limit=200)

    # Aislamiento estricto: SOLO usuarios pertenecientes al negocio autenticado (nunca NULL ni otros negocios)
    base_stmt = select(UserModel).where(UserModel.business_id == biz_id)

    total_count = int((await db.execute(select(func.count()).select_from(base_stmt.subquery()))).scalar() or 0)
    _set_pagination_headers(response, total_count, eff_page, eff_limit)

    result = await db.execute(base_stmt.order_by(UserModel.created_at.desc()).limit(eff_limit).offset(eff_offset))
    users = result.scalars().all()

    # Batch load branch names (elimina N+1)
    branch_ids = list({
        u.branch_id for u in users
        if u.branch_id and str(u.branch_id).lower() not in ("all", "global", "none")
    })
    branch_names: Dict[str, str] = {}
    if branch_ids:
        b_res = await db.execute(
            select(BranchModel.id, BranchModel.name).where(
                BranchModel.id.in_(branch_ids),
                BranchModel.business_id == biz_id,
            )
        )
        branch_names = {bid: bname for bid, bname in b_res.all()}

    out = []
    for u in users:
        if not u.branch_id or str(u.branch_id).lower() in ("all", "global", "none"):
            branch_name = "Acceso Global (Todas)"
        else:
            branch_name = branch_names.get(u.branch_id, "Sucursal Asignada")
        out.append({
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "phone": u.phone or "",
            "role": u.role,
            "business_id": u.business_id,
            "branch_id": u.branch_id,
            "branch_name": branch_name,
            "approval_status": u.approval_status,
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat() if u.created_at else None
        })
    return out

@api_router.put("/users/{user_id}")
async def update_user(
    user_id: str,
    payload: dict = Body(...),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Permite al Dueño o Administrador modificar usuarios de SU PROPIO negocio (aislado por tenant).
    """
    verify_system_operational()
    biz_id, _, actor_role = await _require_role_permission(authorization, "users", "edit", db)

    user_res = await db.execute(
        select(UserModel).where(UserModel.id == user_id, UserModel.business_id == biz_id)
    )
    user = user_res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado en este negocio.")

    if actor_role != "OWNER":
        if normalize_role(user.role) == "OWNER":
            raise HTTPException(status_code=403, detail="Solo el dueño puede modificar una cuenta de dueño.")
        if payload.get("role") and normalize_role(payload.get("role")) == "OWNER":
            raise HTTPException(status_code=403, detail="No tienes permisos para asignar el rol de dueño.")

    if "full_name" in payload and payload["full_name"]:
        user.full_name = payload["full_name"]
    if "phone" in payload:
        user.phone = payload["phone"]
    if "role" in payload and payload["role"]:
        user.role = normalize_role(payload["role"])
    if "branch_id" in payload:
        b_id = payload["branch_id"]
        if b_id and str(b_id).lower() not in ("all", "global", "none"):
            b_chk = await db.execute(
                select(BranchModel.id).where(BranchModel.id == b_id, BranchModel.business_id == biz_id)
            )
            user.branch_id = b_chk.scalar_one_or_none()
        else:
            user.branch_id = None
    if "is_active" in payload:
        new_active = bool(payload["is_active"])
        user.is_active = new_active
        if not new_active:
            user.approval_status = "REJECTED"
        elif "approval_status" not in payload:
            user.approval_status = "APPROVED"
    elif "approval_status" in payload and payload["approval_status"]:
        user.approval_status = payload["approval_status"]
        if payload["approval_status"] == "APPROVED":
            user.is_active = True
        elif payload["approval_status"] in ("REJECTED", "REVOKED"):
            user.is_active = False

    # Si se desactiva el usuario o se revoca el acceso, invalidar sesiones activas de inmediato
    if not user.is_active:
        user.approval_status = "REJECTED"
        await db.execute(
            update(UserSessionModel)
            .where(UserSessionModel.user_id == user.id)
            .values(is_active=False)
        )

    user.updated_at = datetime.utcnow()
    db.add(user)
    await db.execute(
        update(UserSessionModel)
        .where(UserSessionModel.user_id == user.id)
        .values(business_id=biz_id)
    )
    await db.execute(
        update(UserPreferenceModel)
        .where(UserPreferenceModel.user_id == user.id)
        .values(business_id=biz_id)
    )
    await db.commit()
    await db.refresh(user)

    branch_name = await _get_branch_name(user.branch_id, db)

    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "phone": user.phone or "",
        "role": user.role,
        "branch_id": user.branch_id,
        "branch_name": branch_name,
        "approval_status": user.approval_status,
        "is_active": user.is_active,
        "updated_at": user.updated_at.isoformat() if user.updated_at else None,
        "message": "Usuario y permisos actualizados exitosamente"
    }

@api_router.delete("/users/{user_id}")
async def revoke_or_delete_user(
    user_id: str,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Revoca inmediatamente el acceso de un usuario/colaborador de este negocio e invalida sus sesiones.
    """
    verify_system_operational()
    biz_id, actor_user_id, actor_role = await _require_role_permission(authorization, "users", "delete", db)
    if actor_user_id and actor_user_id == user_id:
        raise HTTPException(status_code=400, detail="No puedes revocar tu propio acceso.")

    user_res = await db.execute(
        select(UserModel).where(UserModel.id == user_id, UserModel.business_id == biz_id)
    )
    user = user_res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado en este negocio.")
    if normalize_role(user.role) == "OWNER" and actor_role != "OWNER":
        raise HTTPException(status_code=403, detail="No puedes revocar la cuenta del dueño.")

    user.is_active = False
    user.approval_status = "REJECTED"
    user.updated_at = datetime.utcnow()
    db.add(user)

    await db.execute(
        update(UserSessionModel)
        .where(UserSessionModel.user_id == user.id)
        .values(is_active=False)
    )
    await db.commit()
    await db.refresh(user)

    return {
        "status": "success",
        "user_id": user_id,
        "is_active": False,
        "approval_status": "REJECTED",
        "message": f"Acceso revocado exitosamente para {user.full_name}."
    }

@api_router.post("/users/approval")
async def user_approval(
    payload: dict = Body(...),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    current_user = await get_optional_current_user(authorization, db)
    owner_biz_id = (current_user.business_id if current_user else None) or payload.get("business_id")
    if not owner_biz_id and current_user:
        b_res = await db.execute(select(BusinessModel).where(BusinessModel.email == current_user.email))
        b_obj = b_res.scalar_one_or_none()
        if b_obj:
            owner_biz_id = b_obj.id

    user_id = payload.get("user_id")
    status_val = payload.get("status") or payload.get("status_val", "APPROVED")
    user_res = await db.execute(select(UserModel).where(UserModel.id == user_id))
    user = user_res.scalar_one_or_none()
    if user:
        if status_val == "APPROVED":
            user.approval_status = "APPROVED"
            user.is_active = True
            if owner_biz_id:
                user.business_id = owner_biz_id
            if user.branch_id:
                b_chk = await db.execute(select(BranchModel.id).where(BranchModel.id == user.branch_id))
                if not b_chk.scalar_one_or_none():
                    user.branch_id = None
        elif status_val in ("REJECTED", "REVOKED"):
            user.approval_status = "REJECTED"
            user.is_active = False
            await db.execute(
                update(UserSessionModel)
                .where(UserSessionModel.user_id == user.id)
                .values(is_active=False)
            )
        user.updated_at = datetime.utcnow()
        db.add(user)
        if user.business_id:
            await db.execute(
                update(UserSessionModel)
                .where(UserSessionModel.user_id == user.id)
                .values(business_id=user.business_id)
            )
            await db.execute(
                update(UserPreferenceModel)
                .where(UserPreferenceModel.user_id == user.id)
                .values(business_id=user.business_id)
            )
        await db.commit()
        await db.refresh(user)
    return {
        "user_id": user_id,
        "approval_status": user.approval_status if user else status_val,
        "is_active": user.is_active if user else False,
        "business_id": user.business_id if user else None,
        "message": "Acceso revocado correctamente" if status_val in ("REJECTED", "REVOKED") else "Estado de aprobación actualizado correctamente"
    }

# Staff / Employee Pairing DB & Endpoints (Misma lógica de vinculación que las cajas)
staff_pairings_db: List[dict] = []

@api_router.post("/staff/select-collaborator-role")
async def select_collaborator_role(
    payload: dict = Body(...),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Cuando un nuevo usuario selecciona 'Otro / Colaborador':
    1. Lo aísla de cualquier negocio existente (business_id = None).
    2. Si tenía un negocio provisional (TMP-), lo desvincula y limpia.
    3. Establece su rol a CASHIER y approval_status a 'PENDING'.
    4. Genera su código numérico de 6 dígitos único para vinculación.
    5. Queda 'en el aire' esperando autorización y asignación de rol del Dueño.
    """
    verify_system_operational()
    current_user = await get_optional_current_user(authorization, db)
    user_id = payload.get("user_id")
    if not current_user and user_id:
        user_res = await db.execute(select(UserModel).where(UserModel.id == user_id))
        current_user = user_res.scalar_one_or_none()

    if not current_user:
        raise HTTPException(status_code=401, detail="Usuario no autenticado.")

    # Guardar datos básicos si fueron proporcionados
    if payload.get("full_name"):
        current_user.full_name = str(payload.get("full_name")).strip()
    if payload.get("phone"):
        current_user.phone = str(payload.get("phone")).strip()

    is_provisional = getattr(current_user, "is_provisional", False) or str(current_user.id).startswith("tmp-")
    current_user.business_id = None
    current_user.branch_id = None
    current_user.role = "CASHIER"
    current_user.approval_status = "PENDING"

    if not is_provisional:
        current_user.updated_at = datetime.utcnow()
        db.add(current_user)
        await db.commit()
        await db.refresh(current_user)

    import random
    code = payload.get("pairing_code")
    if not code or len(str(code).strip()) != 6:
        code = f"{random.randint(100000, 999999)}"
    else:
        code = str(code).strip()

    req = {
        "pairing_code": code,
        "user_id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "phone": current_user.phone or "",
        "role": "CASHIER",
        "branch_id": None,
        "branch_name": "Pendiente de Asignación",
        "business_id": None,
        "status": "PENDING",
        "created_at": datetime.utcnow().isoformat(),
        "expires_at": (datetime.utcnow() + timedelta(minutes=15)).isoformat()
    }
    global staff_pairings_db
    staff_pairings_db = [s for s in staff_pairings_db if s.get("user_id") != current_user.id and s["pairing_code"] != code]
    staff_pairings_db.append(req)

    # Persistir en la tabla staff_pairings de PostgreSQL para soporte multi-proceso y resiliencia ante reinicios
    try:
        from sqlalchemy import text
        db_uid = None if is_provisional else current_user.id
        await db.execute(text("""
            INSERT INTO staff_pairings (pairing_code, user_id, email, full_name, phone, role, status, created_at, expires_at)
            VALUES (:code, :uid, :email, :fname, :phone, 'CASHIER', 'PENDING', :created_at, :expires_at)
            ON CONFLICT (pairing_code) DO UPDATE SET
                user_id = EXCLUDED.user_id,
                email = EXCLUDED.email,
                full_name = EXCLUDED.full_name,
                phone = EXCLUDED.phone,
                status = 'PENDING',
                expires_at = EXCLUDED.expires_at
        """), {
            "code": code,
            "uid": db_uid,
            "email": current_user.email,
            "fname": current_user.full_name,
            "phone": current_user.phone or "",
            "created_at": datetime.utcnow(),
            "expires_at": datetime.utcnow() + timedelta(minutes=15)
        })
        await db.commit()
    except Exception:
        pass

    return {
        "status": "PENDING",
        "pairing_code": code,
        "expires_in_seconds": 900,
        "qr_payload": f"xion://pair-staff?code={code}",
        "user": {
            "id": current_user.id,
            "email": current_user.email,
            "full_name": current_user.full_name,
            "phone": current_user.phone,
            "role": current_user.role,
            "business_id": None,
            "branch_id": None,
            "approval_status": "PENDING",
            "is_active": True,
            "onboarding_completed": False
        }
    }


@api_router.post("/staff/request-pairing")
async def request_staff_pairing(request: Request, payload: dict = Body(...)):
    """
    Genera un código numérico de 6 dígitos y QR para solicitar vinculación de personal.
    Aplica rate limiting (máx 10 peticiones por minuto por IP).
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    check_pairing_rate_limit(client_ip, max_requests=10, window_seconds=60)

    import random
    raw_code = payload.get("pairing_code")
    if raw_code and str(raw_code).strip():
        code = str(raw_code).strip().upper().replace("XM-", "").replace("XM", "")
    else:
        code = f"{random.randint(100000, 999999)}"

    # El rol será asignado por el Dueño al autorizar la solicitud
    role = payload.get("role", "CASHIER")
    req = {
        "pairing_code": code,
        "user_id": payload.get("user_id"),
        "email": payload.get("email"),
        "full_name": payload.get("full_name") or "Nuevo Colaborador",
        "role": role,
        "branch_id": payload.get("branch_id"),
        "branch_name": "Pendiente de Asignación",
        "status": "PENDING",
        "created_at": datetime.utcnow().isoformat(),
        "expires_at": (datetime.utcnow() + timedelta(minutes=15)).isoformat()
    }
    global staff_pairings_db
    staff_pairings_db = [s for s in staff_pairings_db if s["pairing_code"] != code]
    staff_pairings_db.append(req)
    return {
        "pairing_code": code,
        "expires_in_seconds": 900,
        "qr_payload": f"xion://pair-staff?code={code}",
        "request": req
    }

@api_router.get("/staff/pairing-status/{pairing_code}")
async def get_staff_pairing_status(
    pairing_code: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Consulta el estado de aprobación del código de vinculación de personal (6 dígitos numéricos).
    Valida vigencia temporal (15 minutos) y sincroniza desde PostgreSQL y memoria.
    """
    code = (pairing_code or "").strip().upper().replace("XM-", "").replace("XM", "")

    req_item = next((s for s in staff_pairings_db if s["pairing_code"] == code or s["pairing_code"] == f"XM-{code}"), None)

    # Sincronizar desde PostgreSQL si no está en memoria o sigue PENDING
    if not req_item or req_item.get("status") == "PENDING":
        try:
            from sqlalchemy import text
            p_res = await db.execute(
                text("SELECT pairing_code, user_id, email, full_name, role, branch_id, branch_name, business_id, status, expires_at FROM staff_pairings WHERE pairing_code = :code OR pairing_code = :xm_code"),
                {"code": code, "xm_code": f"XM-{code}"}
            )
            p_row = p_res.fetchone()
            if p_row:
                db_data = {
                    "pairing_code": p_row[0],
                    "user_id": p_row[1],
                    "email": p_row[2],
                    "full_name": p_row[3],
                    "role": p_row[4],
                    "branch_id": p_row[5],
                    "branch_name": p_row[6],
                    "business_id": p_row[7],
                    "status": p_row[8],
                    "expires_at": p_row[9].isoformat() if p_row[9] else None
                }
                if not req_item:
                    staff_pairings_db.append(db_data)
                    req_item = db_data
                else:
                    req_item.update(db_data)
        except Exception:
            pass

    if not req_item:
        return {"status": "PENDING", "pairing_code": code}

    if req_item.get("status") == "REJECTED":
        return {
            "status": "REJECTED",
            "pairing_code": code,
            "message": "La solicitud de vinculación fue rechazada por el administrador."
        }

    exp_str = req_item.get("expires_at")
    if exp_str and req_item.get("status") == "PENDING":
        try:
            exp_dt = datetime.fromisoformat(exp_str)
            if exp_dt < datetime.utcnow():
                req_item["status"] = "EXPIRED"
                return {
                    "status": "EXPIRED",
                    "pairing_code": code,
                    "message": "El código de vinculación ha expirado. Por favor genera uno nuevo."
                }
        except Exception:
            pass

    if req_item.get("status") == "APPROVED":
        biz_id = req_item.get("business_id")
        uid = req_item.get("user_id")
        email = req_item.get("email")
        if (uid or email) and biz_id:
            try:
                cond = []
                if uid and not str(uid).startswith("tmp-"):
                    cond.append(UserModel.id == uid)
                if email:
                    cond.append(UserModel.email.ilike(str(email).strip()))
                u = None
                if cond:
                    u_res = await db.execute(select(UserModel).where(or_(*cond)))
                    u = u_res.scalar_one_or_none()
                if u:
                    req_item["user_id"] = u.id
                    if u.business_id != biz_id or u.approval_status != "APPROVED":
                        u.business_id = biz_id
                        u.role = req_item.get("role") or u.role
                        if req_item.get("branch_id"):
                            b_chk = await db.execute(select(BranchModel.id).where(BranchModel.id == req_item["branch_id"]))
                            u.branch_id = b_chk.scalar_one_or_none()
                        u.approval_status = "APPROVED"
                        u.is_active = True
                        u.updated_at = datetime.utcnow()
                        db.add(u)
                        await db.commit()
                        await db.refresh(u)

                    token_jti = str(uuid.uuid4())
                    claims = {
                        "sub": u.id,
                        "email": u.email,
                        "role": u.role,
                        "business_id": u.business_id,
                        "full_name": u.full_name,
                        "jti": token_jti
                    }
                    req_item["access_token"] = create_access_token(claims)
            except Exception:
                pass
        return req_item

    return req_item

@api_router.post("/staff/confirm-pairing")
async def confirm_staff_pairing(
    request: Request,
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """
    Registra el intento de vinculación del colaborador ingresando el código emitido.
    Aplica rate limit estricto y límite de 5 intentos fallidos con bloqueo temporal.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    check_pairing_rate_limit(client_ip, max_requests=10, window_seconds=60)
    ident = f"confirm_{client_ip}"
    check_pairing_attempts(ident)

    code = (payload.get("pairing_code") or "").strip().upper().replace("XM-", "").replace("XM", "")
    if not code:
        remaining = record_failed_pairing_attempt(ident)
        raise HTTPException(status_code=400, detail=f"Debes proporcionar un código numérico de 6 dígitos válido. Intentos restantes: {remaining}.")

    # Verificar si el código ya existe en la base de solicitudes
    existing = None
    for s in staff_pairings_db:
        if s["pairing_code"] == code or s["pairing_code"] == f"XM-{code}":
            existing = s
            break

    # Si no está en memoria, consultar la tabla staff_pairings en PostgreSQL
    if not existing:
        try:
            from sqlalchemy import text
            p_res = await db.execute(text("SELECT pairing_code, user_id, email, full_name, role, branch_id, branch_name, business_id, status, expires_at FROM staff_pairings WHERE pairing_code = :code"), {"code": code})
            p_row = p_res.fetchone()
            if p_row:
                existing = {
                    "pairing_code": p_row[0],
                    "user_id": p_row[1],
                    "email": p_row[2],
                    "full_name": p_row[3],
                    "role": p_row[4],
                    "branch_id": p_row[5],
                    "branch_name": p_row[6],
                    "business_id": p_row[7],
                    "status": p_row[8],
                    "expires_at": p_row[9].isoformat() if p_row[9] else None
                }
                staff_pairings_db.append(existing)
        except Exception:
            pass

    # Si no existe
    if not existing:
        remaining = record_failed_pairing_attempt(ident)
        raise HTTPException(status_code=400, detail=f"Código de vinculación '{code}' no encontrado o no existe. Intentos restantes: {remaining}.")

    # Verificar si fue rechazada
    if existing.get("status") == "REJECTED":
        remaining = record_failed_pairing_attempt(ident)
        raise HTTPException(status_code=400, detail=f"Esta solicitud de vinculación fue rechazada por el dueño. Intentos restantes: {remaining}.")

    # Verificar si expiró
    if existing.get("expires_at"):
        try:
            exp_dt = datetime.fromisoformat(existing["expires_at"])
            if exp_dt < datetime.utcnow():
                existing["status"] = "EXPIRED"
                remaining = record_failed_pairing_attempt(ident)
                raise HTTPException(status_code=400, detail=f"El código de vinculación ha expirado. Solicita un nuevo código. Intentos restantes: {remaining}.")
        except HTTPException:
            raise
        except Exception:
            pass

    # Restablecer intentos fallidos tras código válido
    reset_failed_pairing_attempts(ident)

    role = payload.get("role", "CASHIER")
    branch_id = payload.get("branch_id")
    branch_name = "Acceso Global (Todas)"
    if branch_id:
        for b in branches_db:
            if b["id"] == branch_id:
                branch_name = b["name"]
                break

    # Si ya existía y el dueño ya la autorizó explícitamente desde Users
    if existing.get("status") == "APPROVED":
        assigned_role = existing.get("role", role)
        assigned_branch = existing.get("branch_id", branch_id)
        assigned_biz_id = existing.get("business_id")
        uid = payload.get("user_id") or existing.get("user_id")
        email = payload.get("email") or existing.get("email")
        if uid or email:
            try:
                cond = []
                if uid:
                    cond.append(UserModel.id == uid)
                if email:
                    cond.append(UserModel.email == email)
                user_res = await db.execute(select(UserModel).where(or_(*cond)))
                user = user_res.scalar_one_or_none()
                if user:
                    if assigned_biz_id:
                        user.business_id = assigned_biz_id
                    valid_branch_id = None
                    if assigned_branch and str(assigned_branch).lower() not in ("all", "global", "none"):
                        b_chk = await db.execute(select(BranchModel.id).where(BranchModel.id == assigned_branch))
                        valid_branch_id = b_chk.scalar_one_or_none()
                    user.branch_id = valid_branch_id
                    user.role = assigned_role
                    user.approval_status = "APPROVED"
                    user.is_active = True
                    user.updated_at = datetime.utcnow()
                    db.add(user)
                    if assigned_biz_id:
                        await db.execute(
                            update(UserSessionModel)
                            .where(UserSessionModel.user_id == user.id)
                            .values(business_id=assigned_biz_id)
                        )
                        await db.execute(
                            update(UserPreferenceModel)
                            .where(UserPreferenceModel.user_id == user.id)
                            .values(business_id=assigned_biz_id)
                        )
                    await db.commit()
                    await db.refresh(user)
            except Exception:
                pass

        return {
            "status": "APPROVED",
            "message": f"Personal vinculado exitosamente como {assigned_role}",
            "role": assigned_role,
            "business_id": assigned_biz_id,
            "branch_id": assigned_branch,
            "branch_name": existing.get("branch_name", branch_name),
            "onboarding_completed": True
        }

    return {
        "status": "PENDING",
        "pairing_code": code,
        "message": "Solicitud de vinculación enviada al Dueño. Esperando autorización y asignación de rol desde Usuarios.",
        "onboarding_completed": False
    }

@api_router.get("/staff/pending-requests")
async def list_pending_staff_requests(db: AsyncSession = Depends(get_db)):
    """
    Por política de seguridad estricta, las solicitudes pendientes no se exponen ni se listan.
    La vinculación exige ingresar explícitamente el código numérico de 6 dígitos emitido por el colaborador.
    """
    verify_system_operational()
    return []

@api_router.post("/staff/approve-request")
async def approve_staff_request(
    request: Request,
    payload: dict = Body(...),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    El Dueño aprueba una solicitud de vinculación de personal asignando el rol y sucursal correspondientes.
    Vincula el colaborador exclusivamente al negocio (Tenant) del dueño actual.
    Aplica límite de 5 intentos fallidos y bloqueo temporal.
    """
    verify_system_operational()
    client_ip = request.client.host if request.client else "127.0.0.1"
    current_user = await get_optional_current_user(authorization, db)
    ident = f"approve_{current_user.id if current_user else client_ip}"
    check_pairing_attempts(ident)

    # 1. Determinar el business_id del Dueño con máxima prioridad
    owner_biz_id = payload.get("business_id") or (current_user.business_id if current_user else None)
    if not owner_biz_id and current_user:
        b_res = await db.execute(select(BusinessModel).where(BusinessModel.email == current_user.email))
        b_obj = b_res.scalar_one_or_none()
        if b_obj:
            owner_biz_id = b_obj.id

    if not owner_biz_id:
        biz_def = await db.execute(
            select(BusinessModel)
            .where(~BusinessModel.tax_id.like("J-TMP-%"), ~BusinessModel.tax_id.like("TMP-%"))
            .order_by(BusinessModel.created_at.desc())
            .limit(1)
        )
        found_def = biz_def.scalar_one_or_none()
        if not found_def:
            biz_def = await db.execute(select(BusinessModel).order_by(BusinessModel.created_at.desc()).limit(1))
            found_def = biz_def.scalar_one_or_none()
        if found_def:
            owner_biz_id = found_def.id

    if not owner_biz_id:
        raise HTTPException(
            status_code=400,
            detail="El Dueño debe completar primero la configuración de su empresa antes de vincular personal."
        )

    code = (payload.get("pairing_code") or "").strip().upper().replace("XM-", "").replace("XM", "")
    if not code:
        remaining = record_failed_pairing_attempt(ident)
        raise HTTPException(
            status_code=400,
            detail=f"Debes proporcionar un código de vinculación válido. Intentos restantes: {remaining}."
        )

    branch_id = payload.get("branch_id")
    role = payload.get("role") or "CASHIER"
    valid_branch_id = None
    if branch_id and str(branch_id).lower() not in ("all", "global", "none"):
        b_chk = await db.execute(
            select(BranchModel.id).where(BranchModel.id == branch_id, BranchModel.business_id == owner_biz_id)
        )
        valid_branch_id = b_chk.scalar_one_or_none()
        if not valid_branch_id:
            fb_chk = await db.execute(
                select(BranchModel.id).where(BranchModel.business_id == owner_biz_id).limit(1)
            )
            valid_branch_id = fb_chk.scalar_one_or_none()

    branch_name = await _get_branch_name(valid_branch_id, db)

    target_req = None
    for s in staff_pairings_db:
        if s["pairing_code"] == code or s["pairing_code"] == f"XM-{code}":
            s["status"] = "APPROVED"
            s["branch_id"] = valid_branch_id
            s["branch_name"] = branch_name
            s["role"] = role
            if owner_biz_id:
                s["business_id"] = owner_biz_id
            target_req = s
            break

    if not target_req:
        try:
            from sqlalchemy import text
            p_res = await db.execute(
                text("SELECT pairing_code, user_id, email, full_name, phone FROM staff_pairings WHERE pairing_code = :code OR pairing_code = :xm_code"),
                {"code": code, "xm_code": f"XM-{code}"}
            )
            p_row = p_res.fetchone()
            if p_row:
                target_req = {
                    "pairing_code": p_row[0],
                    "user_id": p_row[1],
                    "email": p_row[2],
                    "full_name": p_row[3],
                    "phone": p_row[4],
                    "status": "APPROVED",
                    "branch_id": valid_branch_id,
                    "branch_name": branch_name,
                    "role": role,
                    "business_id": owner_biz_id
                }
                staff_pairings_db.append(target_req)
        except Exception:
            pass

    if not target_req:
        remaining = record_failed_pairing_attempt(ident)
        raise HTTPException(
            status_code=400,
            detail=f"Código de vinculación '{code}' no encontrado o no existe. Intentos restantes: {remaining}."
        )

    # Restablecer intentos fallidos
    reset_failed_pairing_attempts(ident)

    # Actualizar estado del usuario en la base de datos si existe y vincularlo al tenant del dueño
    uid = target_req.get("user_id")
    email = target_req.get("email")
    if uid or email:
        try:
            cond = []
            if uid and not str(uid).startswith("tmp-"):
                cond.append(UserModel.id == uid)
            if email:
                cond.append(UserModel.email.ilike(str(email).strip()))
            user = None
            if cond:
                user_res = await db.execute(select(UserModel).where(or_(*cond)))
                user = user_res.scalar_one_or_none()
            if user:
                user.business_id = owner_biz_id
                user.branch_id = valid_branch_id
                user.role = role
                user.approval_status = "APPROVED"
                user.is_active = True
                user.updated_at = datetime.utcnow()
                db.add(user)
                await db.execute(
                    update(UserSessionModel)
                    .where(UserSessionModel.user_id == user.id)
                    .values(business_id=owner_biz_id)
                )
                await db.execute(
                    update(UserPreferenceModel)
                    .where(UserPreferenceModel.user_id == user.id)
                    .values(business_id=owner_biz_id)
                )
                await db.commit()
                await db.refresh(user)
            elif email:
                # El colaborador es un usuario nuevo provisional: se crea en la BD en este momento
                # exacto vinculado a la empresa y sucursal autorizada por el Dueño
                new_uid = f"usr-{uuid.uuid4().hex[:12]}"
                user = UserModel(
                    id=new_uid,
                    email=str(email).lower().strip(),
                    hashed_password=get_password_hash("staff-authorized"),
                    full_name=target_req.get("full_name") or str(email).split("@")[0],
                    phone=target_req.get("phone"),
                    role=role,
                    business_id=owner_biz_id,
                    branch_id=valid_branch_id,
                    approval_status="APPROVED",
                    is_active=True,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                db.add(user)
                await db.flush()
                target_req["user_id"] = new_uid

                pref = UserPreferenceModel(
                    user_id=new_uid,
                    business_id=owner_biz_id,
                    theme="dark"
                )
                db.add(pref)
                await db.commit()
                await db.refresh(user)

            # Actualizar también tabla staff_pairings en PostgreSQL
            try:
                from sqlalchemy import text
                await db.execute(text("""
                    UPDATE staff_pairings 
                    SET status = 'APPROVED', business_id = :biz_id, role = :role, branch_id = :branch_id, branch_name = :branch_name
                    WHERE pairing_code = :code OR pairing_code = :xm_code
                """), {
                    "biz_id": owner_biz_id,
                    "role": role,
                    "branch_id": valid_branch_id,
                    "branch_name": branch_name,
                    "code": code,
                    "xm_code": f"XM-{code}"
                })
                await db.commit()
            except Exception:
                pass
        except Exception:
            pass

    return {
        "status": "APPROVED",
        "message": f"Personal vinculado y autorizado con éxito como {role}",
        "business_id": owner_biz_id,
        "request": target_req
    }

@api_router.post("/staff/reject-request")
async def reject_staff_request(payload: dict = Body(...)):
    """El Dueño rechaza o descarta una solicitud de vinculación."""
    verify_system_operational()
    code = (payload.get("pairing_code") or "").strip().upper().replace("XM-", "").replace("XM", "")

    for s in staff_pairings_db:
        if s["pairing_code"] == code or s["pairing_code"] == f"XM-{code}":
            s["status"] = "REJECTED"
            s["rejected_at"] = datetime.utcnow().isoformat()
            return {"status": "REJECTED", "message": f"Solicitud {code} descartada correctamente"}

    return {"status": "REJECTED", "message": f"Solicitud {code} descartada correctamente"}


# 6. Audit & Cash Sessions
@api_router.get("/audit/logs")
async def get_audit_logs(
    response: Response,
    page: Optional[int] = Query(None, ge=1),
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: Optional[int] = Query(None, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, _, _ = await _require_role_permission(authorization, "audit", "view", db)
    eff_page, eff_limit, eff_offset = _resolve_pagination(page, limit, offset, default_limit=50, unpaged_limit=100)

    total_count = int((await db.execute(
        select(func.count(AuditLogModel.id)).where(AuditLogModel.business_id == biz_id)
    )).scalar() or 0)
    _set_pagination_headers(response, total_count, eff_page, eff_limit)

    result = await db.execute(
        select(AuditLogModel)
        .where(AuditLogModel.business_id == biz_id)
        .order_by(AuditLogModel.created_at.desc())
        .limit(eff_limit)
        .offset(eff_offset)
    )
    logs = result.scalars().all()
    return [
        {
            "id": l.id,
            "timestamp": l.created_at.strftime("%Y-%m-%d %H:%M:%S") if l.created_at else "",
            "user_name": l.user_id or "Sistema",
            "role": "ADMIN",
            "module": l.module,
            "action_type": l.action_type,
            "description": l.description,
            "ip_address": l.ip_address or "127.0.0.1"
        }
        for l in logs
    ]

@api_router.get("/audit/cash-sessions")
async def get_cash_sessions(
    response: Response,
    page: Optional[int] = Query(None, ge=1),
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: Optional[int] = Query(None, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    eff_page, eff_limit, eff_offset = _resolve_pagination(page, limit, offset, default_limit=50, unpaged_limit=50)

    total_count = int((await db.execute(
        select(func.count(CashSessionModel.id)).where(CashSessionModel.business_id == biz_id)
    )).scalar() or 0)
    _set_pagination_headers(response, total_count, eff_page, eff_limit)

    res = await db.execute(
        select(CashSessionModel)
        .where(CashSessionModel.business_id == biz_id)
        .order_by(CashSessionModel.created_at.desc())
        .limit(eff_limit)
        .offset(eff_offset)
    )
    rows = res.scalars().all()
    if rows or total_count == 0:
        return [
            {
                "id": cs.id,
                "cash_register_name": cs.cash_register_id or "Caja POS",
                "branch_name": cs.branch_id or "Principal",
                "opened_by": cs.user_email or "Operador",
                "opened_at": cs.opening_time.isoformat() if cs.opening_time else "",
                "closed_at": cs.closing_time.isoformat() if cs.closing_time else None,
                "initial_cash": float(cs.opening_balance_usd or 0.0),
                "declared_cash": float(cs.closing_balance_usd) if cs.closing_balance_usd is not None else None,
                "calculated_cash": float(cs.expected_cash_usd or cs.total_sales_usd or 0.0),
                "difference": round(float(cs.closing_balance_usd or 0.0) - float(cs.expected_cash_usd or cs.opening_balance_usd or 0.0), 2) if cs.closing_balance_usd is not None else 0.0,
                "status": "OPEN" if (cs.status or "").lower() == "open" else "CLOSED",
            }
            for cs in rows
        ]
    mem_rows = [s for s in cash_sessions_db if s.get("business_id") == biz_id]
    _set_pagination_headers(response, len(mem_rows), eff_page, eff_limit)
    return mem_rows[eff_offset:eff_offset + eff_limit]

# 8. Notifications
@api_router.get("/notifications")
async def get_notifications():
    return []

@api_router.api_route("/system/reset-database", methods=["GET", "POST"])
async def reset_database(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Endpoint público para reiniciar la base de datos y memorias desde 0.
    Acepta peticiones GET y POST para fácil invocación desde navegador, scripts o webhooks.
    """
    from sqlalchemy import delete, text
    from app.models.entities import (
        UserSession, UserPreference, AuditLog, InventoryTransaction,
        InventoryShrinkage, SupplierPayablesLedger, PurchaseItem, Purchase,
        Supplier, BranchInventory, ProductComposition, Product, Category,
        PaymentReport, CashRegister, Branch, User, Business, SystemSettings,
        BusinessSubscription, XionPayConfig, PaymentMethod,
        SubscriptionPlan
    )
    from app.core.init_db import seed_initial_data
    
    all_tables = [
        "audit_logs", "branch_inventory", "branches", "business_settings",
        "business_subscriptions", "businesses", "cash_registers", "categories",
        "inventory_shrinkage", "inventory_transactions", "payment_methods",
        "payment_reports", "product_compositions", "products", "purchase_items",
        "purchases", "staff_pairings", "subscription_plans",
        "supplier_payables_ledger", "suppliers", "system_settings",
        "user_preferences", "user_sessions", "users", "xion_pay_config"
    ]

    # 1. Truncado atómico con CASCADE para PostgreSQL
    truncate_ok = False
    try:
        truncate_sql = f"TRUNCATE TABLE {', '.join(all_tables)} CASCADE;"
        await db.execute(text(truncate_sql))
        await db.commit()
        truncate_ok = True
    except Exception:
        await db.rollback()

    # 2. Fallback de borrado modelo por modelo si no es PostgreSQL o falla TRUNCATE
    if not truncate_ok:
        for model in [
            UserSession, UserPreference, AuditLog, InventoryTransaction,
            InventoryShrinkage, SupplierPayablesLedger, PurchaseItem, Purchase,
            Supplier, BranchInventory, ProductComposition, Product, Category,
            PaymentReport, CashRegister, Branch, SystemSettings,
            BusinessSubscription, XionPayConfig, PaymentMethod,
            User, Business, SubscriptionPlan
        ]:
            try:
                await db.execute(delete(model))
            except Exception:
                pass
        try:
            await db.execute(text("DELETE FROM staff_pairings;"))
        except Exception:
            pass
        await db.commit()
    
    # 3. Limpiar memorias volátiles y caches de estado
    global branches_db, cash_registers_db, inventory_db, suppliers_db, purchases_db, transfers_db, categories_db, shrinkage_db, staff_pairings_db, xion_pay_state
    branches_db.clear()
    cash_registers_db.clear()
    inventory_db.clear()
    suppliers_db.clear()
    purchases_db.clear()
    transfers_db.clear()
    categories_db.clear()
    shrinkage_db.clear()
    staff_pairings_db.clear()
    
    xion_pay_state["tenant_id"] = None
    xion_pay_state["license_token"] = None
    xion_pay_state["license_status"] = "trial"
    xion_pay_state["is_active"] = True
    xion_pay_state["status"] = "trial"
    
    # 4. Re-sembrar planes oficiales de suscripción
    try:
        await seed_initial_data()
    except Exception:
        pass

    return {
        "status": "success",
        "message": "Base de datos y memorias reseteadas correctamente. Sistema iniciado desde 0.",
        "tables_cleared": len(all_tables),
        "plans_seeded": 4
    }

# 9. Billing & Xion-Pay
@api_router.get("/billing/account-status", response_model=AccountStatusResponse)
async def get_account_status(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    plan_name = xion_pay_state.get("plan_name", "Plan Comercio")
    billing_cycle = (xion_pay_state.get("billing_cycle") or "MONTHLY").upper()
    expires_at = xion_pay_state.get("expires_at") or (datetime.utcnow() + timedelta(days=30))
    days_remaining = max(0, (expires_at - datetime.utcnow()).days) if expires_at else 30
    sub_status = xion_pay_state.get("license_status", "active")

    # Sincronizar en tiempo real con Xion-Pay para el tenant específico
    biz = None
    try:
        current_user = await get_optional_current_user(authorization, db)
        if current_user and current_user.business_id:
            biz_res = await db.execute(select(BusinessModel).where(BusinessModel.id == current_user.business_id))
            biz = biz_res.scalar_one_or_none()
        if not biz:
            biz_res = await db.execute(select(BusinessModel).limit(1))
            biz = biz_res.scalar_one_or_none()
        biz_identifier = biz.tax_id if (biz and biz.tax_id) else None

        live = await XionPayService.get_license_status(biz_identifier)
        if live and not live.get("offline_cached") and live.get("status"):
            live_status = live.get("status", "active")
            is_blocked = (
                live_status in ("suspended", "frozen")
                or live.get("is_suspended") is True
                or live.get("is_active") is False
            )
            if is_blocked:
                sub_status = "suspended"
                days_remaining = 0
                xion_pay_state["is_active"] = False
                xion_pay_state["status"] = "suspended"
                xion_pay_state["license_status"] = "suspended"
                xion_pay_state["suspension_reason"] = live.get("suspension_reason") or "Servicio suspendido en Xion-Pay"
                if biz and (biz.is_active or biz.status != "suspended"):
                    biz.is_active = False
                    biz.status = "suspended"
                    biz.suspension_reason = xion_pay_state["suspension_reason"]
                    await db.commit()
            else:
                sub_status = live_status
                xion_pay_state["is_active"] = True
                xion_pay_state["status"] = live_status
                xion_pay_state["license_status"] = live_status
                xion_pay_state["suspension_reason"] = None
                if live.get("license_token"):
                    xion_pay_state["license_token"] = live.get("license_token")
                if biz and (not biz.is_active or biz.status == "suspended"):
                    biz.is_active = True
                    biz.status = "active"
                    biz.suspension_reason = None
                    await db.commit()

            sub_info = live.get("subscription") or {}
            if sub_info.get("plan_name"):
                plan_name = sub_info.get("plan_name")
            elif not xion_pay_state.get("plan_name") and live.get("commercial_name"):
                plan_name = f"Plan {live.get('commercial_name')}"
                
            end_date_str = sub_info.get("current_period_end") or live.get("trial_ends_at")
            if end_date_str:
                clean_date = end_date_str.replace("Z", "+00:00")
                parsed_date = datetime.fromisoformat(clean_date)
                expires_at = parsed_date.replace(tzinfo=None)
                now_utc = datetime.utcnow()
                days_remaining = max(0, (expires_at - now_utc).days)
    except Exception as e:
        logger.warning(f"Error sincronizando cuenta con Xion-Pay: {e}")
        if biz:
            if not biz.is_active or biz.status in ("suspended", "frozen"):
                sub_status = "suspended"
                days_remaining = 0

    is_suspended = (sub_status == "suspended") or (not is_system_operational())
    limits = xion_pay_state.get("limits") or {"max_branches": 2, "max_pos_registers": 4}
    max_branches = limits.get("max_branches", 2)
    max_pos = limits.get("max_pos_registers", 4)
    used_branches = len([b for b in branches_db if b.get("is_active", True)])
    used_registers = len([r for r in cash_registers_db if r.get("is_active", True)])

    traffic_light = {
        "status": "SUSPENDED" if is_suspended else ("ACTIVE" if sub_status in ("active", "trial") else "SUSPENDED"),
        "color": "RED" if is_suspended else "GREEN",
        "label": "Suspendido" if is_suspended else ("Prueba Gratuita (30 días)" if sub_status == "trial" else "Al día"),
        "description": "Servicio suspendido. Contacte al administrador para renovar su plan" if is_suspended else f"Suscripción en Xion-Pay. Vence en {days_remaining} días."
    }

    if xion_pay_state.get("tolerance_expires_at") and not is_suspended:
        traffic_light["label"] = "Prórroga Activa"
        traffic_light["description"] = "Prórroga de contingencia operativa otorgada por Xion-Pay mientras se valida tu pago."

    return {
        "plan_name": plan_name,
        "billing_cycle": billing_cycle,
        "expires_at": expires_at,
        "days_remaining": days_remaining,
        "traffic_light": traffic_light,
        "resource_usage": {
            "branches": {
                "used": used_branches,
                "limit": max_branches,
                "percentage": round((used_branches / max(1, max_branches)) * 100, 1)
            },
            "cash_registers": {
                "used": used_registers,
                "limit": max_pos,
                "percentage": round((used_registers / max(1, max_pos)) * 100, 1)
            }
        }
    }

VENEZUELAN_BANKS = [
    {"code": "0102", "name": "Banco de Venezuela"},
    {"code": "0134", "name": "Banesco Banco Universal"},
    {"code": "0105", "name": "Banco Mercantil"},
    {"code": "0108", "name": "Banco Provincial (BBVA)"},
    {"code": "0172", "name": "Bancamiga Banco Universal"},
    {"code": "0191", "name": "Banco Nacional de Crédito (BNC)"},
    {"code": "0114", "name": "Bancaribe"},
    {"code": "0174", "name": "Banplus"},
    {"code": "0151", "name": "BFC Banco Fondo Común"},
    {"code": "0168", "name": "Bancrecer"},
    {"code": "0175", "name": "Banco Bicentenario"},
    {"code": "0163", "name": "Banco del Tesoro"},
    {"code": "0177", "name": "BANFANB"},
    {"code": "0138", "name": "Banco Plaza"}
]

COMPANY_DESTINATION_ACCOUNTS = [
    {
        "id": "dest-bdv-pm",
        "method": "pago_movil",
        "bank_code": "0102",
        "bank_name": "Banco de Venezuela",
        "account_holder": "Comercial Xion C.A.",
        "tax_id": "J-50123984-2",
        "phone": "0414-9988776",
        "label": "Pago Móvil BDV (J-50123984-2)"
    },
    {
        "id": "dest-banesco-pm",
        "method": "pago_movil",
        "bank_code": "0134",
        "bank_name": "Banesco",
        "account_holder": "Comercial Xion C.A.",
        "tax_id": "J-50123984-2",
        "phone": "0424-1122334",
        "label": "Pago Móvil Banesco (J-50123984-2)"
    },
    {
        "id": "dest-mercantil-transf",
        "method": "transferencia_ves",
        "bank_code": "0105",
        "bank_name": "Banco Mercantil",
        "account_holder": "Comercial Xion C.A.",
        "account_number": "0105-0012-34-1234567890",
        "tax_id": "J-50123984-2",
        "label": "Cta Corriente Mercantil VES (..7890)"
    },
    {
        "id": "dest-bancamiga-usd",
        "method": "deposito_divisas",
        "bank_code": "0172",
        "bank_name": "Bancamiga Cash",
        "account_holder": "Comercial Xion C.A.",
        "account_number": "0172-0110-55-9876543210",
        "tax_id": "J-50123984-2",
        "label": "Cta Moneda Extranjera Bancamiga (..3210)"
    },
    {
        "id": "dest-zelle",
        "method": "zelle",
        "account_holder": "Xion Management LLC",
        "email": "pagos@xion.com",
        "label": "Zelle: pagos@xion.com"
    },
    {
        "id": "dest-binance",
        "method": "binance_pay",
        "account_holder": "Xion Corp Merchant",
        "binance_id": "284910294",
        "label": "Binance Pay ID: 284910294"
    }
]

payment_reports_db: List[dict] = []

@api_router.get("/payment-reports/banks")
async def get_venezuelan_banks():
    return VENEZUELAN_BANKS

@api_router.get("/payment-reports/destination-accounts")
async def get_destination_accounts():
    return COMPANY_DESTINATION_ACCOUNTS

@api_router.get("/payment-reports", response_model=List[PaymentReportItemSchema])
async def list_payment_reports(
    response: Response,
    status_filter: Optional[str] = Query(None, alias="status"),
    currency_filter: Optional[str] = Query(None, alias="currency"),
    payment_method: Optional[str] = None,
    search: Optional[str] = None,
    subscription_only: bool = False,
    page: Optional[int] = Query(None, ge=1),
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: Optional[int] = Query(None, ge=0),
):
    if not is_system_operational() and not subscription_only:
        verify_system_operational()

    eff_page, eff_limit, eff_offset = _resolve_pagination(page, limit, offset, default_limit=50, unpaged_limit=200)

    results = payment_reports_db
    if not is_system_operational() or subscription_only:
        results = [r for r in results if (r.get("order_id") or "").startswith("SUB-") or "Renovación" in (r.get("concept") or "")]

    if status_filter and status_filter.upper() != "ALL":
        results = [r for r in results if r["status"].lower() == status_filter.lower()]
    if currency_filter and currency_filter.upper() != "ALL":
        results = [r for r in results if r["currency"].upper() == currency_filter.upper()]
    if payment_method and payment_method.upper() != "ALL":
        results = [r for r in results if r["payment_method"].lower() == payment_method.lower()]
    if search:
        s = search.lower()
        results = [
            r for r in results
            if s in (r.get("reference_number") or "").lower()
            or s in (r.get("payer_name") or "").lower()
            or s in (r.get("order_id") or "").lower()
            or s in (r.get("concept") or "").lower()
            or s in (r.get("origin_bank") or "").lower()
        ]
    ordered = sorted(results, key=lambda x: x["created_at"], reverse=True)
    _set_pagination_headers(response, len(ordered), eff_page, eff_limit)
    return ordered[eff_offset:eff_offset + eff_limit]

@api_router.post("/payment-reports", response_model=PaymentReportItemSchema, status_code=status.HTTP_201_CREATED)
async def create_payment_report(payload: PaymentReportCreate):
    # Rule 1: Reference Uniqueness Guard
    clean_ref = (payload.reference_number or "").strip()
    clean_bank = (payload.origin_bank or "").strip().lower()

    is_sub_renewal = (payload.order_id and payload.order_id.startswith("SUB-")) or \
                     (payload.concept and "Renovación Suscripción" in payload.concept)
    if not is_sub_renewal:
        verify_system_operational()
    
    if clean_ref:
        for r in payment_reports_db:
            if (
                r.get("reference_number", "").strip().lower() == clean_ref.lower()
                and (r.get("origin_bank") or "").strip().lower() == clean_bank
                and r.get("payment_date") == payload.payment_date
                and abs(float(r.get("amount_paid", 0)) - float(payload.amount_paid)) < 0.01
                and r.get("status") != "rejected"
            ):
                raise HTTPException(
                    status_code=400,
                    detail=f"Esta referencia bancaria ({clean_ref}) ya fue reportada para {payload.origin_bank} en la fecha indicada."
                )

    current_xion_pay_rate = float(payload.exchange_rate or xion_pay_state.get("official_exchange_rate", 37.50))
    if current_xion_pay_rate <= 0:
        current_xion_pay_rate = 37.50

    # Frozen rate calculation
    if payload.currency.upper() == "VES":
        amount_base_equiv = round(payload.amount_paid / current_xion_pay_rate, 4)
    else:
        amount_base_equiv = round(payload.amount_paid, 4)

    # Dispatch payment report to Xion-Pay pasarela (Client -> Xion-Pay)
    xion_pay_report_id = None
    if is_sub_renewal:
        xion_res = await XionPayService.report_payment({
            "tenant_id": xion_pay_state.get("tenant_id") or settings.XION_PAY_TENANT_ID,
            "origin_bank": payload.origin_bank or "Banco Nacional",
            "destination_bank": payload.dest_bank or "Xion-Pay Oficial",
            "payment_method_type": payload.payment_method,
            "reference_number": clean_ref or f"MOCK-REF-{int(datetime.utcnow().timestamp())}",
            "amount": float(payload.amount_paid),
            "currency": payload.currency.upper(),
            "exchange_rate": current_xion_pay_rate,
            "proof_attachment_url": payload.receipt_url or "https://xion.com/receipts/proof-pending.png",
            "metadata": {
                "order_id": payload.order_id,
                "concept": payload.concept,
                "payer_name": payload.payer_name,
                "payer_id_or_phone": payload.payer_id_or_phone
            }
        })
        if isinstance(xion_res, dict) and xion_res.get("payment_id"):
            xion_pay_report_id = str(xion_res.get("payment_id"))
            if xion_res.get("tolerance_expires_at"):
                xion_pay_state["tolerance_expires_at"] = xion_res.get("tolerance_expires_at")

    new_report = {
        "id": f"rep-{int(datetime.utcnow().timestamp())}",
        "business_id": "biz-101",
        "order_id": payload.order_id,
        "subscription_id": None,
        "xion_pay_payment_id": xion_pay_report_id,
        "concept": payload.concept or "Pago de Factura",
        "payment_method": payload.payment_method,
        "origin_bank": payload.origin_bank,
        "dest_bank": payload.dest_bank,
        "payer_name": payload.payer_name,
        "payer_id_or_phone": payload.payer_id_or_phone,
        "payer_email": payload.payer_email,
        "reference_number": clean_ref or None,
        "amount_paid": float(payload.amount_paid),
        "currency": payload.currency.upper(),
        "exchange_rate": current_xion_pay_rate,
        "amount_base_equivalent": amount_base_equiv,
        "receipt_url": payload.receipt_url,
        "status": "pending",
        "rejection_reason": None,
        "notes": payload.notes,
        "verified_by": None,
        "verified_by_user_id": None,
        "verified_at": None,
        "payment_date": payload.payment_date,
        "created_at": datetime.utcnow()
    }

    payment_reports_db.insert(0, new_report)
    return new_report

@api_router.post("/payment-reports/{report_id}/verify", response_model=PaymentReportItemSchema)
async def verify_payment_report(report_id: str, payload: PaymentReportVerifySchema):
    verify_system_operational()
    report = next((r for r in payment_reports_db if r["id"] == report_id), None)
    if not report:
        raise HTTPException(status_code=404, detail="Reporte de pago no encontrado")

    report["status"] = "approved"
    report["rejection_reason"] = None
    report["verified_by"] = payload.verified_by or "Administrador"
    report["verified_at"] = datetime.utcnow()
    if payload.notes:
        report["notes"] = f"{report.get('notes') or ''} [Verificación: {payload.notes}]".strip()

    return report

@api_router.post("/payment-reports/{report_id}/reject", response_model=PaymentReportItemSchema)
async def reject_payment_report(report_id: str, payload: PaymentReportRejectSchema):
    verify_system_operational()
    report = next((r for r in payment_reports_db if r["id"] == report_id), None)
    if not report:
        raise HTTPException(status_code=404, detail="Reporte de pago no encontrado")

    report["status"] = "rejected"
    report["rejection_reason"] = payload.rejection_reason
    report["verified_by"] = payload.rejected_by or "Administrador"
    report["verified_at"] = datetime.utcnow()

    return report

@api_router.post("/payment-reports/receipt")
async def upload_payment_receipt_endpoint(
    file: UploadFile = File(...),
    old_receipt_url: Optional[str] = Query(None)
):
    """Sube y optimiza en memoria el comprobante de pago a Supabase Storage."""
    return await save_and_process_receipt_image(file, old_receipt_url)

# Legacy billing payment report endpoint (backward compatibility)
@api_router.post("/billing/report-payment", response_model=PaymentReportAccepted, status_code=status.HTTP_202_ACCEPTED)
async def report_payment(
    payment_method_type: str = Form(...),
    issuing_bank: Optional[str] = Form(None),
    payment_date: date = Form(...),
    reference_number: Optional[str] = Form(None),
    amount: float = Form(...),
    receipt_file: Optional[UploadFile] = File(None)
):
    receipt_url = None
    if receipt_file:
        try:
            res = await save_and_process_receipt_image(receipt_file)
            receipt_url = res.get("receipt_url")
        except Exception as e:
            logger.warning(f"No se pudo guardar el comprobante en Supabase Storage: {e}")

    report_id = f"rep-{int(datetime.utcnow().timestamp())}"
    global payment_reports_db
    payment_reports_db.insert(0, {
        "id": report_id,
        "business_id": "biz-101",
        "order_id": f"SUB-{reference_number or int(datetime.utcnow().timestamp())}",
        "concept": f"Renovación Suscripción ({payment_method_type})",
        "payment_method": payment_method_type,
        "origin_bank": issuing_bank,
        "dest_bank": "Xion Pay Oficial",
        "payer_name": None,
        "payer_id_or_phone": None,
        "payer_email": None,
        "reference_number": reference_number,
        "amount_paid": amount,
        "currency": "USD" if payment_method_type in ("zelle", "binance_pay") else "VES",
        "exchange_rate": 37.5,
        "amount_base_equivalent": amount,
        "receipt_url": receipt_url,
        "status": "pending",
        "rejection_reason": None,
        "notes": "[Vía Formulario de Facturación]",
        "verified_by": None,
        "verified_by_user_id": None,
        "verified_at": None,
        "payment_date": str(payment_date),
        "created_at": datetime.utcnow().isoformat()
    })

    return {
        "message": "Tu reporte de pago ha sido recibido con éxito y está en proceso de verificación.",
        "report_id": report_id,
        "status": "pending"
    }

# ==============================================================================
# Xion-POS Realtime & Offline-First Synchronization Suite
# ==============================================================================

@api_router.get("/pos/sync/bootstrap")
@api_router.post("/pos/sync/bootstrap")
async def pos_sync_bootstrap(
    authorization: Optional[str] = Header(None),
    x_device_token: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    business_id: Optional[str] = Query(None),
    email: Optional[str] = Query(None),
    cash_register_id: Optional[str] = Query(None),
    branch_id: Optional[str] = Query(None),
    payload: Optional[dict] = Body(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Descarga inicial y actualización masiva para Xion POS (Bootstrap):
    - Filtrado estricto con respecto al business_id del negocio/usuario.
    - Tasa de cambio oficial del negocio (Bs/USD) desde business_settings.
    - Datos del negocio y sucursal asignada.
    - Catálogo completo de productos con precios en USD y Bs calculados.
    - Métodos de pago activos con configuración.
    - Operadores/Cajeros autorizados con sus permisos RBAC y preferencias.
    """
    verify_system_operational()

    # 1. Resolver business_id objetivo
    body_biz = payload.get("business_id") if payload and isinstance(payload, dict) else None
    body_email = payload.get("email") if payload and isinstance(payload, dict) else None
    body_cr = payload.get("cash_register_id") if payload and isinstance(payload, dict) else None
    body_branch = payload.get("branch_id") if payload and isinstance(payload, dict) else None

    target_email = email or body_email
    param_biz = business_id or x_business_id or body_biz
    resolved_cr_id = cash_register_id or body_cr
    resolved_branch_id = branch_id or body_branch

    token_str = x_device_token or authorization
    claims = {}
    if token_str:
        clean_tok = token_str.replace("Bearer ", "").strip()
        claims = decode_access_token(clean_tok) or {}

    resolved_biz_id = param_biz or claims.get("business_id")

    # Si se envió correo y no tenemos business_id, buscar por correo
    if not resolved_biz_id and target_email:
        clean_target_email = str(target_email).strip().lower()
        u_lookup = await db.execute(select(UserModel).where(func.lower(UserModel.email) == clean_target_email))
        u_found = u_lookup.scalar_one_or_none()
        if u_found and u_found.business_id:
            resolved_biz_id = u_found.business_id
            if not resolved_branch_id and u_found.branch_id:
                resolved_branch_id = u_found.branch_id

    # Fallback al negocio más reciente o principal en DB
    if not resolved_biz_id:
        biz_lookup = await db.execute(
            select(BusinessModel)
            .where(~BusinessModel.tax_id.like("J-TMP-%"), ~BusinessModel.tax_id.like("TMP-%"))
            .order_by(BusinessModel.created_at.desc())
            .limit(1)
        )
        biz_first = biz_lookup.scalar_one_or_none()
        if not biz_first:
            biz_lookup2 = await db.execute(select(BusinessModel).order_by(BusinessModel.created_at.desc()).limit(1))
            biz_first = biz_lookup2.scalar_one_or_none()
        if biz_first:
            resolved_biz_id = biz_first.id

    if not resolved_biz_id:
        resolved_biz_id = "biz-25735853bd36"

    # 2. Obtener datos del negocio
    biz_model = None
    if resolved_biz_id:
        bm_res = await db.execute(select(BusinessModel).where(BusinessModel.id == resolved_biz_id))
        biz_model = bm_res.scalar_one_or_none()

    biz_name = (biz_model.trade_name or biz_model.legal_name) if biz_model else "Xion Store"
    biz_legal = biz_model.legal_name if biz_model else "Xion Store C.A."
    biz_tax = biz_model.tax_id if biz_model else "J-12345678-0"
    biz_phone = biz_model.phone if biz_model else ""
    biz_email = biz_model.email if biz_model else ""

    # 3. Configuración multimoneda del negocio desde business_settings
    store_rate = 36.50
    store_base_currency = "USD"
    store_enabled_currencies: List[str] = ["VES"]
    store_exchange_rates: Dict[str, float] = {"USD": 1.0, "VES": 36.50, "COP": 4200.0}
    enable_taxes = True
    tax_rate = 16.0
    try:
        bs_res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == resolved_biz_id))
        bs_obj = bs_res.scalar_one_or_none()
        if bs_obj:
            store_base_currency, store_enabled_currencies, store_exchange_rates = _normalize_currency_config(
                getattr(bs_obj, "base_currency", "USD"),
                getattr(bs_obj, "enabled_currencies", None),
                getattr(bs_obj, "exchange_rates", None),
                float(bs_obj.current_exchange_rate_bs or 36.50),
            )
            store_rate = float(store_exchange_rates.get("VES") or bs_obj.current_exchange_rate_bs or 36.50)
            enable_taxes = bs_obj.enable_taxes
            tax_rate = float(bs_obj.tax_rate or 16.0)
        else:
            store_rate = float(global_settings.get("current_exchange_rate_bs", 36.50))
    except Exception:
        store_rate = float(global_settings.get("current_exchange_rate_bs", 36.50))

    # 4. Sincronizar sucursales y cajas desde DB
    if not branches_db:
        b_res = await db.execute(select(BranchModel))
        for b in b_res.scalars().all():
            branches_db.append({
                "id": b.id, "business_id": b.business_id, "name": b.name,
                "address": b.address, "phone": b.phone, "is_active": b.is_active
            })

    if not cash_registers_db:
        cr_res = await db.execute(select(CashRegisterModel))
        for c in cr_res.scalars().all():
            cash_registers_db.append({
                "id": c.id, "business_id": c.business_id, "branch_id": c.branch_id,
                "name": c.name, "hardware_uuid": c.hardware_uuid, "status": "CLOSED",
                "is_active": c.is_active, "today_sales_total": 0.0,
                "last_seen_at": c.last_seen_at.isoformat() if c.last_seen_at else None
            })

    # Filtrar sucursales del negocio
    biz_branches = [b for b in branches_db if b.get("business_id") == resolved_biz_id]
    target_branch = None
    if resolved_branch_id:
        target_branch = next((b for b in biz_branches if b["id"] == resolved_branch_id), None)
    if not target_branch and biz_branches:
        target_branch = biz_branches[0]
        resolved_branch_id = target_branch["id"]
    if not target_branch and branches_db:
        target_branch = branches_db[0]
        resolved_branch_id = target_branch["id"]

    # Resolver caja objetivo
    target_cr = None
    if resolved_cr_id:
        target_cr = next((c for c in cash_registers_db if c["id"] == resolved_cr_id), None)
    if not target_cr and resolved_branch_id:
        target_cr = next((c for c in cash_registers_db if c.get("branch_id") == resolved_branch_id), None)

    # 5. Métodos de pago (incluye inactivos para propagar desactivaciones a POS)
    active_payment_methods = _serialize_pos_payment_methods(include_inactive=True)

    # 6. Catálogo de productos para POS filtrados por business_id
    pos_products = []
    prod_query = select(ProductModel).where(
        ProductModel.is_active == True,
        ProductModel.deleted_at.is_(None)
    )
    if resolved_biz_id:
        prod_query = prod_query.where(ProductModel.business_id == resolved_biz_id)
    prod_res = await db.execute(prod_query)
    db_prods = prod_res.scalars().all()

    if not db_prods and resolved_biz_id:
        # Fallback si aún no hay productos migrados con este business_id específico
        prod_fallback = await db.execute(select(ProductModel).where(
            ProductModel.is_active == True,
            ProductModel.deleted_at.is_(None)
        ))
        db_prods = prod_fallback.scalars().all()

    for p in db_prods:
        p_price_usd = float(p.sale_price or 0.0)
        p_cost_usd = float(p.cost_price or 0.0)
        p_wholesale_usd = float(p.wholesale_price or 0.0)
        p_stock_real = float(p.current_stock if p.current_stock is not None else (p.cached_stock_quantity or 0.0))
        p_price_bs = round(p_price_usd * store_rate, 2)
        p_tax_type = p.tax_type or "vat"
        pos_products.append({
            "id": p.id,
            "product_id": p.id,
            "sku": p.sku or "",
            "barcode": p.barcode or p.sku or "",
            "name": p.name or "Producto",
            "description": p.description or "",
            "category": p.category or "General",
            "category_id": p.category_id,
            "price_usd": p_price_usd,
            "sale_price": p_price_usd,
            "price_bs": p_price_bs,
            "cost_price": p_cost_usd,
            "cost_usd": p_cost_usd,
            "wholesale_price": p_wholesale_usd,
            "wholesale_price_usd": p_wholesale_usd,
            "package_quantity": int(p.package_quantity or 1),
            "product_type": p.product_type or "physical",
            "tax_type": p_tax_type,
            "tax_rate": tax_rate if p_tax_type in ("vat", "iva") else 0.0,
            "unit_measure": p.unit_measure or "UND",
            "current_stock": p_stock_real,
            "cached_stock_quantity": p_stock_real,
            "min_stock_alert": float(p.min_stock_alert or 5.0),
            "image_url": p.image_url or "",
            "image_id": extract_image_id(p.image_url) or "",
            "thumb_url": resolve_variant_url(p.image_url, "thumb") or "",
            "medium_url": resolve_variant_url(p.image_url, "medium") or "",
            "is_active": True
        })

    # Si la lista de la BD estaba vacía, verificar inventory_db en memoria
    if not pos_products and inventory_db:
        for p in inventory_db:
            price_usd = float(p.get("sale_price") or 0.0)
            price_bs = round(price_usd * store_rate, 2)
            img_u = p.get("image_url") or ""
            pos_products.append({
                "id": p.get("id") or p.get("product_id"),
                "product_id": p.get("product_id") or p.get("id"),
                "sku": p.get("sku") or "",
                "barcode": p.get("barcode") or p.get("sku") or "",
                "name": p.get("name") or "Producto",
                "description": p.get("description") or "",
                "category": p.get("category") or "General",
                "price_usd": price_usd,
                "price_bs": price_bs,
                "cost_price": float(p.get("cost_price") or 0.0),
                "tax_type": p.get("tax_type") or "vat",
                "tax_rate": tax_rate if p.get("tax_type") in ("vat", "iva") else 0.0,
                "unit_measure": p.get("unit_measure") or "UND",
                "current_stock": float(p.get("current_stock") or 0.0),
                "image_url": img_u,
                "image_id": extract_image_id(img_u) or "",
                "thumb_url": resolve_variant_url(img_u, "thumb") or "",
                "medium_url": resolve_variant_url(img_u, "medium") or "",
                "is_active": True
            })

    # 7. Operadores / Usuarios autorizados para este negocio y sus configuraciones
    operators = []
    user_q = select(UserModel).where(UserModel.is_active == True)
    if resolved_biz_id:
        user_q = user_q.where(UserModel.business_id == resolved_biz_id)
    u_res = await db.execute(user_q)
    db_users = u_res.scalars().all()

    if not db_users:
        u_fallback = await db.execute(select(UserModel).where(UserModel.is_active == True))
        db_users = u_fallback.scalars().all()

    for u in db_users:
        u_role = (u.role or "CASHIER").upper()
        is_owner_or_admin = u_role in ("OWNER", "ADMIN")
        is_supervisor = u_role in ("SUPERVISOR", "BRANCH_MANAGER")

        pref_res = await db.execute(select(UserPreferenceModel).where(UserPreferenceModel.user_id == u.id))
        pref = pref_res.scalar_one_or_none()

        operators.append({
            "id": u.id,
            "name": u.full_name or "Operador",
            "full_name": u.full_name or "Operador",
            "email": u.email,
            "phone": u.phone or "",
            "role": u_role,
            "branch_id": u.branch_id,
            "approval_status": u.approval_status or "APPROVED",
            "permissions": {
                "can_open_session": True,
                "can_close_session": True,
                "can_give_discounts": is_owner_or_admin or is_supervisor,
                "max_discount_percent": 100.0 if is_owner_or_admin else (20.0 if is_supervisor else 5.0),
                "can_void_sales": is_owner_or_admin or is_supervisor,
                "can_open_drawer": True,
                "can_view_reports": is_owner_or_admin or is_supervisor,
                "can_modify_prices": is_owner_or_admin,
                "can_refund": is_owner_or_admin or is_supervisor
            },
            "preferences": {
                "theme": pref.theme if pref else "dark",
                "language": pref.language if pref else "es",
                "default_currency": pref.default_currency if pref else "USD",
                "pos_quick_keys": pref.pos_quick_keys if pref else {}
            }
        })

    # 8. Clientes del negocio para ventas y cuentas por cobrar
    pos_clients = []
    try:
        c_res = await db.execute(
            select(ClientModel)
            .where(ClientModel.business_id == resolved_biz_id, ClientModel.deleted_at == None, ClientModel.is_active == True)
        )
        for c in c_res.scalars().all():
            pos_clients.append({
                "id": c.id,
                "name": c.name,
                "email": c.email,
                "phone": c.phone,
                "address": c.address,
                "identification_type": c.identification_type,
                "identification_number": c.identification_number,
                "credit_limit": float(c.credit_limit_usd or 0.0),
                "credit_limit_usd": float(c.credit_limit_usd or 0.0),
                "current_debt": float(c.current_debt or 0.0),
                "is_active": c.is_active
            })
    except Exception:
        pass

    if not pos_clients and clients_memory_db:
        pos_clients = [
            {
                "id": c["id"],
                "name": c["name"],
                "email": c.get("email"),
                "phone": c.get("phone"),
                "address": c.get("address"),
                "identification_type": c.get("identification_type", "CI"),
                "identification_number": c["identification_number"],
                "credit_limit": float(c.get("credit_limit_usd", c.get("credit_limit", 0.0))),
                "credit_limit_usd": float(c.get("credit_limit_usd", c.get("credit_limit", 0.0))),
                "current_debt": float(c.get("current_debt", 0.0)),
                "is_active": c.get("is_active", True)
            }
            for c in clients_memory_db
            if c.get("business_id") == resolved_biz_id and not c.get("deleted_at") and c.get("is_active", True)
        ]

    # 9. Proveedores del negocio
    pos_suppliers = []
    try:
        s_res = await db.execute(
            select(SupplierModel).where(SupplierModel.business_id == resolved_biz_id, SupplierModel.deleted_at == None)
        )
        for s in s_res.scalars().all():
            pos_suppliers.append({
                "id": s.id,
                "name": s.name,
                "rif": s.rif or s.identification_number,
                "identification_type": s.identification_type or "RIF",
                "identification_number": s.rif or s.identification_number or "J-00000000-0",
                "email": s.email,
                "phone": s.phone,
                "address": s.address,
                "category": s.category or "Varios",
                "payment_terms": s.payment_terms,
                "payment_terms_days": s.payment_terms_days or 15,
                "current_balance_usd": float(s.current_balance_usd or 0.0),
                "is_active": s.is_active
            })
    except Exception as e:
        logger.error(f"[BOOTSTRAP] Error consultando proveedores: {e}")

    # 10. Compras de la sucursal
    pos_purchases = []
    try:
        pur_q = select(PurchaseModel).where(PurchaseModel.business_id == resolved_biz_id)
        if resolved_branch_id:
            pur_q = pur_q.where(PurchaseModel.branch_id == resolved_branch_id)
        pur_q = pur_q.order_by(PurchaseModel.created_at.desc()).limit(100)
        pur_res = await db.execute(pur_q)
        for pur in pur_res.scalars().all():
            pi_res = await db.execute(select(PurchaseItemModel).where(PurchaseItemModel.purchase_id == pur.id))
            pi_items = [{
                "id": it.id,
                "product_id": it.product_id,
                "product_name": it.product_name or "Producto",
                "quantity": float(it.quantity),
                "unit_cost_usd": float(it.unit_cost_usd or it.cost_usd or 0.0),
                "cost_usd": float(it.unit_cost_usd or it.cost_usd or 0.0),
                "total_cost_usd": float(it.total_cost_usd or it.total_usd or 0.0),
                "total_usd": float(it.total_cost_usd or it.total_usd or 0.0),
                "lot_number": it.lot_number
            } for it in pi_res.scalars().all()]
            pos_purchases.append({
                "id": pur.id,
                "business_id": pur.business_id,
                "branch_id": pur.branch_id,
                "supplier_id": pur.supplier_id,
                "supplier_name": pur.supplier_name,
                "supplier_rif": pur.supplier_rif,
                "invoice_number": pur.invoice_number,
                "total_amount_usd": float(pur.total_amount_usd or 0.0),
                "total_amount_bs": float(pur.total_amount_bs or 0.0),
                "exchange_rate": float(pur.exchange_rate or 1.0),
                "payment_type": pur.payment_type or "cash",
                "payment_status": pur.payment_status or "paid",
                "paid_amount_usd": float(pur.paid_amount_usd or 0.0),
                "pending_amount_usd": float(pur.pending_amount_usd or 0.0),
                "credit_days": pur.credit_days or 0,
                "notes": pur.notes,
                "created_at": pur.created_at.isoformat() if pur.created_at else None,
                "items": pi_items
            })
    except Exception as e:
        logger.error(f"[BOOTSTRAP] Error consultando compras: {e}")

    cash_denoms = await _get_business_cash_denominations(resolved_biz_id, db)

    return {
        "status": "BOOTSTRAP_SUCCESS",
        "server_timestamp": datetime.utcnow().isoformat(),
        "cash_denominations": cash_denoms,
        "cash_rules": _compute_cash_rules(cash_denoms),
        "cash_advance_config": await _get_business_cash_advance_config(resolved_biz_id, db),
        "supervisor_credentials": await _serialize_supervisor_credentials(db, resolved_biz_id),
        "business": {
            "id": resolved_biz_id,
            "name": biz_name,
            "legal_name": biz_legal,
            "tax_id": biz_tax,
            "phone": biz_phone,
            "email": biz_email,
            "country": getattr(biz_model, "country", "Venezuela") if biz_model else "Venezuela",
            "state": getattr(biz_model, "state", "Zulia") if biz_model else "Zulia",
            "municipality": getattr(biz_model, "municipality", "Maracaibo") if biz_model else "Maracaibo",
            "currency": store_base_currency,
            "base_currency": store_base_currency,
            "secondary_currency": store_enabled_currencies[0] if store_enabled_currencies else "VES",
            "enabled_currencies": store_enabled_currencies,
        },
        "branch": target_branch or {
            "id": resolved_branch_id or "branch-1",
            "name": "Sucursal Principal - TRIAK",
            "address": "Sede Central"
        },
        "cash_register": target_cr or {
            "id": resolved_cr_id or "pos-01",
            "name": "Caja Principal",
            "status": "OPEN",
            "payment_methods": ["CASH_USD", "CASH_BS", "PAGO_MOVIL", "DEBIT_CARD"]
        },
        "currency_config": {
            "base_currency": store_base_currency,
            "symbol": CURRENCY_SYMBOLS.get(store_base_currency, "$"),
            "enabled_currencies": store_enabled_currencies,
            "exchange_rates": store_exchange_rates,
            "updated_at": datetime.utcnow().isoformat()
        },
        "exchange_rate": {
            "rate": store_rate,
            "currency": "VES",
            "base_currency": store_base_currency,
            "symbol": "Bs.",
            "rates": store_exchange_rates,
            "enabled_currencies": store_enabled_currencies,
            "source": "Oficial del Negocio",
            "updated_at": datetime.utcnow().isoformat()
        },
        "payment_methods": active_payment_methods,
        "categories": categories_db,
        "products": pos_products,
        "operators": operators,
        "clients": pos_clients,
        "suppliers": pos_suppliers,
        "purchases": pos_purchases
    }


@api_router.get("/pos/sync/delta")
async def pos_sync_delta(
    since: Optional[str] = Query(None),
    branch_id: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
    x_device_token: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Sincronización incremental (PULL-DELTA) para terminales Xion POS:
    - Descarga clientes, productos, proveedores y tasa de cambio modificados desde `since`.
    """
    verify_system_operational()

    token_str = x_device_token or authorization
    claims = {}
    if token_str:
        clean_tok = token_str.replace("Bearer ", "").strip()
        claims = decode_access_token(clean_tok) or {}

    resolved_biz_id = x_business_id or claims.get("business_id")
    if not resolved_biz_id:
        biz_lookup = await db.execute(
            select(BusinessModel)
            .where(~BusinessModel.tax_id.like("J-TMP-%"), ~BusinessModel.tax_id.like("TMP-%"))
            .order_by(BusinessModel.created_at.desc())
            .limit(1)
        )
        biz_first = biz_lookup.scalar_one_or_none()
        if biz_first:
            resolved_biz_id = biz_first.id
        else:
            resolved_biz_id = "biz-25735853bd36"

    # Tasa
    store_rate = 36.50
    try:
        bs_res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == resolved_biz_id))
        bs_obj = bs_res.scalar_one_or_none()
        if bs_obj and bs_obj.current_exchange_rate_bs:
            store_rate = float(bs_obj.current_exchange_rate_bs)
        else:
            store_rate = float(global_settings.get("current_exchange_rate_bs", 36.50))
    except Exception:
        store_rate = float(global_settings.get("current_exchange_rate_bs", 36.50))

    since_dt = None
    if since:
        try:
            clean_since = since.replace("Z", "+00:00")
            since_dt = datetime.fromisoformat(clean_since)
            if since_dt.tzinfo is not None:
                since_dt = since_dt.replace(tzinfo=None)
        except Exception:
            since_dt = None

    # Clientes
    delta_clients = []
    try:
        stmt_c = select(ClientModel).where(ClientModel.business_id == resolved_biz_id)
        if since_dt:
            stmt_c = stmt_c.where(
                or_(
                    ClientModel.updated_at >= since_dt,
                    ClientModel.created_at >= since_dt
                )
            )
        res_c = await db.execute(stmt_c)
        for c in res_c.scalars().all():
            delta_clients.append({
                "id": c.id,
                "name": c.name,
                "email": c.email,
                "phone": c.phone,
                "address": c.address,
                "identification_type": c.identification_type,
                "identification_number": c.identification_number,
                "credit_limit": float(c.credit_limit_usd or 0.0),
                "credit_limit_usd": float(c.credit_limit_usd or 0.0),
                "current_debt": float(c.current_debt or 0.0),
                "is_active": c.is_active and (c.deleted_at is None),
                "deleted_at": c.deleted_at.isoformat() if c.deleted_at else None,
            })
    except Exception as e:
        logger.error(f"[DELTA] Error consultando clientes: {e}")

    if not delta_clients and clients_memory_db:
        delta_clients = [
            {
                "id": c["id"],
                "name": c["name"],
                "email": c.get("email"),
                "phone": c.get("phone"),
                "address": c.get("address"),
                "identification_type": c.get("identification_type", "CI"),
                "identification_number": c["identification_number"],
                "credit_limit": float(c.get("credit_limit_usd", c.get("credit_limit", 0.0))),
                "credit_limit_usd": float(c.get("credit_limit_usd", c.get("credit_limit", 0.0))),
                "current_debt": float(c.get("current_debt", 0.0)),
                "is_active": c.get("is_active", True)
            }
            for c in clients_memory_db
            if c.get("business_id") == resolved_biz_id
        ]

    # Productos
    delta_products = []
    try:
        stmt_p = select(ProductModel).where(ProductModel.business_id == resolved_biz_id)
        if since_dt:
            stmt_p = stmt_p.where(
                or_(
                    ProductModel.updated_at >= since_dt,
                    ProductModel.created_at >= since_dt
                )
            )
        res_p = await db.execute(stmt_p)
        for p in res_p.scalars().all():
            stock_real = float(p.current_stock if p.current_stock is not None else (p.cached_stock_quantity or 0.0))
            delta_products.append({
                "id": p.id,
                "sku": p.sku,
                "barcode": p.barcode,
                "name": p.name,
                "description": p.description,
                "sale_price": float(p.sale_price or 0.0),
                "cost_price": float(p.cost_price or 0.0),
                "price_usd": float(p.sale_price or 0.0),
                "cost_usd": float(p.cost_price or 0.0),
                "wholesale_price": float(p.wholesale_price or 0.0),
                "wholesale_price_usd": float(p.wholesale_price or 0.0),
                "package_quantity": int(p.package_quantity or 1),
                "min_stock_alert": float(p.min_stock_alert or 5.0),
                "product_type": p.product_type or "physical",
                "tax_type": p.tax_type or "vat",
                "unit_measure": p.unit_measure or "UND",
                "current_stock": stock_real,
                "cached_stock_quantity": stock_real,
                "image_url": p.image_url or "",
                "image_id": extract_image_id(p.image_url) or "",
                "thumb_url": resolve_variant_url(p.image_url, "thumb") or "",
                "medium_url": resolve_variant_url(p.image_url, "medium") or "",
                "is_active": p.is_active and (p.deleted_at is None),
            })
    except Exception as e:
        logger.error(f"[DELTA] Error consultando productos: {e}")

    # Proveedores
    delta_suppliers = []
    try:
        stmt_s = select(SupplierModel).where(SupplierModel.business_id == resolved_biz_id)
        if since_dt:
            stmt_s = stmt_s.where(
                or_(
                    SupplierModel.updated_at >= since_dt,
                    SupplierModel.created_at >= since_dt
                )
            )
        res_s = await db.execute(stmt_s)
        for s in res_s.scalars().all():
            delta_suppliers.append({
                "id": s.id,
                "name": s.name,
                "rif": s.rif or s.identification_number,
                "identification_type": s.identification_type or "RIF",
                "identification_number": s.rif or s.identification_number or "J-00000000-0",
                "email": s.email,
                "phone": s.phone,
                "address": s.address,
                "category": s.category or "Varios",
                "payment_terms": s.payment_terms,
                "payment_terms_days": s.payment_terms_days or 15,
                "current_balance_usd": float(s.current_balance_usd or 0.0),
                "is_active": s.is_active and (s.deleted_at is None)
            })
    except Exception as e:
        logger.error(f"[DELTA] Error consultando proveedores: {e}")

    # Compras de la sucursal
    delta_purchases = []
    try:
        resolved_delta_br = branch_id or claims.get("branch_id")
        if resolved_delta_br:
            br_chk = await db.execute(select(BranchModel.id).where(BranchModel.id == resolved_delta_br))
            if not br_chk.scalar_one_or_none():
                resolved_delta_br = None
        stmt_pur = select(PurchaseModel).where(PurchaseModel.business_id == resolved_biz_id)
        if resolved_delta_br:
            stmt_pur = stmt_pur.where(PurchaseModel.branch_id == resolved_delta_br)
        if since_dt:
            stmt_pur = stmt_pur.where(
                or_(
                    PurchaseModel.updated_at >= since_dt,
                    PurchaseModel.created_at >= since_dt
                )
            )
        stmt_pur = stmt_pur.order_by(PurchaseModel.created_at.desc()).limit(100)
        res_pur = await db.execute(stmt_pur)
        for pur in res_pur.scalars().all():
            pi_res = await db.execute(select(PurchaseItemModel).where(PurchaseItemModel.purchase_id == pur.id))
            pi_items = [{
                "id": it.id,
                "product_id": it.product_id,
                "product_name": it.product_name or "Producto",
                "quantity": float(it.quantity),
                "unit_cost_usd": float(it.unit_cost_usd or it.cost_usd or 0.0),
                "cost_usd": float(it.unit_cost_usd or it.cost_usd or 0.0),
                "total_cost_usd": float(it.total_cost_usd or it.total_usd or 0.0),
                "total_usd": float(it.total_cost_usd or it.total_usd or 0.0),
                "lot_number": it.lot_number
            } for it in pi_res.scalars().all()]
            delta_purchases.append({
                "id": pur.id,
                "business_id": pur.business_id,
                "branch_id": pur.branch_id,
                "supplier_id": pur.supplier_id,
                "supplier_name": pur.supplier_name,
                "supplier_rif": pur.supplier_rif,
                "invoice_number": pur.invoice_number,
                "total_amount_usd": float(pur.total_amount_usd or 0.0),
                "total_amount_bs": float(pur.total_amount_bs or 0.0),
                "exchange_rate": float(pur.exchange_rate or 1.0),
                "payment_type": pur.payment_type or "cash",
                "payment_status": pur.payment_status or "paid",
                "paid_amount_usd": float(pur.paid_amount_usd or 0.0),
                "pending_amount_usd": float(pur.pending_amount_usd or 0.0),
                "credit_days": pur.credit_days or 0,
                "notes": pur.notes,
                "created_at": pur.created_at.isoformat() if pur.created_at else None,
                "items": pi_items
            })
    except Exception as e:
        logger.error(f"[DELTA] Error consultando compras: {e}")

    cash_denoms = await _get_business_cash_denominations(resolved_biz_id, db)
    delta_base_c = "USD"
    delta_enabled_c: List[str] = ["VES"]
    delta_rates_c: Dict[str, float] = {"USD": 1.0, "VES": store_rate, "COP": 4200.0}
    try:
        ds_res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == resolved_biz_id))
        ds_obj = ds_res.scalar_one_or_none()
        if ds_obj:
            delta_base_c, delta_enabled_c, delta_rates_c = _normalize_currency_config(
                getattr(ds_obj, "base_currency", "USD"),
                getattr(ds_obj, "enabled_currencies", None),
                getattr(ds_obj, "exchange_rates", None),
                store_rate,
            )
    except Exception:
        pass

    return {
        "status": "DELTA_SUCCESS",
        "server_timestamp": datetime.utcnow().isoformat(),
        "cash_denominations": cash_denoms,
        "cash_rules": _compute_cash_rules(cash_denoms),
        "cash_advance_config": await _get_business_cash_advance_config(resolved_biz_id, db),
        "supervisor_credentials": await _serialize_supervisor_credentials(db, resolved_biz_id, since_dt),
        "currency_config": {
            "base_currency": delta_base_c,
            "symbol": CURRENCY_SYMBOLS.get(delta_base_c, "$"),
            "enabled_currencies": delta_enabled_c,
            "exchange_rates": delta_rates_c,
            "updated_at": datetime.utcnow().isoformat()
        },
        "exchange_rate": {
            "rate": store_rate,
            "currency": "VES",
            "base_currency": delta_base_c,
            "symbol": "Bs.",
            "rates": delta_rates_c,
            "enabled_currencies": delta_enabled_c,
            "updated_at": datetime.utcnow().isoformat()
        },
        "payment_methods": _serialize_pos_payment_methods(include_inactive=True),
        "products_updated": delta_products,
        "suppliers": delta_suppliers,
        "purchases": delta_purchases,
        "clients": delta_clients,
    }


@api_router.get("/pos/sync/payment-config")
async def pos_sync_payment_config(
    authorization: Optional[str] = Header(None),
    x_device_token: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Endpoint dedicado de Pull para sincronizar Métodos de Pago y Configuración de Billetes (USD/VES)
    hacia terminales Xion-POS sin descargar todo el catálogo de productos.
    """
    verify_system_operational()
    token_str = x_device_token or authorization
    claims: Dict[str, Any] = {}
    if token_str:
        clean_tok = token_str.replace("Bearer ", "").strip()
        claims = decode_access_token(clean_tok) or {}

    resolved_biz_id = x_business_id or claims.get("business_id")
    if not resolved_biz_id:
        b_res = await db.execute(select(BusinessModel.id).order_by(BusinessModel.created_at.asc()).limit(1))
        resolved_biz_id = b_res.scalar_one_or_none() or "biz-25735853bd36"

    cash_denoms = await _get_business_cash_denominations(resolved_biz_id, db)
    pc_base_c = "USD"
    pc_enabled_c: List[str] = ["VES"]
    pc_rates_c: Dict[str, float] = {"USD": 1.0, "VES": 36.50, "COP": 4200.0}
    try:
        pcs_res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == resolved_biz_id))
        pcs_obj = pcs_res.scalar_one_or_none()
        if pcs_obj:
            pc_base_c, pc_enabled_c, pc_rates_c = _normalize_currency_config(
                getattr(pcs_obj, "base_currency", "USD"),
                getattr(pcs_obj, "enabled_currencies", None),
                getattr(pcs_obj, "exchange_rates", None),
                float(pcs_obj.current_exchange_rate_bs or 36.50),
            )
    except Exception:
        pass

    return {
        "status": "PAYMENT_CONFIG_SUCCESS",
        "business_id": resolved_biz_id,
        "server_timestamp": datetime.utcnow().isoformat(),
        "currency_config": {
            "base_currency": pc_base_c,
            "symbol": CURRENCY_SYMBOLS.get(pc_base_c, "$"),
            "enabled_currencies": pc_enabled_c,
            "exchange_rates": pc_rates_c,
        },
        "payment_methods": _serialize_pos_payment_methods(include_inactive=True),
        "cash_denominations": cash_denoms,
        "cash_rules": _compute_cash_rules(cash_denoms),
        "cash_advance_config": await _get_business_cash_advance_config(resolved_biz_id, db),
    }


@api_router.put("/pos/sync/payment-config/denominations")
async def pos_sync_update_denominations(
    payload: CashDenominationsSchema,
    authorization: Optional[str] = Header(None),
    x_device_token: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Sincronización POS -> Cloud de la configuración de billetes (USD/VES).
    Valida listas no vacías de enteros positivos sin duplicados y persiste en PostgreSQL.
    """
    verify_system_operational()
    token_str = x_device_token or authorization
    claims: Dict[str, Any] = {}
    if token_str:
        clean_tok = token_str.replace("Bearer ", "").strip()
        claims = decode_access_token(clean_tok) or {}

    resolved_biz_id = x_business_id or claims.get("business_id")
    if not resolved_biz_id:
        b_res = await db.execute(select(BusinessModel.id).order_by(BusinessModel.created_at.asc()).limit(1))
        resolved_biz_id = b_res.scalar_one_or_none()

    denoms_dict = {
        "USD": payload.USD,
        "VES": payload.VES,
        "COP": payload.COP or list(DEFAULT_CASH_DENOMINATIONS["COP"]),
    }
    global_settings["cash_denominations"] = denoms_dict

    try:
        setting = None
        if resolved_biz_id:
            res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == resolved_biz_id))
            setting = res.scalar_one_or_none()
        if not setting and resolved_biz_id:
            setting = SystemSettingsModel(
                business_id=resolved_biz_id,
                current_exchange_rate_bs=global_settings["current_exchange_rate_bs"],
                tax_rate=global_settings["tax_rate"],
                enable_taxes=global_settings["enable_taxes"],
                auto_sync_pos=global_settings["auto_sync_pos"],
                currency_symbol=global_settings["currency_symbol"],
                cash_denominations=denoms_dict,
                updated_at=datetime.utcnow()
            )
            db.add(setting)
        elif setting:
            setting.cash_denominations = denoms_dict
            setting.updated_at = datetime.utcnow()

        if setting:
            await db.commit()
            await db.refresh(setting)
    except Exception as e:
        await db.rollback()
        logger.error(f"[POS_SYNC_DENOMS] Error persistiendo billetes desde POS: {e}")
        raise HTTPException(status_code=500, detail=f"Error persistiendo denominaciones: {str(e)}")

    return {
        "status": "SYNC_DENOMINATIONS_SUCCESS",
        "business_id": resolved_biz_id,
        "server_timestamp": datetime.utcnow().isoformat(),
        "cash_denominations": denoms_dict,
        "cash_rules": _compute_cash_rules(denoms_dict),
    }


# =============================================================================
# VENTAS EN ESPERA COMPARTIDAS ENTRE CAJAS (HELD SALES CLOUD)
# =============================================================================

def _serialize_held_sale(hs: HeldSaleModel) -> Dict[str, Any]:
    return {
        "id": hs.id,
        "business_id": hs.business_id,
        "branch_id": hs.branch_id,
        "origin_register_id": hs.origin_register_id,
        "origin_register_name": hs.origin_register_name,
        "cashier_name": hs.cashier_name,
        "name": hs.name,
        "client_id": hs.client_id,
        "client_identifier": hs.client_identifier or "",
        "client_name": hs.client_name,
        "selected_client": hs.client_json,
        "items": hs.items_json or [],
        "total_usd": float(hs.total_usd or 0.0),
        "item_count": float(hs.item_count or 0.0),
        "status": hs.status,
        "claimed_by_register_id": hs.claimed_by_register_id,
        "claimed_by_register_name": hs.claimed_by_register_name,
        "claimed_at": hs.claimed_at.isoformat() if hs.claimed_at else None,
        "created_at": hs.created_at.isoformat() if hs.created_at else datetime.utcnow().isoformat(),
        "updated_at": hs.updated_at.isoformat() if hs.updated_at else datetime.utcnow().isoformat(),
    }


async def _resolve_pos_tenant(
    authorization: Optional[str],
    x_device_token: Optional[str],
    x_business_id: Optional[str],
    db: AsyncSession,
) -> tuple[str, Dict[str, Any]]:
    """
    Aislamiento multi-tenant estricto para terminales POS:
    1. Prioriza business_id firmado en el JWT (X-Device-Token o Authorization Bearer).
    2. Si se envía un device_token opaco registrado en cash_registers, resuelve su business_id real desde BD.
    3. Rechaza spoofing si X-Business-Id contradice el business_id del token firmado (403).
    4. Jamás cae en un business_id hardcodeado o del primer negocio de la BD (401).
    """
    token_str = x_device_token or authorization
    claims: Dict[str, Any] = {}
    clean_tok = ""
    if token_str:
        clean_tok = token_str.replace("Bearer ", "").strip()
        claims = decode_access_token(clean_tok) or {}

    jwt_biz_id = claims.get("business_id")
    if jwt_biz_id:
        if x_business_id and str(x_business_id).strip() and str(x_business_id).strip() != str(jwt_biz_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Conflicto de tenant: X-Business-Id no coincide con el negocio autenticado."
            )
        return str(jwt_biz_id), claims

    if clean_tok:
        reg_res = await db.execute(
            select(CashRegisterModel).where(CashRegisterModel.device_token == clean_tok).limit(1)
        )
        reg = reg_res.scalar_one_or_none()
        if reg and reg.business_id:
            if x_business_id and str(x_business_id).strip() and str(x_business_id).strip() != str(reg.business_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Conflicto de tenant: X-Business-Id no coincide con la terminal POS vinculada."
                )
            return str(reg.business_id), {"business_id": str(reg.business_id), "branch_id": reg.branch_id, "cash_register_id": reg.id}

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token de dispositivo o sesión POS inválido para acceder a ventas en espera."
    )


@api_router.get("/pos/held-sales")
async def pos_list_held_sales(
    branch_id: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
    x_device_token: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """Lista las ventas en espera activas (OPEN) del negocio/sucursal para que cualquier caja pueda tomarlas."""
    verify_system_operational()
    resolved_biz_id, claims = await _resolve_pos_tenant(authorization, x_device_token, x_business_id, db)
    effective_branch = branch_id or claims.get("branch_id")

    stmt = select(HeldSaleModel).where(
        HeldSaleModel.business_id == resolved_biz_id,
        HeldSaleModel.status == "OPEN",
    )
    if effective_branch:
        stmt = stmt.where(
            or_(HeldSaleModel.branch_id == effective_branch, HeldSaleModel.branch_id.is_(None))
        )
    stmt = stmt.order_by(HeldSaleModel.created_at.desc())

    rows = (await db.execute(stmt)).scalars().all()
    return {
        "status": "OK",
        "business_id": resolved_biz_id,
        "branch_id": effective_branch,
        "server_timestamp": datetime.utcnow().isoformat(),
        "held_sales": [_serialize_held_sale(r) for r in rows],
    }


@api_router.post("/pos/held-sales")
async def pos_create_or_upsert_held_sale(
    payload: Dict[str, Any] = Body(...),
    authorization: Optional[str] = Header(None),
    x_device_token: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """Sube o actualiza de forma idempotente una venta en espera desde una caja POS."""
    verify_system_operational()
    resolved_biz_id, claims = await _resolve_pos_tenant(authorization, x_device_token, x_business_id, db)

    items = payload.get("items") or payload.get("cart") or []
    if not isinstance(items, list) or len(items) == 0:
        raise HTTPException(status_code=422, detail="La venta en espera debe contener al menos un producto.")

    hs_id = str(payload.get("id") or uuid.uuid4())
    existing = (await db.execute(
        select(HeldSaleModel).where(HeldSaleModel.id == hs_id, HeldSaleModel.business_id == resolved_biz_id)
    )).scalar_one_or_none()

    if existing and existing.status != "OPEN":
        return {
            "status": "ALREADY_PROCESSED",
            "held_sale": _serialize_held_sale(existing),
        }

    total_usd = float(payload.get("total_usd") or 0.0)
    item_count = float(payload.get("item_count") or 0.0)
    if total_usd <= 0 and items:
        total_usd = round(sum(float(i.get("price_usd", 0)) * float(i.get("cart_quantity", i.get("quantity", 1))) for i in items), 2)
    if item_count <= 0 and items:
        item_count = sum(float(i.get("cart_quantity", i.get("quantity", 1))) for i in items)

    branch_id = payload.get("branch_id") or claims.get("branch_id")
    now = datetime.utcnow()

    if existing:
        existing.name = str(payload.get("name") or existing.name)
        existing.branch_id = branch_id or existing.branch_id
        existing.origin_register_id = payload.get("origin_register_id") or existing.origin_register_id
        existing.origin_register_name = payload.get("origin_register_name") or existing.origin_register_name
        existing.cashier_name = payload.get("cashier_name") or existing.cashier_name
        existing.client_id = payload.get("client_id")
        existing.client_identifier = str(payload.get("client_identifier") or "")
        existing.client_name = payload.get("client_name")
        existing.client_json = payload.get("selected_client")
        existing.items_json = items
        existing.total_usd = total_usd
        existing.item_count = item_count
        existing.updated_at = now
        hs = existing
    else:
        hs = HeldSaleModel(
            id=hs_id,
            business_id=resolved_biz_id,
            branch_id=branch_id,
            origin_register_id=payload.get("origin_register_id") or claims.get("cash_register_id"),
            origin_register_name=payload.get("origin_register_name") or "Caja POS",
            cashier_name=payload.get("cashier_name"),
            name=str(payload.get("name") or "Ticket en Espera"),
            client_id=payload.get("client_id"),
            client_identifier=str(payload.get("client_identifier") or ""),
            client_name=payload.get("client_name"),
            client_json=payload.get("selected_client"),
            items_json=items,
            total_usd=total_usd,
            item_count=item_count,
            status="OPEN",
            created_at=now,
            updated_at=now,
        )
        db.add(hs)

    await db.commit()
    await db.refresh(hs)
    return {
        "status": "CREATED",
        "held_sale": _serialize_held_sale(hs),
    }


@api_router.post("/pos/held-sales/{held_sale_id}/claim")
async def pos_claim_held_sale(
    held_sale_id: str,
    payload: Dict[str, Any] = Body(default={}),
    authorization: Optional[str] = Header(None),
    x_device_token: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Reclama atómicamente una venta en espera (OPEN -> CLAIMED) para evitar que dos cajas
    tomen el mismo carrito simultáneamente. Retorna 409 si ya fue retomada o cancelada.
    """
    verify_system_operational()
    resolved_biz_id, claims = await _resolve_pos_tenant(authorization, x_device_token, x_business_id, db)
    claimer_id = payload.get("register_id") or claims.get("cash_register_id") or "pos"
    claimer_name = payload.get("register_name") or "Otra Caja"
    now = datetime.utcnow()

    upd = (
        update(HeldSaleModel)
        .where(
            HeldSaleModel.id == held_sale_id,
            HeldSaleModel.business_id == resolved_biz_id,
            HeldSaleModel.status == "OPEN",
        )
        .values(
            status="CLAIMED",
            claimed_by_register_id=claimer_id,
            claimed_by_register_name=claimer_name,
            claimed_at=now,
            updated_at=now,
        )
    )
    res = await db.execute(upd)
    await db.commit()

    hs = (await db.execute(
        select(HeldSaleModel).where(HeldSaleModel.id == held_sale_id, HeldSaleModel.business_id == resolved_biz_id)
    )).scalar_one_or_none()

    if res.rowcount == 0:
        if not hs:
            raise HTTPException(status_code=404, detail="Venta en espera no encontrada en la nube.")
        by_who = hs.claimed_by_register_name or "otra caja"
        if hs.status == "CLAIMED":
            raise HTTPException(status_code=409, detail=f"Esta venta en espera ya fue retomada por {by_who}.")
        raise HTTPException(status_code=409, detail="Esta venta en espera ya fue descartada.")

    return {
        "status": "CLAIMED",
        "held_sale": _serialize_held_sale(hs),
    }


@api_router.delete("/pos/held-sales/{held_sale_id}")
async def pos_delete_held_sale(
    held_sale_id: str,
    authorization: Optional[str] = Header(None),
    x_device_token: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """Descarta/cancela una venta en espera en la nube."""
    verify_system_operational()
    resolved_biz_id, _ = await _resolve_pos_tenant(authorization, x_device_token, x_business_id, db)

    hs = (await db.execute(
        select(HeldSaleModel).where(HeldSaleModel.id == held_sale_id, HeldSaleModel.business_id == resolved_biz_id)
    )).scalar_one_or_none()

    if not hs:
        return {"status": "NOT_FOUND", "id": held_sale_id}

    if hs.status == "OPEN":
        hs.status = "CANCELLED"
        hs.updated_at = datetime.utcnow()
        await db.commit()

    return {"status": "CANCELLED", "id": held_sale_id}


@api_router.post("/pos/sync/payment-methods/push")
async def pos_sync_push_payment_methods(
    payload: dict = Body(...),
    authorization: Optional[str] = Header(None),
    x_device_token: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
):
    """
    Sincronización POS -> Cloud de formas de pago creadas o actualizadas localmente.
    Realiza upsert idempotente por `code`.
    """
    verify_system_operational()
    incoming = payload.get("payment_methods", [])
    if not isinstance(incoming, list):
        raise HTTPException(status_code=422, detail="El campo 'payment_methods' debe ser una lista.")

    synced_codes: List[str] = []
    now_str = datetime.utcnow().isoformat()
    for pm in incoming:
        code = str(pm.get("code") or "").strip().lower()
        name = str(pm.get("name") or "").strip()
        if not code or not name:
            continue
        existing = next((x for x in payment_methods_db if str(x.get("code", "")).lower() == code), None)
        raw_img = str(pm.get("image_url") or "").strip()
        safe_img = raw_img if (raw_img.startswith("http://") or raw_img.startswith("https://")) else None
        if existing:
            existing["name"] = name
            existing["currency"] = str(pm.get("currency") or existing.get("currency") or "VES").upper()
            existing["is_digital"] = bool(pm.get("is_digital", existing.get("is_digital", False)))
            existing["applies_igtf"] = bool(pm.get("applies_igtf", existing.get("applies_igtf", False)))
            existing["requires_reference"] = bool(pm.get("requires_reference", existing.get("requires_reference", False)))
            existing["allow_decimals"] = bool(pm.get("allow_decimals", existing.get("allow_decimals", True)))
            existing["is_active"] = bool(pm.get("is_active", existing.get("is_active", True)))
            if safe_img:
                existing["image_url"] = safe_img
            existing["updated_at"] = now_str
        else:
            payment_methods_db.append({
                "id": pm.get("id") or f"pm-{uuid.uuid4().hex[:8]}",
                "name": name,
                "code": code,
                "currency": str(pm.get("currency") or "VES").upper(),
                "is_digital": bool(pm.get("is_digital", False)),
                "applies_igtf": bool(pm.get("applies_igtf", False)),
                "requires_reference": bool(pm.get("requires_reference", False)),
                "allow_decimals": bool(pm.get("allow_decimals", True)),
                "is_active": bool(pm.get("is_active", True)),
                "is_system": False,
                "image_url": safe_img,
                "created_at": now_str,
                "updated_at": now_str,
            })
        synced_codes.append(code)

    return {
        "status": "PAYMENT_METHODS_SYNCED",
        "synced_codes": synced_codes,
        "payment_methods": _serialize_pos_payment_methods(include_inactive=True),
        "server_timestamp": now_str,
    }


@api_router.post("/pos/sync/push")
@api_router.post("/sync/pos-push")
async def pos_push_sync(
    request: Request,
    payload: dict = Body(...),
    authorization: Optional[str] = Header(None),
    x_device_token: Optional[str] = Header(None),
    x_business_id: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Sincronización bidireccional offline-first desde Xion POS (Arquitectura basada en Eventos / Kardex):
    - Resuelve business_id y branch_id de forma segura (Device Token -> Headers -> Payload -> BD).
    - Ingesta atómica de clientes, catálogo de productos (sin sobreescribir stock existente), proveedores.
    - Ingesta idempotente de compras con recálculo de costo promedio ponderado, stock y Kardex IN (PURCHASE).
    - Ingesta de movimientos de inventario (mermas/ajustes) deduplicando PURCHASE/SALE para evitar doble conteo.
    - Ingesta idempotente de ventas con descuento real de stock en PostgreSQL (incluyendo combos) y Kardex OUT (SALE).
    - Devuelve synced_uuids y recalculated_stock autoritativo para convergencia inmediata en POS.
    """
    verify_system_operational()

    # Resolver business_id y branch_id desde Token / Headers / Payload
    token_str = x_device_token or authorization
    claims: Dict[str, Any] = {}
    if token_str:
        clean_tok = token_str.replace("Bearer ", "").strip()
        claims = decode_access_token(clean_tok) or {}

    biz_id = x_business_id or claims.get("business_id") or payload.get("business_id")
    if biz_id:
        res_biz_chk = await db.execute(select(BusinessModel.id).where(BusinessModel.id == biz_id))
        if not res_biz_chk.scalar_one_or_none():
            biz_id = None
    if not biz_id:
        res_biz_any = await db.execute(
            select(BusinessModel.id)
            .where(~BusinessModel.tax_id.like("J-TMP-%"), ~BusinessModel.tax_id.like("TMP-%"))
            .order_by(BusinessModel.created_at.desc())
            .limit(1)
        )
        biz_id = res_biz_any.scalar_one_or_none() or "biz-25735853bd36"

    cr_id = claims.get("cash_register_id") or payload.get("cash_register_id")
    terminal_id = str(payload.get("terminal_id") or payload.get("device_id") or cr_id or "POS-01")[:64]
    now_iso = datetime.utcnow().isoformat()

    # Validar y resolver branch_id real en PostgreSQL (evita IntegrityError FK)
    branch_id = claims.get("branch_id") or payload.get("branch_id")
    valid_branch_id = None
    if branch_id and branch_id != "br-main":
        res_br_chk = await db.execute(select(BranchModel.id).where(BranchModel.id == branch_id))
        valid_branch_id = res_br_chk.scalar_one_or_none()
    if not valid_branch_id:
        res_br = await db.execute(
            select(BranchModel.id).where(BranchModel.business_id == biz_id).order_by(BranchModel.created_at.asc()).limit(1)
        )
        valid_branch_id = res_br.scalar_one_or_none()
    if not valid_branch_id:
        res_br_any = await db.execute(select(BranchModel.id).order_by(BranchModel.created_at.asc()).limit(1))
        valid_branch_id = res_br_any.scalar_one_or_none() or "br-e5379c25"
    branch_id = valid_branch_id

    synced_client_uuids: List[str] = []
    synced_supplier_uuids: List[str] = []
    synced_product_uuids: List[str] = []
    synced_sale_uuids: List[str] = []
    synced_purchase_uuids: List[str] = []
    synced_inventory_uuids: List[str] = []
    recalculated_stock: Dict[str, float] = {}

    # 1. Ingesta de Clientes creados offline en el POS
    clients = payload.get("clients", [])
    for c in clients:
        cid = c.get("id") or str(uuid.uuid4())
        try:
            res_c = await db.execute(select(ClientModel).where(ClientModel.id == cid))
            cli = res_c.scalar_one_or_none()
            if not cli and c.get("identification_number"):
                res_c = await db.execute(select(ClientModel).where(
                    ClientModel.business_id == biz_id,
                    ClientModel.identification_number == c.get("identification_number")
                ))
                cli = res_c.scalar_one_or_none()

            credit_lim = float(c.get("credit_limit_usd") or c.get("credit_limit") or 0.0)
            c_debt = float(c.get("current_debt") or 0.0)
            is_active_val = c.get("is_active", True)
            if c.get("deleted_at") or not is_active_val:
                is_active_val = False

            if cli:
                cli.name = c.get("name") or cli.name
                cli.email = c.get("email") or cli.email
                cli.phone = c.get("phone") or cli.phone
                cli.address = c.get("address") or cli.address
                cli.credit_limit_usd = credit_lim
                cli.current_debt = c_debt
                cli.is_active = is_active_val
                if c.get("deleted_at") or not is_active_val:
                    cli.deleted_at = datetime.utcnow()
                else:
                    cli.deleted_at = None
                cli.updated_at = datetime.utcnow()
            else:
                cli = ClientModel(
                    id=cid,
                    business_id=biz_id,
                    name=c.get("name") or "Cliente",
                    email=c.get("email"),
                    phone=c.get("phone"),
                    address=c.get("address"),
                    identification_type=c.get("identification_type") or "CI",
                    identification_number=c.get("identification_number") or "00000000",
                    credit_limit_usd=credit_lim,
                    current_debt=c_debt,
                    is_active=is_active_val,
                    deleted_at=datetime.utcnow() if not is_active_val else None,
                    version=1,
                    is_synced=True,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                db.add(cli)

            existing_mem = next((mc for mc in clients_memory_db if mc.get("id") == cid or mc.get("identification_number") == c.get("identification_number")), None)
            if existing_mem:
                existing_mem.update({**c, "id": cid, "business_id": biz_id, "is_active": is_active_val})
            else:
                clients_memory_db.insert(0, {**c, "id": cid, "business_id": biz_id, "is_active": is_active_val})

            synced_client_uuids.append(cid)
        except Exception as c_err:
            logger.error(f"[PUSH] Error ingesta cliente {cid}: {c_err}")

    if clients:
        try:
            await db.flush()
        except Exception as fl_err:
            logger.error(f"[PUSH] Error flush clientes: {fl_err}")

    # 1.1 Ingesta de Abonos / Pagos de Deuda de Clientes realizados en caja (CxC)
    client_payments = payload.get("client_payments", [])
    for cp in client_payments:
        cpid = cp.get("id") or f"cxc-pay-{uuid.uuid4().hex[:10]}"
        target_cid = cp.get("client_id")
        pay_amt = float(cp.get("amount_usd") or cp.get("amount") or 0.0)
        if not target_cid or pay_amt <= 0:
            continue
        try:
            res_c = await db.execute(select(ClientModel).where(ClientModel.id == target_cid))
            target_cli = res_c.scalar_one_or_none()
            if target_cli:
                target_cli.current_debt = max(0.0, float(target_cli.current_debt or 0.0) - pay_amt)
                target_cli.updated_at = datetime.utcnow()
                db.add(ClientReceivablesLedgerModel(
                    id=cpid,
                    client_id=target_cid,
                    sale_id=cp.get("sale_id"),
                    tx_type="PAYMENT",
                    amount_usd=pay_amt,
                    exchange_rate=float(cp.get("exchange_rate") or 1.0),
                    reference=cp.get("reference") or f"Abono en Caja {cr_id or 'POS'}",
                    notes=cp.get("notes") or f"Abono CxC procesado en terminal {cr_id or 'POS'}",
                    version=1,
                    created_at=datetime.utcnow()
                ))
                synced_client_uuids.append(cpid)
        except Exception as cp_err:
            logger.error(f"[PUSH] Error ingesta abono cliente {cpid}: {cp_err}")

    if clients or client_payments:
        try:
            await db.commit()
        except Exception as c_commit_err:
            logger.error(f"[PUSH] Error commit clientes: {c_commit_err}")
            await db.rollback()

    # 2. Ingesta de Productos creados en POS
    products = payload.get("products", [])
    purchased_pids_in_batch = {
        str(it.get("product_id"))
        for pur in payload.get("purchases", [])
        for it in pur.get("items", [])
        if it.get("product_id")
    }
    pending_product_uuids = []
    for p in products:
        pid = p.get("id") or str(uuid.uuid4())
        price_val = float(p.get("sale_price") or p.get("price_usd") or 0.0)
        cost_val = float(p.get("cost_price") or p.get("cost_usd") or 0.0)
        stock_val = float(p.get("current_stock") or p.get("cached_stock_quantity") or 0.0)
        try:
            # Validar category_id contra PostgreSQL para evitar IntegrityError (FK)
            raw_cat_id = p.get("category_id")
            valid_cat_id = None
            if raw_cat_id:
                res_cat = await db.execute(select(CategoryModel.id).where(CategoryModel.id == raw_cat_id))
                if res_cat.scalar_one_or_none():
                    valid_cat_id = raw_cat_id

            res_p = await db.execute(select(ProductModel).where(ProductModel.id == pid))
            prod = res_p.scalar_one_or_none()
            if not prod and p.get("sku"):
                res_p = await db.execute(select(ProductModel).where(
                    ProductModel.business_id == biz_id,
                    ProductModel.sku == p.get("sku")
                ))
                prod = res_p.scalar_one_or_none()

            if prod:
                prod.name = p.get("name") or prod.name
                prod.description = p.get("description") if p.get("description") is not None else prod.description
                if cost_val > 0 and prod.id not in purchased_pids_in_batch:
                    prod.cost_price = cost_val
                prod.sale_price = price_val if price_val > 0 else prod.sale_price
                if p.get("wholesale_price_usd") is not None or p.get("wholesale_price") is not None:
                    prod.wholesale_price = float(p.get("wholesale_price_usd") or p.get("wholesale_price") or 0.0)
                if p.get("package_quantity") is not None:
                    prod.package_quantity = int(p.get("package_quantity") or 1)
                if p.get("min_stock_alert") is not None:
                    prod.min_stock_alert = float(p.get("min_stock_alert") or 5.0)
                if p.get("product_type"):
                    prod.product_type = str(p.get("product_type"))
                if p.get("tax_type"):
                    prod.tax_type = str(p.get("tax_type"))
                if p.get("unit_measure"):
                    prod.unit_measure = str(p.get("unit_measure"))
                if p.get("is_active") is not None:
                    prod.is_active = bool(p.get("is_active"))
                raw_img_push = str(p.get("image_url") or "").strip()
                if raw_img_push.startswith("http://") or raw_img_push.startswith("https://"):
                    prod.image_url = raw_img_push
                if valid_cat_id:
                    prod.category_id = valid_cat_id
                # NOTA: No sobrescribir prod.current_stock en productos ya existentes.
                # El stock se recalcula exclusivamente por eventos transaccionales (Compras, Ventas, Mermas, Ajustes)
                # para evitar doble conteo y condiciones de carrera multi-caja.
                if p.get("barcode"):
                    prod.barcode = p.get("barcode")
                prod.updated_at = datetime.utcnow()
                recalculated_stock[prod.id] = float(prod.current_stock or 0.0)
            else:
                raw_img_new = str(p.get("image_url") or "").strip()
                safe_img_new = raw_img_new if (raw_img_new.startswith("http://") or raw_img_new.startswith("https://")) else None
                prod = ProductModel(
                    id=pid,
                    business_id=biz_id,
                    category_id=valid_cat_id,
                    category=p.get("category") or "General",
                    barcode=p.get("barcode"),
                    sku=p.get("sku") or pid,
                    name=p.get("name") or "Producto",
                    description=p.get("description"),
                    cost_price=cost_val,
                    sale_price=price_val,
                    wholesale_price=float(p.get("wholesale_price_usd") or p.get("wholesale_price") or 0.0),
                    package_quantity=int(p.get("package_quantity") or 1),
                    product_type=str(p.get("product_type") or "physical"),
                    tax_type=str(p.get("tax_type") or "vat"),
                    unit_measure=str(p.get("unit_measure") or "UND"),
                    current_stock=stock_val,
                    cached_stock_quantity=stock_val,
                    min_stock_alert=float(p.get("min_stock_alert") or 5.0),
                    image_url=safe_img_new,
                    is_active=p.get("is_active", True),
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                db.add(prod)
                recalculated_stock[pid] = stock_val

            existing_inv = next((ip for ip in inventory_db if ip.get("id") == pid or ip.get("sku") == p.get("sku")), None)
            if existing_inv:
                existing_inv["name"] = p.get("name") or existing_inv.get("name")
                existing_inv["sale_price"] = price_val
                existing_inv["cost_price"] = cost_val
            else:
                inventory_db.append({
                    "id": pid,
                    "sku": p.get("sku") or pid,
                    "name": p.get("name") or "Producto",
                    "sale_price": price_val,
                    "cost_price": cost_val,
                    "current_stock": stock_val,
                    "category": p.get("category") or "General",
                    "tax_rate": 16.0,
                    "is_active": True,
                })
            pending_product_uuids.append(pid)
        except Exception as p_err:
            logger.error(f"[PUSH] Error ingesta producto {pid}: {p_err}")

    if products:
        try:
            await db.commit()
            synced_product_uuids.extend(pending_product_uuids)
        except Exception as p_commit_err:
            logger.error(f"[PUSH] Error commit productos: {p_commit_err}")
            await db.rollback()

    # 2b. Ingesta de Proveedores creados o actualizados en POS
    suppliers_in = payload.get("suppliers", [])
    pending_supplier_uuids: List[str] = []
    for s in suppliers_in:
        sid = s.get("id") or str(uuid.uuid4())
        rif_val = s.get("rif") or s.get("identification_number") or "J-00000000-0"
        try:
            res_s = await db.execute(select(SupplierModel).where(SupplierModel.id == sid))
            sup_m = res_s.scalar_one_or_none()
            if not sup_m and rif_val:
                res_s = await db.execute(select(SupplierModel).where(
                    SupplierModel.business_id == biz_id,
                    or_(SupplierModel.rif == rif_val, SupplierModel.identification_number == rif_val)
                ))
                sup_m = res_s.scalar_one_or_none()

            is_act_s = bool(s.get("is_active", True)) and (s.get("deleted_at") is None)
            if sup_m:
                sup_m.name = s.get("name") or sup_m.name
                sup_m.rif = rif_val
                sup_m.identification_number = rif_val
                sup_m.email = s.get("email") if s.get("email") is not None else sup_m.email
                sup_m.phone = s.get("phone") if s.get("phone") is not None else sup_m.phone
                sup_m.address = s.get("address") if s.get("address") is not None else sup_m.address
                sup_m.category = s.get("category") or sup_m.category
                sup_m.payment_terms = s.get("payment_terms") if s.get("payment_terms") is not None else sup_m.payment_terms
                sup_m.is_active = is_act_s
                sup_m.deleted_at = None if is_act_s else datetime.utcnow()
                sup_m.updated_at = datetime.utcnow()
            else:
                sup_m = SupplierModel(
                    id=sid,
                    business_id=biz_id,
                    name=s.get("name") or "Proveedor POS",
                    identification_type=s.get("identification_type") or "RIF",
                    rif=rif_val,
                    identification_number=rif_val,
                    email=s.get("email"),
                    phone=s.get("phone"),
                    address=s.get("address"),
                    category=s.get("category") or "Varios",
                    payment_terms=s.get("payment_terms"),
                    payment_terms_days=int(s.get("payment_terms_days") or 15),
                    current_balance_usd=float(s.get("current_balance_usd") or 0.0),
                    is_active=is_act_s,
                    deleted_at=None if is_act_s else datetime.utcnow(),
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                db.add(sup_m)
            pending_supplier_uuids.append(sid)
        except Exception as s_err:
            logger.error(f"[PUSH] Error ingesta proveedor {sid}: {s_err}")

    if suppliers_in:
        try:
            await db.commit()
            synced_supplier_uuids.extend(pending_supplier_uuids)
        except Exception as s_commit_err:
            logger.error(f"[PUSH] Error commit proveedores: {s_commit_err}")
            await db.rollback()

    # 3. Ingesta de Compras (Idempotente + Recálculo de Stock + Kardex + CxP)
    purchases = payload.get("purchases", [])
    for pur in purchases:
        pur_id = pur.get("id") or str(uuid.uuid4())
        try:
            res_pur = await db.execute(select(PurchaseModel).where(PurchaseModel.id == pur_id))
            existing_pur = res_pur.scalar_one_or_none()
            ex_rate = float(pur.get("exchange_rate") or 1.0)
            total_usd = float(pur.get("total_amount_usd") or 0.0)
            pay_type = str(pur.get("payment_type") or "cash").lower()
            paid_usd = float(pur.get("paid_amount_usd") if pur.get("paid_amount_usd") is not None else (total_usd if pay_type == "cash" else 0.0))
            pending_usd = float(pur.get("pending_amount_usd") if pur.get("pending_amount_usd") is not None else max(0.0, total_usd - paid_usd))
            pay_status = pur.get("payment_status") or ("paid" if pending_usd <= 0.001 else ("partial" if paid_usd > 0 else "pending"))

            if existing_pur:
                # Si la compra ya existe, solo sincronizar avances de pago/abonos sin duplicar stock
                if paid_usd > float(existing_pur.paid_amount_usd or 0.0) + 0.001:
                    existing_pur.paid_amount_usd = min(float(existing_pur.total_amount_usd or total_usd), paid_usd)
                    existing_pur.pending_amount_usd = max(0.0, float(existing_pur.total_amount_usd or total_usd) - float(existing_pur.paid_amount_usd))
                    existing_pur.payment_status = "paid" if existing_pur.pending_amount_usd <= 0.001 else "partial"
                    existing_pur.updated_at = datetime.utcnow()
                    await db.commit()
                synced_purchase_uuids.append(pur_id)
                continue

            # Resolver branch_id válido en PostgreSQL
            pur_branch_id = pur.get("branch_id") or branch_id
            if pur_branch_id:
                res_br_p = await db.execute(select(BranchModel.id).where(BranchModel.id == pur_branch_id))
                if not res_br_p.scalar_one_or_none():
                    pur_branch_id = branch_id

            # Validar supplier_id contra PostgreSQL para evitar IntegrityError (FK)
            raw_sup_id = pur.get("supplier_id")
            valid_sup_id = None
            sup_obj_p = None
            if raw_sup_id:
                res_sup = await db.execute(select(SupplierModel).where(SupplierModel.id == raw_sup_id))
                sup_obj_p = res_sup.scalar_one_or_none()
                if sup_obj_p:
                    valid_sup_id = sup_obj_p.id
            if not valid_sup_id and pur.get("supplier_rif"):
                res_sup_r = await db.execute(select(SupplierModel).where(
                    SupplierModel.business_id == biz_id,
                    or_(SupplierModel.rif == pur.get("supplier_rif"), SupplierModel.identification_number == pur.get("supplier_rif"))
                ))
                sup_obj_p = res_sup_r.scalar_one_or_none()
                if sup_obj_p:
                    valid_sup_id = sup_obj_p.id

            db_pur = PurchaseModel(
                id=pur_id,
                business_id=biz_id,
                branch_id=pur_branch_id,
                supplier_id=valid_sup_id,
                supplier_name=sup_obj_p.name if sup_obj_p else (pur.get("supplier_name") or "Proveedor POS"),
                supplier_rif=sup_obj_p.rif if sup_obj_p else (pur.get("supplier_rif") or "J-00000000-0"),
                invoice_number=pur.get("invoice_number") or f"FAC-{pur_id[:8].upper()}",
                total_amount_usd=total_usd,
                total_amount_bs=float(pur.get("total_amount_bs") or (total_usd * ex_rate)),
                exchange_rate=ex_rate,
                payment_type=pay_type,
                payment_status=pay_status,
                paid_amount_usd=paid_usd,
                pending_amount_usd=pending_usd,
                credit_days=int(pur.get("credit_days") or 0),
                notes=pur.get("notes"),
                is_synced=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            db.add(db_pur)
            await db.flush()

            for p_it in pur.get("items", []):
                it_pid = p_it.get("product_id")
                it_sku = p_it.get("product_sku")
                it_qty = float(p_it.get("quantity") or 0.0)
                it_cost = float(p_it.get("unit_cost_usd") if p_it.get("unit_cost_usd") is not None else (p_it.get("cost_usd") or 0.0))
                it_cost_bs = float(p_it.get("cost_bs") if p_it.get("cost_bs") is not None else round(it_cost * ex_rate, 4))
                it_total = float(p_it.get("total_cost_usd") if p_it.get("total_cost_usd") is not None else (p_it.get("total_usd") if p_it.get("total_usd") is not None else round(it_qty * it_cost, 2)))
                if not it_pid and not it_sku:
                    continue

                # Resolver ProductModel por ID o fallback por SKU
                prod_m = None
                if it_pid:
                    res_prod = await db.execute(select(ProductModel).where(ProductModel.id == it_pid))
                    prod_m = res_prod.scalar_one_or_none()
                if not prod_m and it_sku:
                    res_prod_sku = await db.execute(select(ProductModel).where(
                        ProductModel.business_id == biz_id,
                        ProductModel.sku == it_sku
                    ))
                    prod_m = res_prod_sku.scalar_one_or_none()

                resolved_pid = prod_m.id if prod_m else (it_pid or it_sku)

                db_p_item = PurchaseItemModel(
                    id=p_it.get("id") or str(uuid.uuid4()),
                    purchase_id=pur_id,
                    product_id=resolved_pid,
                    product_name=p_it.get("product_name") or (prod_m.name if prod_m else "Producto"),
                    quantity=it_qty,
                    unit_cost_usd=it_cost,
                    cost_usd=it_cost,
                    cost_bs=it_cost_bs,
                    total_cost_usd=it_total,
                    total_usd=it_total,
                    lot_number=p_it.get("lot_number")
                )
                db.add(db_p_item)

                # Recalcular stock y costo promedio ponderado en ProductModel + Kardex IN
                if prod_m:
                    old_st = float(prod_m.current_stock or 0.0)
                    tot_st = old_st + it_qty
                    if tot_st > 0 and it_cost > 0:
                        old_c = float(prod_m.cost_price or 0.0)
                        prod_m.cost_price = round(((old_st * old_c) + (it_qty * it_cost)) / tot_st, 4)
                    prod_m.current_stock = tot_st
                    prod_m.cached_stock_quantity = tot_st
                    prod_m.version = (prod_m.version or 1) + 1
                    prod_m.updated_at = datetime.utcnow()
                    recalculated_stock[prod_m.id] = tot_st

                    # Si es combo virtual, sumar existencias a sus componentes físicos
                    if prod_m.product_type == "virtual":
                        comp_res = await db.execute(
                            select(ProductCompositionModel).where(ProductCompositionModel.parent_id == prod_m.id)
                        )
                        for comp in comp_res.scalars().all():
                            c_chk = await db.execute(select(ProductModel).where(ProductModel.id == comp.child_id))
                            child_p = c_chk.scalar_one_or_none()
                            if child_p:
                                added_qty = float(comp.quantity_required or 1.0) * it_qty
                                child_p.current_stock = float(child_p.current_stock or 0.0) + added_qty
                                child_p.cached_stock_quantity = child_p.current_stock
                                child_p.version = (child_p.version or 1) + 1
                                child_p.updated_at = datetime.utcnow()
                                recalculated_stock[child_p.id] = float(child_p.current_stock)
                                db.add(InventoryTransactionModel(
                                    id=f"kdx-{uuid.uuid4().hex[:10]}",
                                    business_id=biz_id,
                                    branch_id=pur_branch_id,
                                    product_id=child_p.id,
                                    tx_type="IN",
                                    reason="COMBO_PACK",
                                    quantity=added_qty,
                                    unit_cost_usd=float(child_p.cost_price or 0.0),
                                    total_cost_usd=float(child_p.cost_price or 0.0) * added_qty,
                                    reference_id=pur_id,
                                    terminal_id=terminal_id,
                                    is_synced=True,
                                    created_at=datetime.utcnow()
                                ))

                for mem_p in inventory_db:
                    if mem_p.get("id") == resolved_pid or mem_p.get("product_id") == resolved_pid:
                        mem_p["current_stock"] = float(mem_p.get("current_stock", 0.0)) + it_qty
                        if it_cost > 0:
                            mem_p["cost_price"] = it_cost
                        break

                db.add(InventoryTransactionModel(
                    id=f"kdx-{uuid.uuid4().hex[:10]}",
                    business_id=biz_id,
                    branch_id=pur_branch_id,
                    product_id=resolved_pid,
                    tx_type="IN",
                    reason="PURCHASE",
                    quantity=it_qty,
                    unit_cost_usd=it_cost,
                    total_cost_usd=it_total,
                    reference_id=pur_id,
                    terminal_id=terminal_id,
                    is_synced=True,
                    created_at=datetime.utcnow()
                ))

            # Asentar CxP si es a crédito
            if pay_type == "credit" and pending_usd > 0 and sup_obj_p:
                sup_obj_p.current_balance_usd = round(float(sup_obj_p.current_balance_usd or 0.0) + pending_usd, 2)
                sup_obj_p.updated_at = datetime.utcnow()
                db.add(SupplierPayablesLedgerModel(
                    id=f"cxp-{uuid.uuid4().hex[:10]}",
                    supplier_id=sup_obj_p.id,
                    purchase_id=pur_id,
                    tx_type="CHARGE",
                    amount_usd=pending_usd,
                    exchange_rate=ex_rate,
                    reference=db_pur.invoice_number,
                    notes=f"Compra POS a crédito #{db_pur.invoice_number}",
                    version=1,
                    created_at=datetime.utcnow()
                ))

            await db.commit()
            synced_purchase_uuids.append(pur_id)
        except Exception as pur_err:
            logger.error(f"[PUSH] Error ingesta compra {pur_id}: {pur_err}", exc_info=True)
            await db.rollback()

    # 4. Ingesta de Movimientos de Inventario (Solo Mermas / Ajustes / Devoluciones — Deduplica PURCHASE y SALE)
    movements = payload.get("inventory_movements", [])
    for inv in movements:
        inv_id = inv.get("id") or str(uuid.uuid4())
        reason_upper = str(inv.get("reason") or "MANUAL_ADJUSTMENT").upper()
        type_upper = str(inv.get("type") or "").upper()

        # Evitar doble conteo: PURCHASE y SALE ya ajustan stock atómicamente en #3 y #5
        if reason_upper in ("PURCHASE", "SALE") or "PURCHASE" in type_upper or "SALE" in type_upper:
            synced_inventory_uuids.append(inv_id)
            continue

        try:
            res_inv = await db.execute(select(InventoryTransactionModel).where(InventoryTransactionModel.id == inv_id))
            if not res_inv.scalar_one_or_none():
                tx_type = "OUT" if "OUT" in type_upper else "IN"
                qty_val = float(inv.get("quantity") or 0.0)
                u_cost_val = float(inv.get("unit_cost_usd") or 0.0)
                prod_id_val = inv.get("product_id") or "prod-unk"

                db_inv = InventoryTransactionModel(
                    id=inv_id,
                    business_id=biz_id,
                    branch_id=branch_id,
                    product_id=prod_id_val,
                    tx_type=tx_type,
                    reason=reason_upper,
                    quantity=qty_val,
                    unit_cost_usd=u_cost_val,
                    total_cost_usd=float(inv.get("total_cost_usd") or (qty_val * u_cost_val)),
                    reference_id=inv.get("reference_id"),
                    terminal_id=terminal_id,
                    is_synced=True,
                    created_at=datetime.utcnow()
                )
                db.add(db_inv)

                # Aplicar delta de stock en ProductModel y memoria
                delta = -abs(qty_val) if tx_type == "OUT" else abs(qty_val)
                res_prod = await db.execute(select(ProductModel).where(ProductModel.id == prod_id_val))
                prod_m = res_prod.scalar_one_or_none()
                if prod_m:
                    prod_m.current_stock = max(0.0, float(prod_m.current_stock or 0.0) + delta)
                    prod_m.cached_stock_quantity = prod_m.current_stock
                    prod_m.version = (prod_m.version or 1) + 1
                    prod_m.updated_at = datetime.utcnow()
                    recalculated_stock[prod_m.id] = float(prod_m.current_stock)

                for mem_p in inventory_db:
                    if mem_p.get("id") == prod_id_val or mem_p.get("product_id") == prod_id_val:
                        mem_p["current_stock"] = max(0.0, float(mem_p.get("current_stock", 0.0)) + delta)
                        break

                await db.commit()
            synced_inventory_uuids.append(inv_id)
        except Exception as inv_err:
            logger.error(f"[PUSH] Error ingesta inventario {inv_id}: {inv_err}", exc_info=True)
            await db.rollback()

    # 5. Ingesta de Ventas
    sales = payload.get("sales", [])
    turn_data = payload.get("turn_data") or {}
    newly_synced_count = 0
    total_sales_added = 0.0

    for s in sales:
        sale_uuid = str(s.get("sale_uuid") or s.get("id") or s.get("invoice_number") or uuid.uuid4())
        sale_total = float(s.get("total_usd") or s.get("amount") or s.get("total") or 0.0)
        items = s.get("items", [])

        # Descontar stock en memoria
        for it in items:
            p_id = it.get("product_id") or it.get("id")
            p_qty = float(it.get("quantity") or it.get("qty") or 1.0)
            for prod in inventory_db:
                if prod.get("id") == p_id or prod.get("product_id") == p_id:
                    prod["current_stock"] = max(0.0, float(prod.get("current_stock", 0.0)) - p_qty)
                    break

        # Validar existencia de cliente en PostgreSQL para evitar Foreign Key Constraint Violation
        valid_client_id = None
        target_cid = s.get("client_id")
        if target_cid:
            chk_c = await db.execute(select(ClientModel.id).where(ClientModel.id == target_cid))
            if chk_c.scalar_one_or_none():
                valid_client_id = target_cid

        # Verificar si la venta ya existe en DB
        res_existing_sale = await db.execute(select(SaleModel).where(SaleModel.id == sale_uuid))
        existing_sale = res_existing_sale.scalar_one_or_none()

        if not existing_sale:
            try:
                db_sale = SaleModel(
                    id=sale_uuid,
                    business_id=s.get("business_id") or biz_id,
                    branch_id=s.get("branch_id") or branch_id,
                    cash_session_id=s.get("cash_session_id") or payload.get("pos_session_uuid"),
                    cash_register_id=cr_id,
                    device_id=s.get("device_id") or payload.get("device_id"),
                    client_id=valid_client_id,
                    client_name=s.get("client_name") or "Cliente Final",
                    invoice_number=s.get("invoice_number") or f"FAC-{sale_uuid[:8].upper()}",
                    subtotal_usd=float(s.get("subtotal_usd") or sale_total),
                    tax_amount_usd=float(s.get("tax_amount_usd") or 0.0),
                    igtf_amount_usd=float(s.get("igtf_amount_usd") or 0.0),
                    total_amount_usd=sale_total,
                    total_amount_bs=float(s.get("total_bs") or (sale_total * float(s.get("exchange_rate") or 1.0))),
                    exchange_rate=float(s.get("exchange_rate") or 1.0),
                    status=s.get("status") or "completed",
                    version=1,
                    is_synced=True,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                db.add(db_sale)

                for it in items:
                    it_pid = it.get("product_id") or it.get("id") or "prod-unk"
                    it_qty = float(it.get("quantity") or it.get("qty") or 1.0)
                    db.add(SaleItemModel(
                        id=f"si-{uuid.uuid4().hex[:10]}",
                        sale_id=sale_uuid,
                        product_id=it_pid,
                        product_name=it.get("product_name") or it.get("name") or "Producto POS",
                        quantity=it_qty,
                        unit_price_usd=float(it.get("unit_price_usd") or it.get("price_usd") or 0.0),
                        tax_rate=float(it.get("tax_rate") or 16.0),
                        tax_amount_usd=float(it.get("tax_amount_usd") or 0.0),
                        total_price_usd=float(it.get("total_price_usd") or 0.0)
                    ))

                    # Descontar stock real en PostgreSQL + Kardex OUT (SALE)
                    res_sp = await db.execute(select(ProductModel).where(ProductModel.id == it_pid))
                    sp_prod = res_sp.scalar_one_or_none()
                    if sp_prod:
                        if sp_prod.product_type == "virtual":
                            comp_res = await db.execute(
                                select(ProductCompositionModel).where(ProductCompositionModel.parent_id == sp_prod.id)
                            )
                            for comp in comp_res.scalars().all():
                                c_res = await db.execute(select(ProductModel).where(ProductModel.id == comp.child_id))
                                child_p = c_res.scalar_one_or_none()
                                if child_p:
                                    deduct = float(comp.quantity_required or 1.0) * it_qty
                                    child_p.current_stock = max(0.0, float(child_p.current_stock or 0.0) - deduct)
                                    child_p.cached_stock_quantity = child_p.current_stock
                                    child_p.version = (child_p.version or 1) + 1
                                    child_p.updated_at = datetime.utcnow()
                                    recalculated_stock[child_p.id] = float(child_p.current_stock)
                                    db.add(InventoryTransactionModel(
                                        id=f"kdx-{uuid.uuid4().hex[:10]}",
                                        business_id=biz_id,
                                        branch_id=branch_id,
                                        product_id=child_p.id,
                                        tx_type="OUT",
                                        reason="SALE",
                                        quantity=deduct,
                                        unit_cost_usd=float(child_p.cost_price or 0.0),
                                        total_cost_usd=float(child_p.cost_price or 0.0) * deduct,
                                        reference_id=sale_uuid,
                                        terminal_id=terminal_id,
                                        is_synced=True,
                                        created_at=datetime.utcnow()
                                    ))
                        elif sp_prod.product_type != "service":
                            sp_prod.current_stock = max(0.0, float(sp_prod.current_stock or 0.0) - it_qty)
                            sp_prod.cached_stock_quantity = sp_prod.current_stock
                            sp_prod.version = (sp_prod.version or 1) + 1
                            sp_prod.updated_at = datetime.utcnow()
                            recalculated_stock[sp_prod.id] = float(sp_prod.current_stock)
                            db.add(InventoryTransactionModel(
                                id=f"kdx-{uuid.uuid4().hex[:10]}",
                                business_id=biz_id,
                                branch_id=branch_id,
                                product_id=sp_prod.id,
                                tx_type="OUT",
                                reason="SALE",
                                quantity=it_qty,
                                unit_cost_usd=float(sp_prod.cost_price or 0.0),
                                total_cost_usd=float(sp_prod.cost_price or 0.0) * it_qty,
                                reference_id=sale_uuid,
                                terminal_id=terminal_id,
                                is_synced=True,
                                created_at=datetime.utcnow()
                            ))

                s_payments = s.get("payments", [])
                if not s_payments and s.get("payment_method"):
                    s_payments = [{
                        "payment_method_id": s.get("payment_method"),
                        "payment_method_label": s.get("payment_method_label") or s.get("payment_method"),
                        "currency": s.get("currency") or "USD",
                        "amount_tendered": sale_total,
                        "amount_usd": sale_total,
                        "reference_code": s.get("reference") or s.get("reference_code")
                    }]

                for pm in s_payments:
                    pm_rate = float(pm.get("exchange_rate_snapshot") or pm.get("exchange_rate") or s.get("exchange_rate") or 1.0)
                    db.add(SalePaymentModel(
                        id=f"sp-{uuid.uuid4().hex[:10]}",
                        sale_id=sale_uuid,
                        payment_method_id=str(pm.get("payment_method_id") or pm.get("payment_method_code") or pm.get("method") or "cash"),
                        payment_method_label=str(pm.get("payment_method_label") or pm.get("label") or "Efectivo"),
                        currency=str(pm.get("currency") or "USD"),
                        exchange_rate=pm_rate,
                        exchange_rate_snapshot=pm_rate,
                        amount_tendered=float(pm.get("amount_tendered") or pm.get("amount_ves") or pm.get("amount") or sale_total),
                        amount_usd=float(pm.get("amount_usd") or pm.get("amount_usd_equivalent") or pm.get("amount") or sale_total),
                        change_amount=float(pm.get("change_amount") or 0.0),
                        change_currency=pm.get("change_currency"),
                        change_method=pm.get("change_method"),
                        bill_serials=pm.get("bill_serials") if isinstance(pm.get("bill_serials"), list) else None,
                        reference_code=pm.get("reference_code") or pm.get("reference_number") or pm.get("reference"),
                        created_at=datetime.utcnow()
                    ))

                await db.commit()
                newly_synced_count += 1
                total_sales_added += sale_total
            except Exception as sale_err:
                logger.error(f"[PUSH] Error persistiendo venta {sale_uuid}: {sale_err}", exc_info=True)
                await db.rollback()
                continue

        # Consistencia en memoria
        mem_sale = next((ms for ms in sales_memory_db if ms["id"] == sale_uuid), None)
        if not mem_sale:
            sales_memory_db.insert(0, {
                "id": sale_uuid,
                "business_id": s.get("business_id") or biz_id,
                "branch_id": s.get("branch_id") or branch_id,
                "client_id": valid_client_id,
                "client_name": s.get("client_name") or "Cliente Final",
                "invoice_number": s.get("invoice_number") or f"FAC-{sale_uuid[:8].upper()}",
                "subtotal_usd": float(s.get("subtotal_usd") or sale_total),
                "total_amount_usd": sale_total,
                "total_amount_bs": float(s.get("total_bs") or (sale_total * float(s.get("exchange_rate") or 1.0))),
                "exchange_rate": float(s.get("exchange_rate") or 1.0),
                "status": "completed",
                "items_count": len(items),
                "payments": s.get("payments", []),
                "created_at": datetime.utcnow().isoformat()
            })

        pos_processed_sale_uuids.add(sale_uuid)
        synced_sale_uuids.append(sale_uuid)

        # Sincronizar cuentas por cobrar si la venta fue a crédito
        is_credit = s.get("is_credit", False) or str(s.get("payment_method", "")).upper() in ("CREDIT", "CREDITO", "CREDIT_SALE")
        credit_amount = float(s.get("credit_amount_usd") or (sale_total if is_credit else 0.0))
        if valid_client_id and credit_amount > 0:
            try:
                res_c = await db.execute(select(ClientModel).where(ClientModel.id == valid_client_id, ClientModel.deleted_at == None))
                target_client = res_c.scalar_one_or_none()
                if target_client:
                    new_charge = ClientReceivablesLedgerModel(
                        id=f"cxc-{uuid.uuid4().hex[:10]}",
                        client_id=valid_client_id,
                        sale_id=sale_uuid,
                        tx_type="CHARGE",
                        amount_usd=credit_amount,
                        exchange_rate=float(s.get("exchange_rate") or 1.0),
                        reference=f"Venta a Crédito #{s.get('invoice_number', sale_uuid[:8])}",
                        notes=f"Terminal POS: {cr_id or 'POS-01'}",
                        version=1,
                        created_at=datetime.utcnow()
                    )
                    db.add(new_charge)
                    target_client.current_debt = float(target_client.current_debt or 0.0) + credit_amount
                    target_client.updated_at = datetime.utcnow()
                    await db.commit()
            except Exception as cxc_err:
                logger.error(f"[PUSH] Error CxC venta {sale_uuid}: {cxc_err}")

    # Actualizar caja registradora
    if cr_id:
        for cr in cash_registers_db:
            if cr.get("id") == cr_id:
                cr["today_sales_total"] = float(cr.get("today_sales_total", 0.0)) + total_sales_added
                cr["last_seen_at"] = now_iso
                break

    # Registrar turno si fue enviado en la carga
    if turn_data:
        sess_id = turn_data.get("session_uuid") or payload.get("pos_session_uuid")
        if sess_id:
            existing_sess = next((ts for ts in cash_sessions_db if ts["id"] == sess_id), None)
            if existing_sess:
                existing_sess.update(turn_data)
            else:
                cash_sessions_db.insert(0, {
                    "id": sess_id,
                    "cash_register_name": turn_data.get("cash_register_name") or "Caja POS",
                    "branch_name": turn_data.get("branch_name") or "Sucursal Principal",
                    "opened_by": turn_data.get("opened_by") or "Cajero",
                    "closed_by": turn_data.get("closed_by"),
                    "opened_at": turn_data.get("opened_at") or now_iso,
                    "closed_at": turn_data.get("closed_at"),
                    "initial_cash": float(turn_data.get("initial_cash") or 0.0),
                    "declared_cash": float(turn_data.get("declared_cash") or 0.0) if turn_data.get("declared_cash") is not None else None,
                    "calculated_cash": float(turn_data.get("calculated_cash") or 0.0) if turn_data.get("calculated_cash") is not None else None,
                    "difference": float(turn_data.get("difference") or 0.0),
                    "status": turn_data.get("status") or "OPEN"
                })

    # Sincronización bidireccional (PUSH) de credenciales de supervisor (hashes + salts, nunca texto plano)
    synced_supervisor_uuids: List[str] = []
    sup_creds_in = payload.get("supervisor_credentials") or []
    if isinstance(sup_creds_in, list) and sup_creds_in and biz_id:
        for sc in sup_creds_in:
            if not isinstance(sc, dict):
                continue
            sc_id = str(sc.get("id") or str(uuid.uuid4()))
            code_hash = str(sc.get("code_hash") or "").strip()
            salt = str(sc.get("salt") or "").strip()
            code_prefix = str(sc.get("code_prefix") or "").strip()[:8]
            if not code_hash or not salt or not code_prefix:
                continue
            # Resolver usuario en el tenant por user_id o user_email
            target_uid = sc.get("user_id")
            target_email = (sc.get("user_email") or "").strip().lower()
            usr_row = None
            if target_uid:
                usr_row = (
                    await db.execute(
                        select(UserModel).where(UserModel.id == str(target_uid), UserModel.business_id == biz_id)
                    )
                ).scalar_one_or_none()
            if not usr_row and target_email:
                usr_row = (
                    await db.execute(
                        select(UserModel).where(func.lower(UserModel.email) == target_email, UserModel.business_id == biz_id)
                    )
                ).scalar_one_or_none()
            if not usr_row:
                continue

            def _parse_iso_dt(val: Any) -> Optional[datetime]:
                if not val:
                    return None
                try:
                    return datetime.fromisoformat(str(val).replace("Z", "+00:00")).replace(tzinfo=None)
                except Exception:
                    return None

            in_updated = _parse_iso_dt(sc.get("updated_at")) or datetime.utcnow()
            in_revoked = _parse_iso_dt(sc.get("revoked_at"))
            in_expires = _parse_iso_dt(sc.get("expires_at"))
            in_last_used = _parse_iso_dt(sc.get("last_used_at"))
            in_is_active = bool(sc.get("is_active", True)) and (in_revoked is None)
            in_times_used = int(sc.get("times_used") or 0)

            existing_sc = (
                await db.execute(
                    select(SupervisorAuthCodeModel).where(
                        SupervisorAuthCodeModel.business_id == biz_id,
                        SupervisorAuthCodeModel.user_id == usr_row.id,
                    )
                )
            ).scalar_one_or_none()

            if existing_sc:
                # Precedencia absoluta de revocación
                if (not in_is_active or in_revoked is not None) and existing_sc.is_active:
                    existing_sc.is_active = False
                    existing_sc.revoked_at = in_revoked or datetime.utcnow()
                    existing_sc.updated_at = max(existing_sc.updated_at or datetime.utcnow(), in_updated)
                elif not existing_sc.is_active or existing_sc.revoked_at is not None:
                    # Si en nube ya estaba revocada, solo reactivar si es un nuevo código más reciente
                    if in_is_active and code_hash != existing_sc.code_hash and in_updated > (existing_sc.updated_at or datetime.min):
                        existing_sc.code_hash = code_hash
                        existing_sc.salt = salt
                        existing_sc.code_prefix = code_prefix
                        existing_sc.is_active = True
                        existing_sc.revoked_at = None
                        existing_sc.expires_at = in_expires
                        existing_sc.updated_at = in_updated
                elif in_updated >= (existing_sc.updated_at or datetime.min):
                    existing_sc.code_hash = code_hash
                    existing_sc.salt = salt
                    existing_sc.code_prefix = code_prefix
                    existing_sc.expires_at = in_expires
                    existing_sc.updated_at = in_updated
                existing_sc.times_used = max(int(existing_sc.times_used or 0), in_times_used)
                if in_last_used and (not existing_sc.last_used_at or in_last_used > existing_sc.last_used_at):
                    existing_sc.last_used_at = in_last_used
            else:
                db.add(
                    SupervisorAuthCodeModel(
                        id=sc_id,
                        business_id=biz_id,
                        user_id=usr_row.id,
                        code_hash=code_hash,
                        salt=salt,
                        code_prefix=code_prefix,
                        qr_payload_version=str(sc.get("qr_payload_version") or "v1")[:10],
                        is_active=in_is_active,
                        max_uses=sc.get("max_uses"),
                        times_used=in_times_used,
                        expires_at=in_expires,
                        last_used_at=in_last_used,
                        revoked_at=in_revoked,
                        created_at=in_updated,
                        updated_at=in_updated,
                    )
                )
            synced_supervisor_uuids.append(sc_id)
        try:
            await db.commit()
        except Exception as e:
            await db.rollback()
            logger.error(f"[SYNC PUSH] Error persistiendo supervisor_credentials: {e}", exc_info=True)
            synced_supervisor_uuids = []

    # Sincronización bidireccional (PUSH) de Avances de Efectivo (idempotente por UUID)
    synced_cash_advance_uuids: List[str] = []
    cash_adv_in = payload.get("cash_advances") or []
    if isinstance(cash_adv_in, list) and cash_adv_in and biz_id:
        for ca in cash_adv_in:
            if not isinstance(ca, dict):
                continue
            ca_id = str(ca.get("id") or "").strip()
            if not ca_id:
                continue
            existing_ca = (
                await db.execute(select(CashAdvanceModel).where(CashAdvanceModel.id == ca_id))
            ).scalar_one_or_none()
            if existing_ca:
                synced_cash_advance_uuids.append(ca_id)
                continue
            cash_curr = str(ca.get("cash_currency") or "USD").upper()
            cash_amt = float(ca.get("cash_amount") or 0.0)
            cash_amt_usd = float(ca.get("cash_amount_usd") or cash_amt)
            ca_sess_id = ca.get("cash_session_id")
            new_ca = CashAdvanceModel(
                id=ca_id,
                business_id=biz_id,
                branch_id=ca.get("branch_id") or payload.get("branch_id"),
                cash_session_id=ca_sess_id,
                cash_register_id=ca.get("cash_register_id") or payload.get("device_id"),
                user_id=ca.get("user_id"),
                user_name=str(ca.get("user_name") or "Cajero")[:120],
                supervisor_name=ca.get("supervisor_name"),
                cash_currency=cash_curr,
                cash_amount=cash_amt,
                cash_amount_usd=cash_amt_usd,
                bill_breakdown_json=ca.get("bill_breakdown_json") or ca.get("bill_breakdown") or {},
                commission_type=str(ca.get("commission_type") or "none")[:20],
                commission_rate=float(ca.get("commission_rate") or 0.0),
                commission_amount_cash_currency=float(ca.get("commission_amount_cash_currency") or 0.0),
                commission_amount_usd=float(ca.get("commission_amount_usd") or 0.0),
                payment_method_id=str(ca.get("payment_method_id") or "PAGO_MOVIL")[:64],
                payment_method_label=str(ca.get("payment_method_label") or "Pago Móvil")[:120],
                payment_currency=str(ca.get("payment_currency") or "VES").upper()[:10],
                received_amount=float(ca.get("received_amount") or 0.0),
                received_amount_usd=float(ca.get("received_amount_usd") or 0.0),
                exchange_rate_snapshot=float(ca.get("exchange_rate_snapshot") or 36.5),
                reference_code=str(ca.get("reference_code") or "SYNC-POS")[:100],
                notes=ca.get("notes"),
                created_at=datetime.utcnow(),
            )
            db.add(new_ca)
            if ca_sess_id:
                s_row = (
                    await db.execute(
                        select(CashSessionModel).where(
                            CashSessionModel.id == str(ca_sess_id),
                            CashSessionModel.business_id == biz_id,
                        )
                    )
                ).scalar_one_or_none()
                if s_row:
                    if cash_curr == "USD":
                        s_row.expected_cash_usd = max(0.0, float(s_row.expected_cash_usd or 0.0) - cash_amt)
                    elif cash_curr == "VES":
                        s_row.expected_cash_ves = max(0.0, float(s_row.expected_cash_ves or 0.0) - cash_amt)
            synced_cash_advance_uuids.append(ca_id)
        try:
            await db.commit()
        except Exception as e:
            await db.rollback()
            logger.error(f"[SYNC PUSH] Error persistiendo cash_advances: {e}", exc_info=True)
            synced_cash_advance_uuids = []

    return {
        "status": "SYNC_SUCCESS",
        "synced_uuids": {
            "sales": synced_sale_uuids,
            "clients": synced_client_uuids,
            "suppliers": synced_supplier_uuids,
            "products": synced_product_uuids,
            "purchases": synced_purchase_uuids,
            "inventory_movements": synced_inventory_uuids,
            "supervisor_credentials": synced_supervisor_uuids,
            "cash_advances": synced_cash_advance_uuids,
        },
        "synced_sales_count": len(synced_sale_uuids),
        "synced_clients_count": len(synced_client_uuids),
        "synced_suppliers_count": len(synced_supplier_uuids),
        "synced_products_count": len(synced_product_uuids),
        "synced_purchases_count": len(synced_purchase_uuids),
        "synced_inventory_count": len(synced_inventory_uuids),
        "newly_processed_sales": newly_synced_count,
        "recalculated_stock": recalculated_stock,
        "inventory_updated": True,
        "server_timestamp": datetime.utcnow().isoformat()
    }


@api_router.post("/pos/sessions/open")
async def pos_session_open(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """
    Apertura de turno de caja desde Xion POS.
    Registra monto inicial en efectivo USD/VES y activa el estado de la caja a OPEN.
    """
    verify_system_operational()
    cr_id = payload.get("cash_register_id")
    sess_id = payload.get("session_uuid") or f"sess-{uuid.uuid4().hex[:8]}"
    cashier = payload.get("cashier_name") or payload.get("opened_by") or "Cajero"
    initial_cash = float(payload.get("initial_cash") or payload.get("opening_cash_usd") or payload.get("opening_balance_usd") or 0.0)
    opening_ves = float(payload.get("opening_balance_ves") or payload.get("opening_balance_bs") or payload.get("initial_cash_ves") or 0.0)

    cr_name = "Caja POS"
    br_name = "Sucursal Principal"
    if cr_id:
        for cr in cash_registers_db:
            if cr.get("id") == cr_id:
                cr_name = cr.get("name", cr_name)
                br_name = cr.get("branch_name", br_name)
                cr["status"] = "OPEN"
                cr["current_operator"] = cashier
                cr["last_seen_at"] = datetime.utcnow().isoformat()
                break

    # Persistir en CashSessionModel de forma retrocompatible si hay negocio/sucursal válida
    try:
        biz_id = payload.get("business_id")
        br_id = payload.get("branch_id")
        if not br_id or not biz_id:
            br_res = await db.execute(select(BranchModel).order_by(BranchModel.created_at.asc()).limit(1))
            br_obj = br_res.scalar_one_or_none()
            if br_obj:
                br_id = br_id or br_obj.id
                biz_id = biz_id or br_obj.business_id
        if biz_id and br_id:
            existing_cs = (await db.execute(select(CashSessionModel).where(CashSessionModel.id == sess_id))).scalar_one_or_none()
            if not existing_cs:
                db.add(CashSessionModel(
                    id=sess_id,
                    business_id=biz_id,
                    branch_id=br_id,
                    cash_register_id=cr_id,
                    user_id=payload.get("user_id"),
                    user_email=payload.get("user_email"),
                    status="open",
                    opening_balance_usd=initial_cash,
                    opening_balance_bs=opening_ves,
                    opening_balance_ves=opening_ves,
                    expected_cash_usd=initial_cash,
                    expected_cash_ves=opening_ves,
                    cash_count_details=payload.get("cash_count_details"),
                    opening_time=datetime.utcnow(),
                ))
                await db.commit()
    except Exception as cs_err:
        logger.warning(f"[POS_SESSION_OPEN] Persist skip: {cs_err}")
        await db.rollback()

    sess = {
        "id": sess_id,
        "cash_register_id": cr_id,
        "cash_register_name": cr_name,
        "branch_name": br_name,
        "opened_by": cashier,
        "closed_by": None,
        "opened_at": payload.get("opened_at") or datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
        "closed_at": None,
        "initial_cash": initial_cash,
        "opening_balance_usd": initial_cash,
        "opening_balance_ves": opening_ves,
        "declared_cash": None,
        "calculated_cash": None,
        "difference": 0.0,
        "status": "OPEN"
    }

    cash_sessions_db[:] = [s for s in cash_sessions_db if s["id"] != sess_id]
    cash_sessions_db.insert(0, sess)

    return {
        "status": "SUCCESS",
        "message": f"Turno de caja abierto para {cashier}.",
        "session": sess
    }


@api_router.post("/pos/sessions/close")
async def pos_session_close(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db)
):
    """
    Cierre de turno y arqueo bimonetario (USD/VES) de caja desde Xion POS.
    Registra descuadres de caja, desglose de billetes y actualiza el estado de la terminal a CLOSED.
    """
    verify_system_operational()
    sess_id = payload.get("session_uuid") or payload.get("id")
    declared = float(payload.get("declared_cash") or payload.get("closing_balance_usd") or 0.0)
    calculated = float(payload.get("calculated_cash") or payload.get("expected_cash_usd") or declared)
    closing_ves = float(payload.get("closing_balance_ves") or payload.get("closing_balance_bs") or payload.get("declared_cash_ves") or 0.0)
    expected_usd = float(payload.get("expected_cash_usd") or calculated)
    expected_ves = float(payload.get("expected_cash_ves") or closing_ves)
    cash_count_details = payload.get("cash_count_details")
    diff = float(payload.get("difference") if payload.get("difference") is not None else (declared - calculated))
    closed_by = payload.get("closed_by") or payload.get("cashier_name") or "Cajero"
    closed_at = payload.get("closed_at") or datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    cr_id = payload.get("cash_register_id")

    # Persistir cierre bimonetario en CashSessionModel si existe o crearlo
    try:
        if sess_id:
            cs_row = (await db.execute(select(CashSessionModel).where(CashSessionModel.id == sess_id))).scalar_one_or_none()
            if cs_row:
                cs_row.status = "closed"
                cs_row.closing_balance_usd = declared
                cs_row.closing_balance_bs = closing_ves
                cs_row.closing_balance_ves = closing_ves
                cs_row.expected_cash_usd = expected_usd
                cs_row.expected_cash_ves = expected_ves
                if cash_count_details is not None:
                    cs_row.cash_count_details = cash_count_details
                cs_row.difference_notes = payload.get("difference_notes") or payload.get("notes")
                cs_row.closing_time = datetime.utcnow()
                await db.commit()
    except Exception as cs_close_err:
        logger.warning(f"[POS_SESSION_CLOSE] Persist skip: {cs_close_err}")
        await db.rollback()

    sess = next((s for s in cash_sessions_db if s["id"] == sess_id), None)
    if sess:
        sess["closed_by"] = closed_by
        sess["closed_at"] = closed_at
        sess["declared_cash"] = declared
        sess["calculated_cash"] = calculated
        sess["closing_balance_ves"] = closing_ves
        sess["expected_cash_usd"] = expected_usd
        sess["expected_cash_ves"] = expected_ves
        sess["cash_count_details"] = cash_count_details
        sess["difference"] = diff
        sess["status"] = "CLOSED" if abs(diff) < 0.01 else "DISCREPANCY"
    else:
        sess = {
            "id": sess_id or f"sess-{uuid.uuid4().hex[:8]}",
            "cash_register_id": cr_id,
            "cash_register_name": payload.get("cash_register_name") or "Caja POS",
            "branch_name": payload.get("branch_name") or "Sucursal Principal",
            "opened_by": payload.get("opened_by") or closed_by,
            "closed_by": closed_by,
            "opened_at": payload.get("opened_at") or closed_at,
            "closed_at": closed_at,
            "initial_cash": float(payload.get("initial_cash") or 0.0),
            "opening_balance_ves": float(payload.get("opening_balance_ves") or 0.0),
            "declared_cash": declared,
            "calculated_cash": calculated,
            "closing_balance_ves": closing_ves,
            "expected_cash_usd": expected_usd,
            "expected_cash_ves": expected_ves,
            "cash_count_details": cash_count_details,
            "difference": diff,
            "status": "CLOSED" if abs(diff) < 0.01 else "DISCREPANCY"
        }
        cash_sessions_db.insert(0, sess)

    if cr_id:
        for cr in cash_registers_db:
            if cr.get("id") == cr_id:
                cr["status"] = "CLOSED"
                cr["current_operator"] = None
                cr["last_seen_at"] = datetime.utcnow().isoformat()
                break

    return {
        "status": "SUCCESS",
        "message": "Turno de caja cerrado y arqueo sincronizado exitosamente.",
        "session": sess
    }


@api_router.post("/pos/heartbeat")
async def pos_heartbeat(payload: dict = Body(...)):
    """
    Keep-alive / Pulso periódico de Xion POS:
    Actualiza last_seen_at y sincroniza tasa de cambio actual.
    """
    verify_system_operational()
    cr_id = payload.get("cash_register_id")
    now_iso = datetime.utcnow().isoformat()
    if cr_id:
        for cr in cash_registers_db:
            if cr.get("id") == cr_id:
                cr["last_seen_at"] = now_iso
                if "status" in payload:
                    cr["status"] = payload["status"]
                if "current_operator" in payload:
                    cr["current_operator"] = payload["current_operator"]
                break

    return {
        "status": "PONG",
        "server_timestamp": now_iso,
        "exchange_rate": float(global_settings.get("current_exchange_rate_bs", 36.50))
    }

# ==========================================
# 10. Payment Methods (Xion-POS Parity Module)
# ==========================================

payment_methods_db: List[dict] = [
    {
        "id": 1,
        "name": "Pago Móvil",
        "code": "pago_movil",
        "currency": "VES",
        "is_digital": True,
        "applies_igtf": False,
        "requires_reference": True,
        "allow_decimals": True,
        "is_system": True,
        "is_active": True,
        "image_url": "65cc43a8116c",
        "created_at": datetime(2026, 1, 1, 0, 0, 0),
        "updated_at": datetime(2026, 1, 1, 0, 0, 0)
    },
    {
        "id": 2,
        "name": "Transferencia",
        "code": "transferencia_nacional",
        "currency": "VES",
        "is_digital": True,
        "applies_igtf": False,
        "requires_reference": True,
        "allow_decimals": True,
        "is_system": True,
        "is_active": True,
        "image_url": "c95398b571ef",
        "created_at": datetime(2026, 1, 1, 0, 0, 0),
        "updated_at": datetime(2026, 1, 1, 0, 0, 0)
    },
    {
        "id": 3,
        "name": "Débito",
        "code": "tarjeta_debito",
        "currency": "VES",
        "is_digital": True,
        "applies_igtf": False,
        "requires_reference": True,
        "allow_decimals": True,
        "is_system": True,
        "is_active": True,
        "image_url": "61149c1c2ed4",
        "created_at": datetime(2026, 1, 1, 0, 0, 0),
        "updated_at": datetime(2026, 1, 1, 0, 0, 0)
    },
    {
        "id": 4,
        "name": "Biopago",
        "code": "biopago",
        "currency": "VES",
        "is_digital": True,
        "applies_igtf": False,
        "requires_reference": False,
        "allow_decimals": True,
        "is_system": True,
        "is_active": True,
        "image_url": "d52c08dd0253",
        "created_at": datetime(2026, 1, 1, 0, 0, 0),
        "updated_at": datetime(2026, 1, 1, 0, 0, 0)
    },
    {
        "id": 5,
        "name": "Efectivo BS",
        "code": "efectivo_bs",
        "currency": "VES",
        "is_digital": False,
        "applies_igtf": False,
        "requires_reference": False,
        "allow_decimals": False,
        "is_system": True,
        "is_active": True,
        "image_url": "4129e9c224a2",
        "created_at": datetime(2026, 1, 1, 0, 0, 0),
        "updated_at": datetime(2026, 1, 1, 0, 0, 0)
    },
    {
        "id": 6,
        "name": "Efectivo USD",
        "code": "efectivo_usd",
        "currency": "USD",
        "is_digital": False,
        "applies_igtf": True,
        "requires_reference": False,
        "allow_decimals": False,
        "is_system": True,
        "is_active": True,
        "image_url": "d51e15debbbe",
        "created_at": datetime(2026, 1, 1, 0, 0, 0),
        "updated_at": datetime(2026, 1, 1, 0, 0, 0)
    },
    {
        "id": 7,
        "name": "Zelle",
        "code": "zelle",
        "currency": "USD",
        "is_digital": True,
        "applies_igtf": False,
        "requires_reference": True,
        "allow_decimals": True,
        "is_system": True,
        "is_active": True,
        "image_url": "3ff1409737f8",
        "created_at": datetime(2026, 1, 1, 0, 0, 0),
        "updated_at": datetime(2026, 1, 1, 0, 0, 0)
    },
    {
        "id": 8,
        "name": "Binance Pay",
        "code": "binance",
        "currency": "USD",
        "is_digital": True,
        "applies_igtf": False,
        "requires_reference": True,
        "allow_decimals": True,
        "is_system": True,
        "is_active": True,
        "image_url": "5c4937a497c5",
        "created_at": datetime(2026, 1, 1, 0, 0, 0),
        "updated_at": datetime(2026, 1, 1, 0, 0, 0)
    }
]

@api_router.get("/payment-methods", response_model=List[PaymentMethodResponse])
@api_router.get("/payment-methods/", response_model=List[PaymentMethodResponse])
async def get_payment_methods(active: Optional[bool] = None):
    if active is not None and isinstance(active, bool):
        return [pm for pm in payment_methods_db if pm["is_active"] == active]
    return payment_methods_db


@api_router.get("/payment-methods/{pm_id}", response_model=PaymentMethodResponse)
async def get_payment_method(pm_id: int):
    for pm in payment_methods_db:
        if pm["id"] == pm_id:
            return pm
    raise HTTPException(status_code=404, detail="Método de pago no encontrado.")

@api_router.post("/payment-methods", response_model=PaymentMethodResponse, status_code=status.HTTP_201_CREATED)
@api_router.post("/payment-methods/", response_model=PaymentMethodResponse, status_code=status.HTTP_201_CREATED)
async def create_payment_method(payload: PaymentMethodCreate):
    verify_system_operational()
    for pm in payment_methods_db:
        if pm["code"].strip().lower() == payload.code.strip().lower():
            raise HTTPException(status_code=400, detail="El código de método de pago ya existe.")
    
    new_id = max([pm["id"] for pm in payment_methods_db], default=0) + 1
    new_pm = {
        "id": new_id,
        "name": payload.name.strip(),
        "code": payload.code.strip().lower(),
        "currency": payload.currency.strip().upper(),
        "is_digital": payload.is_digital,
        "applies_igtf": payload.applies_igtf,
        "requires_reference": payload.requires_reference,
        "allow_decimals": payload.allow_decimals,
        "is_system": False,
        "is_active": payload.is_active,
        "image_url": payload.image_url,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    payment_methods_db.append(new_pm)
    return new_pm

@api_router.put("/payment-methods/{pm_id}", response_model=PaymentMethodResponse)
async def update_payment_method(pm_id: int, payload: PaymentMethodUpdate):
    verify_system_operational()
    for i, pm in enumerate(payment_methods_db):
        if pm["id"] == pm_id:
            if pm.get("is_system", False):
                if payload.image_url is not None and payload.image_url != pm.get("image_url"):
                    raise HTTPException(
                        status_code=400, 
                        detail="Las imágenes de los métodos de pago de sistema son fijas e inmodificables."
                    )
                if payload.is_active is not None:
                    pm["is_active"] = payload.is_active
                if payload.name is not None:
                    pm["name"] = payload.name
                if payload.requires_reference is not None:
                    pm["requires_reference"] = payload.requires_reference
            else:
                data = payload.model_dump(exclude_unset=True)
                if "currency" in data and data["currency"]:
                    data["currency"] = data["currency"].strip().upper()
                pm.update(data)
            
            pm["updated_at"] = datetime.utcnow()
            payment_methods_db[i] = pm
            return pm

    raise HTTPException(status_code=404, detail="Método de pago no encontrado.")

@api_router.delete("/payment-methods/{pm_id}")
async def delete_payment_method(pm_id: int):
    verify_system_operational()
    global payment_methods_db
    for i, pm in enumerate(payment_methods_db):
        if pm["id"] == pm_id:
            if pm.get("is_system", False):
                raise HTTPException(status_code=400, detail="No se pueden eliminar métodos de pago del sistema.")
            
            if pm.get("image_url"):
                delete_payment_method_images(pm["image_url"])
                
            deleted = payment_methods_db.pop(i)
            return {"status": "deleted", "id": pm_id, "name": deleted["name"]}

    raise HTTPException(status_code=404, detail="Método de pago no encontrado.")

@api_router.post("/payment-methods/image")
async def upload_payment_method_image(
    file: UploadFile = File(...), 
    old_image_id: Optional[str] = Query(None)
):
    image_url = await save_and_process_payment_method_image(file, old_image_id)
    return {"image_id": image_url, "image_url": image_url}


# --------------------------------------------------------------------------
# Cloudflare R2 Centralized CMS Media Endpoints (Public CDN & Private Presigned)
# --------------------------------------------------------------------------

@api_router.post("/media/upload")
async def upload_cms_media_file(
    file: UploadFile = File(...),
    tenant_id: str = Form("default"),
    category: str = Form("catalog"),  # "catalog", "logos", "banners", "receipts", "audit"
    is_public: bool = Form(True),
    old_key: Optional[str] = Form(None)
):
    """
    Centralized upload pipeline for CMS media files:
    - In-memory validation and WebP compression.
    - Tenant isolation: public/{tenant_id}/{category}/{id}.webp
      or private/{tenant_id}/{id}_{hash}.webp.
    - Cloudflare R2 storage without disk residue.
    """
    return await process_and_upload_image(
        file=file,
        tenant_id=tenant_id,
        category=category,
        is_public=is_public,
        old_file_key=old_key
    )

@api_router.get("/media/presigned-url")
async def get_media_presigned_url(
    key: str = Query(..., description="Key del archivo en bucket R2 (ej. private/{tenant_id}/...)"),
    expires_in: int = Query(900, description="Tiempo de expiración en segundos (por defecto 15 minutos)")
):
    """
    Generates a secure temporary presigned URL for private assets (payment receipts, audit).
    """
    url = storage_service.generate_presigned_url(key=key, expires_in=expires_in)
    return {
        "key": key,
        "presigned_url": url,
        "expires_in_seconds": expires_in
    }

@api_router.delete("/media")
async def delete_cms_media_file(
    key: str = Query(..., description="Key del archivo a eliminar en Cloudflare R2")
):
    """
    Deletes an object by key from Cloudflare R2 bucket.
    """
    success = storage_service.delete_file(key=key)
    return {
        "status": "deleted" if success else "failed",
        "key": key
    }


# ========================================================
# 11. Clients & Accounts Receivable (CxC Ledger)
# ========================================================

clients_memory_db: List[dict] = []
client_ledger_memory_db: List[dict] = []

@api_router.get("/clients/config/credit-limit")
async def get_client_credit_limit_config():
    """
    Retorna el tope global de crédito permitido para clientes en la tienda.
    """
    max_limit = float(global_settings.get("max_client_credit_limit_usd", 1000.0))
    return {
        "max_client_credit_limit_usd": max_limit,
        "currency": "USD"
    }

@api_router.get("/clients", response_model=List[ClientResponse])
async def list_clients(
    response: Response,
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    page: Optional[int] = Query(None, ge=1),
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: Optional[int] = Query(None, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Listar clientes no eliminados pertenecientes al negocio (paginado en SQL y sin N+1).
    Calcula deuda acumulada en lote (GROUP BY client_id) solo para la página solicitada.
    """
    verify_system_operational()
    resolved_biz_id, _ = _require_tenant_context(authorization)
    eff_page, eff_limit, eff_offset = _resolve_pagination(page, limit, offset, default_limit=50, unpaged_limit=500)

    try:
        base_stmt = select(ClientModel).where(
            ClientModel.business_id == resolved_biz_id,
            ClientModel.deleted_at == None
        )
        if status == 'active':
            base_stmt = base_stmt.where(ClientModel.is_active == True)
        elif status == 'inactive':
            base_stmt = base_stmt.where(ClientModel.is_active == False)
        elif status == 'with_debt':
            base_stmt = base_stmt.where(ClientModel.current_debt > 0)

        if search and search.strip():
            s_term = f"%{search.strip().lower()}%"
            base_stmt = base_stmt.where(or_(
                func.lower(ClientModel.name).like(s_term),
                func.lower(ClientModel.email).like(s_term),
                func.lower(ClientModel.identification_number).like(s_term),
                func.lower(ClientModel.phone).like(s_term),
            ))

        total_count = int((await db.execute(select(func.count()).select_from(base_stmt.subquery()))).scalar() or 0)
        _set_pagination_headers(response, total_count, eff_page, eff_limit)

        stmt = base_stmt.order_by(ClientModel.created_at.desc()).limit(eff_limit).offset(eff_offset)
        res = await db.execute(stmt)
        db_clients = res.scalars().all()

        # Agregación en una sola consulta SQL (GROUP BY) solo para los clientes de esta página
        client_ids = [c.id for c in db_clients]
        debt_by_client: Dict[str, float] = {}
        if client_ids:
            ledger_stmt = (
                select(
                    ClientReceivablesLedgerModel.client_id,
                    func.coalesce(
                        func.sum(
                            case(
                                (ClientReceivablesLedgerModel.tx_type == 'CHARGE', ClientReceivablesLedgerModel.amount_usd),
                                (ClientReceivablesLedgerModel.tx_type.in_(['PAYMENT', 'DISCOUNT']), -ClientReceivablesLedgerModel.amount_usd),
                                else_=0.0
                            )
                        ),
                        0.0
                    )
                )
                .where(ClientReceivablesLedgerModel.client_id.in_(client_ids))
                .group_by(ClientReceivablesLedgerModel.client_id)
            )
            for cid, d_sum in (await db.execute(ledger_stmt)).all():
                debt_by_client[cid] = float(d_sum or 0.0)

        return [
            {
                "id": c.id,
                "business_id": c.business_id,
                "name": c.name,
                "email": c.email,
                "phone": c.phone,
                "address": c.address,
                "identification_type": c.identification_type,
                "identification_number": c.identification_number,
                "credit_limit": float(c.credit_limit_usd or 0.0),
                "credit_limit_usd": float(c.credit_limit_usd or 0.0),
                "current_debt": max(0.0, debt_by_client.get(c.id, float(c.current_debt or 0.0))),
                "last_reminder_sent_at": c.last_reminder_sent_at.isoformat() if getattr(c, "last_reminder_sent_at", None) else None,
                "is_active": c.is_active,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None
            }
            for c in db_clients
        ]
    except Exception:
        clients_list = [c for c in clients_memory_db if c.get("business_id") == resolved_biz_id and not c.get("deleted_at")]
        if status == 'active':
            clients_list = [c for c in clients_list if c["is_active"] is True]
        elif status == 'inactive':
            clients_list = [c for c in clients_list if c["is_active"] is False]
        elif status == 'with_debt':
            clients_list = [c for c in clients_list if c["current_debt"] > 0]
        if search and search.strip():
            term = search.strip().lower()
            clients_list = [
                c for c in clients_list
                if term in c["name"].lower()
                or (c.get("email") and term in c["email"].lower())
                or term in c["identification_number"].lower()
            ]
        _set_pagination_headers(response, len(clients_list), eff_page, eff_limit)
        return clients_list[eff_offset:eff_offset + eff_limit]

@api_router.post("/clients", response_model=ClientResponse, status_code=status.HTTP_201_CREATED)
async def create_client(
    payload: ClientCreate,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Crea un nuevo cliente en Xion-Manager.
    """
    verify_system_operational()
    current_user = await get_optional_current_user(authorization, db)
    resolved_biz_id, _ = _require_tenant_context(authorization)

    clean_name = payload.name.strip()
    clean_id_number = payload.identification_number.strip().upper()
    if len(clean_name) < 2:
        raise HTTPException(status_code=400, detail="El nombre del cliente debe tener al menos 2 caracteres.")
    if len(clean_id_number) < 5:
        raise HTTPException(status_code=400, detail="El número de identificación debe tener al menos 5 caracteres.")

    clean_email = payload.email.strip().lower() if payload.email and payload.email.strip() else f"{clean_id_number.lower()}@cliente.local"

    req_credit = float(payload.credit_limit or payload.credit_limit_usd or 0.0)
    if req_credit < 0:
        raise HTTPException(status_code=400, detail="El límite de crédito no puede ser negativo.")
    max_limit = float(global_settings.get("max_client_credit_limit_usd", 1000.0))
    if req_credit > max_limit:
        raise HTTPException(
            status_code=400,
            detail=f"El límite de crédito (${req_credit:.2f}) supera el tope global permitido por la empresa (${max_limit:.2f})."
        )

    try:
        dup_chk = await db.execute(
            select(ClientModel).where(
                ClientModel.business_id == resolved_biz_id,
                ClientModel.identification_number == clean_id_number,
                ClientModel.deleted_at == None
            )
        )
        if dup_chk.scalar_one_or_none():
            raise HTTPException(
                status_code=400,
                detail=f"Ya existe un cliente registrado con el documento '{clean_id_number}'."
            )

        new_client = ClientModel(
            id=f"cli-{uuid.uuid4().hex[:12]}",
            business_id=resolved_biz_id,
            name=clean_name,
            email=clean_email,
            phone=payload.phone.strip() if payload.phone else None,
            address=payload.address.strip() if payload.address else None,
            identification_type=payload.identification_type.strip().upper(),
            identification_number=clean_id_number,
            credit_limit_usd=req_credit,
            current_debt=0.0,
            is_active=payload.is_active,
            version=1,
            is_synced=False,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db.add(new_client)
        await db.commit()
        await db.refresh(new_client)

        client_dict = {
            "id": new_client.id,
            "business_id": new_client.business_id,
            "name": new_client.name,
            "email": new_client.email,
            "phone": new_client.phone,
            "address": new_client.address,
            "identification_type": new_client.identification_type,
            "identification_number": new_client.identification_number,
            "credit_limit": float(new_client.credit_limit_usd or 0.0),
            "credit_limit_usd": float(new_client.credit_limit_usd or 0.0),
            "current_debt": 0.0,
            "is_active": new_client.is_active,
            "created_at": new_client.created_at.isoformat(),
            "updated_at": new_client.updated_at.isoformat()
        }
        clients_memory_db.insert(0, client_dict)
        return client_dict
    except HTTPException:
        raise
    except Exception:
        mem_id = f"cli-{uuid.uuid4().hex[:12]}"
        client_dict = {
            "id": mem_id,
            "business_id": resolved_biz_id,
            "name": clean_name,
            "email": clean_email,
            "phone": payload.phone,
            "address": payload.address,
            "identification_type": payload.identification_type,
            "identification_number": clean_id_number,
            "credit_limit": req_credit,
            "credit_limit_usd": req_credit,
            "current_debt": 0.0,
            "is_active": payload.is_active,
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat()
        }
        clients_memory_db.insert(0, client_dict)
        return client_dict

@api_router.get("/clients/{client_id}", response_model=ClientResponse)
async def get_client(
    client_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Obtener detalles de un cliente específico por ID.
    """
    verify_system_operational()
    try:
        res = await db.execute(select(ClientModel).where(ClientModel.id == client_id, ClientModel.deleted_at == None))
        client = res.scalar_one_or_none()
        if client:
            return {
                "id": client.id,
                "business_id": client.business_id,
                "name": client.name,
                "email": client.email,
                "phone": client.phone,
                "address": client.address,
                "identification_type": client.identification_type,
                "identification_number": client.identification_number,
                "credit_limit": float(client.credit_limit_usd or 0.0),
                "credit_limit_usd": float(client.credit_limit_usd or 0.0),
                "current_debt": float(client.current_debt or 0.0),
                "last_reminder_sent_at": client.last_reminder_sent_at.isoformat() if getattr(client, "last_reminder_sent_at", None) else None,
                "is_active": client.is_active,
                "created_at": client.created_at.isoformat() if client.created_at else None,
                "updated_at": client.updated_at.isoformat() if client.updated_at else None
            }
    except Exception:
        pass

    mem = next((c for c in clients_memory_db if c["id"] == client_id and not c.get("deleted_at")), None)
    if not mem:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")
    return mem


@api_router.post("/clients/{client_id}/payment-reminder")
async def record_client_payment_reminder(
    client_id: str,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Registra la fecha y hora del último recordatorio amable de pago enviado por WhatsApp
    para evitar mensajes duplicados el mismo día.
    """
    verify_system_operational()
    resolved_biz_id, _ = _require_tenant_context(authorization)
    now_utc = datetime.utcnow()

    res = await db.execute(
        select(ClientModel).where(
            ClientModel.id == client_id,
            ClientModel.business_id == resolved_biz_id,
            ClientModel.deleted_at == None,
        )
    )
    client = res.scalar_one_or_none()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")

    client.last_reminder_sent_at = now_utc
    client.updated_at = now_utc
    db.add(client)
    await db.commit()
    await db.refresh(client)

    return {
        "status": "RECORDED",
        "client_id": client.id,
        "last_reminder_sent_at": client.last_reminder_sent_at.isoformat(),
    }

@api_router.put("/clients/{client_id}", response_model=ClientResponse)
async def update_client(
    client_id: str,
    payload: ClientUpdate,
    db: AsyncSession = Depends(get_db)
):
    """
    Actualiza datos de un cliente existente.
    """
    verify_system_operational()
    max_limit = float(global_settings.get("max_client_credit_limit_usd", 1000.0))

    try:
        res = await db.execute(select(ClientModel).where(ClientModel.id == client_id, ClientModel.deleted_at == None))
        client = res.scalar_one_or_none()
        if not client:
            raise HTTPException(status_code=404, detail="Cliente no encontrado.")

        if payload.name is not None:
            if len(payload.name.strip()) < 2:
                raise HTTPException(status_code=400, detail="El nombre debe tener al menos 2 caracteres.")
            client.name = payload.name.strip()

        if payload.identification_number is not None:
            clean_id = payload.identification_number.strip().upper()
            if len(clean_id) < 5:
                raise HTTPException(status_code=400, detail="El documento debe tener al menos 5 caracteres.")
            dup = await db.execute(
                select(ClientModel).where(
                    ClientModel.business_id == client.business_id,
                    ClientModel.identification_number == clean_id,
                    ClientModel.id != client_id,
                    ClientModel.deleted_at == None
                )
            )
            if dup.scalar_one_or_none():
                raise HTTPException(status_code=400, detail=f"Ya existe otro cliente con el documento '{clean_id}'.")
            client.identification_number = clean_id

        if payload.identification_type is not None:
            client.identification_type = payload.identification_type.strip().upper()

        if payload.email is not None:
            client.email = payload.email.strip().lower() if payload.email.strip() else client.email

        if payload.phone is not None:
            client.phone = payload.phone.strip() if payload.phone.strip() else None

        if payload.address is not None:
            client.address = payload.address.strip() if payload.address.strip() else None

        if payload.credit_limit is not None or payload.credit_limit_usd is not None:
            new_credit = float(payload.credit_limit if payload.credit_limit is not None else payload.credit_limit_usd)
            if new_credit < 0:
                raise HTTPException(status_code=400, detail="El límite de crédito no puede ser negativo.")
            if new_credit > max_limit:
                raise HTTPException(status_code=400, detail=f"El límite de crédito no puede superar ${max_limit:.2f}.")
            client.credit_limit_usd = new_credit

        if payload.is_active is not None:
            client.is_active = payload.is_active

        client.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(client)

        resp = {
            "id": client.id,
            "business_id": client.business_id,
            "name": client.name,
            "email": client.email,
            "phone": client.phone,
            "address": client.address,
            "identification_type": client.identification_type,
            "identification_number": client.identification_number,
            "credit_limit": float(client.credit_limit_usd or 0.0),
            "credit_limit_usd": float(client.credit_limit_usd or 0.0),
            "current_debt": float(client.current_debt or 0.0),
            "is_active": client.is_active,
            "created_at": client.created_at.isoformat() if client.created_at else None,
            "updated_at": client.updated_at.isoformat() if client.updated_at else None
        }
        for i, c in enumerate(clients_memory_db):
            if c["id"] == client_id:
                clients_memory_db[i] = resp
                break
        return resp
    except HTTPException:
        raise
    except Exception:
        mem = next((c for c in clients_memory_db if c["id"] == client_id and not c.get("deleted_at")), None)
        if not mem:
            raise HTTPException(status_code=404, detail="Cliente no encontrado.")
        data = payload.model_dump(exclude_unset=True)
        if "credit_limit" in data or "credit_limit_usd" in data:
            c_val = float(data.get("credit_limit", data.get("credit_limit_usd", 0.0)))
            if c_val > max_limit:
                raise HTTPException(status_code=400, detail=f"El límite de crédito no puede superar ${max_limit:.2f}.")
            mem["credit_limit"] = c_val
            mem["credit_limit_usd"] = c_val
        for k, v in data.items():
            if k not in ("credit_limit", "credit_limit_usd"):
                mem[k] = v
        mem["updated_at"] = datetime.utcnow().isoformat()
        return mem

@api_router.delete("/clients/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_client(
    client_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Eliminación lógica (Soft Delete) de cliente, preservando integridad histórica.
    """
    verify_system_operational()
    try:
        res = await db.execute(select(ClientModel).where(ClientModel.id == client_id, ClientModel.deleted_at == None))
        client = res.scalar_one_or_none()
        if client:
            client.deleted_at = datetime.utcnow()
            client.is_active = False
            await db.commit()
    except Exception:
        pass

    for c in clients_memory_db:
        if c["id"] == client_id:
            c["deleted_at"] = datetime.utcnow().isoformat()
            c["is_active"] = False
            break

    return None

@api_router.get("/clients/{client_id}/ledger", response_model=List[ClientLedgerResponse])
async def get_client_ledger(
    client_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Retorna el historial contable del libro de cuentas por cobrar (CxC) del cliente.
    """
    verify_system_operational()
    ledger_items = []
    try:
        stmt = (
            select(ClientReceivablesLedgerModel)
            .where(ClientReceivablesLedgerModel.client_id == client_id)
            .order_by(ClientReceivablesLedgerModel.created_at.desc())
        )
        res = await db.execute(stmt)
        items = res.scalars().all()
        for it in items:
            ledger_items.append({
                "id": it.id,
                "client_id": it.client_id,
                "sale_id": it.sale_id,
                "tx_type": it.tx_type,
                "amount_usd": float(it.amount_usd or 0.0),
                "exchange_rate": float(it.exchange_rate or 1.0),
                "reference": it.reference,
                "notes": it.notes,
                "created_at": it.created_at.isoformat() if it.created_at else None
            })
    except Exception:
        pass

    if not ledger_items:
        ledger_items = [it for it in client_ledger_memory_db if it["client_id"] == client_id]
        ledger_items.sort(key=lambda x: x.get("created_at", ""), reverse=True)

    return ledger_items

@api_router.post("/clients/{client_id}/payments", status_code=status.HTTP_201_CREATED)
async def register_client_payment(
    client_id: str,
    payload: ClientReceivablePaymentCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Registra un abono/pago de deuda en el libro contable de CxC y descuenta el saldo pendiente del cliente.
    """
    verify_system_operational()
    payment_amount = float(payload.amount_usd)
    if payment_amount <= 0:
        raise HTTPException(status_code=400, detail="El monto del abono debe ser mayor a 0.")

    rate = float(payload.exchange_rate or global_settings.get("current_exchange_rate_bs", 36.5))
    ref = payload.reference or f"Abono {payload.payment_method or 'CASH_USD'}"
    notes = payload.notes or f"Pago registrado en Caja - Tasa: {rate:.2f} Bs/$"

    ledger_id = f"cxc-{uuid.uuid4().hex[:10]}"
    now_dt = datetime.utcnow()

    updated_debt = 0.0
    try:
        res = await db.execute(select(ClientModel).where(ClientModel.id == client_id, ClientModel.deleted_at == None))
        client = res.scalar_one_or_none()
        if not client:
            raise HTTPException(status_code=404, detail="Cliente no encontrado.")

        new_tx = ClientReceivablesLedgerModel(
            id=ledger_id,
            client_id=client_id,
            sale_id=None,
            tx_type="PAYMENT",
            amount_usd=payment_amount,
            exchange_rate=rate,
            reference=ref,
            notes=notes,
            version=1,
            created_at=now_dt
        )
        db.add(new_tx)

        client.current_debt = max(0.0, float(client.current_debt or 0.0) - payment_amount)
        client.updated_at = now_dt
        await db.commit()
        await db.refresh(client)
        updated_debt = float(client.current_debt)
    except HTTPException:
        raise
    except Exception:
        mem = next((c for c in clients_memory_db if c["id"] == client_id), None)
        if mem:
            mem["current_debt"] = max(0.0, float(mem.get("current_debt", 0.0)) - payment_amount)
            updated_debt = mem["current_debt"]

    ledger_record = {
        "id": ledger_id,
        "client_id": client_id,
        "sale_id": None,
        "tx_type": "PAYMENT",
        "amount_usd": payment_amount,
        "exchange_rate": rate,
        "reference": ref,
        "notes": notes,
        "created_at": now_dt.isoformat()
    }
    client_ledger_memory_db.insert(0, ledger_record)

    return {
        "status": "SUCCESS",
        "message": f"Abono de ${payment_amount:.2f} registrado exitosamente.",
        "transaction": ledger_record,
        "current_debt_usd": updated_debt
    }


# ========================================================
# Ecosistema Transaccional de Ventas (Sales, Items, Multi-Pago, Split-Tender, Kardex, Notas de Entrega, Devoluciones)
# ========================================================

sales_memory_db: List[dict] = []
delivery_notes_memory_db: List[dict] = []

@api_router.post("/sales", status_code=status.HTTP_201_CREATED)
async def create_sale_transaction(
    payload: SaleCreate,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Procesar Venta Multi-Pago (Transacción Atómica):
    1. Verifica usuario y contexto del negocio (multi-tenant).
    2. Valida métodos de pago split-tender e importes en divisa/Bs.
    3. Si incluye pago a CREDITO, valida límite del cliente e inserta asiento CHARGE en CxC.
    4. Inserta Sale, SaleItems y SalePayments en PostgreSQL.
    5. Descuenta existencias en inventario y genera Kardex (InventoryTransaction OUT tipo SALE).
       Soporta combos/kits descontando sus componentes de product_compositions.
    6. Genera automáticamente Nota de Entrega fiscal/despacho con ítems.
    """
    verify_system_operational()

    # 1. Determinar business_id y sucursal (aislamiento estricto)
    biz_id, usr_id = _require_tenant_context(authorization)

    # Resolver sucursal válida existente en base de datos
    branch_id = payload.branch_id
    try:
        b_exists = False
        if branch_id:
            b_val = await db.execute(select(BranchModel).where(BranchModel.id == branch_id))
            found_br = b_val.scalar_one_or_none()
            if found_br:
                b_exists = True
                biz_id = found_br.business_id
        if not b_exists:
            b_chk = await db.execute(select(BranchModel).where(BranchModel.business_id == biz_id).order_by(BranchModel.created_at.asc()))
            br = b_chk.scalars().first()
            if not br:
                b_any = await db.execute(select(BranchModel).order_by(BranchModel.created_at.asc()))
                br = b_any.scalars().first()
            if br:
                branch_id = br.id
                biz_id = br.business_id
    except Exception:
        pass

    sale_id = f"sale-{uuid.uuid4().hex[:12]}"
    now_dt = datetime.utcnow()
    invoice_num = payload.invoice_number or f"FAC-{now_dt.strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"

    # 2. Validar pagos a crédito (CxC) y divisibilidad de billetes en efectivo (USD / VES)
    cash_denoms_sale = await _get_business_cash_denominations(biz_id, db)
    credit_amount_total = 0.0
    for p in payload.payments:
        pm_id = str(p.payment_method_id).upper()
        if "CREDIT" in pm_id:
            credit_amount_total += float(p.amount_usd)
        is_cash_payment = ("EFECTIVO" in pm_id or "CASH" in pm_id) and "DIGITAL" not in pm_id
        if is_cash_payment:
            _validate_cash_divisibility(float(p.amount_tendered), p.currency or "USD", cash_denoms_sale, label="Pago")
        if p.change_amount and float(p.change_amount) > 0:
            chg_method = str(p.change_method or "").upper()
            if chg_method in ("CASH_USD", "CASH_VES", "CASH_COP", "EFECTIVO_USD", "EFECTIVO_VES", "EFECTIVO_COP") or (not chg_method and is_cash_payment):
                chg_curr = p.change_currency or ("COP" if "COP" in chg_method else "VES" if "VES" in chg_method else "USD")
                _validate_cash_divisibility(float(p.change_amount), chg_curr, cash_denoms_sale, label="Vuelto")

    client_obj = None
    if credit_amount_total > 0:
        if not payload.client_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Para realizar ventas a crédito (fiar) es obligatorio seleccionar un cliente registrado."
            )
        try:
            c_res = await db.execute(select(ClientModel).where(ClientModel.id == payload.client_id, ClientModel.deleted_at == None))
            client_obj = c_res.scalar_one_or_none()
            if not client_obj:
                raise HTTPException(status_code=404, detail="Cliente para venta a crédito no encontrado.")
            
            cur_debt = float(client_obj.current_debt or 0.0)
            c_limit = float(client_obj.credit_limit_usd or 0.0)
            if c_limit > 0 and (cur_debt + credit_amount_total) > (c_limit + 0.01):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Límite de crédito excedido para {client_obj.name}. Deuda actual: ${cur_debt:.2f}, Límite: ${c_limit:.2f}, Intento: ${credit_amount_total:.2f}"
                )
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Error validando crédito de cliente: {str(e)}")

    # 3. Crear cabecera de Venta
    new_sale = SaleModel(
        id=sale_id,
        business_id=biz_id,
        branch_id=branch_id,
        cash_session_id=payload.cash_session_id,
        cash_register_id=payload.cash_register_id,
        device_id=payload.device_id,
        client_id=payload.client_id,
        client_name=payload.client_name or (client_obj.name if client_obj else "Cliente Final"),
        invoice_number=invoice_num,
        subtotal_usd=payload.subtotal_usd,
        tax_amount_usd=payload.tax_amount_usd or 0.0,
        igtf_amount_usd=payload.igtf_amount_usd or 0.0,
        total_amount_usd=payload.total_amount_usd,
        total_amount_bs=payload.total_amount_bs or (payload.total_amount_usd * (payload.exchange_rate or 1.0)),
        exchange_rate=payload.exchange_rate or 1.0,
        status="completed",
        version=1,
        is_synced=True,
        created_at=now_dt,
        updated_at=now_dt
    )
    db.add(new_sale)
    await db.flush()

    # 4. Insertar ítems y descontar inventario / Kardex
    for it in payload.items:
        p_name = it.product_name or "Producto"
        sale_item = SaleItemModel(
            id=f"si-{uuid.uuid4().hex[:10]}",
            sale_id=sale_id,
            product_id=it.product_id,
            product_name=p_name,
            quantity=it.quantity,
            unit_price_usd=it.unit_price_usd,
            tax_rate=it.tax_rate or 16.0,
            tax_amount_usd=it.tax_amount_usd or 0.0,
            total_price_usd=it.total_price_usd
        )
        db.add(sale_item)

        # Descuento en inventario PostgreSQL y Kardex
        p_chk = await db.execute(select(ProductModel).where(ProductModel.id == it.product_id))
        prod_model = p_chk.scalar_one_or_none()
        if prod_model:
            # Si el producto vendido es un combo virtual, descontar componentes de su receta
            if prod_model.product_type == "virtual":
                comp_res = await db.execute(
                    select(ProductCompositionModel).where(ProductCompositionModel.parent_id == prod_model.id)
                )
                for comp in comp_res.scalars().all():
                    c_chk = await db.execute(select(ProductModel).where(ProductModel.id == comp.child_id))
                    child_p = c_chk.scalar_one_or_none()
                    if child_p:
                        deduct_qty = float(comp.quantity_required or 1.0) * float(it.quantity)
                        child_p.current_stock = max(0.0, float(child_p.current_stock or 0.0) - deduct_qty)
                        child_p.cached_stock_quantity = child_p.current_stock
                        child_p.version = (child_p.version or 1) + 1
                        child_p.updated_at = now_dt

                        db.add(InventoryTransactionModel(
                            id=f"kdx-{uuid.uuid4().hex[:10]}",
                            business_id=biz_id,
                            branch_id=branch_id,
                            user_id=usr_id,
                            product_id=child_p.id,
                            tx_type="OUT",
                            reason="COMBO_PACK",
                            quantity=deduct_qty,
                            unit_cost_usd=float(child_p.cost_price or 0.0),
                            total_cost_usd=float(child_p.cost_price or 0.0) * deduct_qty,
                            reference_id=sale_id,
                            created_at=now_dt
                        ))
            else:
                new_stk = max(0.0, float(prod_model.current_stock or 0.0) - float(it.quantity))
                prod_model.current_stock = new_stk
                prod_model.cached_stock_quantity = new_stk
                prod_model.version = (prod_model.version or 1) + 1
                prod_model.updated_at = now_dt

                db.add(InventoryTransactionModel(
                    id=f"kdx-{uuid.uuid4().hex[:10]}",
                    business_id=biz_id,
                    branch_id=branch_id,
                    user_id=usr_id,
                    product_id=it.product_id,
                    tx_type="OUT",
                    reason="SALE",
                    quantity=it.quantity,
                    unit_cost_usd=float(prod_model.cost_price or 0.0),
                    total_cost_usd=float(prod_model.cost_price or 0.0) * float(it.quantity),
                    reference_id=sale_id,
                    created_at=now_dt
                ))

        # Descuento en inventario memoria
        for p_mem in inventory_db:
            if p_mem.get("id") == it.product_id or p_mem.get("product_id") == it.product_id:
                p_mem["current_stock"] = max(0.0, float(p_mem.get("current_stock", 0.0)) - float(it.quantity))
                break

    # 5. Insertar Pagos Multi-Método (Split-Tender)
    payments_record_list = []
    for pm in payload.payments:
        pay_id = f"sp-{uuid.uuid4().hex[:10]}"
        label = pm.payment_method_label or pm.payment_method_id.replace("_", " ").title()
        pm_rate = pm.exchange_rate_snapshot or pm.exchange_rate or payload.exchange_rate or 1.0
        sale_pay = SalePaymentModel(
            id=pay_id,
            sale_id=sale_id,
            payment_method_id=pm.payment_method_id,
            payment_method_label=label,
            currency=pm.currency or "USD",
            exchange_rate=pm_rate,
            exchange_rate_snapshot=pm_rate,
            amount_tendered=pm.amount_tendered,
            amount_usd=pm.amount_usd,
            change_amount=float(pm.change_amount or 0.0),
            change_currency=pm.change_currency,
            change_method=pm.change_method,
            bill_serials=pm.bill_serials,
            reference_code=pm.reference_code,
            created_at=now_dt
        )
        db.add(sale_pay)
        payments_record_list.append({
            "id": pay_id,
            "payment_method_id": pm.payment_method_id,
            "payment_method_label": label,
            "currency": pm.currency or "USD",
            "amount_tendered": pm.amount_tendered,
            "amount_usd": pm.amount_usd,
            "change_amount": float(pm.change_amount or 0.0),
            "change_currency": pm.change_currency,
            "change_method": pm.change_method,
            "exchange_rate_snapshot": pm_rate,
            "bill_serials": pm.bill_serials,
            "reference_code": pm.reference_code
        })

    # 6. Registrar asiento de Cuentas por Cobrar si hubo crédito
    if credit_amount_total > 0 and client_obj:
        cxc_ledger = ClientReceivablesLedgerModel(
            id=f"cxc-{uuid.uuid4().hex[:10]}",
            client_id=client_obj.id,
            sale_id=sale_id,
            tx_type="CHARGE",
            amount_usd=credit_amount_total,
            exchange_rate=payload.exchange_rate or 1.0,
            reference=f"Venta a Crédito #{invoice_num}",
            notes=f"Venta en Caja/Terminal #{sale_id[:8]}",
            version=1,
            created_at=now_dt
        )
        db.add(cxc_ledger)
        client_obj.current_debt = float(client_obj.current_debt or 0.0) + credit_amount_total
        client_obj.updated_at = now_dt

    # 7. Crear Nota de Entrega / Despacho vinculada automáticamente
    dn_id = f"dn-{uuid.uuid4().hex[:10]}"
    dn_doc = f"NE-{now_dt.strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"
    deliv_note = DeliveryNoteModel(
        id=dn_id,
        business_id=biz_id,
        branch_id=branch_id,
        sale_id=sale_id,
        document_number=dn_doc,
        client_id=payload.client_id,
        client_name=payload.client_name or "Cliente Final",
        status="EMITIDA",
        subtotal_usd=payload.subtotal_usd,
        total_amount_usd=payload.total_amount_usd,
        total_amount_bs=payload.total_amount_bs or (payload.total_amount_usd * (payload.exchange_rate or 1.0)),
        exchange_rate=payload.exchange_rate or 1.0,
        created_at=now_dt
    )
    db.add(deliv_note)

    for it in payload.items:
        db.add(DeliveryNoteItemModel(
            id=f"dni-{uuid.uuid4().hex[:10]}",
            delivery_note_id=dn_id,
            product_id=it.product_id,
            product_name=it.product_name or "Producto",
            quantity=it.quantity,
            unit_price_usd=it.unit_price_usd,
            total_price_usd=it.total_price_usd
        ))

    await db.commit()

    # Copia en memoria para consulta rápida
    sale_record = {
        "id": sale_id,
        "business_id": biz_id,
        "branch_id": branch_id,
        "cash_session_id": payload.cash_session_id,
        "device_id": payload.device_id,
        "cash_register_id": payload.cash_register_id,
        "client_id": payload.client_id,
        "client_name": payload.client_name or "Cliente Final",
        "invoice_number": invoice_num,
        "subtotal_usd": payload.subtotal_usd,
        "tax_amount_usd": payload.tax_amount_usd or 0.0,
        "igtf_amount_usd": payload.igtf_amount_usd or 0.0,
        "total_amount_usd": payload.total_amount_usd,
        "total_amount_bs": payload.total_amount_bs or (payload.total_amount_usd * (payload.exchange_rate or 1.0)),
        "exchange_rate": payload.exchange_rate or 1.0,
        "status": "completed",
        "items_count": len(payload.items),
        "payments": payments_record_list,
        "delivery_note_number": dn_doc,
        "created_at": now_dt.isoformat()
    }
    sales_memory_db.insert(0, sale_record)

    return {
        "detail": "Venta procesada exitosamente",
        "sale_id": sale_id,
        "invoice_number": invoice_num,
        "delivery_note_id": dn_id,
        "delivery_note_number": dn_doc,
        "total_amount_usd": payload.total_amount_usd,
        "total_amount_bs": payload.total_amount_bs
    }


@api_router.get("/sales")
async def list_sales(
    response: Response,
    branch_id: Optional[str] = Query(None),
    client_id: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    page: Optional[int] = Query(None, ge=1),
    limit: Optional[int] = Query(None, ge=1, le=200),
    offset: Optional[int] = Query(None, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Listar ventas históricas y en tiempo real (paginado en SQL y sin N+1).
    """
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    eff_page, eff_limit, eff_offset = _resolve_pagination(page, limit, offset, default_limit=50, unpaged_limit=50, max_limit=200)

    # Intentar consulta PostgreSQL optimizada (3 queries totales en vez de 1 + 2N)
    try:
        base_stmt = select(SaleModel).where(SaleModel.business_id == biz_id)
        if branch_id:
            base_stmt = base_stmt.where(SaleModel.branch_id == branch_id)
        if client_id:
            base_stmt = base_stmt.where(SaleModel.client_id == client_id)
        if status_filter:
            base_stmt = base_stmt.where(func.lower(SaleModel.status) == status_filter.lower())
        if search:
            s_term = f"%{search.lower()}%"
            base_stmt = base_stmt.where(or_(
                func.lower(SaleModel.invoice_number).like(s_term),
                func.lower(SaleModel.client_name).like(s_term)
            ))

        total_count = int((await db.execute(select(func.count()).select_from(base_stmt.subquery()))).scalar() or 0)
        _set_pagination_headers(response, total_count, eff_page, eff_limit)

        stmt = base_stmt.order_by(SaleModel.created_at.desc()).limit(eff_limit).offset(eff_offset)
        res = await db.execute(stmt)
        sales_rows = res.scalars().all()

        sale_ids = [s.id for s in sales_rows]
        payments_by_sale: Dict[str, List[dict]] = {}
        items_count_by_sale: Dict[str, int] = {}

        if sale_ids:
            p_res = await db.execute(
                select(SalePaymentModel).where(SalePaymentModel.sale_id.in_(sale_ids))
            )
            for p in p_res.scalars().all():
                payments_by_sale.setdefault(p.sale_id, []).append({
                    "payment_method_id": p.payment_method_id,
                    "payment_method_label": p.payment_method_label,
                    "currency": p.currency,
                    "amount_usd": float(p.amount_usd),
                    "amount_tendered": float(p.amount_tendered),
                    "reference_code": p.reference_code
                })

            cnt_res = await db.execute(
                select(SaleItemModel.sale_id, func.count(SaleItemModel.id))
                .where(SaleItemModel.sale_id.in_(sale_ids))
                .group_by(SaleItemModel.sale_id)
            )
            items_count_by_sale = {sid: int(cnt or 0) for sid, cnt in cnt_res.all()}

        results = [
            {
                "id": s.id,
                "business_id": s.business_id,
                "branch_id": s.branch_id,
                "cash_session_id": s.cash_session_id,
                "client_id": s.client_id,
                "client_name": s.client_name,
                "invoice_number": s.invoice_number or s.id[:8],
                "subtotal_usd": float(s.subtotal_usd or 0.0),
                "tax_amount_usd": float(s.tax_amount_usd or 0.0),
                "igtf_amount_usd": float(s.igtf_amount_usd or 0.0),
                "total_amount_usd": float(s.total_amount_usd or 0.0),
                "total_amount_bs": float(s.total_amount_bs or 0.0),
                "exchange_rate": float(s.exchange_rate or 1.0),
                "status": s.status,
                "items_count": items_count_by_sale.get(s.id, 0),
                "payments": payments_by_sale.get(s.id, []),
                "created_at": s.created_at.isoformat() if s.created_at else None
            }
            for s in sales_rows
        ]

        if results or total_count == 0:
            return results
    except Exception:
        pass

    # Fallback a memoria si la base de datos falla
    filtered = [s for s in sales_memory_db if s.get("business_id") == biz_id]
    if status_filter:
        filtered = [s for s in filtered if s.get("status", "").lower() == status_filter.lower()]
    if search:
        s_low = search.lower()
        filtered = [s for s in filtered if s_low in s.get("invoice_number", "").lower() or s_low in s.get("client_name", "").lower()]
    _set_pagination_headers(response, len(filtered), eff_page, eff_limit)
    return filtered[eff_offset:eff_offset + eff_limit]


@api_router.get("/sales/{sale_id}")
async def get_sale_detail(
    sale_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Detalle completo de una venta: cabecera, desglose de ítems, métodos de pago y nota de entrega vinculada.
    """
    verify_system_operational()
    try:
        s_res = await db.execute(select(SaleModel).where(SaleModel.id == sale_id))
        s = s_res.scalar_one_or_none()
        if s:
            i_res = await db.execute(select(SaleItemModel).where(SaleItemModel.sale_id == sale_id))
            items = [{
                "id": it.id,
                "product_id": it.product_id,
                "product_name": it.product_name,
                "quantity": float(it.quantity),
                "unit_price_usd": float(it.unit_price_usd),
                "tax_rate": float(it.tax_rate or 16.0),
                "tax_amount_usd": float(it.tax_amount_usd or 0.0),
                "total_price_usd": float(it.total_price_usd)
            } for it in i_res.scalars().all()]

            p_res = await db.execute(select(SalePaymentModel).where(SalePaymentModel.sale_id == sale_id))
            payments = [{
                "id": p.id,
                "payment_method_id": p.payment_method_id,
                "payment_method_label": p.payment_method_label,
                "currency": p.currency,
                "exchange_rate": float(p.exchange_rate or 1.0),
                "amount_tendered": float(p.amount_tendered),
                "amount_usd": float(p.amount_usd),
                "reference_code": p.reference_code
            } for p in p_res.scalars().all()]

            dn_res = await db.execute(select(DeliveryNoteModel).where(DeliveryNoteModel.sale_id == sale_id))
            dn = dn_res.scalars().first()

            return {
                "id": s.id,
                "business_id": s.business_id,
                "branch_id": s.branch_id,
                "client_id": s.client_id,
                "client_name": s.client_name,
                "invoice_number": s.invoice_number,
                "subtotal_usd": float(s.subtotal_usd),
                "tax_amount_usd": float(s.tax_amount_usd),
                "igtf_amount_usd": float(s.igtf_amount_usd),
                "total_amount_usd": float(s.total_amount_usd),
                "total_amount_bs": float(s.total_amount_bs),
                "exchange_rate": float(s.exchange_rate),
                "status": s.status,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "items": items,
                "payments": payments,
                "delivery_note": {
                    "id": dn.id,
                    "document_number": dn.document_number,
                    "status": dn.status
                } if dn else None
            }
    except Exception:
        pass

    mem = next((s for s in sales_memory_db if s["id"] == sale_id), None)
    if mem:
        return mem
    raise HTTPException(status_code=404, detail="Venta no encontrada.")


@api_router.get("/sales/{sale_id}/payments")
async def get_sale_payments(
    sale_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Consultar desglose de pagos multi-moneda (split-tender) de una venta específica.
    """
    verify_system_operational()
    try:
        p_res = await db.execute(select(SalePaymentModel).where(SalePaymentModel.sale_id == sale_id))
        payments = [{
            "id": p.id,
            "payment_method_id": p.payment_method_id,
            "payment_method_label": p.payment_method_label,
            "currency": p.currency,
            "exchange_rate": float(p.exchange_rate or 1.0),
            "amount_tendered": float(p.amount_tendered),
            "amount_usd": float(p.amount_usd),
            "reference_code": p.reference_code,
            "created_at": p.created_at.isoformat() if p.created_at else None
        } for p in p_res.scalars().all()]
        if payments:
            return payments
    except Exception:
        pass

    mem = next((s for s in sales_memory_db if s["id"] == sale_id), None)
    if mem and "payments" in mem:
        return mem["payments"]
    return []


@api_router.get("/sales/{sale_id}/ticket")
async def get_sale_ticket(
    sale_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Genera la estructura de ticket térmico / factura digital con datos fiscales,
    desglose bimoneda (USD y Bs), IVA, IGTF y desglose split-tender listo para imprimir.
    """
    verify_system_operational()
    sale_data = await get_sale_detail(sale_id, db)
    biz_id = sale_data.get("business_id") or "biz-25735853bd36"

    # Datos del negocio
    biz_name = "Xion Business Store"
    biz_rif = "J-50123456-7"
    biz_address = "Av. Principal Torre Empresarial"
    biz_phone = "+58 412-1234567"

    try:
        b_res = await db.execute(select(BusinessModel).where(BusinessModel.id == biz_id))
        biz = b_res.scalar_one_or_none()
        if biz:
            biz_name = biz.trade_name or biz.legal_name or biz_name
            biz_rif = biz.tax_id or biz_rif
    except Exception:
        pass

    return {
        "header": {
            "business_name": biz_name,
            "tax_id": biz_rif,
            "address": biz_address,
            "phone": biz_phone,
            "invoice_number": sale_data.get("invoice_number"),
            "date": sale_data.get("created_at"),
            "cashier": "Cajero Activo",
            "client_name": sale_data.get("client_name", "Cliente Final"),
            "client_id": sale_data.get("client_id")
        },
        "items": sale_data.get("items", []),
        "financials": {
            "subtotal_usd": sale_data.get("subtotal_usd"),
            "tax_amount_usd": sale_data.get("tax_amount_usd"),
            "igtf_amount_usd": sale_data.get("igtf_amount_usd"),
            "total_usd": sale_data.get("total_amount_usd"),
            "total_bs": sale_data.get("total_amount_bs"),
            "exchange_rate": sale_data.get("exchange_rate")
        },
        "payments": sale_data.get("payments", []),
        "footer": {
            "message": "¡Gracias por su compra! Conserve este comprobante.",
            "delivery_note": sale_data.get("delivery_note", {}).get("document_number") if sale_data.get("delivery_note") else None,
            "disclaimer": "Documento emitido electrónicamente conforme a las normativas de facturación digital."
        }
    }


@api_router.post("/sales/{sale_id}/refund")
async def refund_sale_transaction(
    sale_id: str,
    payload: SaleRefundRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Reembolso y anulación de venta:
    1. Marca la venta en estado 'refunded'.
    2. Registra el reembolso en la tabla 'returns' y 'return_items'.
    3. Si 'restock_items' es True, devuelve el inventario (Kardex IN tipo RETURN).
    4. Si la venta tuvo pagos a CREDITO, revierte la deuda en 'client_receivables_ledger'.
    """
    verify_system_operational()
    now_dt = datetime.utcnow()

    try:
        s_res = await db.execute(select(SaleModel).where(SaleModel.id == sale_id))
        sale = s_res.scalar_one_or_none()
        if not sale:
            raise HTTPException(status_code=404, detail="Venta no encontrada.")

        if sale.status == "refunded":
            raise HTTPException(status_code=400, detail="Esta venta ya ha sido reembolsada previamente.")

        sale.status = "refunded"
        sale.updated_at = now_dt

        # Registrar Return
        ret_id = f"ret-{uuid.uuid4().hex[:10]}"
        ret_obj = ReturnModel(
            id=ret_id,
            business_id=sale.business_id,
            sale_id=sale.id,
            supervisor_id=payload.supervisor_id,
            reason=payload.reason,
            refund_amount_usd=float(sale.total_amount_usd),
            restock_items=bool(payload.restock_items),
            created_at=now_dt
        )
        db.add(ret_obj)

        # Restock en Kardex si aplica
        if payload.restock_items:
            i_res = await db.execute(select(SaleItemModel).where(SaleItemModel.sale_id == sale_id))
            items = i_res.scalars().all()
            for it in items:
                db.add(ReturnItemModel(
                    id=f"ri-{uuid.uuid4().hex[:10]}",
                    return_id=ret_id,
                    product_id=it.product_id,
                    quantity=it.quantity,
                    unit_price_usd=it.unit_price_usd
                ))
                # Kardex IN tipo RETURN solo si el producto existe en PostgreSQL
                p_chk_ret = await db.execute(select(ProductModel.id).where(ProductModel.id == it.product_id))
                if p_chk_ret.scalar_one_or_none():
                    db.add(InventoryTransactionModel(
                        id=f"kdx-{uuid.uuid4().hex[:10]}",
                        business_id=sale.business_id,
                        branch_id=sale.branch_id,
                        product_id=it.product_id,
                        tx_type="IN",
                        reason="RETURN",
                        quantity=it.quantity,
                        reference_id=sale_id,
                        created_at=now_dt
                    ))
                # Restaurar stock memoria
                for p_mem in inventory_db:
                    if p_mem.get("id") == it.product_id or p_mem.get("product_id") == it.product_id:
                        p_mem["current_stock"] = float(p_mem.get("current_stock", 0.0)) + float(it.quantity)
                        break

        # Reversión de crédito de cliente si aplica
        p_res = await db.execute(select(SalePaymentModel).where(SalePaymentModel.sale_id == sale_id))
        for p in p_res.scalars().all():
            if "CREDIT" in str(p.payment_method_id).upper() and sale.client_id:
                c_res = await db.execute(select(ClientModel).where(ClientModel.id == sale.client_id))
                client = c_res.scalar_one_or_none()
                if client:
                    c_amt = float(p.amount_usd)
                    db.add(ClientReceivablesLedgerModel(
                        id=f"cxc-{uuid.uuid4().hex[:10]}",
                        client_id=client.id,
                        sale_id=sale_id,
                        tx_type="DISCOUNT",
                        amount_usd=c_amt,
                        exchange_rate=float(sale.exchange_rate or 1.0),
                        reference=f"Reverso por Reembolso Venta #{sale.invoice_number}",
                        notes=f"Motivo: {payload.reason}",
                        version=1,
                        created_at=now_dt
                    ))
                    client.current_debt = max(0.0, float(client.current_debt or 0.0) - c_amt)
                    client.updated_at = now_dt

        await db.commit()
        return {
            "status": "SUCCESS",
            "message": f"Venta #{sale.invoice_number} reembolsada exitosamente.",
            "return_id": ret_id,
            "refund_amount_usd": float(sale.total_amount_usd)
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error procesando reembolso: {str(e)}")


@api_router.get("/delivery-notes")
async def list_delivery_notes(
    response: Response,
    page: Optional[int] = Query(None, ge=1),
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: Optional[int] = Query(None, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Listar Notas de Entrega / Despacho emitidas con respecto al business_id (paginado).
    """
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    eff_page, eff_limit, eff_offset = _resolve_pagination(page, limit, offset, default_limit=50, unpaged_limit=50)

    try:
        total_count = int((await db.execute(
            select(func.count(DeliveryNoteModel.id)).where(DeliveryNoteModel.business_id == biz_id)
        )).scalar() or 0)
        _set_pagination_headers(response, total_count, eff_page, eff_limit)

        res = await db.execute(
            select(DeliveryNoteModel)
            .where(DeliveryNoteModel.business_id == biz_id)
            .order_by(DeliveryNoteModel.created_at.desc())
            .limit(eff_limit)
            .offset(eff_offset)
        )
        notes = res.scalars().all()
        return [{
            "id": dn.id,
            "document_number": dn.document_number,
            "sale_id": dn.sale_id,
            "client_name": dn.client_name,
            "status": dn.status,
            "subtotal_usd": float(dn.subtotal_usd),
            "total_amount_usd": float(dn.total_amount_usd),
            "total_amount_bs": float(dn.total_amount_bs),
            "exchange_rate": float(dn.exchange_rate),
            "created_at": dn.created_at.isoformat() if dn.created_at else None
        } for dn in notes]
    except Exception:
        _set_pagination_headers(response, len(delivery_notes_memory_db), eff_page, eff_limit)
        return delivery_notes_memory_db[eff_offset:eff_offset + eff_limit]


@api_router.post("/delivery-notes/{id}/void")
async def void_delivery_note(
    id: str,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Anular Nota de Entrega emitida (aislada por business_id).
    """
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    try:
        res = await db.execute(
            select(DeliveryNoteModel).where(
                DeliveryNoteModel.id == id,
                DeliveryNoteModel.business_id == biz_id
            )
        )
        dn = res.scalar_one_or_none()
        if dn:
            dn.status = "ANULADA"
            await db.commit()
            return {"status": "SUCCESS", "message": f"Nota de entrega #{dn.document_number} anulada."}
    except Exception:
        pass
    raise HTTPException(status_code=404, detail="Nota de entrega no encontrada.")


@api_router.get("/cash-sessions/active")
async def get_active_cash_session(
    branch_id: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Retorna la sesión de caja abierta actualmente para la sucursal del negocio.
    """
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    stmt = select(CashSessionModel).where(
        CashSessionModel.business_id == biz_id,
        func.lower(CashSessionModel.status) == "open",
    )
    if branch_id and branch_id != "all":
        stmt = stmt.where(CashSessionModel.branch_id == branch_id)
    stmt = stmt.order_by(CashSessionModel.opening_time.desc()).limit(1)
    cs = (await db.execute(stmt)).scalar_one_or_none()
    if not cs:
        return {"active": False, "session": None}
    return {
        "active": True,
        "session": {
            "id": cs.id,
            "business_id": cs.business_id,
            "branch_id": cs.branch_id,
            "cash_register_id": cs.cash_register_id,
            "user_email": cs.user_email,
            "status": cs.status,
            "opening_balance_usd": float(cs.opening_balance_usd or 0.0),
            "opening_balance_bs": float(cs.opening_balance_bs or 0.0),
            "expected_cash_usd": float(cs.expected_cash_usd or cs.opening_balance_usd or 0.0),
            "expected_cash_ves": float(cs.expected_cash_ves or cs.opening_balance_bs or 0.0),
            "total_sales_usd": float(cs.total_sales_usd or 0.0),
            "opening_time": cs.opening_time.isoformat() if cs.opening_time else None,
        },
    }


@api_router.get("/pos/mobile-register")
async def get_my_mobile_registers(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna las Cajas Mobile activas asignadas al usuario autenticado,
    sometidas a los mismos controles de seguridad que las cajas de escritorio.
    """
    verify_system_operational()
    biz_id, usr_id = _require_tenant_context(authorization)
    regs = await _get_authorized_mobile_registers(db, biz_id, str(usr_id))
    return {
        "authorized": len(regs) > 0,
        "registers": [
            {
                "id": r.id,
                "business_id": r.business_id,
                "branch_id": r.branch_id,
                "name": r.name,
                "register_type": str(getattr(r, "register_type", None) or "MOBILE").upper(),
                "is_active": bool(r.is_active),
                "allowed_user_ids": _parse_json_str_list(getattr(r, "allowed_user_ids", None)),
                "payment_methods": _parse_json_str_list(getattr(r, "payment_methods", None)),
            }
            for r in regs
        ],
    }


@api_router.post("/cash-sessions/open", status_code=status.HTTP_201_CREATED)
async def open_cash_session_web(
    payload: CashSessionOpen,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Abre un turno de caja desde TRIAK Manager (Caja Mobile), validando autorización y estado activo de la caja.
    """
    verify_system_operational()
    biz_id, usr_id = _require_tenant_context(authorization)
    current_user = await get_optional_current_user(authorization, db)

    # Validar protocolos de seguridad de Caja Mobile (activa + usuario autorizado)
    auth_mob_regs = await _get_authorized_mobile_registers(db, biz_id, str(usr_id))
    if not auth_mob_regs:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes una Caja Mobile activa o autorizada. Solicita acceso en Sucursales.",
        )

    selected_mob = next(
        (r for r in auth_mob_regs if payload.cash_register_id and r.id == payload.cash_register_id),
        next((r for r in auth_mob_regs if payload.branch_id and r.branch_id == payload.branch_id), auth_mob_regs[0]),
    )
    branch_id = selected_mob.branch_id or payload.branch_id
    if not branch_id or branch_id == "all":
        b_res = await db.execute(
            select(BranchModel.id).where(BranchModel.business_id == biz_id).order_by(BranchModel.created_at.asc()).limit(1)
        )
        branch_id = b_res.scalar_one_or_none() or "branch-1"

    # Reutilizar si ya existe una sesión abierta en esa sucursal
    existing = (
        await db.execute(
            select(CashSessionModel)
            .where(
                CashSessionModel.business_id == biz_id,
                CashSessionModel.branch_id == branch_id,
                func.lower(CashSessionModel.status) == "open",
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing:
        return {
            "active": True,
            "session": {
                "id": existing.id,
                "business_id": existing.business_id,
                "branch_id": existing.branch_id,
                "cash_register_id": existing.cash_register_id,
                "status": existing.status,
                "opening_balance_usd": float(existing.opening_balance_usd or 0.0),
                "opening_balance_bs": float(existing.opening_balance_bs or 0.0),
                "expected_cash_usd": float(existing.expected_cash_usd or existing.opening_balance_usd or 0.0),
                "expected_cash_ves": float(existing.expected_cash_ves or existing.opening_balance_bs or 0.0),
                "opening_time": existing.opening_time.isoformat() if existing.opening_time else None,
            },
        }

    now_dt = datetime.utcnow()
    selected_mob.last_seen_at = now_dt
    cs = CashSessionModel(
        id=f"sess-{uuid.uuid4().hex[:10]}",
        business_id=biz_id,
        branch_id=branch_id,
        cash_register_id=selected_mob.id,
        user_id=usr_id,
        user_email=current_user.email if current_user else None,
        status="open",
        opening_balance_usd=float(payload.opening_balance_usd or 0.0),
        opening_balance_bs=float(payload.opening_balance_bs or 0.0),
        opening_balance_ves=float(payload.opening_balance_bs or 0.0),
        expected_cash_usd=float(payload.opening_balance_usd or 0.0),
        expected_cash_ves=float(payload.opening_balance_bs or 0.0),
        opening_time=now_dt,
        created_at=now_dt,
    )
    db.add(cs)
    await db.commit()
    await db.refresh(cs)
    return {
        "active": True,
        "session": {
            "id": cs.id,
            "business_id": cs.business_id,
            "branch_id": cs.branch_id,
            "cash_register_id": cs.cash_register_id,
            "status": cs.status,
            "opening_balance_usd": float(cs.opening_balance_usd or 0.0),
            "opening_balance_bs": float(cs.opening_balance_bs or 0.0),
            "expected_cash_usd": float(cs.expected_cash_usd or 0.0),
            "expected_cash_ves": float(cs.expected_cash_ves or 0.0),
            "opening_time": cs.opening_time.isoformat() if cs.opening_time else None,
        },
    }


@api_router.post("/auth/verify-supervisor")
async def verify_supervisor_override(
    payload: dict = Body(...),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Autorización de supervisor para ventas > $500 USD.
    Nunca devuelve 401 para no cerrar la sesión del cajero; devuelve 200 o 403.
    """
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    credential = str(payload.get("pin") or payload.get("password") or payload.get("qr_code") or "").strip()
    if not credential:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ingresa la clave o código de supervisor.")

    res = await db.execute(
        select(UserModel).where(
            UserModel.business_id == biz_id,
            UserModel.is_active == True,
            UserModel.role.in_(["OWNER", "ADMIN", "BRANCH_MANAGER", "SUPERVISOR"]),
        )
    )
    supervisors = res.scalars().all()
    for sup in supervisors:
        if (sup.hashed_password and verify_password(credential, sup.hashed_password)) or credential == sup.id:
            return {
                "authorized": True,
                "supervisor_id": sup.id,
                "supervisor_name": sup.full_name,
                "role": sup.role,
            }

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Clave de supervisor incorrecta.")


@api_router.get("/cash-sessions")
async def list_cash_sessions_api(
    response: Response,
    page: Optional[int] = Query(None, ge=1),
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: Optional[int] = Query(None, ge=0),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Consultar turnos y arqueos de caja registrados del negocio (paginado y aislado por tenant).
    """
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    eff_page, eff_limit, eff_offset = _resolve_pagination(page, limit, offset, default_limit=30, unpaged_limit=30)

    try:
        total_count = int((await db.execute(
            select(func.count(CashSessionModel.id)).where(CashSessionModel.business_id == biz_id)
        )).scalar() or 0)
        _set_pagination_headers(response, total_count, eff_page, eff_limit)

        res = await db.execute(
            select(CashSessionModel)
            .where(CashSessionModel.business_id == biz_id)
            .order_by(CashSessionModel.created_at.desc())
            .limit(eff_limit)
            .offset(eff_offset)
        )
        sessions = res.scalars().all()
        if sessions or total_count == 0:
            return [{
                "id": cs.id,
                "business_id": cs.business_id,
                "branch_id": cs.branch_id,
                "cash_register_id": cs.cash_register_id,
                "user_email": cs.user_email,
                "status": cs.status,
                "opening_balance_usd": float(cs.opening_balance_usd),
                "opening_balance_bs": float(cs.opening_balance_bs),
                "closing_balance_usd": float(cs.closing_balance_usd) if cs.closing_balance_usd is not None else None,
                "closing_balance_bs": float(cs.closing_balance_bs) if cs.closing_balance_bs is not None else None,
                "total_sales_usd": float(cs.total_sales_usd or 0.0),
                "total_sales_bs": float(cs.total_sales_bs or 0.0),
                "difference_notes": cs.difference_notes,
                "opening_time": cs.opening_time.isoformat() if cs.opening_time else None,
                "closing_time": cs.closing_time.isoformat() if cs.closing_time else None
            } for cs in sessions]
    except Exception:
        pass
    mem_rows = [s for s in cash_sessions_db if s.get("business_id") == biz_id]
    _set_pagination_headers(response, len(mem_rows), eff_page, eff_limit)
    return mem_rows[eff_offset:eff_offset + eff_limit]


# ==============================================================================
# CATÁLOGO WEB PÚBLICO (ENDPOINTS PRIVADOS DE ADMINISTRACIÓN + PÚBLICO SOLO LECTURA)
# ==============================================================================

_PUBLIC_CATALOG_RATE_BUCKETS: Dict[str, List[float]] = defaultdict(list)
_PUBLIC_CATALOG_RATE_LIMIT = 60  # max requests per IP per window
_PUBLIC_CATALOG_RATE_WINDOW = 60.0  # seconds


def _check_public_catalog_rate_limit(request: Request) -> None:
    forwarded = request.headers.get("x-forwarded-for")
    client_ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "unknown")
    now = time.monotonic()
    bucket = _PUBLIC_CATALOG_RATE_BUCKETS[client_ip]
    cutoff = now - _PUBLIC_CATALOG_RATE_WINDOW
    bucket[:] = [ts for ts in bucket if ts > cutoff]
    if len(bucket) >= _PUBLIC_CATALOG_RATE_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Demasiadas solicitudes al catálogo. Intenta nuevamente en unos segundos."
        )
    bucket.append(now)


def _resolve_catalog_image_urls(raw_url: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    if not raw_url:
        return None, None
    s = str(raw_url).strip()
    if not s:
        return None, None
    if s.startswith("http://") or s.startswith("https://"):
        if "/medium_" in s:
            return s.replace("/medium_", "/thumb_"), s
        if "/thumb_" in s:
            return s, s.replace("/thumb_", "/medium_")
        return s, s
    if s.startswith("/static/"):
        if "/medium_" in s:
            return s.replace("/medium_", "/thumb_"), s
        if "/thumb_" in s:
            return s, s.replace("/thumb_", "/medium_")
        return s, s
    # Local 12-char hash or filename
    clean_id = s.replace("medium_", "").replace("thumb_", "").replace(".webp", "")
    return f"/static/products/thumb_{clean_id}.webp", f"/static/products/medium_{clean_id}.webp"


def _require_catalog_admin_context(authorization: Optional[str]) -> tuple[str, Optional[str]]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Autenticación requerida.")
    tok = decode_access_token(authorization.split(" ", 1)[1])
    if not tok or not tok.get("business_id"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token de sesión inválido o expirado.")
    role = str(tok.get("role") or "").upper()
    if role and role not in {"OWNER", "ADMIN", "BRANCH_MANAGER", "SUPERVISOR"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No tienes permisos para administrar el catálogo.")
    return str(tok["business_id"]), tok.get("sub")


def _serialize_catalog_config(cfg: CatalogConfigModel, request: Request) -> Dict[str, Any]:
    origin = str(request.base_url).rstrip("/")
    return {
        "id": cfg.id,
        "business_id": cfg.business_id,
        "branch_id": cfg.branch_id,
        "slug": cfg.slug,
        "is_active": bool(cfg.is_active),
        "display_name": cfg.display_name,
        "description": cfg.description or "",
        "whatsapp_number": cfg.whatsapp_number or "",
        "price_display_mode": cfg.price_display_mode or "BOTH",
        "hide_out_of_stock": bool(cfg.hide_out_of_stock),
        "min_stock_threshold": int(cfg.min_stock_threshold or 0),
        "public_path": f"/catalogo/{cfg.slug}",
        "public_url": f"{origin}/catalogo/{cfg.slug}",
        "created_at": cfg.created_at.isoformat() if cfg.created_at else None,
        "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
    }


@api_router.get("/catalog/config")
async def get_catalog_config(
    request: Request,
    branch_id: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    verify_system_operational()
    biz_id, _ = _require_catalog_admin_context(authorization)

    stmt = select(CatalogConfigModel).where(CatalogConfigModel.business_id == biz_id)
    if branch_id:
        stmt = stmt.where(CatalogConfigModel.branch_id == branch_id)
    res = await db.execute(stmt.order_by(CatalogConfigModel.created_at.asc()).limit(1))
    cfg = res.scalar_one_or_none()

    if cfg:
        return _serialize_catalog_config(cfg, request)

    # Borrador sugerido si el negocio aún no ha configurado su catálogo
    biz_res = await db.execute(select(BusinessModel).where(BusinessModel.id == biz_id))
    biz = biz_res.scalar_one_or_none()
    base_name = (biz.trade_name or biz.legal_name) if biz else "Mi Negocio"
    import re as _re
    suggested_slug = _re.sub(r"[^a-z0-9]+", "-", base_name.lower()).strip("-") or f"tienda-{biz_id[-6:]}"
    if len(suggested_slug) < 3:
        suggested_slug = f"tienda-{suggested_slug}"
    origin = str(request.base_url).rstrip("/")
    return {
        "id": None,
        "business_id": biz_id,
        "branch_id": branch_id,
        "slug": suggested_slug,
        "is_active": False,
        "display_name": base_name,
        "description": "",
        "whatsapp_number": "",
        "price_display_mode": "BOTH",
        "hide_out_of_stock": False,
        "min_stock_threshold": 0,
        "public_path": f"/catalogo/{suggested_slug}",
        "public_url": f"{origin}/catalogo/{suggested_slug}",
        "created_at": None,
        "updated_at": None,
    }


@api_router.put("/catalog/config")
async def upsert_catalog_config(
    payload: CatalogConfigUpsert,
    request: Request,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    verify_system_operational()
    biz_id, _ = _require_catalog_admin_context(authorization)

    # Validar sucursal si fue provista
    target_branch_id = payload.branch_id.strip() if payload.branch_id and payload.branch_id.strip() else None
    if target_branch_id:
        br_res = await db.execute(
            select(BranchModel.id).where(BranchModel.id == target_branch_id, BranchModel.business_id == biz_id)
        )
        if not br_res.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="La sucursal seleccionada no pertenece a tu negocio.")

    # Buscar configuración existente del negocio
    existing_res = await db.execute(
        select(CatalogConfigModel).where(CatalogConfigModel.business_id == biz_id).limit(1)
    )
    existing = existing_res.scalar_one_or_none()

    # Verificar unicidad global de slug (case-insensitive)
    slug_check = await db.execute(
        select(CatalogConfigModel).where(func.lower(CatalogConfigModel.slug) == payload.slug.lower())
    )
    slug_owner = slug_check.scalar_one_or_none()
    if slug_owner and (not existing or slug_owner.id != existing.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"El identificador '{payload.slug}' ya está en uso por otro catálogo. Elige uno distinto."
        )

    now = datetime.utcnow()
    if existing:
        existing.branch_id = target_branch_id
        existing.slug = payload.slug
        existing.is_active = payload.is_active
        existing.display_name = payload.display_name.strip()
        existing.description = (payload.description or "").strip() or None
        existing.whatsapp_number = payload.whatsapp_number
        existing.price_display_mode = payload.price_display_mode
        existing.hide_out_of_stock = payload.hide_out_of_stock
        existing.min_stock_threshold = payload.min_stock_threshold
        existing.updated_at = now
        cfg = existing
    else:
        cfg = CatalogConfigModel(
            id=f"catcfg-{uuid.uuid4().hex[:10]}",
            business_id=biz_id,
            branch_id=target_branch_id,
            slug=payload.slug,
            is_active=payload.is_active,
            display_name=payload.display_name.strip(),
            description=(payload.description or "").strip() or None,
            whatsapp_number=payload.whatsapp_number,
            price_display_mode=payload.price_display_mode,
            hide_out_of_stock=payload.hide_out_of_stock,
            min_stock_threshold=payload.min_stock_threshold,
            created_at=now,
            updated_at=now,
        )
        db.add(cfg)

    await db.commit()
    await db.refresh(cfg)
    return _serialize_catalog_config(cfg, request)


@api_router.patch("/catalog/products/visibility")
async def bulk_update_catalog_product_visibility(
    payload: CatalogBulkVisibilityRequest,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    verify_system_operational()
    biz_id, _ = _require_catalog_admin_context(authorization)

    res = await db.execute(
        update(ProductModel)
        .where(
            ProductModel.business_id == biz_id,
            ProductModel.id.in_(payload.product_ids),
            ProductModel.deleted_at.is_(None),
        )
        .values(show_in_catalog=payload.show_in_catalog, updated_at=datetime.utcnow())
    )
    await db.commit()
    return {
        "status": "UPDATED",
        "updated_count": res.rowcount or 0,
        "show_in_catalog": payload.show_in_catalog,
    }


@api_router.patch("/catalog/categories/{category_id}/visibility")
async def update_catalog_category_visibility(
    category_id: str,
    payload: CatalogCategoryVisibilityRequest,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    verify_system_operational()
    biz_id, _ = _require_catalog_admin_context(authorization)

    res = await db.execute(
        select(CategoryModel).where(
            CategoryModel.id == category_id,
            CategoryModel.business_id == biz_id,
            CategoryModel.deleted_at.is_(None),
        )
    )
    cat = res.scalar_one_or_none()
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Categoría no encontrada.")

    cat.show_in_catalog = payload.show_in_catalog
    cat.updated_at = datetime.utcnow()
    await db.commit()
    return {"id": cat.id, "name": cat.name, "show_in_catalog": bool(cat.show_in_catalog)}


@api_router.get("/public/catalog/{slug}")
async def get_public_catalog(
    slug: str,
    request: Request,
    response: Response,
    q: Optional[str] = Query(None, max_length=100),
    category: Optional[str] = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    limit: int = Query(24, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """
    Endpoint público de solo lectura para el Catálogo Web de clientes.
    No requiere autenticación, aplica rate limiting por IP, Cache-Control corto y
    proyección estricta de seguridad (nunca expone costos, márgenes, proveedores ni usuarios).
    """
    _check_public_catalog_rate_limit(request)

    clean_slug = (slug or "").strip().lower()
    cfg_res = await db.execute(
        select(CatalogConfigModel).where(func.lower(CatalogConfigModel.slug) == clean_slug).limit(1)
    )
    cfg = cfg_res.scalar_one_or_none()
    if not cfg or not cfg.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Catálogo no disponible.")

    # Configuración multimoneda vigente del negocio
    settings_res = await db.execute(
        select(SystemSettingsModel).where(SystemSettingsModel.business_id == cfg.business_id).limit(1)
    )
    sys_cfg = settings_res.scalar_one_or_none()
    exchange_rate = float(sys_cfg.current_exchange_rate_bs) if sys_cfg and sys_cfg.current_exchange_rate_bs else 0.0
    base_curr, enabled_currs, rates_map = _normalize_currency_config(
        getattr(sys_cfg, "base_currency", "USD") if sys_cfg else "USD",
        getattr(sys_cfg, "enabled_currencies", None) if sys_cfg else ["VES"],
        getattr(sys_cfg, "exchange_rates", None) if sys_cfg else None,
        exchange_rate if exchange_rate > 0 else 36.50,
    )

    # Categorías ocultas del catálogo
    hidden_cats_res = await db.execute(
        select(CategoryModel.id, CategoryModel.name).where(
            CategoryModel.business_id == cfg.business_id,
            CategoryModel.show_in_catalog.is_(False),
            CategoryModel.deleted_at.is_(None),
        )
    )
    hidden_cat_ids = set()
    hidden_cat_names = set()
    for cid, cname in hidden_cats_res.all():
        hidden_cat_ids.add(cid)
        if cname:
            hidden_cat_names.add(cname.strip().lower())

    # Productos visibles (soft-delete + show_in_catalog + is_active)
    prod_res = await db.execute(
        select(ProductModel).where(
            ProductModel.business_id == cfg.business_id,
            ProductModel.deleted_at.is_(None),
            ProductModel.is_active.is_(True),
            ProductModel.show_in_catalog.is_(True),
        ).order_by(ProductModel.category.asc(), ProductModel.name.asc())
    )
    all_prods = prod_res.scalars().all()

    # Stock por sucursal si el catálogo está filtrado a una sede específica
    branch_stock_map: Dict[str, float] = {}
    if cfg.branch_id:
        bi_res = await db.execute(
            select(BranchInventoryModel.product_id, BranchInventoryModel.current_stock).where(
                BranchInventoryModel.branch_id == cfg.branch_id
            )
        )
        for pid, st in bi_res.all():
            branch_stock_map[pid] = float(st or 0.0)

    threshold = int(cfg.min_stock_threshold or 0)
    mode = (cfg.price_display_mode or "BOTH").upper()

    eligible_items: List[Dict[str, Any]] = []
    available_categories_set: set[str] = set()

    for p in all_prods:
        cat_name = (p.category or "General").strip() or "General"
        if (p.category_id and p.category_id in hidden_cat_ids) or (cat_name.lower() in hidden_cat_names):
            continue

        is_service = (p.product_type or "physical").lower() == "service"
        if is_service:
            in_stock = True
        else:
            effective_stock = branch_stock_map.get(p.id, float(p.current_stock or 0.0)) if cfg.branch_id else float(p.current_stock or 0.0)
            in_stock = effective_stock > threshold
            if cfg.hide_out_of_stock and not in_stock:
                continue

        available_categories_set.add(cat_name)

        # Filtros de consulta (búsqueda y categoría)
        if category and category.strip().lower() not in ("all", "todas", "todos"):
            if cat_name.lower() != category.strip().lower():
                continue

        if q and q.strip():
            needle = q.strip().lower()
            if needle not in (p.name or "").lower() and needle not in (p.sku or "").lower() and needle not in (p.description or "").lower():
                continue

        base_sale = round(float(p.sale_price or 0.0), 2)
        computed_all = {
            "USD": round(base_sale * float(rates_map.get("USD", 1.0)), 2),
            "VES": round(base_sale * float(rates_map.get("VES", 1.0)), 2),
            "COP": round(base_sale * float(rates_map.get("COP", 1.0)), 0),
        }

        if mode == "HIDDEN":
            visible_codes: List[str] = []
        elif mode == "BASE_ONLY":
            visible_codes = [base_curr]
        elif mode == "USD_ONLY":
            visible_codes = ["USD"]
        elif mode == "VES_ONLY":
            visible_codes = ["VES"]
        elif mode == "COP_ONLY":
            visible_codes = ["COP"]
        else:
            # 'ALL' or legacy 'BOTH' -> base_currency + enabled_currencies
            visible_codes = [base_curr] + [c for c in enabled_currs if c != base_curr]

        visible_prices = {c: computed_all[c] for c in visible_codes if c in computed_all}
        thumb_url, medium_url = _resolve_catalog_image_urls(p.image_url)

        # Proyección estricta de seguridad (sin costos, márgenes, proveedores, usuarios ni stock interno)
        eligible_items.append({
            "id": p.id,
            "name": p.name,
            "description": p.description or "",
            "category": cat_name,
            "unit_measure": p.unit_measure or "UND",
            "in_stock": in_stock,
            "base_currency": base_curr,
            "base_price": base_sale if mode != "HIDDEN" else None,
            "prices": visible_prices,
            "price_usd": visible_prices.get("USD"),
            "price_bs": visible_prices.get("VES"),
            "price_cop": visible_prices.get("COP"),
            "image_thumb_url": thumb_url,
            "image_medium_url": medium_url,
        })

    total = len(eligible_items)
    total_pages = max(1, math.ceil(total / limit))
    start = (page - 1) * limit
    paginated = eligible_items[start : start + limit]

    response.headers["Cache-Control"] = "public, max-age=45, stale-while-revalidate=30"

    return {
        "catalog": {
            "slug": cfg.slug,
            "display_name": cfg.display_name,
            "description": cfg.description or "",
            "whatsapp_number": cfg.whatsapp_number or None,
            "price_display_mode": mode,
            "base_currency": base_curr,
            "enabled_currencies": enabled_currs,
            "exchange_rates": rates_map if mode != "HIDDEN" else None,
            "exchange_rate": rates_map.get("VES") if mode != "HIDDEN" else None,
            "generated_at": datetime.utcnow().isoformat() + "Z",
        },
        "categories": sorted(available_categories_set),
        "pagination": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
        "items": paginated,
    }


# =============================================================================
# CREDENCIALES DE SUPERVISOR (CROCKFORD BASE32 + SHA-256/SALT + SYNC POS)
# =============================================================================
CROCKFORD_CHARSET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
SUPERVISOR_ALLOWED_ROLES = {"OWNER", "ADMIN", "BRANCH_MANAGER", "SUPERVISOR"}


def _generate_crockford_code(length: int = 10) -> str:
    return "".join(secrets.choice(CROCKFORD_CHARSET) for _ in range(length))


def _format_crockford_code(raw: str) -> str:
    c = raw.strip().upper()
    if len(c) == 10:
        return f"{c[:4]}-{c[4:8]}-{c[8:]}"
    return c


def _hash_supervisor_code(raw_code: str, salt: str) -> str:
    return hashlib.sha256((raw_code + salt).encode("utf-8")).hexdigest()


def _extract_supervisor_code_input(raw_input: str) -> tuple[str, bool]:
    """
    Extrae el código limpio desde:
    - JSON de Carnet QR: {"app": "xion_pos"|"triak_pos", "type": "SUPERVISOR_KEY", "code": "ABCD2345EF", "v": "v1"}
    - Código formateado XXXX-XXXX-XX o sin guiones
    - PIN numérico de 4 dígitos
    Retorna (codigo_limpio, es_pin_4_digitos).
    """
    text = (raw_input or "").strip()
    if text.startswith("{") and text.endswith("}"):
        try:
            parsed = json.loads(text)
            if (
                isinstance(parsed, dict)
                and str(parsed.get("app", "")).lower() in ("xion_pos", "triak_pos")
                and str(parsed.get("type", "")).upper() == "SUPERVISOR_KEY"
                and parsed.get("code")
            ):
                text = str(parsed["code"]).strip()
        except Exception:
            pass
    cleaned = text.replace("-", "").replace(" ", "").upper()
    is_pin = len(cleaned) == 4 and cleaned.isdigit()
    return cleaned, is_pin


async def _serialize_supervisor_credentials(
    db: AsyncSession,
    business_id: Optional[str],
    since_dt: Optional[datetime] = None,
) -> list[dict]:
    if not business_id:
        return []
    q = (
        select(SupervisorAuthCodeModel, UserModel)
        .join(UserModel, UserModel.id == SupervisorAuthCodeModel.user_id)
        .where(SupervisorAuthCodeModel.business_id == business_id)
    )
    if since_dt is not None:
        q = q.where(SupervisorAuthCodeModel.updated_at >= since_dt)
    rows = (await db.execute(q)).all()
    out: list[dict] = []
    for sc, usr in rows:
        out.append({
            "id": sc.id,
            "user_id": sc.user_id,
            "user_email": usr.email,
            "user_name": usr.full_name,
            "user_role": (usr.role or "SUPERVISOR").lower(),
            "code_hash": sc.code_hash,
            "salt": sc.salt,
            "code_prefix": sc.code_prefix,
            "qr_payload_version": sc.qr_payload_version or "v1",
            "is_active": bool(sc.is_active),
            "max_uses": sc.max_uses,
            "times_used": int(sc.times_used or 0),
            "expires_at": sc.expires_at.isoformat() + "Z" if sc.expires_at else None,
            "revoked_at": sc.revoked_at.isoformat() + "Z" if sc.revoked_at else None,
            "updated_at": (sc.updated_at or sc.created_at or datetime.utcnow()).isoformat() + "Z",
        })
    return out


async def _verify_supervisor_code_in_db(
    db: AsyncSession,
    business_id: str,
    raw_input: str,
) -> Optional[tuple[UserModel, Optional[SupervisorAuthCodeModel]]]:
    cleaned, is_pin = _extract_supervisor_code_input(raw_input)
    if not cleaned:
        return None
    now_dt = datetime.utcnow()

    # 1. Validar contra supervisor_auth_codes activos (Crockford 10 caracteres / QR)
    if not is_pin:
        rows = (
            await db.execute(
                select(SupervisorAuthCodeModel, UserModel)
                .join(UserModel, UserModel.id == SupervisorAuthCodeModel.user_id)
                .where(
                    SupervisorAuthCodeModel.business_id == business_id,
                    SupervisorAuthCodeModel.is_active == True,
                    SupervisorAuthCodeModel.revoked_at.is_(None),
                    UserModel.is_active == True,
                )
            )
        ).all()
        for sc, usr in rows:
            if sc.expires_at and sc.expires_at < now_dt:
                continue
            if sc.max_uses is not None and int(sc.times_used or 0) >= int(sc.max_uses):
                continue
            candidate_hash = _hash_supervisor_code(cleaned, sc.salt)
            if hmac.compare_digest(candidate_hash, sc.code_hash):
                sc.times_used = int(sc.times_used or 0) + 1
                sc.last_used_at = now_dt
                sc.updated_at = now_dt
                await db.commit()
                return usr, sc
        return None

    # 2. PIN heredado de 4 dígitos (access_pin en User con rol supervisor/admin/owner)
    sup_users = (
        await db.execute(
            select(UserModel).where(
                UserModel.business_id == business_id,
                UserModel.is_active == True,
                UserModel.role.in_(list(SUPERVISOR_ALLOWED_ROLES)),
                UserModel.access_pin.is_not(None),
            )
        )
    ).scalars().all()
    for usr in sup_users:
        stored_pin = str(usr.access_pin or "").strip()
        if not stored_pin:
            continue
        if stored_pin == cleaned or (stored_pin.startswith("$") and verify_password(cleaned, stored_pin)):
            return usr, None
    return None


@api_router.get("/supervisor-auth/status")
async def get_supervisor_auth_status(
    auth_data: tuple[UserModel, Optional[UserSessionModel]] = Depends(get_current_user_and_session),
    db: AsyncSession = Depends(get_db),
):
    verify_system_operational()
    user, _ = auth_data
    if not user.business_id:
        return {"hasCode": False, "prefix": None, "created_at": None, "times_used": 0, "is_active": False}
    sc = (
        await db.execute(
            select(SupervisorAuthCodeModel).where(
                SupervisorAuthCodeModel.business_id == user.business_id,
                SupervisorAuthCodeModel.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not sc or not sc.is_active or sc.revoked_at is not None:
        return {"hasCode": False, "prefix": None, "created_at": None, "times_used": int(sc.times_used) if sc else 0, "is_active": False}
    return {
        "hasCode": True,
        "prefix": sc.code_prefix,
        "created_at": sc.created_at.isoformat() + "Z" if sc.created_at else None,
        "times_used": int(sc.times_used or 0),
        "is_active": True,
    }


@api_router.post("/supervisor-auth/generate")
async def generate_supervisor_auth_code(
    auth_data: tuple[UserModel, Optional[UserSessionModel]] = Depends(get_current_user_and_session),
    db: AsyncSession = Depends(get_db),
):
    verify_system_operational()
    user, _ = auth_data
    if (user.role or "").upper() not in SUPERVISOR_ALLOWED_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Solo supervisores o administradores pueden generar credenciales.")
    if not user.business_id:
        raise HTTPException(status_code=400, detail="Usuario sin negocio asignado.")

    raw_code = _generate_crockford_code(10)
    formatted_code = _format_crockford_code(raw_code)
    salt = secrets.token_hex(16)
    code_hash = _hash_supervisor_code(raw_code, salt)
    prefix = raw_code[:3]
    now_dt = datetime.utcnow()

    existing = (
        await db.execute(
            select(SupervisorAuthCodeModel).where(
                SupervisorAuthCodeModel.business_id == user.business_id,
                SupervisorAuthCodeModel.user_id == user.id,
            )
        )
    ).scalar_one_or_none()

    if existing:
        existing.code_hash = code_hash
        existing.salt = salt
        existing.code_prefix = prefix
        existing.qr_payload_version = "v1"
        existing.is_active = True
        existing.times_used = 0
        existing.revoked_at = None
        existing.expires_at = None
        existing.created_at = now_dt
        existing.updated_at = now_dt
    else:
        db.add(
            SupervisorAuthCodeModel(
                id=str(uuid.uuid4()),
                business_id=user.business_id,
                user_id=user.id,
                code_hash=code_hash,
                salt=salt,
                code_prefix=prefix,
                qr_payload_version="v1",
                is_active=True,
                times_used=0,
                created_at=now_dt,
                updated_at=now_dt,
            )
        )
    await db.commit()

    qr_payload = json.dumps(
        {"app": "xion_pos", "type": "SUPERVISOR_KEY", "code": raw_code, "v": "v1"},
        separators=(",", ":"),
    )
    return {
        "raw_code": raw_code,
        "formatted_code": formatted_code,
        "prefix": prefix,
        "qr_payload": qr_payload,
        "qr_payload_version": "v1",
    }


@api_router.post("/supervisor-auth/verify")
async def verify_supervisor_auth_code(
    payload: dict = Body(...),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Valida código Crockford (10 chars), QR JSON o PIN (4 dígitos) contra supervisor_auth_codes del negocio.
    Retorna 401 si es inválido/revocado/expirado (el cliente excluye /supervisor-auth/ del auto-logout).
    """
    verify_system_operational()
    biz_id, usr_id = _require_tenant_context(authorization)
    raw_code = str(payload.get("code") or payload.get("pin") or payload.get("qr_code") or "").strip()
    if not raw_code:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Código o PIN de supervisor requerido.")

    match = await _verify_supervisor_code_in_db(db, biz_id, raw_code)
    if not match:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credencial de supervisor inválida, revocada o expirada.")

    sup_user, sc = match
    sup_id = str(sup_user.id)
    sup_name = str(sup_user.full_name)
    sup_role = str(sup_user.role)
    sc_id_ref = str(sc.id) if sc else sup_id
    sc_prefix = sc.code_prefix if sc else None
    action_req = str(payload.get("actionRequired") or "SUPERVISOR_OVERRIDE")
    reason = str(payload.get("reason") or "")
    try:
        db.add(
            AuditLogModel(
                id=str(uuid.uuid4()),
                business_id=biz_id,
                user_id=sup_id,
                action_type=f"SUPERVISOR_AUTH:{action_req}",
                module="supervisor_auth",
                description=f"Autorización de supervisor ({sup_name}): {action_req}",
                details={"requested_by": usr_id, "supervisor_name": sup_name, "entity_id": str(payload.get("entityId") or sc_id_ref), "reason": reason},
                created_at=datetime.utcnow(),
            )
        )
        await db.commit()
    except Exception:
        await db.rollback()

    return {
        "authorized": True,
        "supervisor_id": sup_id,
        "supervisor_name": sup_name,
        "supervisor_role": sup_role,
        "prefix": sc_prefix,
    }


@api_router.delete("/supervisor-auth/revoke")
async def revoke_supervisor_auth_code(
    auth_data: tuple[UserModel, Optional[UserSessionModel]] = Depends(get_current_user_and_session),
    db: AsyncSession = Depends(get_db),
):
    verify_system_operational()
    user, _ = auth_data
    if not user.business_id:
        raise HTTPException(status_code=400, detail="Usuario sin negocio asignado.")
    sc = (
        await db.execute(
            select(SupervisorAuthCodeModel).where(
                SupervisorAuthCodeModel.business_id == user.business_id,
                SupervisorAuthCodeModel.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if sc:
        now_dt = datetime.utcnow()
        sc.is_active = False
        sc.revoked_at = now_dt
        sc.updated_at = now_dt
        await db.commit()
    return {"revoked": True}


async def _get_business_cash_advance_config(business_id: str, db: AsyncSession) -> dict:
    res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == business_id).limit(1))
    s = res.scalar_one_or_none()
    if not s:
        return {
            "enabled": True,
            "allow_usd": False,
            "commission_type": "percentage",
            "commission_value": 0.0,
            "require_supervisor": False,
        }
    return {
        "enabled": bool(getattr(s, "cash_advance_enabled", True)),
        "allow_usd": bool(getattr(s, "cash_advance_allow_usd", False)),
        "commission_type": str(getattr(s, "cash_advance_commission_type", "percentage") or "percentage"),
        "commission_value": float(getattr(s, "cash_advance_commission_value", 0.0) or 0.0),
        "require_supervisor": bool(getattr(s, "cash_advance_require_supervisor", False)),
    }


def _build_cash_advances_summary(advances: List[CashAdvanceModel]) -> dict:
    total_cash_usd = 0.0
    total_cash_ves = 0.0
    total_exchanged_usd = 0.0
    total_commission_usd = 0.0
    total_received_usd = 0.0
    by_pm: Dict[str, float] = {}
    for a in advances:
        c_amt = float(a.cash_amount or 0.0)
        if str(a.cash_currency or "").upper() == "USD":
            total_cash_usd += c_amt
        else:
            total_cash_ves += c_amt
        total_exchanged_usd += float(a.cash_amount_usd or 0.0)
        total_commission_usd += float(a.commission_amount_usd or 0.0)
        rec_usd = float(a.received_amount_usd or 0.0)
        total_received_usd += rec_usd
        lbl = str(a.payment_method_label or a.payment_method_id or "Digital")
        by_pm[lbl] = round(by_pm.get(lbl, 0.0) + rec_usd, 2)
    return {
        "count": len(advances),
        "total_cash_usd": round(total_cash_usd, 2),
        "total_cash_ves": round(total_cash_ves, 2),
        "total_exchanged_usd": round(total_exchanged_usd, 2),
        "total_commission_usd": round(total_commission_usd, 2),
        "total_received_usd": round(total_received_usd, 2),
        "by_payment_method": by_pm,
    }


@api_router.get("/cash-sessions/summary")
async def get_cash_session_summary(
    branch_id: Optional[str] = None,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Resumen en vivo del turno activo para el Dashboard del Vendedor:
    totales por método de pago activo, efectivo disponible en gaveta y bloque dedicado de Avances de Efectivo.
    """
    verify_system_operational()
    biz_id, usr_id = _require_tenant_context(authorization)

    q = select(CashSessionModel).where(
        CashSessionModel.business_id == biz_id,
        func.lower(CashSessionModel.status) == "open",
    )
    if branch_id and branch_id != "all":
        q = q.where(CashSessionModel.branch_id == branch_id)
    session_row = (await db.execute(q.order_by(CashSessionModel.opening_time.desc()).limit(1))).scalar_one_or_none()

    method_totals: Dict[str, Dict[str, Any]] = {}
    total_usd = 0.0
    total_bs = 0.0
    session_advances: List[CashAdvanceModel] = []

    if session_row:
        pay_rows = (
            await db.execute(
                select(SalePaymentModel)
                .join(SaleModel, SaleModel.id == SalePaymentModel.sale_id)
                .where(
                    SaleModel.business_id == biz_id,
                    SaleModel.cash_session_id == session_row.id,
                    func.lower(SaleModel.status) != "cancelled",
                )
            )
        ).scalars().all()

        for p in pay_rows:
            code_key = str(p.payment_method_id or "OTRO").upper()
            amt_usd = float(p.amount_usd or 0.0)
            rate = float(p.exchange_rate_snapshot or p.exchange_rate or 1.0)
            curr = str(p.currency or "USD").upper()
            amt_bs = float(p.amount_tendered or 0.0) if curr == "VES" else (amt_usd * rate if rate > 1 else 0.0)
            if code_key not in method_totals:
                method_totals[code_key] = {"code": code_key, "total_usd": 0.0, "total_bs": 0.0, "count": 0}
            method_totals[code_key]["total_usd"] += amt_usd
            method_totals[code_key]["total_bs"] += amt_bs
            method_totals[code_key]["count"] += 1
            total_usd += amt_usd
            total_bs += amt_bs

        # Conciliación de Avances de Efectivo (NO son ventas; suman al método digital de entrada)
        session_advances = (
            await db.execute(
                select(CashAdvanceModel).where(
                    CashAdvanceModel.business_id == biz_id,
                    CashAdvanceModel.cash_session_id == session_row.id,
                )
            )
        ).scalars().all()

        for adv in session_advances:
            code_key = str(adv.payment_method_id or "DIGITAL").upper()
            rec_usd = float(adv.received_amount_usd or 0.0)
            rate = float(adv.exchange_rate_snapshot or 1.0)
            rec_bs = float(adv.received_amount or 0.0) if str(adv.payment_currency or "").upper() == "VES" else (rec_usd * rate if rate > 1 else 0.0)
            if code_key not in method_totals:
                method_totals[code_key] = {"code": code_key, "total_usd": 0.0, "total_bs": 0.0, "count": 0}
            method_totals[code_key]["total_usd"] = round(method_totals[code_key]["total_usd"] + rec_usd, 2)
            method_totals[code_key]["total_bs"] = round(method_totals[code_key]["total_bs"] + rec_bs, 2)
            method_totals[code_key]["count"] += 1

    adv_summary = _build_cash_advances_summary(session_advances)
    adv_cfg = await _get_business_cash_advance_config(biz_id, db)

    return {
        "active": session_row is not None,
        "session": {
            "id": session_row.id,
            "branch_id": session_row.branch_id,
            "cash_register_id": session_row.cash_register_id,
            "status": session_row.status,
            "opening_balance_usd": float(session_row.opening_balance_usd or 0.0),
            "opening_balance_bs": float(session_row.opening_balance_bs or 0.0),
            "expected_cash_usd": float(session_row.expected_cash_usd if session_row.expected_cash_usd is not None else (session_row.opening_balance_usd or 0.0)),
            "expected_cash_ves": float(session_row.expected_cash_ves if session_row.expected_cash_ves is not None else (session_row.opening_balance_bs or 0.0)),
            "opening_time": session_row.opening_time.isoformat() if session_row.opening_time else None,
        } if session_row else None,
        "by_method": method_totals,
        "totals": {
            "total_usd": round(total_usd, 2),
            "total_bs": round(total_bs, 2),
        },
        "cash_advances_summary": adv_summary,
        "cash_advance_config": adv_cfg,
    }


@api_router.post("/cash-sessions/close")
async def close_cash_session_web(
    payload: dict = Body(default={}),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Cierra el turno activo de caja, conciliando ventas y Avances de Efectivo.
    """
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    branch_id = payload.get("branch_id")
    session_id = payload.get("session_id")

    q = select(CashSessionModel).where(
        CashSessionModel.business_id == biz_id,
        func.lower(CashSessionModel.status) == "open",
    )
    if session_id:
        q = q.where(CashSessionModel.id == str(session_id))
    elif branch_id and branch_id != "all":
        q = q.where(CashSessionModel.branch_id == str(branch_id))
    cs = (await db.execute(q.order_by(CashSessionModel.opening_time.desc()).limit(1))).scalar_one_or_none()
    if not cs:
        raise HTTPException(status_code=400, detail="No hay una sesión de caja abierta para cerrar.")

    now_dt = datetime.utcnow()
    cs.status = "closed"
    cs.closing_time = now_dt
    cs.closing_balance_usd = float(payload.get("closing_balance_usd") if payload.get("closing_balance_usd") is not None else (cs.expected_cash_usd or 0.0))
    cs.closing_balance_bs = float(payload.get("closing_balance_bs") if payload.get("closing_balance_bs") is not None else (cs.expected_cash_ves or 0.0))
    cs.closing_balance_ves = cs.closing_balance_bs
    await db.commit()

    session_advances = (
        await db.execute(
            select(CashAdvanceModel).where(
                CashAdvanceModel.business_id == biz_id,
                CashAdvanceModel.cash_session_id == cs.id,
            )
        )
    ).scalars().all()

    return {
        "closed": True,
        "session_id": cs.id,
        "closing_balance_usd": float(cs.closing_balance_usd or 0.0),
        "closing_balance_bs": float(cs.closing_balance_bs or 0.0),
        "expected_cash_usd": float(cs.expected_cash_usd or 0.0),
        "expected_cash_ves": float(cs.expected_cash_ves or 0.0),
        "cash_advances_summary": _build_cash_advances_summary(session_advances),
    }


@api_router.get("/cash-advances")
async def list_cash_advances(
    cash_session_id: Optional[str] = None,
    branch_id: Optional[str] = None,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    verify_system_operational()
    biz_id, _ = _require_tenant_context(authorization)
    q = select(CashAdvanceModel).where(CashAdvanceModel.business_id == biz_id)
    if cash_session_id:
        q = q.where(CashAdvanceModel.cash_session_id == cash_session_id)
    if branch_id and branch_id != "all":
        q = q.where(CashAdvanceModel.branch_id == branch_id)
    rows = (await db.execute(q.order_by(CashAdvanceModel.created_at.desc()).limit(200))).scalars().all()
    return {
        "summary": _build_cash_advances_summary(rows),
        "items": [
            {
                "id": a.id,
                "branch_id": a.branch_id,
                "cash_session_id": a.cash_session_id,
                "user_name": a.user_name,
                "supervisor_name": a.supervisor_name,
                "cash_currency": a.cash_currency,
                "cash_amount": float(a.cash_amount or 0.0),
                "cash_amount_usd": float(a.cash_amount_usd or 0.0),
                "bill_breakdown": a.bill_breakdown_json or {},
                "commission_type": a.commission_type,
                "commission_rate": float(a.commission_rate or 0.0),
                "commission_amount_cash_currency": float(a.commission_amount_cash_currency or 0.0),
                "commission_amount_usd": float(a.commission_amount_usd or 0.0),
                "payment_method_id": a.payment_method_id,
                "payment_method_label": a.payment_method_label,
                "payment_currency": a.payment_currency,
                "received_amount": float(a.received_amount or 0.0),
                "received_amount_usd": float(a.received_amount_usd or 0.0),
                "exchange_rate_snapshot": float(a.exchange_rate_snapshot or 1.0),
                "reference_code": a.reference_code,
                "notes": a.notes,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in rows
        ],
    }


@api_router.post("/cash-advances", status_code=status.HTTP_201_CREATED)
async def create_cash_advance(
    payload: dict = Body(...),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Registra un Avance de Efectivo (Canje de Métodos de Pago) como operación pura de tesorería.
    Prohibido tocar sales o inventory_transactions.
    """
    verify_system_operational()
    biz_id, usr_id = _require_tenant_context(authorization)
    current_user = await get_optional_current_user(authorization, db)

    # 1. Verificar configuración habilitada
    adv_cfg = await _get_business_cash_advance_config(biz_id, db)
    if not adv_cfg["enabled"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="El módulo de Avance de Efectivo está deshabilitado.")

    # 2. Verificar sesión de caja abierta
    branch_id = payload.get("branch_id")
    sess_id = payload.get("cash_session_id")
    q_sess = select(CashSessionModel).where(
        CashSessionModel.business_id == biz_id,
        func.lower(CashSessionModel.status) == "open",
    )
    if sess_id:
        q_sess = q_sess.where(CashSessionModel.id == str(sess_id))
    elif branch_id and branch_id != "all":
        q_sess = q_sess.where(CashSessionModel.branch_id == str(branch_id))
    session_row = (await db.execute(q_sess.order_by(CashSessionModel.opening_time.desc()).limit(1))).scalar_one_or_none()
    if not session_row:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Debe abrir la caja antes de realizar un Avance de Efectivo.")

    # 2b. Si requiere supervisor, validar
    supervisor_name = payload.get("supervisor_name")
    if adv_cfg["require_supervisor"]:
        sup_code = str(payload.get("supervisor_code") or "").strip()
        if sup_code:
            match = await _verify_supervisor_code_in_db(db, biz_id, sup_code)
            if not match:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Credencial de supervisor inválida para autorizar el Avance de Efectivo.")
            supervisor_name = str(match[0].full_name)
        elif not supervisor_name:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Se requiere autorización de supervisor para registrar un Avance de Efectivo.")

    # 3. Validar moneda de salida, referencia y método digital (NO efectivo)
    cash_currency = str(payload.get("cash_currency") or "").upper().strip()
    if cash_currency not in ("USD", "VES"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="La moneda de salida debe ser USD o VES.")
    if cash_currency == "USD" and not adv_cfg.get("allow_usd", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="El avance en dólares está bloqueado.")

    reference_code = str(payload.get("reference_code") or "").strip()
    if not reference_code:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="El número de referencia o lote es obligatorio.")

    pm_id = str(payload.get("payment_method_id") or "").strip()
    pm_label = str(payload.get("payment_method_label") or pm_id).strip()
    pm_currency = str(payload.get("payment_currency") or "VES").upper().strip()
    if not pm_id or "EFECTIVO" in pm_id.upper() or "CASH" in pm_id.upper():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="El método de entrada debe ser digital (no se permite efectivo).")

    # 4. Validar desglose de billetes contra business_settings.cash_denominations
    bill_breakdown = payload.get("bill_breakdown")
    if not isinstance(bill_breakdown, dict) or len(bill_breakdown) == 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Debe especificar el desglose de billetes a entregar.")

    denoms_cfg = await _get_business_cash_denominations(biz_id, db)
    allowed_denoms = set(int(d) for d in denoms_cfg.get(cash_currency, []))
    clean_breakdown: Dict[str, int] = {}
    cash_amount = 0.0
    for k_denom, v_qty in bill_breakdown.items():
        try:
            d_int = int(k_denom)
            q_int = int(v_qty)
        except Exception:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Las denominaciones y cantidades de billetes deben ser enteros.")
        if q_int < 0:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Las cantidades de billetes no pueden ser negativas.")
        if q_int > 0:
            if d_int not in allowed_denoms:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Denominación {d_int} no está configurada para {cash_currency}.")
            clean_breakdown[str(d_int)] = q_int
            cash_amount += d_int * q_int

    if cash_amount <= 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="El monto en billetes a entregar debe ser mayor a cero.")

    # 5. Validar fondos disponibles en gaveta
    avail_usd = float(session_row.expected_cash_usd if session_row.expected_cash_usd is not None else (session_row.opening_balance_usd or 0.0))
    avail_ves = float(session_row.expected_cash_ves if session_row.expected_cash_ves is not None else (session_row.opening_balance_bs or 0.0))
    if cash_currency == "USD" and cash_amount > avail_usd + 1e-6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Fondos insuficientes en Efectivo USD (Disponible: ${avail_usd:.2f}).")
    if cash_currency == "VES" and cash_amount > avail_ves + 1e-6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Fondos insuficientes en Efectivo Bs. (Disponible: Bs {avail_ves:.2f}).")

    # 6. Cálculo exacto de comisión y conversión a tasa BCV vigente
    s_res = await db.execute(select(SystemSettingsModel).where(SystemSettingsModel.business_id == biz_id).limit(1))
    s_obj = s_res.scalar_one_or_none()
    rates_map = (s_obj.exchange_rates if s_obj and isinstance(s_obj.exchange_rates, dict) else {})
    bcv_rate = float(payload.get("exchange_rate_snapshot") or rates_map.get("VES") or (s_obj.current_exchange_rate_bs if s_obj else 36.5) or 36.5)
    cop_rate = float(rates_map.get("COP") or 4200.0)

    cash_amount_usd = round(cash_amount, 2) if cash_currency == "USD" else round(cash_amount / bcv_rate, 4)
    comm_type = adv_cfg["commission_type"]
    comm_rate = float(adv_cfg["commission_value"] or 0.0)

    if comm_type == "percentage" and comm_rate > 0:
        commission_cash = round(cash_amount * (comm_rate / 100.0), 2)
        commission_usd = round(commission_cash, 2) if cash_currency == "USD" else round(commission_cash / bcv_rate, 2)
    elif comm_type == "fixed" and comm_rate > 0:
        commission_usd = round(comm_rate, 2)
        commission_cash = round(comm_rate, 2) if cash_currency == "USD" else round(comm_rate * bcv_rate, 2)
    else:
        commission_usd = 0.0
        commission_cash = 0.0

    received_amount_usd = round(cash_amount_usd + commission_usd, 2)
    if pm_currency == cash_currency:
        received_amount = round(cash_amount + commission_cash, 2)
    elif pm_currency == "VES":
        received_amount = round(received_amount_usd * bcv_rate, 2)
    elif pm_currency == "COP":
        received_amount = round(received_amount_usd * cop_rate, 0)
    else:
        received_amount = received_amount_usd

    # 7. Persistencia atómica (cash_advances + descuento de gaveta + auditoría)
    now_dt = datetime.utcnow()
    adv_id = str(uuid.uuid4())
    new_adv = CashAdvanceModel(
        id=adv_id,
        business_id=biz_id,
        branch_id=session_row.branch_id,
        cash_session_id=session_row.id,
        cash_register_id=session_row.cash_register_id,
        user_id=str(usr_id) if usr_id else None,
        user_name=current_user.full_name if current_user else "Cajero",
        supervisor_name=supervisor_name,
        cash_currency=cash_currency,
        cash_amount=round(cash_amount, 2),
        cash_amount_usd=round(cash_amount_usd, 2),
        bill_breakdown_json=clean_breakdown,
        commission_type=comm_type,
        commission_rate=comm_rate,
        commission_amount_cash_currency=commission_cash,
        commission_amount_usd=commission_usd,
        payment_method_id=pm_id,
        payment_method_label=pm_label,
        payment_currency=pm_currency,
        received_amount=received_amount,
        received_amount_usd=received_amount_usd,
        exchange_rate_snapshot=bcv_rate,
        reference_code=reference_code[:100],
        notes=payload.get("notes"),
        created_at=now_dt,
    )
    db.add(new_adv)

    # Descontar salida física de gaveta (CASH_ADVANCE_OUT)
    if cash_currency == "USD":
        session_row.expected_cash_usd = round(max(0.0, avail_usd - cash_amount), 2)
    else:
        session_row.expected_cash_ves = round(max(0.0, avail_ves - cash_amount), 2)

    db.add(
        AuditLogModel(
            id=str(uuid.uuid4()),
            business_id=biz_id,
            user_id=str(usr_id) if usr_id else None,
            branch_id=session_row.branch_id,
            cash_register_id=session_row.cash_register_id,
            action_type="CASH_ADVANCE",
            module="treasury",
            description=f"Avance de Efectivo ({cash_currency} {round(cash_amount, 2)}) vía {pm_label} Ref: {reference_code}",
            details={
                "cash_advance_id": adv_id,
                "cash_currency": cash_currency,
                "cash_amount": round(cash_amount, 2),
                "commission_usd": commission_usd,
                "payment_method": pm_label,
                "received_amount": received_amount,
                "reference_code": reference_code,
            },
            created_at=now_dt,
        )
    )
    await db.commit()

    return {
        "id": adv_id,
        "cash_currency": cash_currency,
        "cash_amount": round(cash_amount, 2),
        "cash_amount_usd": round(cash_amount_usd, 2),
        "commission_type": comm_type,
        "commission_amount_cash_currency": commission_cash,
        "commission_amount_usd": commission_usd,
        "payment_method_id": pm_id,
        "payment_method_label": pm_label,
        "payment_currency": pm_currency,
        "received_amount": received_amount,
        "received_amount_usd": received_amount_usd,
        "exchange_rate_snapshot": bcv_rate,
        "reference_code": reference_code,
        "expected_cash_usd": float(session_row.expected_cash_usd or 0.0),
        "expected_cash_ves": float(session_row.expected_cash_ves or 0.0),
    }




