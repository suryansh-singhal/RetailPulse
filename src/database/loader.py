"""Create the schema and bulk-load the processed star-schema CSVs."""
from __future__ import annotations

from pathlib import Path

from src.config import get_path, load_config, project_path
from src.database.connection import Database, DatabaseError
from src.utils.logger import get_logger

log = get_logger("db_loader")

# Dimensions first so fact-table foreign keys resolve.
LOAD_ORDER = ["dim_date", "dim_region", "dim_customer", "dim_product", "fact_sales"]


def setup_schema(db: Database) -> None:
    """(Re)create all tables, indexes and views. Destructive: drops existing tables."""
    db.execute_script(project_path("database/schema.sql"))


def row_counts(db: Database) -> dict[str, int]:
    return {t: int(db.query(f"SELECT COUNT(*) AS n FROM {t}")["n"].iloc[0]) for t in LOAD_ORDER}


def load_processed_tables(db: Database, processed_dir: Path | None = None) -> dict[str, int]:
    """Load every processed CSV into its table and return row counts from the DB."""
    processed_dir = processed_dir or get_path("processed_dir", load_config())
    for table in LOAD_ORDER:
        path = Path(processed_dir) / f"{table}.csv"
        if not path.exists():
            raise FileNotFoundError(f"{path} not found - run the ETL first (python main.py etl).")
        db.copy_csv(table, path)
        log.info("Loaded %s", table)
    return row_counts(db)


def rebuild_database(db: Database, expected_counts: dict[str, int] | None = None,
                     processed_dir: Path | None = None) -> dict[str, int]:
    """Drop/recreate the schema, load all tables and verify row counts.

    Raises:
        DatabaseError: if any table's row count differs from ``expected_counts``.
    """
    setup_schema(db)
    counts = load_processed_tables(db, processed_dir)
    if expected_counts:
        wrong = {t: (counts[t], n) for t, n in expected_counts.items() if counts.get(t) != n}
        if wrong:
            raise DatabaseError(f"Row-count mismatch after load (db, expected): {wrong}")
    return counts
