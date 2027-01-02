import os
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.core.config import settings
from app.core.database import engine, Base
from app.core.exceptions import AppException, app_exception_handler
from app.api.v1.api_router import api_router

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    debug=settings.DEBUG
)

# CORS Middleware setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count", "X-Page", "X-Limit", "X-Total-Pages", "X-Has-Next"],
)

# Optional Local Static Files for Legacy Uploads (Development / Offline Fallback)
BASE_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPLOAD_PAYMENT_METHODS_DIR = os.path.join(BASE_BACKEND_DIR, "data", "uploads", "payment_methods")
try:
    os.makedirs(UPLOAD_PAYMENT_METHODS_DIR, exist_ok=True)
    if os.path.isdir(UPLOAD_PAYMENT_METHODS_DIR):
        app.mount("/static/payment_methods", StaticFiles(directory=UPLOAD_PAYMENT_METHODS_DIR), name="payment_method_images")
except Exception:
    # Ignorado de forma segura en contenedores efímeros de producción (Render)
    pass

# Domain Exception Handler
app.add_exception_handler(AppException, app_exception_handler)

# API Routers
app.include_router(api_router, prefix=settings.API_V1_STR)

# Aliases directos para Webhooks de Xion-Pay
from app.api.v1.api_router import receive_xion_pay_webhook
app.add_api_route("/xionpay-webhook", receive_xion_pay_webhook, methods=["POST"], include_in_schema=False)
app.add_api_route("/webhooks/xion-pay", receive_xion_pay_webhook, methods=["POST"], include_in_schema=False)


# WebSocket Realtime Live Sync Endpoint
@app.websocket("/ws/live-sync")
async def websocket_live_sync(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_text()
            await websocket.send_text(f"Xion-Manager WebSocket Echo: {data}")
    except WebSocketDisconnect:
        pass

from fastapi.responses import FileResponse

# Resolve Frontend Build Directory for unified single-container deployment
BASE_PROJECT_DIR = os.path.dirname(BASE_BACKEND_DIR)
CANDIDATE_FRONTEND_PATHS = [
    settings.FRONTEND_DIST_DIR,
    "/app/frontend_dist",
    os.path.join(BASE_PROJECT_DIR, "frontend-web", "dist"),
    os.path.join(BASE_BACKEND_DIR, "dist")
]
FRONTEND_DIST_DIR = next((p for p in CANDIDATE_FRONTEND_PATHS if p and os.path.isdir(p)), None)

if FRONTEND_DIST_DIR:
    assets_dir = os.path.join(FRONTEND_DIST_DIR, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="frontend_assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("static/") or full_path in ("docs", "redoc", "openapi.json"):
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="Not Found")

        file_path = os.path.join(FRONTEND_DIST_DIR, full_path)
        if full_path and os.path.isfile(file_path):
            return FileResponse(file_path)

        index_html = os.path.join(FRONTEND_DIST_DIR, "index.html")
        if os.path.isfile(index_html):
            return FileResponse(index_html)

        return {"system": settings.PROJECT_NAME, "status": "online", "version": "1.0.0"}
else:
    @app.get("/")
    async def root():
        return {
            "system": settings.PROJECT_NAME,
            "status": "online",
            "version": "1.0.0",
            "docs": "/docs"
        }

@app.on_event("startup")
async def on_startup():
    try:
        from app.core.init_db import seed_initial_data
        await seed_initial_data()
    except Exception:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    # Migraciones idempotentes y auto-reparación de consistencia relacional
    try:
        from sqlalchemy import text
        async with engine.begin() as conn:
            # 1. Garantizar columnas nullable para usuarios sin empresa (colaboradores en espera)
            await conn.execute(text("ALTER TABLE users ALTER COLUMN business_id DROP NOT NULL;"))
            await conn.execute(text("ALTER TABLE user_sessions ALTER COLUMN business_id DROP NOT NULL;"))
            await conn.execute(text("ALTER TABLE user_preferences ALTER COLUMN business_id DROP NOT NULL;"))

            # 2. Crear tabla de vinculación de colaboradores si no existe
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS staff_pairings (
                    id VARCHAR(36) PRIMARY KEY,
                    pairing_code VARCHAR(10) UNIQUE NOT NULL,
                    user_id VARCHAR(36) REFERENCES users(id) ON DELETE CASCADE,
                    business_id VARCHAR(36) REFERENCES businesses(id) ON DELETE CASCADE,
                    branch_id VARCHAR(36) REFERENCES branches(id) ON DELETE SET NULL,
                    branch_name VARCHAR(120),
                    email VARCHAR(120),
                    full_name VARCHAR(150),
                    phone VARCHAR(30),
                    role VARCHAR(20) DEFAULT 'CASHIER',
                    status VARCHAR(20) DEFAULT 'PENDING',
                    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc'),
                    expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
                );
            """))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_staff_pairings_code ON staff_pairings (pairing_code);"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_staff_pairings_status ON staff_pairings (status);"))

        # 2.1. Migraciones aditivas idempotentes (fuera del bloque outer para evitar deadlock de lock en `users`)
        additive_alters = [
                "ALTER TABLE cash_registers ADD COLUMN IF NOT EXISTS device_token TEXT;",
                "ALTER TABLE cash_registers ADD COLUMN IF NOT EXISTS paired_at TIMESTAMP WITHOUT TIME ZONE;",
                "ALTER TABLE cash_registers ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMP WITHOUT TIME ZONE;",
                "ALTER TABLE inventory_transactions ADD COLUMN IF NOT EXISTS business_id VARCHAR(36);",
                "ALTER TABLE inventory_transactions ADD COLUMN IF NOT EXISTS branch_id VARCHAR(36);",
                "ALTER TABLE inventory_transactions ADD COLUMN IF NOT EXISTS user_id VARCHAR(36);",
                "ALTER TABLE inventory_transactions ADD COLUMN IF NOT EXISTS terminal_id VARCHAR(64);",
                "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS identification_number VARCHAR(50);",
                "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS payment_terms VARCHAR(100);",
                "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS notes TEXT;",
                "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS version INTEGER DEFAULT 1;",
                "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP WITHOUT TIME ZONE;",
                "ALTER TABLE purchases ADD COLUMN IF NOT EXISTS version INTEGER DEFAULT 1;",
                "ALTER TABLE purchases ADD COLUMN IF NOT EXISTS is_synced BOOLEAN DEFAULT FALSE;",
                "ALTER TABLE purchase_items ADD COLUMN IF NOT EXISTS unit_cost_usd NUMERIC(12, 4);",
                "ALTER TABLE purchase_items ADD COLUMN IF NOT EXISTS total_cost_usd NUMERIC(14, 2);",
                "ALTER TABLE purchase_items ADD COLUMN IF NOT EXISTS product_name VARCHAR(255);",
                "ALTER TABLE supplier_payables_ledger ADD COLUMN IF NOT EXISTS version INTEGER DEFAULT 1;",
                """ALTER TABLE public.business_settings ADD COLUMN IF NOT EXISTS cash_denominations JSONB DEFAULT '{"USD": [1, 2, 5, 10, 20, 50, 100], "VES": [5, 10, 20, 50, 100, 200, 500]}'::jsonb;""",
                "ALTER TABLE public.sale_payments ADD COLUMN IF NOT EXISTS change_amount NUMERIC(14, 2) DEFAULT 0.0;",
                "ALTER TABLE public.sale_payments ADD COLUMN IF NOT EXISTS change_currency VARCHAR(10);",
                "ALTER TABLE public.sale_payments ADD COLUMN IF NOT EXISTS change_method VARCHAR(30);",
                "ALTER TABLE public.sale_payments ADD COLUMN IF NOT EXISTS exchange_rate_snapshot NUMERIC(12, 4);",
                "ALTER TABLE public.sale_payments ADD COLUMN IF NOT EXISTS bill_serials JSONB;",
                "ALTER TABLE public.cash_sessions ADD COLUMN IF NOT EXISTS opening_balance_ves NUMERIC(14, 2) DEFAULT 0.0;",
                "ALTER TABLE public.cash_sessions ADD COLUMN IF NOT EXISTS closing_balance_ves NUMERIC(14, 2) DEFAULT 0.0;",
                "ALTER TABLE public.cash_sessions ADD COLUMN IF NOT EXISTS expected_cash_usd NUMERIC(12, 2) DEFAULT 0.0;",
                "ALTER TABLE public.cash_sessions ADD COLUMN IF NOT EXISTS expected_cash_ves NUMERIC(14, 2) DEFAULT 0.0;",
                "ALTER TABLE public.cash_sessions ADD COLUMN IF NOT EXISTS cash_count_details JSONB;",
                # Esquema homologado de inventario (Plantilla Oficial Xion-POS: 14 campos)
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS category_id VARCHAR(36) REFERENCES categories(id) ON DELETE SET NULL;",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS category VARCHAR(100) DEFAULT 'General';",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS barcode VARCHAR(80);",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS description TEXT;",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS cost_price NUMERIC(12, 4) DEFAULT 0.0;",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS sale_price NUMERIC(12, 4) DEFAULT 0.0;",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS wholesale_price NUMERIC(12, 4) DEFAULT 0.0;",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS package_quantity INTEGER DEFAULT 1;",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS product_type VARCHAR(20) DEFAULT 'physical';",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS tax_type VARCHAR(20) DEFAULT 'none';",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS unit_measure VARCHAR(20) DEFAULT 'UND';",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS current_stock NUMERIC(12, 4) DEFAULT 0.0;",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS cached_stock_quantity NUMERIC(12, 4) DEFAULT 0.0;",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS min_stock_alert NUMERIC(12, 2) DEFAULT 5.0;",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS image_url TEXT;",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS version INTEGER DEFAULT 1;",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS is_synced BOOLEAN DEFAULT FALSE;",
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP WITHOUT TIME ZONE;",
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_products_business_sku_active ON public.products (business_id, UPPER(sku)) WHERE deleted_at IS NULL;",
                "CREATE INDEX IF NOT EXISTS ix_products_business_barcode ON public.products (business_id, barcode) WHERE barcode IS NOT NULL AND deleted_at IS NULL;",
                "CREATE INDEX IF NOT EXISTS ix_products_business_category ON public.products (business_id, category_id) WHERE deleted_at IS NULL;",
                # Catálogo Web Público (catalog_configs + visibilidad en productos/categorías)
                "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS show_in_catalog BOOLEAN DEFAULT TRUE;",
                "ALTER TABLE public.categories ADD COLUMN IF NOT EXISTS show_in_catalog BOOLEAN DEFAULT TRUE;",
                "CREATE INDEX IF NOT EXISTS ix_products_catalog_visible ON public.products (business_id, show_in_catalog) WHERE deleted_at IS NULL;",
                """
                CREATE TABLE IF NOT EXISTS public.catalog_configs (
                    id VARCHAR(36) PRIMARY KEY,
                    business_id VARCHAR(36) NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    branch_id VARCHAR(36) REFERENCES branches(id) ON DELETE SET NULL,
                    slug VARCHAR(100) UNIQUE NOT NULL,
                    is_active BOOLEAN NOT NULL DEFAULT FALSE,
                    display_name VARCHAR(150) NOT NULL DEFAULT '',
                    description TEXT,
                    whatsapp_number VARCHAR(30),
                    price_display_mode VARCHAR(20) NOT NULL DEFAULT 'BOTH',
                    hide_out_of_stock BOOLEAN NOT NULL DEFAULT FALSE,
                    min_stock_threshold INTEGER NOT NULL DEFAULT 0,
                    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc'),
                    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc')
                );
                """,
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_catalog_configs_slug_lower ON public.catalog_configs (LOWER(slug));",
                "CREATE INDEX IF NOT EXISTS ix_catalog_configs_business_branch ON public.catalog_configs (business_id, branch_id);",
                """
                CREATE TABLE IF NOT EXISTS public.held_sales (
                    id VARCHAR(36) PRIMARY KEY,
                    business_id VARCHAR(36) NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    branch_id VARCHAR(36),
                    origin_register_id VARCHAR(64),
                    origin_register_name VARCHAR(120),
                    cashier_name VARCHAR(120),
                    name VARCHAR(255) NOT NULL,
                    client_id VARCHAR(36),
                    client_identifier VARCHAR(100) DEFAULT '',
                    client_name VARCHAR(255),
                    client_json JSONB,
                    items_json JSONB NOT NULL DEFAULT '[]'::jsonb,
                    total_usd NUMERIC(12, 2) DEFAULT 0.0,
                    item_count NUMERIC(12, 3) DEFAULT 0.0,
                    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
                    claimed_by_register_id VARCHAR(64),
                    claimed_by_register_name VARCHAR(120),
                    claimed_at TIMESTAMP WITHOUT TIME ZONE,
                    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc'),
                    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc')
                );
                """,
                "CREATE INDEX IF NOT EXISTS ix_held_sales_biz_branch_status ON public.held_sales (business_id, branch_id, status);",
                # Multimoneda (USD / VES / COP) y Ubicación Geográfica (País / Estado / Municipio)
                "ALTER TABLE public.businesses ADD COLUMN IF NOT EXISTS country VARCHAR(60) DEFAULT 'Venezuela';",
                "ALTER TABLE public.businesses ADD COLUMN IF NOT EXISTS state VARCHAR(80) DEFAULT 'Zulia';",
                "ALTER TABLE public.businesses ADD COLUMN IF NOT EXISTS municipality VARCHAR(80) DEFAULT 'Maracaibo';",
                "ALTER TABLE public.business_settings ADD COLUMN IF NOT EXISTS base_currency VARCHAR(10) DEFAULT 'USD';",
                "ALTER TABLE public.business_settings ADD COLUMN IF NOT EXISTS bs_rate_mode VARCHAR(20) DEFAULT 'MANUAL';",
                "ALTER TABLE public.business_settings ADD COLUMN IF NOT EXISTS enable_pos_module BOOLEAN DEFAULT FALSE;",
                "ALTER TABLE public.business_settings ADD COLUMN IF NOT EXISTS cash_advance_enabled BOOLEAN NOT NULL DEFAULT TRUE;",
                "ALTER TABLE public.business_settings ADD COLUMN IF NOT EXISTS cash_advance_allow_usd BOOLEAN NOT NULL DEFAULT FALSE;",
                "ALTER TABLE public.business_settings ADD COLUMN IF NOT EXISTS cash_advance_commission_type VARCHAR(20) NOT NULL DEFAULT 'percentage';",
                "ALTER TABLE public.business_settings ADD COLUMN IF NOT EXISTS cash_advance_commission_value NUMERIC(12, 4) NOT NULL DEFAULT 0.0;",
                "ALTER TABLE public.business_settings ADD COLUMN IF NOT EXISTS cash_advance_require_supervisor BOOLEAN NOT NULL DEFAULT FALSE;",
                """
                CREATE TABLE IF NOT EXISTS public.cash_advances (
                    id VARCHAR(36) PRIMARY KEY,
                    business_id VARCHAR(36) NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    branch_id VARCHAR(36),
                    cash_session_id VARCHAR(36),
                    cash_register_id VARCHAR(64),
                    user_id VARCHAR(36),
                    user_name VARCHAR(120) NOT NULL DEFAULT 'Cajero',
                    supervisor_name VARCHAR(120),
                    cash_currency VARCHAR(10) NOT NULL,
                    cash_amount NUMERIC(14, 2) NOT NULL,
                    cash_amount_usd NUMERIC(14, 2) NOT NULL,
                    bill_breakdown_json JSONB NOT NULL DEFAULT '{}'::jsonb,
                    commission_type VARCHAR(20) NOT NULL DEFAULT 'none',
                    commission_rate NUMERIC(12, 4) NOT NULL DEFAULT 0.0,
                    commission_amount_cash_currency NUMERIC(14, 2) NOT NULL DEFAULT 0.0,
                    commission_amount_usd NUMERIC(14, 2) NOT NULL DEFAULT 0.0,
                    payment_method_id VARCHAR(64) NOT NULL,
                    payment_method_label VARCHAR(120) NOT NULL,
                    payment_currency VARCHAR(10) NOT NULL DEFAULT 'VES',
                    received_amount NUMERIC(14, 2) NOT NULL,
                    received_amount_usd NUMERIC(14, 2) NOT NULL,
                    exchange_rate_snapshot NUMERIC(14, 4) NOT NULL DEFAULT 36.5,
                    reference_code VARCHAR(100) NOT NULL,
                    notes TEXT,
                    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc')
                );
                """,
                "CREATE INDEX IF NOT EXISTS ix_cash_advances_biz_branch_session ON public.cash_advances (business_id, branch_id, cash_session_id);",
                "ALTER TABLE public.cash_registers ADD COLUMN IF NOT EXISTS register_type VARCHAR(20) DEFAULT 'DESKTOP';",
                "ALTER TABLE public.cash_registers ADD COLUMN IF NOT EXISTS allowed_user_ids TEXT;",
                "ALTER TABLE public.cash_registers ADD COLUMN IF NOT EXISTS payment_methods TEXT;",
                "ALTER TABLE public.users ADD COLUMN IF NOT EXISTS access_pin VARCHAR(128);",
                """
                CREATE TABLE IF NOT EXISTS public.supervisor_auth_codes (
                    id VARCHAR(36) PRIMARY KEY,
                    business_id VARCHAR(36) NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    code_hash VARCHAR(64) NOT NULL,
                    salt VARCHAR(64) NOT NULL,
                    code_prefix VARCHAR(8) NOT NULL,
                    qr_payload_version VARCHAR(10) DEFAULT 'v1',
                    is_active BOOLEAN NOT NULL DEFAULT TRUE,
                    max_uses INTEGER,
                    times_used INTEGER NOT NULL DEFAULT 0,
                    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc'),
                    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc'),
                    expires_at TIMESTAMP WITHOUT TIME ZONE,
                    last_used_at TIMESTAMP WITHOUT TIME ZONE,
                    revoked_at TIMESTAMP WITHOUT TIME ZONE,
                    UNIQUE (business_id, user_id)
                );
                """,
                "CREATE INDEX IF NOT EXISTS ix_supervisor_auth_biz_active ON public.supervisor_auth_codes (business_id, is_active);",
                "ALTER TABLE public.clients ADD COLUMN IF NOT EXISTS last_reminder_sent_at TIMESTAMP WITHOUT TIME ZONE;",
                """ALTER TABLE public.business_settings ADD COLUMN IF NOT EXISTS enabled_currencies JSONB DEFAULT '["VES"]'::jsonb;""",
                """ALTER TABLE public.business_settings ADD COLUMN IF NOT EXISTS exchange_rates JSONB;""",
                """UPDATE public.business_settings SET exchange_rates = jsonb_build_object('USD', 1.0, 'VES', COALESCE(current_exchange_rate_bs, 36.5)::numeric, 'COP', 4200.0) WHERE exchange_rates IS NULL;""",
                """
                CREATE TABLE IF NOT EXISTS public.bcv_exchange_rates (
                    id VARCHAR(36) PRIMARY KEY,
                    usd_rate NUMERIC(14, 4) NOT NULL,
                    eur_rate NUMERIC(14, 4) NOT NULL,
                    value_date VARCHAR(64),
                    source VARCHAR(40) NOT NULL DEFAULT 'BCV_SCRAPING',
                    is_fallback_cache BOOLEAN NOT NULL DEFAULT FALSE,
                    synced_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc'),
                    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc')
                );
                """,
                "CREATE INDEX IF NOT EXISTS ix_bcv_exchange_rates_synced_at ON public.bcv_exchange_rates (synced_at DESC);",
                # Índices compuestos y parciales para paginación eficiente por negocio y fecha (PostgreSQL)
                "CREATE INDEX IF NOT EXISTS ix_products_biz_active_created ON public.products (business_id, created_at DESC) WHERE deleted_at IS NULL AND is_active = TRUE;",
                "CREATE INDEX IF NOT EXISTS ix_sales_biz_created ON public.sales (business_id, created_at DESC);",
                "CREATE INDEX IF NOT EXISTS ix_sales_biz_branch_created ON public.sales (business_id, branch_id, created_at DESC);",
                "CREATE INDEX IF NOT EXISTS ix_purchases_biz_created ON public.purchases (business_id, created_at DESC);",
                "CREATE INDEX IF NOT EXISTS ix_clients_biz_created ON public.clients (business_id, created_at DESC) WHERE deleted_at IS NULL;",
                "CREATE INDEX IF NOT EXISTS ix_suppliers_biz_name ON public.suppliers (business_id, name ASC) WHERE deleted_at IS NULL;",
                "CREATE INDEX IF NOT EXISTS ix_inv_tx_biz_created ON public.inventory_transactions (business_id, created_at DESC);",
                "CREATE INDEX IF NOT EXISTS ix_audit_logs_biz_created ON public.audit_logs (business_id, created_at DESC);",
                "CREATE INDEX IF NOT EXISTS ix_cash_sessions_biz_created ON public.cash_sessions (business_id, created_at DESC);",
                "CREATE INDEX IF NOT EXISTS ix_delivery_notes_biz_created ON public.delivery_notes (business_id, created_at DESC);",
                "CREATE INDEX IF NOT EXISTS ix_users_biz_created ON public.users (business_id, created_at DESC);",
            ]
        for alter_sql in additive_alters:
            try:
                async with engine.begin() as mig_conn:
                    await mig_conn.execute(text(alter_sql))
            except Exception as mig_err:
                print(f"[STARTUP] Migration note ({alter_sql[:55]}...): {mig_err}")

        async with engine.begin() as conn:
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS cash_register_pairings (
                    id VARCHAR(36) PRIMARY KEY,
                    pairing_code VARCHAR(10) UNIQUE NOT NULL,
                    cash_register_id VARCHAR(36) REFERENCES cash_registers(id) ON DELETE CASCADE,
                    business_id VARCHAR(36) REFERENCES businesses(id) ON DELETE CASCADE,
                    branch_id VARCHAR(36) REFERENCES branches(id) ON DELETE SET NULL,
                    branch_name VARCHAR(120),
                    name VARCHAR(80),
                    hardware_uuid VARCHAR(150),
                    device_name VARCHAR(120),
                    client_version VARCHAR(50),
                    status VARCHAR(20) DEFAULT 'PENDING',
                    device_token TEXT,
                    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc'),
                    expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
                );
            """))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_cash_register_pairings_code ON cash_register_pairings (pairing_code);"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_cash_register_pairings_status ON cash_register_pairings (status);"))

            # 3. Auto-reparación: Asegurar que toda empresa registrada posea su sucursal principal en branches
            await conn.execute(text("""
                INSERT INTO branches (id, business_id, name, address, is_active, created_at, updated_at)
                SELECT 
                    'br-' || substr(md5(b.id || '-main-branch'), 1, 8),
                    b.id,
                    'Principal - ' || COALESCE(NULLIF(b.trade_name, ''), NULLIF(b.legal_name, ''), 'Sede Principal'),
                    'Sede Principal',
                    true,
                    NOW() AT TIME ZONE 'utc',
                    NOW() AT TIME ZONE 'utc'
                FROM businesses b
                WHERE NOT EXISTS (SELECT 1 FROM branches br WHERE br.business_id = b.id);
            """))

            # 4. Auto-reparación: Asegurar que usuarios con business_id tengan su branch_id asignado a su sucursal
            await conn.execute(text("""
                UPDATE users u
                SET branch_id = (
                    SELECT br.id FROM branches br 
                    WHERE br.business_id = u.business_id 
                    ORDER BY br.created_at ASC 
                    LIMIT 1
                )
                WHERE u.business_id IS NOT NULL AND u.branch_id IS NULL;
            """))

            # 5. Módulo de Clientes y Cuentas por Cobrar (CxC Ledger)
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS clients (
                    id VARCHAR(36) PRIMARY KEY,
                    business_id VARCHAR(36) NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    name VARCHAR(255) NOT NULL,
                    email VARCHAR(255),
                    phone VARCHAR(50),
                    address TEXT,
                    identification_type VARCHAR(20) NOT NULL DEFAULT 'CI',
                    identification_number VARCHAR(50) NOT NULL,
                    credit_limit_usd NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    current_debt NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    is_active BOOLEAN NOT NULL DEFAULT TRUE,
                    version INTEGER NOT NULL DEFAULT 1,
                    is_synced BOOLEAN NOT NULL DEFAULT FALSE,
                    deleted_at TIMESTAMP WITHOUT TIME ZONE NULL,
                    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc'),
                    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc')
                );
            """))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS idx_clients_business_id ON clients(business_id);"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS idx_clients_identification ON clients(identification_number);"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS idx_clients_name ON clients(name);"))

            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS client_receivables_ledger (
                    id VARCHAR(36) PRIMARY KEY,
                    client_id VARCHAR(36) NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                    sale_id VARCHAR(36) NULL,
                    tx_type VARCHAR(20) NOT NULL DEFAULT 'CHARGE',
                    amount_usd NUMERIC(12, 2) NOT NULL,
                    exchange_rate NUMERIC(12, 4) NOT NULL DEFAULT 1.0000,
                    reference VARCHAR(100) NULL,
                    notes TEXT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc')
                );
            """))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS idx_cxc_ledger_client_id ON client_receivables_ledger(client_id);"))

            try:
                await conn.execute(text("""
                    CREATE OR REPLACE VIEW view_client_balances AS
                    SELECT 
                        c.id AS client_id,
                        c.business_id,
                        c.name,
                        c.identification_type,
                        c.identification_number,
                        c.credit_limit_usd,
                        COALESCE(SUM(
                            CASE 
                                WHEN l.tx_type = 'CHARGE' THEN l.amount_usd
                                WHEN l.tx_type IN ('PAYMENT', 'DISCOUNT') THEN -l.amount_usd
                                ELSE 0 
                            END
                        ), 0.00) AS current_debt_usd
                    FROM clients c
                    LEFT JOIN client_receivables_ledger l ON c.id = l.client_id
                    WHERE c.deleted_at IS NULL
                    GROUP BY c.id, c.business_id, c.name, c.identification_type, c.identification_number, c.credit_limit_usd;
                """))
            except Exception:
                pass

            # 6. Ecosistema Transaccional de Ventas (Sales, Items, Payments, Sessions, Delivery Notes, Returns)
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS cash_sessions (
                    id VARCHAR(36) PRIMARY KEY,
                    business_id VARCHAR(36) NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    branch_id VARCHAR(36) NOT NULL REFERENCES branches(id) ON DELETE CASCADE,
                    cash_register_id VARCHAR(36) NULL,
                    user_id VARCHAR(36) NULL,
                    user_email VARCHAR(255) NULL,
                    status VARCHAR(20) NOT NULL DEFAULT 'open',
                    opening_balance_usd NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    opening_balance_bs NUMERIC(14, 2) NOT NULL DEFAULT 0.00,
                    closing_balance_usd NUMERIC(12, 2) NULL,
                    closing_balance_bs NUMERIC(14, 2) NULL,
                    total_sales_usd NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    total_sales_bs NUMERIC(14, 2) NOT NULL DEFAULT 0.00,
                    difference_notes TEXT NULL,
                    opening_time TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc'),
                    closing_time TIMESTAMP WITHOUT TIME ZONE NULL,
                    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc')
                );
                CREATE INDEX IF NOT EXISTS idx_cash_sessions_business ON cash_sessions(business_id);
                CREATE INDEX IF NOT EXISTS idx_cash_sessions_branch ON cash_sessions(branch_id);
                CREATE INDEX IF NOT EXISTS idx_cash_sessions_status ON cash_sessions(status);

                CREATE TABLE IF NOT EXISTS sales (
                    id VARCHAR(36) PRIMARY KEY,
                    business_id VARCHAR(36) NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    branch_id VARCHAR(36) NOT NULL REFERENCES branches(id) ON DELETE CASCADE,
                    cash_session_id VARCHAR(36) NULL,
                    device_id VARCHAR(64) NULL,
                    cash_register_id VARCHAR(36) NULL,
                    client_id VARCHAR(36) NULL REFERENCES clients(id) ON DELETE SET NULL,
                    client_name VARCHAR(255) NOT NULL DEFAULT 'Cliente Final',
                    invoice_number VARCHAR(60) NULL,
                    subtotal_usd NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    tax_amount_usd NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    igtf_amount_usd NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    total_amount_usd NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    total_amount_bs NUMERIC(14, 2) NOT NULL DEFAULT 0.00,
                    exchange_rate NUMERIC(12, 4) NOT NULL DEFAULT 1.0000,
                    status VARCHAR(20) NOT NULL DEFAULT 'completed',
                    version INTEGER NOT NULL DEFAULT 1,
                    is_synced BOOLEAN NOT NULL DEFAULT FALSE,
                    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc'),
                    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc')
                );
                CREATE INDEX IF NOT EXISTS idx_sales_business ON sales(business_id);
                CREATE INDEX IF NOT EXISTS idx_sales_branch ON sales(branch_id);
                CREATE INDEX IF NOT EXISTS idx_sales_session ON sales(cash_session_id);
                CREATE INDEX IF NOT EXISTS idx_sales_created_at ON sales(created_at);
                CREATE INDEX IF NOT EXISTS idx_sales_invoice ON sales(invoice_number);

                CREATE TABLE IF NOT EXISTS sale_items (
                    id VARCHAR(36) PRIMARY KEY,
                    sale_id VARCHAR(36) NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
                    product_id VARCHAR(36) NOT NULL,
                    product_name VARCHAR(255) NOT NULL,
                    quantity NUMERIC(12, 3) NOT NULL,
                    unit_price_usd NUMERIC(12, 2) NOT NULL,
                    tax_rate NUMERIC(5, 2) NOT NULL DEFAULT 16.00,
                    tax_amount_usd NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    total_price_usd NUMERIC(12, 2) NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_sale_items_sale ON sale_items(sale_id);
                CREATE INDEX IF NOT EXISTS idx_sale_items_product ON sale_items(product_id);

                CREATE TABLE IF NOT EXISTS sale_payments (
                    id VARCHAR(36) PRIMARY KEY,
                    sale_id VARCHAR(36) NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
                    payment_method_id VARCHAR(50) NOT NULL,
                    payment_method_label VARCHAR(100) NOT NULL,
                    currency VARCHAR(10) NOT NULL DEFAULT 'USD',
                    exchange_rate NUMERIC(12, 4) NOT NULL DEFAULT 1.0000,
                    amount_tendered NUMERIC(14, 2) NOT NULL,
                    amount_usd NUMERIC(12, 2) NOT NULL,
                    reference_code VARCHAR(100) NULL,
                    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc')
                );
                CREATE INDEX IF NOT EXISTS idx_sale_payments_sale ON sale_payments(sale_id);
                CREATE INDEX IF NOT EXISTS idx_sale_payments_method ON sale_payments(payment_method_id);

                CREATE TABLE IF NOT EXISTS delivery_notes (
                    id VARCHAR(36) PRIMARY KEY,
                    business_id VARCHAR(36) NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    branch_id VARCHAR(36) NOT NULL REFERENCES branches(id) ON DELETE CASCADE,
                    sale_id VARCHAR(36) NULL REFERENCES sales(id) ON DELETE SET NULL,
                    document_number VARCHAR(50) NOT NULL,
                    client_id VARCHAR(36) NULL,
                    client_name VARCHAR(255) NOT NULL DEFAULT 'Cliente Final',
                    status VARCHAR(20) NOT NULL DEFAULT 'EMITIDA',
                    subtotal_usd NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    total_amount_usd NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    total_amount_bs NUMERIC(14, 2) NOT NULL DEFAULT 0.00,
                    exchange_rate NUMERIC(12, 4) NOT NULL DEFAULT 1.0000,
                    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc')
                );
                CREATE INDEX IF NOT EXISTS idx_delivery_notes_business ON delivery_notes(business_id);
                CREATE INDEX IF NOT EXISTS idx_delivery_notes_doc ON delivery_notes(document_number);

                CREATE TABLE IF NOT EXISTS delivery_note_items (
                    id VARCHAR(36) PRIMARY KEY,
                    delivery_note_id VARCHAR(36) NOT NULL REFERENCES delivery_notes(id) ON DELETE CASCADE,
                    product_id VARCHAR(36) NOT NULL,
                    product_name VARCHAR(255) NOT NULL,
                    quantity NUMERIC(12, 3) NOT NULL,
                    unit_price_usd NUMERIC(12, 2) NOT NULL,
                    total_price_usd NUMERIC(12, 2) NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_delivery_note_items_dn ON delivery_note_items(delivery_note_id);

                CREATE TABLE IF NOT EXISTS returns (
                    id VARCHAR(36) PRIMARY KEY,
                    business_id VARCHAR(36) NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    sale_id VARCHAR(36) NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
                    supervisor_id VARCHAR(36) NULL,
                    reason TEXT NOT NULL,
                    refund_amount_usd NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    restock_items BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT (NOW() AT TIME ZONE 'utc')
                );
                CREATE INDEX IF NOT EXISTS idx_returns_business ON returns(business_id);
                CREATE INDEX IF NOT EXISTS idx_returns_sale ON returns(sale_id);

                CREATE TABLE IF NOT EXISTS return_items (
                    id VARCHAR(36) PRIMARY KEY,
                    return_id VARCHAR(36) NOT NULL REFERENCES returns(id) ON DELETE CASCADE,
                    product_id VARCHAR(36) NOT NULL,
                    quantity NUMERIC(12, 3) NOT NULL,
                    unit_price_usd NUMERIC(12, 2) NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_return_items_ret ON return_items(return_id);
            """))
    except Exception:
        pass

    # Iniciar scheduler centralizado de tasas BCV (08:00, 13:00, 17:30 VET / UTC-4)
    try:
        from app.services.bcv_service import start_bcv_scheduler
        start_bcv_scheduler()
    except Exception as bcv_sched_err:
        print(f"[STARTUP] BCV scheduler note: {bcv_sched_err}")


@app.on_event("shutdown")
async def on_shutdown():
    try:
        from app.services.bcv_service import stop_bcv_scheduler
        stop_bcv_scheduler()
    except Exception:
        pass

