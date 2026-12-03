"""Safely copy the local SQLite dataset into an empty PostgreSQL database."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session

from backend.database.models import (
    AdminUser,
    Base,
    Customer,
    DataMigration,
    Inventory,
    Order,
    OrderItem,
    Product,
    Recommendation,
    Supplier,
)


MIGRATION_KEY = "sqlite-to-postgres-v1"
MODELS_IN_INSERT_ORDER = (
    AdminUser,
    Product,
    Customer,
    Supplier,
    Order,
    Inventory,
    OrderItem,
    Recommendation,
)


def _json_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _rows(db: Session, model) -> list[dict]:
    columns = [column.name for column in model.__table__.columns]
    return [
        {column: getattr(row, column) for column in columns}
        for row in db.query(model).order_by(model.id).all()
    ]


def _fingerprint(source_rows: dict[str, list[dict]]) -> str:
    serializable = {
        table: [{key: _json_value(value) for key, value in row.items()} for row in rows]
        for table, rows in source_rows.items()
    }
    payload = json.dumps(serializable, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _reset_postgres_sequences(db: Session) -> None:
    for model in MODELS_IN_INSERT_ORDER:
        table_name = model.__tablename__
        db.execute(text(
            f"SELECT setval(pg_get_serial_sequence('{table_name}', 'id'), "
            f"COALESCE((SELECT MAX(id) FROM {table_name}), 1), "
            f"EXISTS (SELECT 1 FROM {table_name}))"
        ))


def migrate(source_path: Path, target_url: str, *, execute: bool) -> tuple[dict[str, int], bool]:
    if not source_path.is_file():
        raise FileNotFoundError(f"SQLite source does not exist: {source_path}")
    if not target_url.startswith(("postgresql://", "postgresql+psycopg2://")):
        raise ValueError("DATABASE_URL_UNPOOLED must be a PostgreSQL connection string")
    if "-pooler" in make_url(target_url).host:
        raise ValueError("Use Neon's direct URL for migration, not the -pooler application URL")

    source_engine = create_engine(f"sqlite:///{source_path.resolve()}")
    target_engine = create_engine(target_url, pool_pre_ping=True)
    try:
        source_tables = set(inspect(source_engine).get_table_names())
        required_tables = {model.__tablename__ for model in MODELS_IN_INSERT_ORDER if model is not AdminUser}
        missing = sorted(required_tables - source_tables)
        if missing:
            raise RuntimeError(f"SQLite source is missing required tables: {', '.join(missing)}")

        with Session(source_engine) as source_db:
            source_rows = {
                model.__tablename__: _rows(source_db, model)
                for model in MODELS_IN_INSERT_ORDER
                if model.__tablename__ in source_tables
            }
        counts = {table: len(rows) for table, rows in source_rows.items()}
        fingerprint = _fingerprint(source_rows)

        if not execute:
            return counts, False

        Base.metadata.create_all(target_engine)
        with Session(target_engine) as target_db:
            completed = target_db.get(DataMigration, MIGRATION_KEY)
            if completed:
                if completed.source_fingerprint != fingerprint:
                    raise RuntimeError("This migration key already exists for different source data")
                return counts, False

            occupied = {
                model.__tablename__: target_db.query(model).count()
                for model in MODELS_IN_INSERT_ORDER
                if target_db.query(model).count()
            }
            if occupied:
                details = ", ".join(f"{table}={count}" for table, count in occupied.items())
                raise RuntimeError(f"Target database is not empty; refusing to overwrite data ({details})")

            try:
                for model in MODELS_IN_INSERT_ORDER:
                    rows = source_rows.get(model.__tablename__, [])
                    if rows:
                        target_db.bulk_insert_mappings(model, rows)
                target_db.flush()

                for model in MODELS_IN_INSERT_ORDER:
                    expected = counts.get(model.__tablename__, 0)
                    actual = target_db.query(model).count()
                    if actual != expected:
                        raise RuntimeError(
                            f"Verification failed for {model.__tablename__}: expected {expected}, got {actual}"
                        )

                _reset_postgres_sequences(target_db)
                target_db.add(DataMigration(key=MIGRATION_KEY, source_fingerprint=fingerprint))
                target_db.commit()
            except Exception:
                target_db.rollback()
                raise
        return counts, True
    finally:
        source_engine.dispose()
        target_engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("streamlit_demo.db"))
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Perform the migration. Without this flag, only source validation and counts run.",
    )
    args = parser.parse_args()
    target_url = os.getenv("DATABASE_URL_UNPOOLED", "")
    if not target_url:
        parser.error("Set DATABASE_URL_UNPOOLED to the direct Neon connection string")

    safe_target = make_url(target_url).render_as_string(hide_password=True)
    print(f"Source: {args.source.resolve()}")
    print(f"Target: {safe_target}")
    counts, committed = migrate(args.source, target_url, execute=args.execute)
    print("Verified rows:", ", ".join(f"{table}={count}" for table, count in counts.items()))
    if committed:
        print("Migration committed.")
    elif args.execute:
        print("Migration was already completed for this exact source; no data was changed.")
    else:
        print("Dry run complete; no target data was changed.")


if __name__ == "__main__":
    main()
