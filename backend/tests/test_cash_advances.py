import json
import os
import sys
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-cash-advances")

from app.core.database import Base, get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models.entities import (
    Business,
    Branch,
    User,
    CashRegister,
    SystemSettings,
    Sale,
    InventoryTransaction,
    CashAdvance,
)


@pytest_asyncio.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        biz = Business(
            id="biz-ca-1",
            legal_name="Comercio Tesorería C.A.",
            trade_name="Comercio Tesorería",
            tax_id="J-88888888-8",
            phone="+58 412-8888888",
            email="owner-ca@triak.app",
            is_active=True,
        )
        branch = Branch(
            id="br-ca-1",
            business_id="biz-ca-1",
            name="Sede Principal",
            address="Av. Bella Vista",
            is_active=True,
        )
        owner = User(
            id="usr-ca-owner",
            business_id="biz-ca-1",
            branch_id="br-ca-1",
            email="owner-ca@triak.app",
            hashed_password=get_password_hash("OwnerPass123!"),
            full_name="Dueño Tesorería",
            role="OWNER",
            approval_status="APPROVED",
            is_active=True,
        )
        cashier = User(
            id="usr-ca-cashier",
            business_id="biz-ca-1",
            branch_id="br-ca-1",
            email="cashier-ca@triak.app",
            hashed_password=get_password_hash("CashierPass123!"),
            full_name="Cajero Tesorería",
            role="CASHIER",
            approval_status="APPROVED",
            is_active=True,
        )
        mob = CashRegister(
            id="reg-mob-ca-1",
            business_id="biz-ca-1",
            branch_id="br-ca-1",
            name="Caja Mobile 01",
            register_type="MOBILE",
            is_active=True,
            allowed_user_ids=json.dumps(["usr-ca-owner", "usr-ca-cashier"]),
            payment_methods=json.dumps([]),
        )
        settings = SystemSettings(
            business_id="biz-ca-1",
            base_currency="USD",
            enabled_currencies=["VES"],
            exchange_rates={"USD": 1.0, "VES": 50.0, "COP": 4200.0},
            current_exchange_rate_bs=50.0,
            cash_advance_enabled=True,
            cash_advance_allow_usd=False,
            cash_advance_commission_type="percentage",
            cash_advance_commission_value=5.0,
            cash_advance_require_supervisor=False,
        )
        session.add_all([biz, branch, owner, cashier, mob, settings])
        await session.commit()
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_cash_advance_accounting_blocks_and_bidirectional_sync(async_session: AsyncSession):
    async def override_get_db():
        yield async_session

    app.dependency_overrides[get_db] = override_get_db

    owner_token = create_access_token({"sub": "usr-ca-owner", "business_id": "biz-ca-1", "role": "OWNER"})
    cashier_token = create_access_token({"sub": "usr-ca-cashier", "business_id": "biz-ca-1", "role": "CASHIER"})

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Abrir caja con $100 USD y Bs 2000
            r_open = await client.post(
                "/api/v1/cash-sessions/open",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={"branch_id": "br-ca-1", "opening_balance_usd": 100.0, "opening_balance_bs": 2000.0},
            )
            assert r_open.status_code == 201, r_open.text
            sess_id = r_open.json()["session"]["id"]

            # 0. Por defecto cash_advance_allow_usd=False -> avance en USD bloqueado (403)
            r_usd_blocked = await client.post(
                "/api/v1/cash-advances",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={
                    "branch_id": "br-ca-1",
                    "cash_session_id": sess_id,
                    "cash_currency": "USD",
                    "bill_breakdown": {"20": 2},
                    "payment_method_id": "PAGO_MOVIL",
                    "payment_method_label": "Pago Móvil",
                    "payment_currency": "VES",
                    "reference_code": "PM-BLOCKED",
                },
            )
            assert r_usd_blocked.status_code == 403

            # Dueño habilita avance en USD explícitamente
            r_allow_usd = await client.put(
                "/api/v1/settings/exchange-rate",
                headers={"Authorization": f"Bearer {owner_token}"},
                json={"cash_advance_allow_usd": True},
            )
            assert r_allow_usd.status_code == 200

            # 1. Avance de $40 USD (2x$20) con comisión 5% ($2) -> Pago Móvil a tasa 50 Bs/$
            r_adv = await client.post(
                "/api/v1/cash-advances",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={
                    "branch_id": "br-ca-1",
                    "cash_session_id": sess_id,
                    "cash_currency": "USD",
                    "bill_breakdown": {"20": 2},
                    "payment_method_id": "PAGO_MOVIL",
                    "payment_method_label": "Pago Móvil",
                    "payment_currency": "VES",
                    "reference_code": "PM-445566",
                },
            )
            assert r_adv.status_code == 201, r_adv.text
            adv_data = r_adv.json()
            assert adv_data["cash_amount"] == 40.0
            assert adv_data["commission_amount_usd"] == 2.0
            assert adv_data["received_amount_usd"] == 42.0
            assert adv_data["received_amount"] == 2100.0  # 42 * 50
            assert adv_data["expected_cash_usd"] == 60.0  # 100 - 40

            # Verificar que sales e inventory_transactions siguen en 0
            sales_cnt = (await async_session.execute(select(func.count()).select_from(Sale))).scalar()
            inv_cnt = (await async_session.execute(select(func.count()).select_from(InventoryTransaction))).scalar()
            assert sales_cnt == 0
            assert inv_cnt == 0

            # Verificar conciliación en /cash-sessions/summary
            r_sum = await client.get(
                "/api/v1/cash-sessions/summary?branch_id=br-ca-1",
                headers={"Authorization": f"Bearer {cashier_token}"},
            )
            assert r_sum.status_code == 200
            sum_data = r_sum.json()
            assert sum_data["session"]["expected_cash_usd"] == 60.0
            assert sum_data["by_method"]["PAGO_MOVIL"]["total_usd"] == 42.0
            assert sum_data["cash_advances_summary"]["count"] == 1
            assert sum_data["cash_advances_summary"]["total_exchanged_usd"] == 40.0
            assert sum_data["cash_advances_summary"]["total_commission_usd"] == 2.0

            # 2. Bloqueos: fondos insuficientes (400), referencia vacía (422), método efectivo como entrada (422)
            r_insuff = await client.post(
                "/api/v1/cash-advances",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={
                    "cash_session_id": sess_id,
                    "cash_currency": "USD",
                    "bill_breakdown": {"100": 1},
                    "payment_method_id": "PAGO_MOVIL",
                    "payment_method_label": "Pago Móvil",
                    "payment_currency": "VES",
                    "reference_code": "PM-999",
                },
            )
            assert r_insuff.status_code == 400

            r_noref = await client.post(
                "/api/v1/cash-advances",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={
                    "cash_session_id": sess_id,
                    "cash_currency": "USD",
                    "bill_breakdown": {"10": 1},
                    "payment_method_id": "PAGO_MOVIL",
                    "payment_method_label": "Pago Móvil",
                    "payment_currency": "VES",
                    "reference_code": "   ",
                },
            )
            assert r_noref.status_code == 422

            r_cash_in = await client.post(
                "/api/v1/cash-advances",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={
                    "cash_session_id": sess_id,
                    "cash_currency": "USD",
                    "bill_breakdown": {"10": 1},
                    "payment_method_id": "EFECTIVO_BS",
                    "payment_method_label": "Efectivo BS",
                    "payment_currency": "VES",
                    "reference_code": "REF-1",
                },
            )
            assert r_cash_in.status_code == 422

            # 3. Sync PULL (/pos/sync/payment-config) refleja cambio de comisión y deshabilitación (403)
            r_upd_cfg = await client.put(
                "/api/v1/settings/exchange-rate",
                headers={"Authorization": f"Bearer {owner_token}"},
                json={
                    "cash_advance_enabled": False,
                    "cash_advance_commission_type": "fixed",
                    "cash_advance_commission_value": 3.0,
                },
            )
            assert r_upd_cfg.status_code == 200

            r_pc = await client.get(
                "/api/v1/pos/sync/payment-config",
                headers={"Authorization": f"Bearer {owner_token}", "X-Business-Id": "biz-ca-1"},
            )
            assert r_pc.status_code == 200
            ca_cfg_sync = r_pc.json()["cash_advance_config"]
            assert ca_cfg_sync["enabled"] is False
            assert ca_cfg_sync["commission_type"] == "fixed"
            assert ca_cfg_sync["commission_value"] == 3.0

            # Función deshabilitada -> 403
            r_dis = await client.post(
                "/api/v1/cash-advances",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={
                    "cash_session_id": sess_id,
                    "cash_currency": "USD",
                    "bill_breakdown": {"10": 1},
                    "payment_method_id": "PAGO_MOVIL",
                    "payment_method_label": "Pago Móvil",
                    "payment_currency": "VES",
                    "reference_code": "PM-123",
                },
            )
            assert r_dis.status_code == 403

            # 4. Sync PUSH (/pos/sync/push) de un avance desde POS es idempotente
            r_push = await client.post(
                "/api/v1/pos/sync/push",
                headers={"Authorization": f"Bearer {owner_token}", "X-Business-Id": "biz-ca-1"},
                json={
                    "business_id": "biz-ca-1",
                    "branch_id": "br-ca-1",
                    "cash_advances": [
                        {
                            "id": "ca-pos-sync-001",
                            "cash_session_id": sess_id,
                            "cash_currency": "USD",
                            "cash_amount": 20.0,
                            "cash_amount_usd": 20.0,
                            "bill_breakdown": {"20": 1},
                            "commission_type": "fixed",
                            "commission_rate": 3.0,
                            "commission_amount_cash_currency": 3.0,
                            "commission_amount_usd": 3.0,
                            "payment_method_id": "ZELLE",
                            "payment_method_label": "Zelle",
                            "payment_currency": "USD",
                            "received_amount": 23.0,
                            "received_amount_usd": 23.0,
                            "exchange_rate_snapshot": 50.0,
                            "reference_code": "ZELLE-777",
                        }
                    ],
                },
            )
            assert r_push.status_code == 200, r_push.text
            assert "ca-pos-sync-001" in r_push.json()["synced_uuids"]["cash_advances"]

            # Cerrar caja y verificar cash_advances_summary en el cierre
            r_close = await client.post(
                "/api/v1/cash-sessions/close",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={"session_id": sess_id, "closing_balance_usd": 40.0, "closing_balance_bs": 2000.0},
            )
            assert r_close.status_code == 200, r_close.text
            assert r_close.json()["closed"] is True
            assert r_close.json()["cash_advances_summary"]["count"] == 2
            assert r_close.json()["cash_advances_summary"]["total_commission_usd"] == 5.0
    finally:
        app.dependency_overrides.clear()
