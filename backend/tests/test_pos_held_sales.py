import os
import sys
import uuid
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from httpx import AsyncClient, ASGITransport

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-held-sales")

from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.models.entities import Business, Branch
from app.main import app


@pytest_asyncio.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        biz_a = Business(
            id="biz-hs-a",
            legal_name="Negocio A",
            trade_name="Tienda A",
            tax_id="J-100000001",
            phone="+58 414-1000001",
            email="hs-a@xion.com",
            is_active=True,
        )
        biz_b = Business(
            id="biz-hs-b",
            legal_name="Negocio B",
            trade_name="Tienda B",
            tax_id="J-100000002",
            phone="+58 414-1000002",
            email="hs-b@xion.com",
            is_active=True,
        )
        br_a = Branch(id="br-hs-a", business_id=biz_a.id, name="Sede A", address="Dir A", is_active=True)
        br_b = Branch(id="br-hs-b", business_id=biz_b.id, name="Sede B", address="Dir B", is_active=True)
        session.add_all([biz_a, biz_b, br_a, br_b])
        await session.commit()
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_shared_held_sales_atomic_claim_and_multitenant_isolation(async_session: AsyncSession):
    async def override_get_db():
        yield async_session

    app.dependency_overrides[get_db] = override_get_db
    tok_a = create_access_token({"sub": "pos-1", "business_id": "biz-hs-a", "branch_id": "br-hs-a", "cash_register_id": "reg-01"})
    tok_b = create_access_token({"sub": "pos-b", "business_id": "biz-hs-b", "branch_id": "br-hs-b", "cash_register_id": "reg-b1"})
    headers_a = {
        "Authorization": f"Bearer {tok_a}",
        "X-Device-Token": tok_a,
        "X-Business-Id": "biz-hs-a",
    }
    headers_b = {
        "Authorization": f"Bearer {tok_b}",
        "X-Device-Token": tok_b,
        "X-Business-Id": "biz-hs-b",
    }

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 0. Sin autenticación -> 401; spoofing X-Business-Id -> 403
            r_unauth = await client.get("/api/v1/pos/held-sales")
            assert r_unauth.status_code == 401
            r_spoof = await client.get(
                "/api/v1/pos/held-sales",
                headers={"Authorization": f"Bearer {tok_a}", "X-Business-Id": "biz-hs-b"},
            )
            assert r_spoof.status_code == 403

            # 1. Validación: carrito vacío -> 422
            r_empty = await client.post(
                "/api/v1/pos/held-sales",
                headers=headers_a,
                json={"name": "Carrito vacío", "items": []},
            )
            assert r_empty.status_code == 422

            # 2. Caja 1 pausa carrito
            hs_id = str(uuid.uuid4())
            r_create = await client.post(
                "/api/v1/pos/held-sales",
                headers=headers_a,
                json={
                    "id": hs_id,
                    "branch_id": "br-hs-a",
                    "origin_register_id": "reg-01",
                    "origin_register_name": "Caja Principal",
                    "cashier_name": "Carlos",
                    "name": "Venta de Juan Pérez",
                    "client_identifier": "V-12345678",
                    "client_name": "Juan Pérez",
                    "items": [{"id": "prod-1", "sku": "SKU-01", "name": "Harina PAN", "price_usd": 1.60, "cart_quantity": 3}],
                },
            )
            assert r_create.status_code == 200, r_create.text
            assert r_create.json()["status"] == "CREATED"
            assert r_create.json()["held_sale"]["total_usd"] == 4.80

            # 3. Caja 2 del mismo negocio la ve; Negocio B NO ve nada
            r_list_a = await client.get("/api/v1/pos/held-sales?branch_id=br-hs-a", headers=headers_a)
            assert r_list_a.status_code == 200
            assert len(r_list_a.json()["held_sales"]) == 1
            assert r_list_a.json()["held_sales"][0]["origin_register_name"] == "Caja Principal"

            r_list_b = await client.get("/api/v1/pos/held-sales?branch_id=br-hs-b", headers=headers_b)
            assert r_list_b.status_code == 200
            assert r_list_b.json()["held_sales"] == []

            # 4. Reclamo atómico desde Caja 2 -> 200 CLAIMED
            r_claim_1 = await client.post(
                f"/api/v1/pos/held-sales/{hs_id}/claim",
                headers=headers_a,
                json={"register_id": "reg-02", "register_name": "Caja 2"},
            )
            assert r_claim_1.status_code == 200
            assert r_claim_1.json()["status"] == "CLAIMED"

            # 5. Segundo reclamo concurrente -> 409 Conflict
            r_claim_2 = await client.post(
                f"/api/v1/pos/held-sales/{hs_id}/claim",
                headers=headers_a,
                json={"register_id": "reg-01", "register_name": "Caja Principal"},
            )
            assert r_claim_2.status_code == 409
            assert "Caja 2" in r_claim_2.json()["detail"]

            # 6. Re-upsert de un ticket ya reclamado -> ALREADY_PROCESSED (no lo reabre)
            r_reupsert = await client.post(
                "/api/v1/pos/held-sales",
                headers=headers_a,
                json={
                    "id": hs_id,
                    "name": "Intento reapertura",
                    "items": [{"id": "prod-1", "price_usd": 1.60, "cart_quantity": 3}],
                },
            )
            assert r_reupsert.status_code == 200
            assert r_reupsert.json()["status"] == "ALREADY_PROCESSED"

            # 7. Cancelar/descartar una venta OPEN
            hs_id_2 = str(uuid.uuid4())
            await client.post(
                "/api/v1/pos/held-sales",
                headers=headers_a,
                json={
                    "id": hs_id_2,
                    "branch_id": "br-hs-a",
                    "name": "Ticket a cancelar",
                    "items": [{"id": "prod-2", "price_usd": 2.0, "cart_quantity": 1}],
                },
            )
            r_del = await client.delete(f"/api/v1/pos/held-sales/{hs_id_2}", headers=headers_a)
            assert r_del.status_code == 200
            assert r_del.json()["status"] == "CANCELLED"
            r_list_after = await client.get("/api/v1/pos/held-sales?branch_id=br-hs-a", headers=headers_a)
            assert r_list_after.json()["held_sales"] == []
    finally:
        app.dependency_overrides.clear()
