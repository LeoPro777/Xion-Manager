import os
import sys
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from httpx import AsyncClient, ASGITransport

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-multicurrency-geo")

from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.models.entities import Business, Branch, SystemSettings, Category, Product, User, CashRegister
from app.main import app


@pytest_asyncio.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        user = User(
            id="usr-frontier-01",
            email="frontera@triak.app",
            hashed_password="hashed-password-test",
            full_name="Carlos Frontera",
            role="OWNER",
            is_active=True,
        )
        session.add(user)
        await session.commit()
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_onboarding_geo_and_multicurrency_end_to_end(async_session: AsyncSession):
    async def override_get_db():
        yield async_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        initial_token = create_access_token(
            {"sub": "frontera@triak.app", "user_id": "usr-frontier-01", "role": "OWNER"}
        )

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Complete Onboarding with Venezuela + Zulia + Maracaibo + Multi-currency (USD base + VES + COP)
            onb_resp = await client.post(
                "/api/v1/onboarding/complete",
                headers={"Authorization": f"Bearer {initial_token}"},
                json={
                    "user_id": "usr-frontier-01",
                    "full_name": "Carlos Frontera",
                    "phone": "+58 412-1234567",
                    "primary_company": {
                        "legal_name": "Inversiones Frontera C.A.",
                        "trade_name": "Abasto Frontera",
                        "tax_id": "J-41234567-8",
                        "phone": "+58 412-1234567",
                        "email": "frontera@triak.app",
                        "address": "Av. 5 de Julio, Local 12",
                        "country": "Venezuela",
                        "state": "Zulia",
                        "municipality": "Maracaibo",
                        "latitude": 10.6666,
                        "longitude": -71.6124,
                    },
                    "base_currency": "USD",
                    "enabled_currencies": ["VES", "COP"],
                    "exchange_rates": {"USD": 1.0, "VES": 68.5, "COP": 4200.0},
                    "current_exchange_rate_bs": 68.5,
                    "tax_rate": 16.0,
                    "enable_taxes": True,
                },
            )
            assert onb_resp.status_code == 200, onb_resp.text
            onb_data = onb_resp.json()
            biz_id = onb_data["business"]["id"]
            assert onb_data["business"]["country"] == "Venezuela"
            assert onb_data["business"]["state"] == "Zulia"
            assert onb_data["business"]["municipality"] == "Maracaibo"
            assert onb_data["settings"]["base_currency"] == "USD"
            assert set(onb_data["settings"]["enabled_currencies"]) == {"VES", "COP"}

            tenant_token = create_access_token(
                {
                    "sub": "frontera@triak.app",
                    "user_id": "usr-frontier-01",
                    "business_id": biz_id,
                    "role": "OWNER",
                }
            )
            auth_headers = {"Authorization": f"Bearer {tenant_token}"}

            # 2. Verify GET /settings/exchange-rate returns USD base + VES & COP rates + COP cash_denominations
            get_cfg = await client.get("/api/v1/settings/exchange-rate", headers=auth_headers)
            assert get_cfg.status_code == 200, get_cfg.text
            cfg_json = get_cfg.json()
            assert cfg_json["base_currency"] == "USD"
            assert set(cfg_json["enabled_currencies"]) == {"VES", "COP"}
            assert cfg_json["exchange_rates"]["USD"] == 1.0
            assert cfg_json["exchange_rates"]["VES"] == 68.5
            assert cfg_json["exchange_rates"]["COP"] == 4200.0
            assert cfg_json["cash_denominations"]["COP"] == [2000, 5000, 10000, 20000, 50000, 100000]

            # 3. Seed a POS cash register & product to test POS sync + Public Catalog
            branch_res = await client.get("/api/v1/branches", headers=auth_headers)
            assert branch_res.status_code == 200
            branch_id = branch_res.json()[0]["id"]

            reg = CashRegister(
                id="reg-frontier-01",
                business_id=biz_id,
                branch_id=branch_id,
                name="Caja Frontera 01",
                is_active=True,
            )
            prod = Product(
                id="prod-harina-01",
                business_id=biz_id,
                category="Víveres",
                sku="HAR-001",
                name="Harina Precocida 1kg",
                cost_price=1.0,
                sale_price=2.0,
                current_stock=50.0,
                cached_stock_quantity=50.0,
                show_in_catalog=True,
                is_active=True,
            )
            async_session.add_all([reg, prod])
            await async_session.commit()

            # 4. Verify POS Bootstrap & Delta expose currency_config + COP denominations + geo fields
            boot = await client.get(
                f"/api/v1/pos/sync/bootstrap?business_id={biz_id}",
                headers={**auth_headers, "X-Business-Id": biz_id},
            )
            assert boot.status_code == 200, boot.text
            boot_json = boot.json()
            assert boot_json["business"]["country"] == "Venezuela"
            assert boot_json["business"]["state"] == "Zulia"
            assert boot_json["business"]["municipality"] == "Maracaibo"
            assert boot_json["currency_config"]["base_currency"] == "USD"
            assert set(boot_json["currency_config"]["enabled_currencies"]) == {"VES", "COP"}
            assert boot_json["currency_config"]["exchange_rates"]["COP"] == 4200.0
            assert boot_json["cash_denominations"]["COP"] == [2000, 5000, 10000, 20000, 50000, 100000]
            assert boot_json["cash_rules"]["COP"]["min_bill"] == 2000
            assert boot_json["cash_rules"]["COP"]["gcd"] == 1000

            delta = await client.get(
                f"/api/v1/pos/sync/delta?business_id={biz_id}",
                headers={**auth_headers, "X-Business-Id": biz_id},
            )
            assert delta.status_code == 200, delta.text
            assert delta.json()["currency_config"]["exchange_rates"]["COP"] == 4200.0

            pay_cfg = await client.get(
                "/api/v1/pos/sync/payment-config",
                headers={**auth_headers, "X-Business-Id": biz_id},
            )
            assert pay_cfg.status_code == 200, pay_cfg.text
            assert pay_cfg.json()["currency_config"]["base_currency"] == "USD"
            assert pay_cfg.json()["cash_denominations"]["COP"] == [2000, 5000, 10000, 20000, 50000, 100000]

            # 5. Create Public Catalog in 'ALL' mode and verify USD + VES + COP prices
            cat_cfg = await client.put(
                "/api/v1/catalog/config",
                headers=auth_headers,
                json={
                    "slug": "abasto-frontera",
                    "is_active": True,
                    "display_name": "Abasto Frontera",
                    "description": "Precios multimoneda",
                    "whatsapp_number": "584121234567",
                    "price_display_mode": "ALL",
                    "hide_out_of_stock": False,
                    "min_stock_threshold": 0,
                },
            )
            assert cat_cfg.status_code == 200, cat_cfg.text

            pub_all = await client.get("/api/v1/public/catalog/abasto-frontera")
            assert pub_all.status_code == 200, pub_all.text
            item_all = pub_all.json()["items"][0]
            assert item_all["price_usd"] == 2.0
            assert item_all["price_bs"] == 137.0
            assert item_all["price_cop"] == 8400.0
            assert item_all["prices"] == {"USD": 2.0, "VES": 137.0, "COP": 8400.0}

            # 6. Switch catalog mode to COP_ONLY and verify only COP is exposed
            await client.put(
                "/api/v1/catalog/config",
                headers=auth_headers,
                json={
                    "slug": "abasto-frontera",
                    "is_active": True,
                    "display_name": "Abasto Frontera",
                    "price_display_mode": "COP_ONLY",
                },
            )
            pub_cop = await client.get("/api/v1/public/catalog/abasto-frontera")
            assert pub_cop.status_code == 200
            item_cop = pub_cop.json()["items"][0]
            assert item_cop["prices"] == {"COP": 8400.0}
            assert item_cop["price_usd"] is None
            assert item_cop["price_bs"] is None
            assert item_cop["price_cop"] == 8400.0

            # 7. Switch business base_currency to COP (e.g. Táchira border store pricing directly in Pesos)
            upd_base = await client.put(
                "/api/v1/settings/exchange-rate",
                headers=auth_headers,
                json={
                    "base_currency": "COP",
                    "enabled_currencies": ["USD", "VES"],
                    "exchange_rates": {
                        "COP": 1.0,
                        "USD": 1.0 / 4000.0,
                        "VES": 70.0 / 4000.0,
                    },
                    "tax_rate": 16.0,
                    "enable_taxes": True,
                    "auto_sync_pos": True,
                },
            )
            assert upd_base.status_code == 200, upd_base.text
            assert upd_base.json()["base_currency"] == "COP"
            assert upd_base.json()["currency_symbol"] == "COP"
    finally:
        app.dependency_overrides.clear()
