import os
import sys
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-bcv-rates")

from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.main import app
from app.models.entities import Business, SystemSettings, BcvExchangeRate
from app.services.bcv_service import (
    ExtractedBcvRates,
    SOURCE_BCV_SCRAPING,
    SOURCE_DOLARAPI,
    parse_bcv_html,
    parse_venezuelan_decimal,
    sync_bcv_rates,
)


SAMPLE_BCV_HTML = """
<!DOCTYPE html>
<html>
  <body>
    <div id="euro">
      <div class="col-sm-6"><span>EUR</span></div>
      <div class="col-sm-6 centrar"><strong>74,12845678</strong></div>
    </div>
    <div id="dolar">
      <div class="col-sm-6"><span>USD</span></div>
      <div class="col-sm-6 centrar"><strong>68,45214900</strong></div>
    </div>
    <div class="pull-right dinpro center">
      Fecha Valor: <span property="dc:date" content="2026-12-28T00:00:00-04:00" class="date-display-single">Lunes, 28 Diciembre 2026</span>
    </div>
  </body>
</html>
"""


def test_parse_venezuelan_decimal_precision():
    assert parse_venezuelan_decimal("1.234,56784") == Decimal("1234.5678")
    assert parse_venezuelan_decimal("68,45215") == Decimal("68.4522")
    assert parse_venezuelan_decimal("Bs. 74,120000") == Decimal("74.1200")

    with pytest.raises(ValueError):
        parse_venezuelan_decimal("0,0000")
    with pytest.raises(ValueError):
        parse_venezuelan_decimal("texto sin numero")


def test_parse_bcv_html_extracts_usd_eur_and_value_date():
    extracted = parse_bcv_html(SAMPLE_BCV_HTML)
    assert extracted.usd_rate == Decimal("68.4521")
    assert extracted.eur_rate == Decimal("74.1285")
    assert extracted.value_date == "2026-12-28"
    assert extracted.source == SOURCE_BCV_SCRAPING


@pytest_asyncio.fixture
async def async_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        biz_auto = Business(
            id="biz-bcv-auto",
            legal_name="Comercio BCV Auto C.A.",
            trade_name="BCV Auto",
            tax_id="J-50001111-1",
            phone="+58 412-0000001",
            email="auto@triak.app",
            is_active=True,
        )
        biz_manual = Business(
            id="biz-bcv-manual",
            legal_name="Comercio Manual C.A.",
            trade_name="Manual",
            tax_id="J-50002222-2",
            phone="+58 412-0000002",
            email="manual@triak.app",
            is_active=True,
        )
        cfg_auto = SystemSettings(
            id="cfg-bcv-auto",
            business_id=biz_auto.id,
            base_currency="USD",
            enabled_currencies=["VES"],
            current_exchange_rate_bs=50.0,
            bs_rate_mode="BCV_USD",
        )
        cfg_manual = SystemSettings(
            id="cfg-bcv-manual",
            business_id=biz_manual.id,
            base_currency="USD",
            enabled_currencies=["VES"],
            current_exchange_rate_bs=99.0,
            bs_rate_mode="MANUAL",
        )
        session.add_all([biz_auto, biz_manual, cfg_auto, cfg_manual])
        await session.commit()
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_bcv_cascade_fallback_endpoint_and_business_propagation(async_session: AsyncSession):
    async def override_get_db():
        yield async_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        # 1. Opción 1 (Scraping BCV directo exitoso) + propagación automática a negocios BCV_USD (y no a MANUAL)
        with patch(
            "app.services.bcv_service.fetch_from_bcv_direct",
            new=AsyncMock(
                return_value=ExtractedBcvRates(
                    usd_rate=Decimal("68.4521"),
                    eur_rate=Decimal("74.1285"),
                    value_date="2026-12-28",
                    source=SOURCE_BCV_SCRAPING,
                )
            ),
        ):
            rec1 = await sync_bcv_rates(async_session)
            assert rec1 is not None
            assert Decimal(str(rec1.usd_rate)) == Decimal("68.4521")
            assert Decimal(str(rec1.eur_rate)) == Decimal("74.1285")
            assert rec1.source == SOURCE_BCV_SCRAPING
            assert rec1.is_fallback_cache is False

        cfg_auto = (
            await async_session.execute(select(SystemSettings).where(SystemSettings.business_id == "biz-bcv-auto"))
        ).scalar_one()
        cfg_manual = (
            await async_session.execute(select(SystemSettings).where(SystemSettings.business_id == "biz-bcv-manual"))
        ).scalar_one()
        assert Decimal(str(cfg_auto.current_exchange_rate_bs)).quantize(Decimal("0.0001")) == Decimal("68.4521")
        assert Decimal(str(cfg_manual.current_exchange_rate_bs)).quantize(Decimal("0.0001")) == Decimal("99.0000")

        # 2. Opción 2 (BCV falla -> Contingencia 1 DolarAPI exitosa)
        with (
            patch("app.services.bcv_service.fetch_from_bcv_direct", new=AsyncMock(side_effect=TimeoutError("BCV timeout"))),
            patch(
                "app.services.bcv_service.fetch_from_dolarapi",
                new=AsyncMock(
                    return_value=ExtractedBcvRates(
                        usd_rate=Decimal("69.1050"),
                        eur_rate=Decimal("75.2500"),
                        value_date="2026-12-29",
                        source=SOURCE_DOLARAPI,
                    )
                ),
            ),
        ):
            rec2 = await sync_bcv_rates(async_session)
            assert rec2 is not None
            assert Decimal(str(rec2.usd_rate)) == Decimal("69.1050")
            assert Decimal(str(rec2.eur_rate)) == Decimal("75.2500")
            assert rec2.source == SOURCE_DOLARAPI
            assert rec2.is_fallback_cache is False

        # 3. Opción 3 (BCV y DolarAPI fallan -> Contingencia 2 mantiene último respaldo válido en BD sin colapsar)
        with (
            patch("app.services.bcv_service.fetch_from_bcv_direct", new=AsyncMock(side_effect=RuntimeError("BCV down"))),
            patch("app.services.bcv_service.fetch_from_dolarapi", new=AsyncMock(side_effect=RuntimeError("DolarAPI down"))),
        ):
            rec3 = await sync_bcv_rates(async_session)
            assert rec3 is not None
            assert Decimal(str(rec3.usd_rate)) == Decimal("69.1050")
            assert Decimal(str(rec3.eur_rate)) == Decimal("75.2500")
            assert rec3.is_fallback_cache is True

        # 4. Endpoint GET /api/v1/rates/bcv (rápido, solo lectura desde BD) y cambio de modo BCV_EUR en settings
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/v1/rates/bcv")
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert Decimal(str(body["usd_rate"])) == Decimal("69.1050")
            assert Decimal(str(body["eur_rate"])) == Decimal("75.2500")
            assert body["value_date"] == "2026-12-29"
            assert body["source"] == SOURCE_DOLARAPI
            assert body["is_fallback_cache"] is True
            assert body["synced_at"]

            # Cambiar negocio a BCV_EUR debe aplicar automáticamente la tasa EUR oficial (75.2500)
            token = create_access_token({"sub": "auto@triak.app", "business_id": "biz-bcv-auto", "role": "OWNER"})
            upd = await client.put(
                "/api/v1/settings/exchange-rate",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "base_currency": "USD",
                    "enabled_currencies": ["VES"],
                    "bs_rate_mode": "BCV_EUR",
                    "tax_rate": 16.0,
                    "enable_taxes": True,
                    "auto_sync_pos": True,
                },
            )
            assert upd.status_code == 200, upd.text
            upd_json = upd.json()
            assert upd_json["bs_rate_mode"] == "BCV_EUR"
            assert upd_json["current_exchange_rate_bs"] == 75.25
    finally:
        app.dependency_overrides.clear()
