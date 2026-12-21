import os
import sys
import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from httpx import AsyncClient, ASGITransport

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-inventory-excel")

from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.models.entities import Business, Branch, Product, Category, InventoryTransaction, BranchInventory
from app.main import app


@pytest_asyncio.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        biz = Business(
            id="biz-25735853bd36",
            legal_name="Comercial Xion C.A.",
            trade_name="Comercial Xion",
            tax_id="J-123456789",
            phone="+58 414-0000000",
            email="test@xion.com",
            is_active=True,
        )
        branch = Branch(
            id="branch-1",
            business_id=biz.id,
            name="Principal - Xion",
            address="Av. Principal",
            is_active=True,
        )
        session.add_all([biz, branch])
        await session.commit()
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_bulk_import_official_14_columns_and_atomicity(async_session: AsyncSession):
    async def override_get_db():
        yield async_session

    app.dependency_overrides[get_db] = override_get_db
    token = create_access_token({"sub": "usr-test-1", "business_id": "biz-25735853bd36", "role": "OWNER"})
    auth = {"Authorization": f"Bearer {token}"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Importación válida con los 3 registros exactos de Plantilla_Inventario
            payload = {
                "branch_id": "branch-1",
                "items": [
                    {
                        "SKU": "BEB-001",
                        "CodigoBarras": "759100100101",
                        "Nombre": "Refresco Cola 2L",
                        "Descripcion": "Botella PET retornable 2 litros",
                        "Categoria": "Bebidas",
                        "Costo_USD": "$1.25",
                        "PrecioVenta_USD": "$2.00",
                        "PrecioMayorista_USD": "$1.75",
                        "UnidadesPaquete": 6,
                        "StockInicial": 48,
                        "AlertaStock": 12,
                        "TipoProducto": "Fisico",
                        "RegimenFiscal": "IVA",
                        "UnidadMedida": "UND",
                    },
                    {
                        "SKU": "VIV-002",
                        "CodigoBarras": "759100200202",
                        "Nombre": "Harina de Maíz Precocida 1kg",
                        "Descripcion": "Harina blanca enriquecida",
                        "Categoria": "Víveres",
                        "Costo_USD": "$0.95",
                        "PrecioVenta_USD": "$1.35",
                        "PrecioMayorista_USD": "$1.20",
                        "UnidadesPaquete": 20,
                        "StockInicial": 100,
                        "AlertaStock": 20,
                        "TipoProducto": "Fisico",
                        "RegimenFiscal": "Exento",
                        "UnidadMedida": "KG",
                    },
                    {
                        "SKU": "SRV-003",
                        "CodigoBarras": "",
                        "Nombre": "Servicio de Delivery Urbano",
                        "Descripcion": "Entrega estándar dentro de la ciudad",
                        "Categoria": "Servicios",
                        "Costo_USD": "$0.00",
                        "PrecioVenta_USD": "$3.00",
                        "PrecioMayorista_USD": "$0.00",
                        "UnidadesPaquete": 1,
                        "StockInicial": 0,
                        "AlertaStock": 0,
                        "TipoProducto": "Servicio",
                        "RegimenFiscal": "Exento",
                        "UnidadMedida": "UND",
                    },
                ],
            }
            resp = await client.post("/api/v1/inventory/products/bulk-import", headers=auth, json=payload)
            assert resp.status_code == 201, resp.text
            data = resp.json()
            assert data["imported_count"] == 3
            assert data["kardex_entries_created"] == 2

            # Verificar persistencia exacta en BDD
            prods = (await async_session.execute(select(Product).order_by(Product.sku))).scalars().all()
            assert len(prods) == 3
            by_sku = {p.sku: p for p in prods}

            assert by_sku["BEB-001"].product_type == "physical"
            assert by_sku["BEB-001"].tax_type == "vat"
            assert by_sku["BEB-001"].unit_measure == "UND"
            assert float(by_sku["BEB-001"].cost_price) == 1.25
            assert float(by_sku["BEB-001"].sale_price) == 2.00
            assert float(by_sku["BEB-001"].wholesale_price) == 1.75
            assert by_sku["BEB-001"].package_quantity == 6
            assert float(by_sku["BEB-001"].current_stock) == 48.0
            assert float(by_sku["BEB-001"].min_stock_alert) == 12.0
            assert by_sku["BEB-001"].category_id is not None

            assert by_sku["VIV-002"].tax_type == "none"
            assert by_sku["VIV-002"].unit_measure == "KG"

            assert by_sku["SRV-003"].product_type == "service"
            assert by_sku["SRV-003"].barcode is None
            assert float(by_sku["SRV-003"].current_stock) == 0.0

            # Verificar categorías auto-creadas
            cats = (await async_session.execute(select(Category))).scalars().all()
            assert {c.name for c in cats} >= {"Bebidas", "Víveres", "Servicios"}

            # Verificar asientos Kardex IN generados solo para productos físicos con StockInicial > 0
            kdx = (await async_session.execute(select(InventoryTransaction))).scalars().all()
            assert len(kdx) == 2
            assert all(t.tx_type == "IN" and t.reference_id == "INITIAL_STOCK" for t in kdx)

            # Verificar BranchInventory
            bi = (await async_session.execute(select(BranchInventory))).scalars().all()
            assert len(bi) == 3

            # 2. Validación atómica Todo o Nada (1 fila válida + 1 fila con SKU duplicado/inválido)
            bad_payload = {
                "branch_id": "branch-1",
                "items": [
                    {
                        "SKU": "NEW-999",
                        "Nombre": "Producto Nuevo Valido",
                        "Costo_USD": 1.0,
                        "PrecioVenta_USD": 2.0,
                        "TipoProducto": "Fisico",
                        "RegimenFiscal": "IVA",
                        "UnidadMedida": "UND",
                    },
                    {
                        "SKU": "BEB-001",  # Duplicado en BDD
                        "Nombre": "Duplicado",
                        "Costo_USD": 1.0,
                        "PrecioVenta_USD": 0,  # Inválido (<= 0)
                        "TipoProducto": "Fisico",
                        "RegimenFiscal": "IVA",
                        "UnidadMedida": "UND",
                    },
                ],
            }
            resp_bad = await client.post("/api/v1/inventory/products/bulk-import", headers=auth, json=bad_payload)
            assert resp_bad.status_code == 422
            # Confirmar que NEW-999 NO fue insertado (rollback/Todo o Nada)
            check_new = (await async_session.execute(select(Product).where(Product.sku == "NEW-999"))).scalar_one_or_none()
            assert check_new is None
    finally:
        app.dependency_overrides.clear()
