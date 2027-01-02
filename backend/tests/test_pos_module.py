import os
import sys
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-pos-module")

from app.core.database import Base, get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models.entities import Business, Branch, User, Product, Client, InventoryTransaction


@pytest_asyncio.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        biz = Business(
            id="biz-pos-1",
            legal_name="Comercio POS C.A.",
            trade_name="Comercio POS",
            tax_id="J-55555555-5",
            phone="+58 412-5555555",
            email="owner-pos@triak.app",
            is_active=True,
        )
        branch = Branch(
            id="br-pos-1",
            business_id="biz-pos-1",
            name="Sede Principal",
            address="Av. Bella Vista, Maracaibo",
            is_active=True,
        )
        owner = User(
            id="usr-pos-owner",
            business_id="biz-pos-1",
            branch_id="br-pos-1",
            email="owner-pos@triak.app",
            hashed_password=get_password_hash("OwnerPass123!"),
            full_name="Dueño POS",
            role="OWNER",
            approval_status="APPROVED",
            is_active=True,
        )
        cashier = User(
            id="usr-pos-cashier",
            business_id="biz-pos-1",
            branch_id="br-pos-1",
            email="cashier-pos@triak.app",
            hashed_password=get_password_hash("CashierPass123!"),
            full_name="Cajero POS",
            role="CASHIER",
            approval_status="APPROVED",
            is_active=True,
        )
        supervisor = User(
            id="usr-pos-sup",
            business_id="biz-pos-1",
            branch_id="br-pos-1",
            email="sup-pos@triak.app",
            hashed_password=get_password_hash("SupSecret99!"),
            full_name="Supervisor POS",
            role="SUPERVISOR",
            approval_status="APPROVED",
            is_active=True,
        )
        prod = Product(
            id="prod-pos-1",
            business_id="biz-pos-1",
            sku="HARINA-01",
            barcode="7591234567890",
            name="Harina PAN 1Kg",
            cost_price=1.0,
            sale_price=2.0,
            current_stock=50.0,
            product_type="physical",
            tax_type="none",
            is_active=True,
        )
        client_rec = Client(
            id="cli-pos-1",
            business_id="biz-pos-1",
            name="Juan Pérez",
            identification_type="V",
            identification_number="V-12345678",
            phone="04141234567",
            credit_limit_usd=100.0,
            current_debt=0.0,
            is_active=True,
        )
        session.add_all([biz, branch, owner, cashier, supervisor, prod, client_rec])
        await session.commit()
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_pos_module_toggle_session_supervisor_and_sale(async_session: AsyncSession):
    async def override_get_db():
        yield async_session

    app.dependency_overrides[get_db] = override_get_db

    owner_token = create_access_token({"sub": "usr-pos-owner", "business_id": "biz-pos-1", "role": "OWNER"})
    cashier_token = create_access_token({"sub": "usr-pos-cashier", "business_id": "biz-pos-1", "role": "CASHIER"})

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Sin Caja Mobile asignada -> 'pos' NO aparece en /users/me
            r_me_off = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {cashier_token}"})
            assert r_me_off.status_code == 200, r_me_off.text
            assert "pos" not in r_me_off.json()["access"]["allowed_modules"]

            # 2. Dueño crea una Caja Mobile (register_type='MOBILE') desde Sucursales -> siempre activa sin switch global
            r_create_mob = await client.post(
                "/api/v1/cash-registers",
                headers={"Authorization": f"Bearer {owner_token}"},
                json={
                    "branch_id": "br-pos-1",
                    "name": "Caja Mobile 01",
                    "register_type": "MOBILE",
                    "allowed_user_ids": ["usr-pos-owner"],
                    "payment_methods": ["efectivo_usd", "pago_movil"],
                },
            )
            assert r_create_mob.status_code == 201, r_create_mob.text
            assert r_create_mob.json().get("register_type") == "MOBILE"

            # Verificar que Caja Mobile aparece en /cash-registers (Sucursales)
            r_regs = await client.get("/api/v1/cash-registers", headers={"Authorization": f"Bearer {owner_token}"})
            assert r_regs.status_code == 200, r_regs.text
            mob_regs = [r for r in r_regs.json() if r.get("register_type") == "MOBILE"]
            assert len(mob_regs) == 1
            mob_reg_id = mob_regs[0]["id"]
            assert "usr-pos-owner" in mob_regs[0]["allowed_user_ids"]

            # Dueño SÍ tiene 'pos', pero Cajero AÚN NO está asignado a la Caja Mobile -> no ve 'pos' y 403 al abrir turno
            r_perm_owner = await client.get("/api/v1/auth/permissions", headers={"Authorization": f"Bearer {owner_token}"})
            assert r_perm_owner.status_code == 200
            assert "pos" in r_perm_owner.json()["allowed_modules"]

            r_me_unassigned = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {cashier_token}"})
            assert r_me_unassigned.status_code == 200
            assert "pos" not in r_me_unassigned.json()["access"]["allowed_modules"]

            r_open_denied = await client.post(
                "/api/v1/cash-sessions/open",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={"branch_id": "br-pos-1", "opening_balance_usd": 10.0, "opening_balance_bs": 0.0},
            )
            assert r_open_denied.status_code == 403

            # Dueño asigna al Cajero a la Caja Mobile desde Sucursales (PUT /cash-registers/{id})
            r_assign = await client.put(
                f"/api/v1/cash-registers/{mob_reg_id}",
                headers={"Authorization": f"Bearer {owner_token}"},
                json={"allowed_user_ids": ["usr-pos-owner", "usr-pos-cashier"], "payment_methods": ["efectivo_usd", "pago_movil"]},
            )
            assert r_assign.status_code == 200, r_assign.text

            # Ahora el Cajero SÍ ve 'pos' y su Caja Mobile asignada
            r_me_on = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {cashier_token}"})
            assert r_me_on.status_code == 200
            assert "pos" in r_me_on.json()["access"]["allowed_modules"]

            r_mob_me = await client.get("/api/v1/pos/mobile-register", headers={"Authorization": f"Bearer {cashier_token}"})
            assert r_mob_me.status_code == 200
            assert r_mob_me.json()["authorized"] is True
            assert r_mob_me.json()["registers"][0]["id"] == mob_reg_id
            assert r_mob_me.json()["registers"][0]["payment_methods"] == ["efectivo_usd", "pago_movil"]

            # 3. Estado de caja: inicialmente cerrada -> abrir caja -> queda activa
            r_sess_closed = await client.get(
                "/api/v1/cash-sessions/active?branch_id=br-pos-1",
                headers={"Authorization": f"Bearer {cashier_token}"},
            )
            assert r_sess_closed.status_code == 200, r_sess_closed.text
            assert r_sess_closed.json()["active"] is False

            r_open = await client.post(
                "/api/v1/cash-sessions/open",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={"branch_id": "br-pos-1", "opening_balance_usd": 20.0, "opening_balance_ves": 500.0},
            )
            assert r_open.status_code == 201, r_open.text
            session_id = r_open.json()["session"]["id"]

            r_sess_open = await client.get(
                "/api/v1/cash-sessions/active?branch_id=br-pos-1",
                headers={"Authorization": f"Bearer {cashier_token}"},
            )
            assert r_sess_open.status_code == 200
            assert r_sess_open.json()["active"] is True
            assert r_sess_open.json()["session"]["id"] == session_id

            # 4. Verificación de supervisor: clave incorrecta -> 403 (nunca 401); clave válida -> 200
            r_sup_bad = await client.post(
                "/api/v1/auth/verify-supervisor",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={"pin": "WrongPass"},
            )
            assert r_sup_bad.status_code == 403

            r_sup_ok = await client.post(
                "/api/v1/auth/verify-supervisor",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={"pin": "SupSecret99!"},
            )
            assert r_sup_ok.status_code == 200, r_sup_ok.text
            assert r_sup_ok.json()["authorized"] is True
            assert r_sup_ok.json()["supervisor_name"] == "Supervisor POS"

            # 5. Venta atómica multipago (Efectivo USD con vuelto + Pago Móvil + Crédito)
            # 10 unidades x $2 = $20. Pagos: $10 efectivo USD ($2 vuelto) + $5 pago móvil (180 Bs @ 36) + $7 crédito -> total neto $20
            r_sale = await client.post(
                "/api/v1/sales",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={
                    "branch_id": "br-pos-1",
                    "cash_session_id": session_id,
                    "client_id": "cli-pos-1",
                    "client_name": "Juan Pérez",
                    "subtotal_usd": 20.0,
                    "tax_amount_usd": 0.0,
                    "igtf_amount_usd": 0.0,
                    "total_amount_usd": 20.0,
                    "total_amount_bs": 720.0,
                    "exchange_rate": 36.0,
                    "items": [
                        {
                            "product_id": "prod-pos-1",
                            "product_name": "Harina PAN 1Kg",
                            "quantity": 10,
                            "unit_price_usd": 2.0,
                            "tax_rate": 0.0,
                            "tax_amount_usd": 0.0,
                            "total_price_usd": 20.0,
                        }
                    ],
                    "payments": [
                        {
                            "payment_method_id": "efectivo_usd",
                            "payment_method_label": "Efectivo USD",
                            "currency": "USD",
                            "exchange_rate": 1.0,
                            "amount_tendered": 10.0,
                            "amount_usd": 8.0,
                            "change_amount": 2.0,
                            "change_currency": "USD",
                            "change_method": "CASH_USD",
                        },
                        {
                            "payment_method_id": "pago_movil",
                            "payment_method_label": "Pago Móvil",
                            "currency": "VES",
                            "exchange_rate": 36.0,
                            "amount_tendered": 180.0,
                            "amount_usd": 5.0,
                            "reference_code": "PM-998877",
                        },
                        {
                            "payment_method_id": "CREDITO",
                            "payment_method_label": "Fiar / Crédito",
                            "currency": "USD",
                            "exchange_rate": 1.0,
                            "amount_tendered": 7.0,
                            "amount_usd": 7.0,
                        },
                    ],
                },
            )
            assert r_sale.status_code == 201, r_sale.text
            sale_id = r_sale.json()["sale_id"]
            assert sale_id

            # Verificar descuento de stock (50 - 10 = 40), Kardex OUT y deuda cliente ($7)
            prod_after = (await async_session.execute(select(Product).where(Product.id == "prod-pos-1"))).scalar_one()
            assert prod_after.current_stock == 40.0

            cli_after = (await async_session.execute(select(Client).where(Client.id == "cli-pos-1"))).scalar_one()
            assert cli_after.current_debt == 7.0

            kardex_rows = (
                await async_session.execute(
                    select(InventoryTransaction).where(InventoryTransaction.reference_id == sale_id)
                )
            ).scalars().all()
            assert len(kardex_rows) == 1
            assert kardex_rows[0].tx_type == "OUT"
            assert float(kardex_rows[0].quantity) == 10.0

            # 6. Suspender Caja Mobile desde Sucursales (is_active=False) revoca acceso de inmediato
            r_suspend = await client.put(
                f"/api/v1/cash-registers/{mob_reg_id}",
                headers={"Authorization": f"Bearer {owner_token}"},
                json={"is_active": False},
            )
            assert r_suspend.status_code == 200
            r_me_susp = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {cashier_token}"})
            assert r_me_susp.status_code == 200
            assert "pos" not in r_me_susp.json()["access"]["allowed_modules"]
    finally:
        app.dependency_overrides.clear()
