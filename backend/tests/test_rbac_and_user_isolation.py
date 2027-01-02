import os
import sys
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-rbac-isolation")

from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.main import app
from app.models.entities import Business, User


@pytest_asyncio.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        biz_a = Business(
            id="biz-rbac-a",
            legal_name="Comercio A C.A.",
            trade_name="Comercio A",
            tax_id="J-11111111-1",
            phone="+58 412-1111111",
            email="owner-a@triak.app",
            is_active=True,
        )
        biz_b = Business(
            id="biz-rbac-b",
            legal_name="Comercio B C.A.",
            trade_name="Comercio B",
            tax_id="J-22222222-2",
            phone="+58 412-2222222",
            email="owner-b@triak.app",
            is_active=True,
        )
        owner_a = User(
            id="usr-owner-a",
            business_id="biz-rbac-a",
            email="owner-a@triak.app",
            hashed_password="hash",
            full_name="Dueño A",
            role="OWNER",
            approval_status="APPROVED",
            is_active=True,
        )
        cashier_a = User(
            id="usr-cashier-a",
            business_id="biz-rbac-a",
            email="cashier-a@triak.app",
            hashed_password="hash",
            full_name="Cajero A",
            role="CASHIER",
            approval_status="APPROVED",
            is_active=True,
        )
        owner_b = User(
            id="usr-owner-b",
            business_id="biz-rbac-b",
            email="owner-b@triak.app",
            hashed_password="hash",
            full_name="Dueño B",
            role="OWNER",
            approval_status="APPROVED",
            is_active=True,
        )
        orphan_user = User(
            id="usr-orphan",
            business_id=None,
            email="orphan@triak.app",
            hashed_password="hash",
            full_name="Usuario Sin Empresa",
            role="CASHIER",
            approval_status="PENDING",
            is_active=True,
        )
        session.add_all([biz_a, biz_b, owner_a, cashier_a, owner_b, orphan_user])
        await session.commit()
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_strict_user_tenant_isolation_and_backend_rbac(async_session: AsyncSession):
    async def override_get_db():
        yield async_session

    app.dependency_overrides[get_db] = override_get_db

    owner_a_token = create_access_token({"sub": "usr-owner-a", "business_id": "biz-rbac-a", "role": "OWNER"})
    cashier_a_token = create_access_token({"sub": "usr-cashier-a", "business_id": "biz-rbac-a", "role": "CASHIER"})

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Aislamiento estricto de /users: Dueño A SOLO ve usuarios de biz-rbac-a (nunca biz-rbac-b ni orphan)
            r_users_a = await client.get("/api/v1/users", headers={"Authorization": f"Bearer {owner_a_token}"})
            assert r_users_a.status_code == 200, r_users_a.text
            ids_a = {u["id"] for u in r_users_a.json()}
            assert ids_a == {"usr-owner-a", "usr-cashier-a"}
            assert "usr-owner-b" not in ids_a
            assert "usr-orphan" not in ids_a

            # 2. Aislamiento cross-tenant en PUT/DELETE /users/{id}: Dueño A NO puede modificar ni eliminar a Dueño B
            r_cross_put = await client.put(
                "/api/v1/users/usr-owner-b",
                headers={"Authorization": f"Bearer {owner_a_token}"},
                json={"full_name": "Hackeado"},
            )
            assert r_cross_put.status_code == 404

            r_cross_del = await client.delete(
                "/api/v1/users/usr-owner-b",
                headers={"Authorization": f"Bearer {owner_a_token}"},
            )
            assert r_cross_del.status_code == 404

            # 3. Separación estricta de roles en /users/me y /auth/permissions
            r_me_owner = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {owner_a_token}"})
            assert r_me_owner.status_code == 200
            owner_access = r_me_owner.json()["access"]
            assert owner_access["role"] == "OWNER"
            assert "users" in owner_access["allowed_modules"]
            assert "settings" in owner_access["allowed_modules"]
            assert "billing" in owner_access["allowed_modules"]

            r_me_cashier = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {cashier_a_token}"})
            assert r_me_cashier.status_code == 200
            cashier_access = r_me_cashier.json()["access"]
            assert cashier_access["role"] == "CASHIER"
            assert cashier_access["default_module"] == "seller-dashboard"
            assert cashier_access["allowed_modules"] == ["seller-dashboard", "sales", "clients", "preferences"]
            assert "users" not in cashier_access["allowed_modules"]
            assert "settings" not in cashier_access["allowed_modules"]

            # 4. Bloqueo en backend (403 Forbidden) si un CAJERO intenta consultar /users, /audit/logs o editar /settings
            assert (await client.get("/api/v1/users", headers={"Authorization": f"Bearer {cashier_a_token}"})).status_code == 403
            assert (await client.get("/api/v1/audit/logs", headers={"Authorization": f"Bearer {cashier_a_token}"})).status_code == 403
            assert (
                await client.put(
                    "/api/v1/settings/exchange-rate",
                    headers={"Authorization": f"Bearer {cashier_a_token}"},
                    json={"current_exchange_rate_bs": 99.0, "tax_rate": 16.0},
                )
            ).status_code == 403
    finally:
        app.dependency_overrides.clear()
