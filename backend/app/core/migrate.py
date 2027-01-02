"""
Migrador automático idempotente para PostgreSQL / Supabase (ejecutado antes de iniciar Uvicorn).
1. Crea tablas nuevas definidas en SQLAlchemy Base.metadata (CREATE TABLE IF NOT EXISTS).
2. Compara cada columna de cada modelo en Base.metadata contra information_schema.columns
   y aplica ALTER TABLE ... ADD COLUMN IF NOT EXISTS en transacciones independientes (cero deadlocks).
"""
from __future__ import annotations

import asyncio
import logging
from sqlalchemy import text
from sqlalchemy.dialects import postgresql

from app.core.database import Base, engine
# Registrar todos los modelos en Base.metadata
import app.models.entities  # noqa: F401

logger = logging.getLogger("triak.migrate")


def _pg_column_type(col) -> str:
    try:
        return col.type.compile(dialect=postgresql.dialect())
    except Exception:
        return "TEXT"


async def run_auto_migrations() -> None:
    dialect_name = engine.dialect.name
    print(f"[MIGRATE] Iniciando auto-migración idempotente (dialect={dialect_name})...")

    # 1. Crear todas las tablas nuevas faltantes
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # 2. En PostgreSQL, sincronizar columnas aditivas faltantes en tablas existentes (sin deadlocks)
    if dialect_name == "postgresql":
        existing_cols: dict[str, set[str]] = {}
        async with engine.connect() as conn:
            res = await conn.execute(
                text(
                    "SELECT table_name, column_name "
                    "FROM information_schema.columns "
                    "WHERE table_schema = 'public'"
                )
            )
            for tbl, col in res.all():
                existing_cols.setdefault(str(tbl), set()).add(str(col))

        added = 0
        for _, table in Base.metadata.tables.items():
            raw_table_name = table.name
            present = existing_cols.get(raw_table_name)
            if present is None:
                continue
            for col in table.columns:
                if col.name in present:
                    continue
                pg_type = _pg_column_type(col)
                sql = f'ALTER TABLE public."{raw_table_name}" ADD COLUMN IF NOT EXISTS "{col.name}" {pg_type};'
                try:
                    async with engine.begin() as mig_conn:
                        await mig_conn.execute(text(sql))
                    added += 1
                    print(f"[MIGRATE] + {raw_table_name}.{col.name} ({pg_type})")
                except Exception as exc:
                    print(f"[MIGRATE] Aviso en {raw_table_name}.{col.name}: {exc}")

        print(f"[MIGRATE] Auto-migración PostgreSQL completada ({added} columna(s) nuevas aplicadas).")
    else:
        print("[MIGRATE] Base de datos SQLite lista (Base.metadata.create_all aplicado).")


def main() -> None:
    asyncio.run(run_auto_migrations())


if __name__ == "__main__":
    main()
