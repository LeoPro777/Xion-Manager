import hashlib
import json
import os
import sys
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-supervisor-auth")

from app.core.database import Base, get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models.entities import Business, Branch, User, CashRegister, SupervisorAuthCode


@pytest_asyncio.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        biz = Business(
            id="biz-sup-1",
            legal_name="Comercio Sup C.A.",
            trade_name="Comercio Sup",
            tax_id="J-77777777-7",
            phone="+58 412-7777777",
            email="owner-sup@triak.app",
            is_active=True,
        )
        branch = Branch(
            id="br-sup-1",
            business_id="biz-sup-1",
            name="Sede Principal",
            address="Av. 5 de Julio",
            is_active=True,
        )
        owner = User(
            id="usr-sup-owner",
            business_id="biz-sup-1",
            branch_id="br-sup-1",
            email="owner-sup@triak.app",
            hashed_password=get_password_hash("OwnerPass123!"),
            access_pin="4829",
            full_name="Carlos Dueño",
            role="OWNER",
            approval_status="APPROVED",
            is_active=True,
        )
        cashier = User(
            id="usr-sup-cashier",
            business_id="biz-sup-1",
            branch_id="br-sup-1",
            email="cashier-sup@triak.app",
            hashed_password=get_password_hash("CashierPass123!"),
            full_name="Ana Cajera",
            role="CASHIER",
            approval_status="APPROVED",
            is_active=True,
        )
        mob = CashRegister(
            id="reg-mob-sup-1",
            business_id="biz-sup-1",
            branch_id="br-sup-1",
            name="Caja Mobile 01",
            register_type="MOBILE",
            is_active=True,
            allowed_user_ids=json.dumps(["usr-sup-owner", "usr-sup-cashier"]),
            payment_methods=json.dumps([]),
        )
        session.add_all([biz, branch, owner, cashier, mob])
        await session.commit()
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_supervisor_auth_crockford_qr_sync_and_seller_summary(async_session: AsyncSession):
    async def override_get_db():
        yield async_session

    app.dependency_overrides[get_db] = override_get_db

    owner_token = create_access_token({"sub": "usr-sup-owner", "business_id": "biz-sup-1", "role": "OWNER"})
    cashier_token = create_access_token({"sub": "usr-sup-cashier", "business_id": "biz-sup-1", "role": "CASHIER"})

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Cajero NO puede generar credenciales de supervisor (403)
            r_gen_forbid = await client.post(
                "/api/v1/supervisor-auth/generate",
                headers={"Authorization": f"Bearer {cashier_token}"},
            )
            assert r_gen_forbid.status_code == 403

            # 2. Dueño genera credencial Crockford Base32 (10 chars, XXXX-XXXX-XX, zero plaintext en BD)
            r_gen = await client.post(
                "/api/v1/supervisor-auth/generate",
                headers={"Authorization": f"Bearer {owner_token}"},
            )
            assert r_gen.status_code == 200, r_gen.text
            gen_data = r_gen.json()
            raw_code = gen_data["raw_code"]
            formatted_code = gen_data["formatted_code"]
            qr_payload = gen_data["qr_payload"]
            assert len(raw_code) == 10
            assert len(formatted_code) == 12
            assert gen_data["prefix"] == raw_code[:3]

            # Verificar zero plaintext en PostgreSQL
            db_sc = (await async_session.execute(select(SupervisorAuthCode))).scalar_one()
            assert db_sc.code_hash == hashlib.sha256((raw_code + db_sc.salt).encode("utf-8")).hexdigest()
            assert raw_code not in db_sc.code_hash

            # 3. Validar con código formateado, con QR JSON (xion_pos / triak_pos) y con PIN 4 dígitos
            r_ver_fmt = await client.post(
                "/api/v1/supervisor-auth/verify",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={"code": formatted_code, "actionRequired": "CASH_SESSION_OPEN"},
            )
            assert r_ver_fmt.status_code == 200, r_ver_fmt.text
            assert r_ver_fmt.json()["authorized"] is True
            assert r_ver_fmt.json()["supervisor_name"] == "Carlos Dueño"

            r_ver_qr = await client.post(
                "/api/v1/supervisor-auth/verify",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={"code": qr_payload, "actionRequired": "CASH_SESSION_OPEN"},
            )
            assert r_ver_qr.status_code == 200

            r_ver_pin = await client.post(
                "/api/v1/supervisor-auth/verify",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={"code": "4829", "actionRequired": "CASH_SESSION_OPEN"},
            )
            assert r_ver_pin.status_code == 200

            # Código inválido -> 401
            r_ver_bad = await client.post(
                "/api/v1/supervisor-auth/verify",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={"code": "AAAA-BBBB-CC"},
            )
            assert r_ver_bad.status_code == 401

            # 4. Sync PULL: bootstrap y delta incluyen supervisor_credentials (solo hashes + salts)
            r_boot = await client.get(
                "/api/v1/pos/sync/bootstrap",
                headers={"Authorization": f"Bearer {owner_token}", "X-Business-Id": "biz-sup-1"},
            )
            assert r_boot.status_code == 200, r_boot.text
            boot_creds = r_boot.json().get("supervisor_credentials", [])
            assert len(boot_creds) == 1
            assert boot_creds[0]["code_prefix"] == raw_code[:3]
            assert boot_creds[0]["code_hash"] == db_sc.code_hash
            assert boot_creds[0]["times_used"] == 2

            # 5. Revocación -> 401 inmediato al intentar usar el código
            r_rev = await client.delete(
                "/api/v1/supervisor-auth/revoke",
                headers={"Authorization": f"Bearer {owner_token}"},
            )
            assert r_rev.status_code == 200
            r_ver_after_rev = await client.post(
                "/api/v1/supervisor-auth/verify",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={"code": formatted_code},
            )
            assert r_ver_after_rev.status_code == 401

            # 6. Seller Dashboard Summary: cerrada -> abrir turno -> activa con fondos iniciales
            r_sum_closed = await client.get(
                "/api/v1/cash-sessions/summary?branch_id=br-sup-1",
                headers={"Authorization": f"Bearer {cashier_token}"},
            )
            assert r_sum_closed.status_code == 200
            assert r_sum_closed.json()["active"] is False

            r_open = await client.post(
                "/api/v1/cash-sessions/open",
                headers={"Authorization": f"Bearer {cashier_token}"},
                json={"branch_id": "br-sup-1", "opening_balance_usd": 50.0, "opening_balance_bs": 1500.0},
            )
            assert r_open.status_code == 201, r_open.text

            r_sum_open = await client.get(
                "/api/v1/cash-sessions/summary?branch_id=br-sup-1",
                headers={"Authorization": f"Bearer {cashier_token}"},
            )
            assert r_sum_open.status_code == 200
            assert r_sum_open.json()["active"] is True
            assert r_sum_open.json()["session"]["opening_balance_usd"] == 50.0
            assert r_sum_open.json()["session"]["opening_balance_bs"] == 1500.0
    finally:
        app.dependency_overrides.clear()
