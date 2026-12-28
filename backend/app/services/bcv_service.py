"""
Servicio centralizado para extracción, almacenamiento y consulta de tasas oficiales
del Banco Central de Venezuela (BCV) para USD y EUR.

Cascada de extracción estricta:
  1. Scraping directo a https://www.bcv.org.ve/ (timeout 15s, verify=False solo aquí).
  2. Contingencia 1: API pública DolarAPI (USD y EUR oficiales).
  3. Contingencia 2: Última tasa válida persistida en BD (is_fallback_cache=True), sin colapsar ni sobrescribir.

Precisión numérica: exclusivamente Decimal redondeado a 4 decimales (ROUND_HALF_UP).
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional

import httpx
from bs4 import BeautifulSoup
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.entities import BcvExchangeRate, SystemSettings

BCV_HOME_URL = "https://www.bcv.org.ve/"
DOLARAPI_USD_URL = "https://ve.dolarapi.com/v1/dolares/oficial"
DOLARAPI_EUR_URL = "https://ve.dolarapi.com/v1/euros/oficial"

HTTP_TIMEOUT_SECONDS = 15.0
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

FOUR_DECIMALS = Decimal("0.0001")
VET_TIMEZONE = timezone(timedelta(hours=-4))

SOURCE_BCV_SCRAPING = "BCV_SCRAPING"
SOURCE_DOLARAPI = "DOLARAPI_FALLBACK"
SOURCE_DB_CACHE = "DB_FALLBACK_CACHE"


@dataclass(frozen=True)
class ExtractedBcvRates:
    usd_rate: Decimal
    eur_rate: Decimal
    value_date: Optional[str]
    source: str


def quantize_rate(value: Decimal) -> Decimal:
    """Redondea de forma exacta a 4 decimales usando ROUND_HALF_UP."""
    return value.quantize(FOUR_DECIMALS, rounding=ROUND_HALF_UP)


def parse_venezuelan_decimal(raw_text: str) -> Decimal:
    """
    Convierte un número en formato venezolano (punto para miles, coma para decimales,
    ej. '1.234,56780000' o '68,45210000') a Decimal exacto redondeado a 4 decimales.
    También tolera formato decimal estándar con punto si no contiene coma.
    """
    if not raw_text or not isinstance(raw_text, str):
        raise ValueError("Texto numérico vacío")

    match = re.search(r"\d[\d\.,]*", raw_text.strip())
    if not match:
        raise ValueError(f"No se encontró valor numérico en: {raw_text!r}")

    token = match.group(0).strip()
    if "," in token:
        # Formato venezolano: '.' miles, ',' decimales
        normalized = token.replace(".", "").replace(",", ".")
    else:
        # Formato estándar sin coma
        normalized = token

    try:
        dec = Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError(f"Decimal inválido tras normalizar {token!r} -> {normalized!r}") from exc

    if not dec.is_finite() or dec <= Decimal("0"):
        raise ValueError(f"La tasa debe ser mayor a cero, recibido: {dec}")

    return quantize_rate(dec)


def parse_strict_decimal(raw_value: object) -> Decimal:
    """Convierte valores JSON (str/int/Decimal/float) a Decimal exacto sin aritmética float."""
    if raw_value is None or isinstance(raw_value, bool):
        raise ValueError("Valor numérico nulo o booleano")
    try:
        dec = Decimal(str(raw_value).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Valor no convertible a Decimal: {raw_value!r}") from exc

    if not dec.is_finite() or dec <= Decimal("0"):
        raise ValueError(f"La tasa debe ser mayor a cero, recibido: {dec}")

    return quantize_rate(dec)


def parse_bcv_html(html: str) -> ExtractedBcvRates:
    """
    Extrae USD (#dolar), EUR (#euro) y Fecha Valor desde el HTML oficial del BCV.
    """
    soup = BeautifulSoup(html, "html.parser")

    dolar_box = soup.find(id="dolar")
    euro_box = soup.find(id="euro")
    if not dolar_box or not euro_box:
        raise ValueError("Estructura HTML del BCV cambió: no se encontraron los contenedores #dolar y/o #euro")

    dolar_strong = dolar_box.find("strong")
    euro_strong = euro_box.find("strong")
    usd_text = dolar_strong.get_text(strip=True) if dolar_strong else dolar_box.get_text(" ", strip=True)
    eur_text = euro_strong.get_text(strip=True) if euro_strong else euro_box.get_text(" ", strip=True)

    usd_rate = parse_venezuelan_decimal(usd_text)
    eur_rate = parse_venezuelan_decimal(eur_text)

    # Fecha Valor oficial (ej. <span class="date-display-single" content="2026-12-28T00:00:00-04:00">Lunes, 28 Diciembre 2026</span>)
    value_date: Optional[str] = None
    date_span = soup.select_one("span.date-display-single")
    if date_span:
        content_attr = (date_span.get("content") or "").strip()
        if content_attr and len(content_attr) >= 10:
            value_date = content_attr[:10]
        else:
            span_txt = date_span.get_text(" ", strip=True)
            if span_txt:
                value_date = span_txt[:64]

    if not value_date:
        # Búsqueda alternativa por texto "Fecha Valor"
        full_text = soup.get_text(" ", strip=True)
        fv_match = re.search(r"Fecha\s+Valor\s*:?\s*([A-Za-zÁÉÍÓÚáéíóúñÑ0-9,\s\-/]{6,45})", full_text, re.IGNORECASE)
        if fv_match:
            value_date = fv_match.group(1).strip()[:64]

    if not value_date:
        value_date = datetime.now(VET_TIMEZONE).strftime("%Y-%m-%d")

    return ExtractedBcvRates(
        usd_rate=usd_rate,
        eur_rate=eur_rate,
        value_date=value_date,
        source=SOURCE_BCV_SCRAPING,
    )


async def fetch_from_bcv_direct() -> ExtractedBcvRates:
    """
    Opción 1 (Fuente Principal): Scraping HTTP GET directo al BCV.
    Timeout máximo 15s, User-Agent estándar y verify=False exclusivamente para esta petición.
    """
    headers = {
        "User-Agent": BROWSER_USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-VE,es;q=0.9,en;q=0.8",
    }
    async with httpx.AsyncClient(
        timeout=HTTP_TIMEOUT_SECONDS,
        verify=False,
        follow_redirects=True,
        headers=headers,
    ) as client:
        response = await client.get(BCV_HOME_URL)
        response.raise_for_status()
        return parse_bcv_html(response.text)


async def fetch_from_dolarapi() -> ExtractedBcvRates:
    """
    Opción 2 (Contingencia 1): API pública de respaldo DolarAPI para USD y EUR oficiales.
    """
    headers = {"User-Agent": BROWSER_USER_AGENT, "Accept": "application/json"}
    async with httpx.AsyncClient(
        timeout=HTTP_TIMEOUT_SECONDS,
        verify=True,
        follow_redirects=True,
        headers=headers,
    ) as client:
        usd_resp, eur_resp = await asyncio.gather(
            client.get(DOLARAPI_USD_URL),
            client.get(DOLARAPI_EUR_URL),
        )
        usd_resp.raise_for_status()
        eur_resp.raise_for_status()

        usd_json = usd_resp.json()
        eur_json = eur_resp.json()

        usd_raw = usd_json.get("promedio")
        eur_raw = eur_json.get("promedio")

        usd_rate = parse_strict_decimal(usd_raw)
        eur_rate = parse_strict_decimal(eur_raw)

        raw_date = usd_json.get("fechaActualizacion") or eur_json.get("fechaActualizacion")
        value_date = str(raw_date)[:10] if raw_date else datetime.now(VET_TIMEZONE).strftime("%Y-%m-%d")

        return ExtractedBcvRates(
            usd_rate=usd_rate,
            eur_rate=eur_rate,
            value_date=value_date,
            source=SOURCE_DOLARAPI,
        )


async def get_latest_bcv_rate(db: AsyncSession) -> Optional[BcvExchangeRate]:
    """Obtiene el último registro válido persistido en bcv_exchange_rates."""
    res = await db.execute(
        select(BcvExchangeRate).order_by(BcvExchangeRate.synced_at.desc(), BcvExchangeRate.created_at.desc()).limit(1)
    )
    return res.scalar_one_or_none()


async def propagate_bcv_rates_to_businesses(db: AsyncSession, usd_rate: Decimal, eur_rate: Decimal) -> int:
    """
    Propaga automáticamente las tasas oficiales vigentes a todos los negocios que
    hayan activado bs_rate_mode en 'BCV_USD' o 'BCV_EUR'. Nunca modifica negocios en 'MANUAL'.
    """
    res = await db.execute(
        select(SystemSettings).where(SystemSettings.bs_rate_mode.in_(["BCV_USD", "BCV_EUR"]))
    )
    settings_rows = res.scalars().all()
    updated_count = 0
    now_utc = datetime.utcnow()

    for row in settings_rows:
        mode = (row.bs_rate_mode or "MANUAL").upper()
        target_bs = usd_rate if mode == "BCV_USD" else eur_rate
        target_bs_num = quantize_rate(target_bs)

        row.current_exchange_rate_bs = target_bs_num
        existing_rates = dict(row.exchange_rates or {})
        base_c = (row.base_currency or "USD").upper()
        if base_c == "USD":
            existing_rates["USD"] = 1.0
            existing_rates["VES"] = float(target_bs_num)
        elif base_c == "VES":
            existing_rates["VES"] = 1.0
            if target_bs_num > Decimal("0"):
                existing_rates["USD"] = float((Decimal("1") / target_bs_num).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))
        row.exchange_rates = existing_rates
        row.updated_at = now_utc
        db.add(row)
        updated_count += 1

    return updated_count


async def sync_bcv_rates(db: Optional[AsyncSession] = None) -> Optional[BcvExchangeRate]:
    """
    Ejecuta el flujo completo de sincronización BCV en cascada (Opción 1 -> Opción 2 -> Opción 3).
    Nunca lanza excepciones no controladas ni sobrescribe la base de datos con ceros o nulos.
    """
    owns_session = db is None
    session: AsyncSession = AsyncSessionLocal() if owns_session else db

    try:
        extracted: Optional[ExtractedBcvRates] = None

        # Opción 1: Scraping directo al BCV
        try:
            extracted = await fetch_from_bcv_direct()
            logger.info(
                f"[BCV] Sincronización directa exitosa | USD={extracted.usd_rate} | EUR={extracted.eur_rate} | Fecha Valor={extracted.value_date}"
            )
        except Exception as bcv_err:
            logger.warning(f"[BCV] Falló scraping directo ({bcv_err}). Activando contingencia 1 (DolarAPI)...")

            # Opción 2: Contingencia 1 - DolarAPI
            try:
                extracted = await fetch_from_dolarapi()
                logger.info(
                    f"[BCV] Contingencia DolarAPI exitosa | USD={extracted.usd_rate} | EUR={extracted.eur_rate} | Fecha={extracted.value_date}"
                )
            except Exception as api_err:
                logger.critical(
                    f"[BCV] CRÍTICO: Fallaron tanto el scraping directo al BCV ({bcv_err}) "
                    f"como DolarAPI ({api_err}). Manteniendo último respaldo válido en BD."
                )

        if extracted is not None:
            now_utc = datetime.utcnow()
            record = BcvExchangeRate(
                usd_rate=quantize_rate(extracted.usd_rate),
                eur_rate=quantize_rate(extracted.eur_rate),
                value_date=extracted.value_date,
                source=extracted.source,
                is_fallback_cache=False,
                synced_at=now_utc,
                created_at=now_utc,
            )
            session.add(record)
            propagated = await propagate_bcv_rates_to_businesses(session, record.usd_rate, record.eur_rate)
            await session.commit()
            await session.refresh(record)
            if propagated > 0:
                logger.info(f"[BCV] Tasa propagada automáticamente a {propagated} negocio(s) en modo BCV.")
            return record

        # Opción 3: Contingencia 2 - Mantener último respaldo válido en BD
        last_valid = await get_latest_bcv_rate(session)
        if last_valid:
            last_valid.is_fallback_cache = True
            session.add(last_valid)
            await session.commit()
            await session.refresh(last_valid)
            return last_valid

        logger.critical("[BCV] CRÍTICO: No existe ningún registro previo de tasas BCV en la base de datos.")
        return None
    except Exception as unexpected_err:
        logger.critical(f"[BCV] Error inesperado durante sync_bcv_rates (aislado para estabilidad): {unexpected_err}")
        try:
            await session.rollback()
        except Exception:
            pass
        return None
    finally:
        if owns_session:
            await session.close()


# ==============================================================================
# SCHEDULER AUTOMÁTICO (3 veces al día en hora de Venezuela VET / UTC-4)
# 08:00 AM, 01:00 PM (13:00), 05:30 PM (17:30)
# ==============================================================================
_bcv_scheduler = None


async def _scheduled_bcv_job() -> None:
    await sync_bcv_rates()


async def _startup_initial_sync_if_empty() -> None:
    try:
        async with AsyncSessionLocal() as session:
            existing = await get_latest_bcv_rate(session)
            if existing is None:
                logger.info("[BCV] Tabla bcv_exchange_rates vacía al iniciar; ejecutando sincronización inicial...")
                await sync_bcv_rates(session)
    except Exception as err:
        logger.warning(f"[BCV] Sincronización inicial en segundo plano omitida por error seguro: {err}")


def start_bcv_scheduler() -> None:
    """Inicia AsyncIOScheduler con los 3 horarios oficiales VET (UTC-4)."""
    global _bcv_scheduler
    if _bcv_scheduler is not None:
        return

    try:
        from apscheduler.schedulers.asyncio import AsyncIOScheduler
        from apscheduler.triggers.cron import CronTrigger

        scheduler = AsyncIOScheduler(timezone=VET_TIMEZONE)
        schedules = [
            ("bcv_sync_0800_vet", 8, 0),
            ("bcv_sync_1300_vet", 13, 0),
            ("bcv_sync_1730_vet", 17, 30),
        ]
        for job_id, hour, minute in schedules:
            scheduler.add_job(
                _scheduled_bcv_job,
                trigger=CronTrigger(hour=hour, minute=minute, timezone=VET_TIMEZONE),
                id=job_id,
                replace_existing=True,
                coalesce=True,
                max_instances=1,
            )

        scheduler.start()
        _bcv_scheduler = scheduler
        logger.info("[BCV] Scheduler iniciado correctamente (08:00, 13:00, 17:30 VET / UTC-4).")

        # Sincronización inicial no bloqueante si no hay registros previos
        asyncio.create_task(_startup_initial_sync_if_empty())
    except Exception as err:
        logger.error(f"[BCV] No se pudo iniciar el scheduler BCV: {err}")


def stop_bcv_scheduler() -> None:
    """Detiene limpiamente el scheduler al apagar FastAPI."""
    global _bcv_scheduler
    if _bcv_scheduler is not None:
        try:
            _bcv_scheduler.shutdown(wait=False)
            logger.info("[BCV] Scheduler detenido limpiamente.")
        except Exception:
            pass
        _bcv_scheduler = None
