import io
import os
import sys
import uuid
import asyncio
import httpx
from PIL import Image

# Usar SQLite en memoria para la BD del test, pero conservar SUPABASE_URL y SERVICE_ROLE_KEY reales del .env
os.environ["USE_SQLITE_FALLBACK"] = "True"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from httpx import AsyncClient, ASGITransport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from fastapi import FastAPI

from app.core.database import Base, get_db
from app.api.v1.api_router import api_router, xion_pay_state
from app.models.entities import Business, Branch, Product


def _make_rgba_png(color=(255, 100, 0, 180), size=(640, 480)) -> bytes:
    img = Image.new("RGBA", size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def _run_inventory_images_e2e():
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

    biz_id = f"biz-img-{uuid.uuid4().hex[:6]}"
    branch_id = f"br-img-{uuid.uuid4().hex[:6]}"
    prod_id = f"prod-img-{uuid.uuid4().hex[:6]}"
    pos_img_id = uuid.uuid4().hex[:12]

    async with TestSession() as db:
        db.add(Business(
            id=biz_id,
            legal_name="Img Test C.A.",
            trade_name="Img Test",
            tax_id=f"J-{uuid.uuid4().hex[:8]}",
            phone="04141234567",
            email=f"img-{uuid.uuid4().hex[:6]}@xion.com",
        ))
        db.add(Branch(id=branch_id, business_id=biz_id, name="Sede Test", address="Calle 1", is_active=True))
        db.add(Product(
            id=prod_id,
            business_id=biz_id,
            sku="IMG-TEST-001",
            name="Producto Foto Test",
            cost_price=1.50,
            sale_price=3.00,
            current_stock=15.0,
            cached_stock_quantity=15.0,
            is_active=True,
        ))
        await db.commit()

    transport = ASGITransport(app=app)
    headers = {"X-Business-Id": biz_id}
    png_web = _make_rgba_png((20, 120, 220, 200))
    png_pos = _make_rgba_png((220, 40, 60, 255))

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Upload desde Xion-Manager Web
        r_web = await client.post(
            f"/api/v1/inventory/products/{prod_id}/image",
            headers=headers,
            files={"file": ("web_photo.png", png_web, "image/png")},
        )
        assert r_web.status_code == 200, r_web.text
        web_res = r_web.json()
        assert web_res["image_url"].startswith("https://")
        assert f"products/{biz_id}/medium_" in web_res["image_url"]
        assert f"products/{biz_id}/thumb_" in web_res["thumb_url"]

        # Verificar descarga real desde Supabase CDN
        async with httpx.AsyncClient(timeout=15.0) as ext:
            chk_m = await ext.get(web_res["image_url"])
            chk_t = await ext.get(web_res["thumb_url"])
            assert chk_m.status_code == 200, f"Medium CDN fallo: {chk_m.status_code}"
            assert chk_t.status_code == 200, f"Thumb CDN fallo: {chk_t.status_code}"

        # 2. Upload desde Xion-POS con image_id específico (y reintento idempotente con mismo image_id)
        for attempt in (1, 2):
            r_pos = await client.post(
                "/api/v1/pos/sync/media/upload",
                headers=headers,
                data={"product_id": prod_id, "image_id": pos_img_id, "business_id": biz_id, "sku": "IMG-TEST-001"},
                files={"file": (f"medium_{pos_img_id}.webp", png_pos, "image/png")},
            )
            assert r_pos.status_code == 200, r_pos.text
            pos_res = r_pos.json()
            assert pos_res["image_id"] == pos_img_id
            assert f"products/{biz_id}/medium_{pos_img_id}.webp" in pos_res["image_url"]

        # Verificar que tras el reintento idempotente los archivos SIGUEN vivos en Supabase (no auto-borrados)
        async with httpx.AsyncClient(timeout=15.0) as ext:
            chk_m2 = await ext.get(pos_res["image_url"])
            chk_t2 = await ext.get(pos_res["thumb_url"])
            assert chk_m2.status_code == 200, f"Auto-borrado en reintento medium: {chk_m2.status_code}"
            assert chk_t2.status_code == 200, f"Auto-borrado en reintento thumb: {chk_t2.status_code}"

        # 3. Push desde POS con hash local sin http NO debe sobrescribir la URL de Supabase
        r_push = await client.post("/api/v1/pos/sync/push", headers=headers, json={
            "business_id": biz_id,
            "branch_id": branch_id,
            "products": [{
                "id": prod_id,
                "sku": "IMG-TEST-001",
                "name": "Producto Foto Test",
                "sale_price": 3.00,
                "cost_price": 1.50,
                "image_url": pos_img_id,  # hash local sin http
                "is_active": True,
            }],
        })
        assert r_push.status_code == 200, r_push.text
        async with TestSession() as db:
            p_row = (await db.execute(select(Product).where(Product.id == prod_id))).scalar_one()
            assert p_row.image_url == pos_res["image_url"], f"Hash local sobrescribio URL Supabase: {p_row.image_url}"

        # 4. Bootstrap y Delta deben entregar URLs completas + image_id
        r_boot = await client.get("/api/v1/pos/sync/bootstrap", headers=headers)
        assert r_boot.status_code == 200
        b_prod = next(p for p in r_boot.json()["products"] if p["id"] == prod_id)
        assert b_prod["image_url"] == pos_res["image_url"]
        assert b_prod["image_id"] == pos_img_id
        assert b_prod["thumb_url"] == pos_res["thumb_url"]

        # 5. Cleanup: DELETE /inventory/products/{id}/image limpia Supabase Storage y BD
        r_del = await client.delete(f"/api/v1/inventory/products/{prod_id}/image", headers=headers)
        assert r_del.status_code == 200, r_del.text
        async with TestSession() as db:
            p_row = (await db.execute(select(Product).where(Product.id == prod_id))).scalar_one()
            assert p_row.image_url is None

    await engine.dispose()


def test_inventory_images_supabase_e2e():
    asyncio.run(_run_inventory_images_e2e())


if __name__ == "__main__":
    asyncio.run(_run_inventory_images_e2e())
    print("ALL INVENTORY IMAGE SUPABASE E2E TESTS PASSED!")
