import os
import sys
import uuid
import asyncio

os.environ["USE_SQLITE_FALLBACK"] = "True"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["SUPABASE_URL"] = ""

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from httpx import AsyncClient, ASGITransport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from fastapi import FastAPI

from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.api.v1.api_router import api_router, xion_pay_state
from app.models.entities import Business, Branch, Product, SalePayment, CashSession


async def _run_bimonetary_tests():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    TestSession = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    app = FastAPI()
    app.include_router(api_router, prefix="/api/v1")

    async def override_get_db():
        async with TestSession() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    xion_pay_state["is_active"] = True
    xion_pay_state["status"] = "active"

    biz_id = f"biz-bm-{uuid.uuid4().hex[:6]}"
    branch_id = f"br-bm-{uuid.uuid4().hex[:6]}"
    prod_id = f"prod-bm-{uuid.uuid4().hex[:6]}"
    sale_id = f"sale-bm-{uuid.uuid4().hex[:8]}"
    sess_id = f"sess-bm-{uuid.uuid4().hex[:8]}"

    async with TestSession() as db:
        db.add(Business(
            id=biz_id,
            legal_name="Bimonetary Test C.A.",
            trade_name="Bimonetary Test",
            tax_id=f"J-{uuid.uuid4().hex[:8]}",
            phone="04141234567",
            email=f"bm-{uuid.uuid4().hex[:6]}@xion.com",
        ))
        db.add(Branch(id=branch_id, business_id=biz_id, name="Sucursal Principal", address="Calle 1", is_active=True))
        db.add(Product(
            id=prod_id,
            business_id=biz_id,
            sku="BM-001",
            name="Producto Test",
            cost_price=5.0,
            sale_price=10.0,
            current_stock=50.0,
            cached_stock_quantity=50.0,
            is_active=True,
        ))
        await db.commit()

    token = create_access_token({"sub": "bm-owner@xion.com", "business_id": biz_id, "role": "OWNER"})
    transport = ASGITransport(app=app)
    headers = {"X-Business-Id": biz_id, "Authorization": f"Bearer {token}"}

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Validación 422 en PUT /settings/cash-denominations (vacío, <= 0, duplicados)
        r_bad1 = await client.put("/api/v1/settings/cash-denominations", headers=headers, json={"USD": [], "VES": [5]})
        assert r_bad1.status_code == 422
        r_bad2 = await client.put("/api/v1/settings/cash-denominations", headers=headers, json={"USD": [5, 5], "VES": [10]})
        assert r_bad2.status_code == 422
        r_bad3 = await client.put("/api/v1/settings/cash-denominations", headers=headers, json={"USD": [0, 5], "VES": [10]})
        assert r_bad3.status_code == 422

        # 2. Guardar denominaciones válidas (desordenadas -> retorna ordenadas)
        custom_denoms = {"USD": [20, 5, 100, 10, 50], "VES": [500, 10, 20, 50, 100, 200]}
        r_put = await client.put("/api/v1/settings/cash-denominations", headers=headers, json=custom_denoms)
        assert r_put.status_code == 200, r_put.text
        assert r_put.json()["USD"] == [5, 10, 20, 50, 100]
        assert r_put.json()["VES"] == [10, 20, 50, 100, 200, 500]

        # 3. Bootstrap y Delta deben devolver cash_denominations en la raíz (incluyendo COP por defecto)
        expected_denoms = {
            "USD": [5, 10, 20, 50, 100],
            "VES": [10, 20, 50, 100, 200, 500],
            "COP": [2000, 5000, 10000, 20000, 50000, 100000],
        }
        r_boot = await client.get("/api/v1/pos/sync/bootstrap", headers=headers)
        assert r_boot.status_code == 200
        assert r_boot.json()["cash_denominations"] == expected_denoms

        r_delta = await client.get(f"/api/v1/pos/sync/delta?branch_id={branch_id}", headers=headers)
        assert r_delta.status_code == 200
        assert r_delta.json()["cash_denominations"] == expected_denoms

        # 4. Push de venta con vuelto bimonetario y seriales de billetes >= $50
        r_push = await client.post("/api/v1/pos/sync/push", headers=headers, json={
            "business_id": biz_id,
            "branch_id": branch_id,
            "sales": [{
                "sale_uuid": sale_id,
                "invoice_number": "FAC-BM-001",
                "total_usd": 45.0,
                "total_bs": 1642.5,
                "exchange_rate": 36.5,
                "items": [{"product_id": prod_id, "product_name": "Producto Test", "quantity": 1, "unit_price_usd": 45.0, "total_price_usd": 45.0}],
                "payments": [{
                    "payment_method_id": "efectivo_usd",
                    "payment_method_label": "Efectivo USD",
                    "currency": "USD",
                    "amount_tendered": 50.0,
                    "amount_usd": 45.0,
                    "change_amount": 5.0,
                    "change_currency": "USD",
                    "change_method": "CASH_USD",
                    "exchange_rate_snapshot": 36.5,
                    "bill_serials": ["AB12345678C"],
                }],
            }],
        })
        assert r_push.status_code == 200, r_push.text
        async with TestSession() as db:
            sp = (await db.execute(select(SalePayment).where(SalePayment.sale_id == sale_id))).scalar_one()
            assert float(sp.amount_tendered) == 50.0
            assert float(sp.change_amount) == 5.0
            assert sp.change_currency == "USD"
            assert sp.change_method == "CASH_USD"
            assert float(sp.exchange_rate_snapshot) == 36.5
            assert sp.bill_serials == ["AB12345678C"]

        # 5. Sesiones de caja bimonetarias (/pos/sessions/open y /close)
        r_open = await client.post("/api/v1/pos/sessions/open", json={
            "session_uuid": sess_id,
            "business_id": biz_id,
            "branch_id": branch_id,
            "cash_register_id": "pos-01",
            "opening_balance_usd": 100.0,
            "opening_balance_ves": 2000.0,
        })
        assert r_open.status_code == 200, r_open.text

        r_close = await client.post("/api/v1/pos/sessions/close", json={
            "session_uuid": sess_id,
            "declared_cash": 145.0,
            "closing_balance_ves": 2500.0,
            "expected_cash_usd": 145.0,
            "expected_cash_ves": 2500.0,
            "cash_count_details": {"USD": {"50": 2, "20": 2, "5": 1}, "VES": {"500": 5}},
        })
        assert r_close.status_code == 200, r_close.text
        async with TestSession() as db:
            cs = (await db.execute(select(CashSession).where(CashSession.id == sess_id))).scalar_one()
            assert float(cs.opening_balance_ves) == 2000.0
            assert float(cs.closing_balance_ves) == 2500.0
            assert float(cs.expected_cash_usd) == 145.0
            assert float(cs.expected_cash_ves) == 2500.0
            assert cs.cash_count_details == {"USD": {"50": 2, "20": 2, "5": 1}, "VES": {"500": 5}}

        # 6. Regla GCD en POST /api/v1/sales (USD = [5,10,20,50,100] -> gcd=5)
        r_sale_bad = await client.post("/api/v1/sales", headers=headers, json={
            "branch_id": branch_id,
            "subtotal_usd": 7.0,
            "total_amount_usd": 7.0,
            "exchange_rate": 36.5,
            "items": [{"product_id": prod_id, "product_name": "Producto Test", "quantity": 1, "unit_price_usd": 7.0, "total_price_usd": 7.0}],
            "payments": [{"payment_method_id": "efectivo_usd", "currency": "USD", "amount_tendered": 7.0, "amount_usd": 7.0}],
        })
        assert r_sale_bad.status_code == 422, f"Debió rechazar $7 con gcd=5, dio {r_sale_bad.status_code}"

        r_sale_ok = await client.post("/api/v1/sales", headers=headers, json={
            "branch_id": branch_id,
            "subtotal_usd": 10.0,
            "total_amount_usd": 10.0,
            "exchange_rate": 36.5,
            "items": [{"product_id": prod_id, "product_name": "Producto Test", "quantity": 1, "unit_price_usd": 10.0, "total_price_usd": 10.0}],
            "payments": [{"payment_method_id": "efectivo_usd", "currency": "USD", "amount_tendered": 10.0, "amount_usd": 10.0}],
        })
        assert r_sale_ok.status_code == 201, r_sale_ok.text

        # 7. Endpoints dedicados de sincronización de formas de pago y billetes
        r_pc = await client.get("/api/v1/pos/sync/payment-config", headers=headers)
        assert r_pc.status_code == 200, r_pc.text
        pc_data = r_pc.json()
        assert pc_data["cash_denominations"] == expected_denoms
        assert pc_data["cash_rules"]["USD"] == {"min_bill": 5, "gcd": 5}
        assert pc_data["cash_rules"]["VES"] == {"min_bill": 10, "gcd": 10}
        assert isinstance(pc_data["payment_methods"], list) and len(pc_data["payment_methods"]) > 0

        # Push de billetes desde POS
        r_pos_den = await client.put(
            "/api/v1/pos/sync/payment-config/denominations",
            headers=headers,
            json={"USD": [1, 5, 10, 20, 50, 100], "VES": [5, 10, 20, 50, 100, 200, 500]},
        )
        assert r_pos_den.status_code == 200, r_pos_den.text
        assert r_pos_den.json()["cash_rules"]["USD"]["min_bill"] == 1

        # Push de método de pago desde POS + verificar en delta
        r_pm_push = await client.post(
            "/api/v1/pos/sync/payment-methods/push",
            headers=headers,
            json={"payment_methods": [{
                "code": "zelle_pos_test",
                "name": "Zelle Caja",
                "currency": "USD",
                "is_digital": True,
                "applies_igtf": True,
                "requires_reference": True,
                "is_active": True,
            }]},
        )
        assert r_pm_push.status_code == 200, r_pm_push.text
        assert "zelle_pos_test" in r_pm_push.json()["synced_codes"]

        r_delta_pm = await client.get(f"/api/v1/pos/sync/delta?branch_id={branch_id}", headers=headers)
        assert r_delta_pm.status_code == 200
        assert any(pm["code"] == "zelle_pos_test" for pm in r_delta_pm.json()["payment_methods"])

    await engine.dispose()


def test_bimonetary_cash_denominations():
    asyncio.run(_run_bimonetary_tests())


if __name__ == "__main__":
    asyncio.run(_run_bimonetary_tests())
    print("ALL BIMONETARY DENOMINATIONS TESTS PASSED!")
