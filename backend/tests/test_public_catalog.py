import os
import sys
from datetime import datetime
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from httpx import AsyncClient, ASGITransport

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-public-catalog")

from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.models.entities import Business, Branch, SystemSettings, Category, Product, BranchInventory
from app.main import app


@pytest_asyncio.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        biz = Business(
            id="biz-cat-001",
            legal_name="Comercial Xion C.A.",
            trade_name="Xion Market",
            tax_id="J-999888777",
            phone="+58 414-0000001",
            email="owner@xionmarket.com",
            is_active=True,
        )
        branch = Branch(
            id="br-cat-001",
            business_id=biz.id,
            name="Sede Principal",
            address="Av. Principal",
            is_active=True,
        )
        sys_cfg = SystemSettings(
            id="cfg-cat-001",
            business_id=biz.id,
            current_exchange_rate_bs=100.0,
        )
        cat_visible = Category(id="cat-1", business_id=biz.id, name="Bebidas", show_in_catalog=True, is_active=True)
        cat_hidden = Category(id="cat-2", business_id=biz.id, name="Insumos Internos", show_in_catalog=False, is_active=True)

        p1 = Product(
            id="p-1",
            business_id=biz.id,
            category_id="cat-1",
            category="Bebidas",
            sku="BEB-001",
            name="Refresco Cola 2L",
            cost_price=1.20,
            sale_price=2.50,
            current_stock=10.0,
            cached_stock_quantity=10.0,
            image_url="https://cdn.supabase.co/storage/v1/object/public/products/medium_abc123.webp",
            show_in_catalog=True,
            is_active=True,
        )
        p_low = Product(
            id="p-2",
            business_id=biz.id,
            category_id="cat-1",
            category="Bebidas",
            sku="BEB-002",
            name="Agua Mineral 500ml",
            cost_price=0.30,
            sale_price=1.00,
            current_stock=2.0,
            cached_stock_quantity=2.0,
            show_in_catalog=True,
            is_active=True,
        )
        p_hidden_prod = Product(
            id="p-3",
            business_id=biz.id,
            category_id="cat-1",
            category="Bebidas",
            sku="BEB-003",
            name="Producto Oculto",
            cost_price=1.00,
            sale_price=3.00,
            current_stock=50.0,
            cached_stock_quantity=50.0,
            show_in_catalog=False,
            is_active=True,
        )
        p_hidden_cat = Product(
            id="p-4",
            business_id=biz.id,
            category_id="cat-2",
            category="Insumos Internos",
            sku="INS-001",
            name="Bolsa Empaque",
            cost_price=0.05,
            sale_price=0.10,
            current_stock=500.0,
            cached_stock_quantity=500.0,
            show_in_catalog=True,
            is_active=True,
        )
        p_deleted = Product(
            id="p-5",
            business_id=biz.id,
            category_id="cat-1",
            category="Bebidas",
            sku="DEL-001",
            name="Eliminado",
            cost_price=1.00,
            sale_price=2.00,
            current_stock=10.0,
            cached_stock_quantity=10.0,
            show_in_catalog=True,
            is_active=True,
            deleted_at=datetime.utcnow(),
        )
        bi1 = BranchInventory(id="bi-1", branch_id=branch.id, product_id="p-1", current_stock=10.0)
        bi2 = BranchInventory(id="bi-2", branch_id=branch.id, product_id="p-2", current_stock=2.0)

        session.add_all([biz, branch, sys_cfg, cat_visible, cat_hidden, p1, p_low, p_hidden_prod, p_hidden_cat, p_deleted, bi1, bi2])
        await session.commit()
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_public_catalog_security_filtering_and_rate_updates(async_session: AsyncSession):
    async def override_get_db():
        yield async_session

    app.dependency_overrides[get_db] = override_get_db
    token = create_access_token({"sub": "usr-1", "business_id": "biz-cat-001", "role": "OWNER"})
    auth = {"Authorization": f"Bearer {token}"}

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Reserved slug must fail with 422
            bad_slug = await client.put(
                "/api/v1/catalog/config",
                headers=auth,
                json={
                    "slug": "admin",
                    "is_active": True,
                    "display_name": "Xion Market",
                    "price_display_mode": "BOTH",
                    "hide_out_of_stock": True,
                    "min_stock_threshold": 3,
                },
            )
            assert bad_slug.status_code == 422

            # 2. Save valid active catalog config
            saved = await client.put(
                "/api/v1/catalog/config",
                headers=auth,
                json={
                    "branch_id": "br-cat-001",
                    "slug": "xion-market",
                    "is_active": True,
                    "display_name": "Xion Market",
                    "description": "Horario 8am - 6pm",
                    "whatsapp_number": "+58 414-123 4567",
                    "price_display_mode": "BOTH",
                    "hide_out_of_stock": True,
                    "min_stock_threshold": 3,
                },
            )
            assert saved.status_code == 200, saved.text
            assert saved.json()["whatsapp_number"] == "584141234567"

            # 3. Public endpoint works WITHOUT auth, applies Cache-Control, filters & strict projection
            pub = await client.get("/api/v1/public/catalog/xion-market")
            assert pub.status_code == 200, pub.text
            assert "max-age=" in pub.headers.get("cache-control", "")
            body = pub.json()
            assert body["catalog"]["display_name"] == "Xion Market"
            assert body["catalog"]["whatsapp_number"] == "584141234567"
            # Only p-1 passes: p-2 stock (2) <= threshold (3), p-3 hidden, p-4 hidden cat, p-5 soft-deleted
            assert len(body["items"]) == 1
            item = body["items"][0]
            assert item["id"] == "p-1"
            assert item["price_usd"] == 2.50
            assert item["price_bs"] == 250.00
            assert item["in_stock"] is True
            assert item["image_thumb_url"].endswith("/thumb_abc123.webp")
            assert item["image_medium_url"].endswith("/medium_abc123.webp")
            # Security projection check: NO cost_price, current_stock, business_id
            for forbidden in ("cost_price", "current_stock", "business_id", "wholesale_price"):
                assert forbidden not in item

            # 4. Bulk toggle visibility hides p-1
            vis = await client.patch(
                "/api/v1/catalog/products/visibility",
                headers=auth,
                json={"product_ids": ["p-1"], "show_in_catalog": False},
            )
            assert vis.status_code == 200
            pub_empty = await client.get("/api/v1/public/catalog/xion-market")
            assert pub_empty.status_code == 200
            assert len(pub_empty.json()["items"]) == 0

            # 5. Deactivating catalog immediately returns clean 404
            deact = await client.put(
                "/api/v1/catalog/config",
                headers=auth,
                json={
                    "branch_id": "br-cat-001",
                    "slug": "xion-market",
                    "is_active": False,
                    "display_name": "Xion Market",
                    "price_display_mode": "HIDDEN",
                    "hide_out_of_stock": False,
                    "min_stock_threshold": 0,
                },
            )
            assert deact.status_code == 200
            pub_404 = await client.get("/api/v1/public/catalog/xion-market")
            assert pub_404.status_code == 404
    finally:
        app.dependency_overrides.clear()
