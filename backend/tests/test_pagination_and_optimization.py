import os
import sys
from datetime import datetime, timedelta
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-pagination")

from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.main import app
from app.models.entities import (
    Business,
    Branch,
    Product,
    Client,
    Supplier,
    Purchase,
    PurchaseItem,
    Sale,
    SaleItem,
    SalePayment,
    AuditLog,
)


@pytest_asyncio.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        biz = Business(
            id="biz-pg-01",
            legal_name="Paginacion Test C.A.",
            trade_name="Paginacion Test",
            tax_id="J-51234567-0",
            phone="+58 414-0000000",
            email="pg@triak.app",
            is_active=True,
        )
        br = Branch(
            id="br-pg-01",
            business_id=biz.id,
            name="Sede Principal",
            address="Av. Principal",
            is_active=True,
        )
        session.add_all([biz, br])

        base_dt = datetime(2026, 12, 1, 10, 0, 0)
        for i in range(1, 16):
            ts = base_dt + timedelta(minutes=i)
            session.add(
                Product(
                    id=f"prod-pg-{i:02d}",
                    business_id=biz.id,
                    sku=f"SKU-PG-{i:02d}",
                    name=f"Producto {i:02d}",
                    cost_price=1.0,
                    sale_price=2.0,
                    current_stock=10.0,
                    cached_stock_quantity=10.0,
                    is_active=True,
                    created_at=ts,
                )
            )
            session.add(
                Client(
                    id=f"cli-pg-{i:02d}",
                    business_id=biz.id,
                    name=f"Cliente {i:02d}",
                    identification_type="CI",
                    identification_number=f"V-100000{i:02d}",
                    current_debt=float(i),
                    is_active=True,
                    created_at=ts,
                )
            )
            session.add(
                Supplier(
                    id=f"sup-pg-{i:02d}",
                    business_id=biz.id,
                    name=f"Proveedor {i:02d}",
                    rif=f"J-200000{i:02d}-1",
                    is_active=True,
                    created_at=ts,
                )
            )
            pur_id = f"pur-pg-{i:02d}"
            session.add(
                Purchase(
                    id=pur_id,
                    business_id=biz.id,
                    branch_id=br.id,
                    supplier_id=f"sup-pg-{i:02d}",
                    supplier_name=f"Proveedor {i:02d}",
                    invoice_number=f"FAC-P-{i:02d}",
                    total_amount_usd=20.0,
                    total_amount_bs=730.0,
                    payment_type="cash",
                    payment_status="paid",
                    created_at=ts,
                )
            )
            session.add(
                PurchaseItem(
                    id=f"pi-pg-{i:02d}",
                    purchase_id=pur_id,
                    product_id=f"prod-pg-{i:02d}",
                    product_name=f"Producto {i:02d}",
                    quantity=5.0,
                    unit_cost_usd=4.0,
                    total_cost_usd=20.0,
                )
            )
            sale_id = f"sale-pg-{i:02d}"
            session.add(
                Sale(
                    id=sale_id,
                    business_id=biz.id,
                    branch_id=br.id,
                    invoice_number=f"INV-{i:02d}",
                    client_name=f"Cliente {i:02d}",
                    subtotal_usd=10.0,
                    total_amount_usd=10.0,
                    total_amount_bs=365.0,
                    exchange_rate=36.5,
                    status="completed",
                    created_at=ts,
                )
            )
            session.add(
                SaleItem(
                    id=f"si-pg-{i:02d}",
                    sale_id=sale_id,
                    product_id=f"prod-pg-{i:02d}",
                    product_name=f"Producto {i:02d}",
                    quantity=5.0,
                    unit_price_usd=2.0,
                    total_price_usd=10.0,
                )
            )
            session.add(
                SalePayment(
                    id=f"sp-pg-{i:02d}",
                    sale_id=sale_id,
                    payment_method_id="efectivo_usd",
                    payment_method_label="Efectivo USD",
                    currency="USD",
                    amount_tendered=10.0,
                    amount_usd=10.0,
                )
            )
            session.add(
                AuditLog(
                    id=f"aud-pg-{i:02d}",
                    business_id=biz.id,
                    action_type="CREATE",
                    module="INVENTORY",
                    description=f"Evento {i:02d}",
                    created_at=ts,
                )
            )
        await session.commit()
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_all_collection_endpoints_pagination_and_headers(async_session: AsyncSession):
    async def override_get_db():
        yield async_session

    app.dependency_overrides[get_db] = override_get_db
    token = create_access_token({"sub": "pg@triak.app", "business_id": "biz-pg-01", "role": "OWNER"})
    headers = {"Authorization": f"Bearer {token}"}

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            endpoints = [
                "/api/v1/inventory",
                "/api/v1/clients",
                "/api/v1/suppliers",
                "/api/v1/purchases",
                "/api/v1/sales",
                "/api/v1/audit/logs",
            ]
            for ep in endpoints:
                r1 = await client.get(f"{ep}?page=1&limit=5", headers=headers)
                assert r1.status_code == 200, f"{ep} failed: {r1.text}"
                data1 = r1.json()
                assert len(data1) == 5, f"{ep} expected 5 items, got {len(data1)}"
                assert r1.headers.get("x-total-count") == "15"
                assert r1.headers.get("x-page") == "1"
                assert r1.headers.get("x-limit") == "5"
                assert r1.headers.get("x-total-pages") == "3"
                assert r1.headers.get("x-has-next") == "true"

                r3 = await client.get(f"{ep}?page=3&limit=5", headers=headers)
                assert r3.status_code == 200
                data3 = r3.json()
                assert len(data3) == 5
                assert r3.headers.get("x-page") == "3"
                assert r3.headers.get("x-has-next") == "false"

                # Ensure pages are strictly disjoint (no duplicate IDs across pages)
                ids1 = {item["id"] for item in data1}
                ids3 = {item["id"] for item in data3}
                assert ids1.isdisjoint(ids3), f"{ep} returned overlapping records across pages"

            # Verify batched payments & items_count on /sales (no N+1)
            r_sales = await client.get("/api/v1/sales?page=1&limit=5", headers=headers)
            first_sale = r_sales.json()[0]
            assert first_sale["items_count"] == 1
            assert len(first_sale["payments"]) == 1

            # Verify batched items & branch_name on /purchases (no N+1)
            r_pur = await client.get("/api/v1/purchases?page=1&limit=5", headers=headers)
            first_pur = r_pur.json()[0]
            assert first_pur["items_count"] == 1
            assert first_pur["branch_name"] == "Sede Principal"
    finally:
        app.dependency_overrides.clear()
