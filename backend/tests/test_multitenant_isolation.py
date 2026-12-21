import os
import sys
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from httpx import AsyncClient, ASGITransport

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-multitenant")

from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.models.entities import Business, Branch, Product, Supplier, Client, AuditLog
from app.main import app


@pytest_asyncio.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        biz_a = Business(
            id="biz-tenant-a",
            legal_name="Negocio A C.A.",
            trade_name="Tienda A",
            tax_id="J-111111111",
            phone="+58 414-1111111",
            email="a@negocioa.com",
            is_active=True,
        )
        biz_b = Business(
            id="biz-tenant-b",
            legal_name="Negocio B C.A.",
            trade_name="Tienda B",
            tax_id="J-222222222",
            phone="+58 414-2222222",
            email="b@negociob.com",
            is_active=True,
        )
        br_a = Branch(id="br-a", business_id=biz_a.id, name="Sede A", address="Dir A", is_active=True)
        br_b = Branch(id="br-b", business_id=biz_b.id, name="Sede B", address="Dir B", is_active=True)

        prod_a = Product(
            id="prod-a-1",
            business_id=biz_a.id,
            sku="AAA-001",
            name="Producto Secreto de A",
            cost_price=5.0,
            sale_price=10.0,
            current_stock=20.0,
            cached_stock_quantity=20.0,
            is_active=True,
        )
        sup_a = Supplier(
            id="sup-a-1",
            business_id=biz_a.id,
            name="Proveedor Exclusivo A",
            rif="J-333333333",
            is_active=True,
        )
        cli_a = Client(
            id="cli-a-1",
            business_id=biz_a.id,
            name="Cliente Exclusivo A",
            identification_type="CI",
            identification_number="V-12345678",
            is_active=True,
        )
        log_a = AuditLog(
            id="log-a-1",
            business_id=biz_a.id,
            module="INVENTORY",
            action_type="CREATE",
            description="Log interno de A",
        )

        session.add_all([biz_a, biz_b, br_a, br_b, prod_a, sup_a, cli_a, log_a])
        await session.commit()
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_strict_multitenant_isolation_across_entities(async_session: AsyncSession):
    async def override_get_db():
        yield async_session

    app.dependency_overrides[get_db] = override_get_db
    tok_a = create_access_token({"sub": "usr-a", "business_id": "biz-tenant-a", "role": "OWNER"})
    tok_b = create_access_token({"sub": "usr-b", "business_id": "biz-tenant-b", "role": "OWNER"})
    auth_a = {"Authorization": f"Bearer {tok_a}"}
    auth_b = {"Authorization": f"Bearer {tok_b}"}

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Sin token -> 401 obligatorio (jamás fallback a otro negocio)
            for ep in (
                "/api/v1/inventory",
                "/api/v1/inventory/products",
                "/api/v1/inventory/categories",
                "/api/v1/suppliers",
                "/api/v1/purchases",
                "/api/v1/clients",
                "/api/v1/sales",
                "/api/v1/branches",
                "/api/v1/audit/logs",
                "/api/v1/audit/cash-sessions",
            ):
                r = await client.get(ep)
                assert r.status_code == 401, f"Endpoint {ep} leaked without auth: {r.status_code}"

            # 2. Negocio A ve sus propios datos
            inv_a = await client.get("/api/v1/inventory", headers=auth_a)
            assert inv_a.status_code == 200
            assert len(inv_a.json()) == 1
            assert inv_a.json()[0]["sku"] == "AAA-001"

            # 3. Negocio B NO ve NADA de Negocio A en ninguna entidad
            inv_b = await client.get("/api/v1/inventory", headers=auth_b)
            assert inv_b.status_code == 200
            assert inv_b.json() == []

            sup_b = await client.get("/api/v1/suppliers", headers=auth_b)
            assert sup_b.status_code == 200
            assert sup_b.json() == []

            cli_b = await client.get("/api/v1/clients", headers=auth_b)
            assert cli_b.status_code == 200
            assert cli_b.json() == []

            br_b = await client.get("/api/v1/branches", headers=auth_b)
            assert br_b.status_code == 200
            assert all(b["business_id"] == "biz-tenant-b" for b in br_b.json())

            logs_b = await client.get("/api/v1/audit/logs", headers=auth_b)
            assert logs_b.status_code == 200
            assert logs_b.json() == []
    finally:
        app.dependency_overrides.clear()
