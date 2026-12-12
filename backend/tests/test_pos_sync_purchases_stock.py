import os
import sys
import uuid
import asyncio
import pytest

# Configurar SQLite en memoria antes de importar app.core.database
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
from app.api.v1.api_router import api_router, xion_pay_state
from app.models.entities import (
    Business,
    Branch,
    Product,
    Supplier,
    Purchase,
    PurchaseItem,
    InventoryTransaction,
    SupplierPayablesLedger,
)


async def _run_full_sync_integration_test():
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

    biz_id = f"biz-{uuid.uuid4().hex[:8]}"
    branch_id = f"br-{uuid.uuid4().hex[:8]}"
    prod_id = f"prod-{uuid.uuid4().hex[:8]}"
    sup_id = f"sup-{uuid.uuid4().hex[:8]}"
    pur_pos_id = f"pur-{uuid.uuid4().hex[:8]}"
    inv_dup_id = f"kdx-{uuid.uuid4().hex[:8]}"
    sale_id = f"sale-{uuid.uuid4().hex[:8]}"
    shrink_id = f"shr-{uuid.uuid4().hex[:8]}"

    # Seed inicial en BD
    async with TestSession() as db:
        db.add(Business(
            id=biz_id,
            legal_name="Test Market C.A.",
            trade_name="Test Market",
            tax_id=f"J-{uuid.uuid4().hex[:8]}",
            phone="04141234567",
            email=f"test-{uuid.uuid4().hex[:6]}@xion.com",
        ))
        db.add(Branch(id=branch_id, business_id=biz_id, name="Sucursal Centro", address="Av. Principal 123", is_active=True))
        db.add(Product(
            id=prod_id,
            business_id=biz_id,
            sku="HAR-PAN-TEST",
            barcode="7590000000001",
            name="Harina PAN 1kg",
            cost_price=2.00,
            sale_price=3.50,
            current_stock=10.0,
            cached_stock_quantity=10.0,
            min_stock_alert=5.0,
            is_active=True,
        ))
        await db.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers = {"X-Business-Id": biz_id}

        # 1. BOOTSTRAP: verificar stock real = 10.0 (no 100.0 hardcodeado)
        r_boot = await client.get("/api/v1/pos/sync/bootstrap", headers=headers)
        assert r_boot.status_code == 200, r_boot.text
        boot_data = r_boot.json()
        boot_prod = next((p for p in boot_data["products"] if p["id"] == prod_id), None)
        assert boot_prod is not None, "Producto no encontrado en bootstrap"
        assert boot_prod["current_stock"] == 10.0, f"Esperado 10.0, obtenido {boot_prod['current_stock']}"
        assert "suppliers" in boot_data and "purchases" in boot_data

        # 2. PUSH desde POS: Proveedor + Compra (+20 a $3.00) + Producto con stock=30 + Movimiento PURCHASE duplicado
        push_payload = {
            "business_id": biz_id,
            "branch_id": branch_id,
            "cash_register_id": "pos-01",
            "terminal_id": "TERM-01",
            "suppliers": [{
                "id": sup_id,
                "name": "Distribuidora Polar Test",
                "rif": "J-99999999-0",
                "identification_number": "J-99999999-0",
                "is_active": True,
            }],
            "products": [{
                "id": prod_id,
                "sku": "HAR-PAN-TEST",
                "name": "Harina PAN 1kg",
                "sale_price": 3.50,
                "cost_price": 3.00,
                "current_stock": 30.0,  # Snapshot POS que NO debe causar doble conteo
                "is_active": True,
            }],
            "purchases": [{
                "id": pur_pos_id,
                "branch_id": branch_id,
                "supplier_id": sup_id,
                "supplier_name": "Distribuidora Polar Test",
                "supplier_rif": "J-99999999-0",
                "invoice_number": "FAC-POS-001",
                "exchange_rate": 36.50,
                "total_amount_usd": 60.00,
                "total_amount_bs": 2190.00,
                "payment_type": "credit",
                "payment_status": "partial",
                "paid_amount_usd": 10.00,
                "pending_amount_usd": 50.00,
                "credit_days": 15,
                "items": [{
                    "id": f"pi-{uuid.uuid4().hex[:8]}",
                    "product_id": prod_id,
                    "product_sku": "HAR-PAN-TEST",
                    "product_name": "Harina PAN 1kg",
                    "quantity": 20.0,
                    "unit_cost_usd": 3.00,
                    "cost_usd": 3.00,
                    "total_cost_usd": 60.00,
                    "total_usd": 60.00,
                }],
            }],
            "inventory_movements": [{
                "id": inv_dup_id,
                "product_id": prod_id,
                "type": "IN_PURCHASE",
                "reason": "PURCHASE",
                "quantity": 20.0,
                "unit_cost_usd": 3.00,
            }],
            "sales": [],
        }

        r_push = await client.post("/api/v1/pos/sync/push", json=push_payload, headers=headers)
        assert r_push.status_code == 200, r_push.text
        push_res = r_push.json()

        assert sup_id in push_res["synced_uuids"]["suppliers"]
        assert prod_id in push_res["synced_uuids"]["products"]
        assert pur_pos_id in push_res["synced_uuids"]["purchases"]
        assert inv_dup_id in push_res["synced_uuids"]["inventory_movements"]
        # Stock exacto = 10 + 20 = 30.0 (CERO doble/triple conteo)
        assert push_res["recalculated_stock"][prod_id] == 30.0, f"Doble conteo detectado: {push_res['recalculated_stock']}"

        # Verificar costo promedio ponderado y CxP en BD
        async with TestSession() as db:
            p_row = (await db.execute(select(Product).where(Product.id == prod_id))).scalar_one()
            assert float(p_row.current_stock) == 30.0
            assert round(float(p_row.cost_price), 4) == 2.6667, f"Costo esperado 2.6667, obtenido {p_row.cost_price}"

            pi_rows = (await db.execute(select(PurchaseItem).where(PurchaseItem.purchase_id == pur_pos_id))).scalars().all()
            assert len(pi_rows) == 1 and float(pi_rows[0].quantity) == 20.0

            s_row = (await db.execute(select(Supplier).where(Supplier.id == sup_id))).scalar_one()
            assert float(s_row.current_balance_usd) == 50.0

        # 3. IDEMPOTENCIA: Reenviar el mismo push no debe alterar stock
        r_push2 = await client.post("/api/v1/pos/sync/push", json=push_payload, headers=headers)
        assert r_push2.status_code == 200
        async with TestSession() as db:
            p_row = (await db.execute(select(Product).where(Product.id == prod_id))).scalar_one()
            assert float(p_row.current_stock) == 30.0, f"Idempotencia rota: stock={p_row.current_stock}"

        # 4. PUSH Venta (-5) + Merma (-2) => stock debe bajar a 23.0
        r_push3 = await client.post("/api/v1/pos/sync/push", headers=headers, json={
            "business_id": biz_id,
            "branch_id": branch_id,
            "terminal_id": "TERM-01",
            "sales": [{
                "sale_uuid": sale_id,
                "invoice_number": "FAC-V-001",
                "total_usd": 17.50,
                "total_bs": 638.75,
                "exchange_rate": 36.50,
                "items": [{
                    "product_id": prod_id,
                    "product_name": "Harina PAN 1kg",
                    "quantity": 5.0,
                    "unit_price_usd": 3.50,
                    "total_price_usd": 17.50,
                }],
            }],
            "inventory_movements": [{
                "id": shrink_id,
                "product_id": prod_id,
                "type": "OUT_SHRINKAGE",
                "reason": "SHRINKAGE",
                "quantity": 2.0,
                "unit_cost_usd": 2.6667,
            }],
        })
        assert r_push3.status_code == 200, r_push3.text
        res3 = r_push3.json()
        assert sale_id in res3["synced_uuids"]["sales"]
        assert shrink_id in res3["synced_uuids"]["inventory_movements"]
        assert res3["recalculated_stock"][prod_id] == 23.0, f"Esperado 23.0, obtenido {res3['recalculated_stock']}"

        # 5. DELTA PULL: debe devolver stock=23.0 y la compra de la sucursal con sus items
        r_delta = await client.get(f"/api/v1/pos/sync/delta?branch_id={branch_id}", headers=headers)
        assert r_delta.status_code == 200, r_delta.text
        delta_data = r_delta.json()
        delta_prod = next((p for p in delta_data["products_updated"] if p["id"] == prod_id), None)
        assert delta_prod is not None and delta_prod["current_stock"] == 23.0
        delta_pur = next((pur for pur in delta_data["purchases"] if pur["id"] == pur_pos_id), None)
        assert delta_pur is not None and len(delta_pur["items"]) == 1

        # 6. COMPRA CREADA EN WEB (POST /api/v1/purchases) -> reflejada en DELTA PULL (+7 => stock=30.0)
        r_web_pur = await client.post("/api/v1/purchases", json={
            "supplier_id": sup_id,
            "supplier_name": "Distribuidora Polar Test",
            "branch_id": branch_id,
            "invoice_number": "FAC-WEB-002",
            "total_amount_usd": 21.00,
            "total_amount_bs": 766.50,
            "exchange_rate": 36.50,
            "payment_type": "cash",
            "items": [{
                "product_id": prod_id,
                "product_name": "Harina PAN 1kg",
                "quantity": 7.0,
                "cost_usd": 3.00,
                "total_usd": 21.00,
            }],
        })
        assert r_web_pur.status_code == 201, r_web_pur.text
        web_pur_id = r_web_pur.json()["purchase_id"]

        r_delta2 = await client.get(f"/api/v1/pos/sync/delta?branch_id={branch_id}", headers=headers)
        assert r_delta2.status_code == 200
        d2 = r_delta2.json()
        d2_prod = next((p for p in d2["products_updated"] if p["id"] == prod_id), None)
        assert d2_prod["current_stock"] == 30.0, f"Esperado 30.0 tras compra web, obtenido {d2_prod['current_stock']}"
        d2_web_pur = next((pur for pur in d2["purchases"] if pur["id"] == web_pur_id), None)
        assert d2_web_pur is not None and len(d2_web_pur["items"]) == 1

    await engine.dispose()


def test_pos_sync_purchases_and_stock_end_to_end():
    asyncio.run(_run_full_sync_integration_test())


if __name__ == "__main__":
    asyncio.run(_run_full_sync_integration_test())
    print("ALL SYNC INTEGRATION TESTS PASSED!")
