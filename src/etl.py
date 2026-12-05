"""End-to-end ETL: raw CSV -> interim (cleaned) -> processed (star schema).

Layers
------
data/raw        immutable source file (never modified)
data/interim    cleaned + feature-enriched transactions, rejected rows with reasons
data/processed  star-schema CSVs (dims + fact) and a denormalised ``sales_flat.csv``

Loading into PostgreSQL is a separate step (``src.database.loader``) so the
file-producing part of the pipeline can run - and be tested - without a database.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import get_path, load_config
from src.preprocessing.cleaning import CleaningResult, clean_transactions
from src.preprocessing.features import add_features
from src.preprocessing.star_schema import build_sales_flat, build_star_schema
from src.preprocessing.validation import assert_valid, validate_star_schema
from src.utils.logger import get_logger

log = get_logger("etl")


def read_raw(raw_path: Path) -> pd.DataFrame:
    """Read the raw CSV as strings so no silent type coercion happens on load."""
    raw_path = Path(raw_path)
    if not raw_path.exists():
        raise FileNotFoundError(f"Raw file not found: {raw_path}. Run `python main.py generate` first.")
    df = pd.read_csv(raw_path, dtype=str, keep_default_na=False, na_values=[""])
    log.info("Extracted %d raw rows from %s", len(df), raw_path.name)
    return df


def run_etl(cfg: dict | None = None, raw_path: Path | None = None, interim_dir: Path | None = None,
            processed_dir: Path | None = None, reports_dir: Path | None = None) -> dict:
    """Run extract -> transform -> validate -> write. Paths default to the config.

    Returns a summary with ``clean_rows``, ``rejected_rows``, ``table_rows``,
    the per-step ``cleaning_steps`` and the ``validation`` outcome per check.
    Any failure is logged with a traceback and re-raised.
    """
    cfg = cfg or load_config()
    raw_path = Path(raw_path) if raw_path else get_path("raw_file", cfg)
    interim_dir = Path(interim_dir) if interim_dir else get_path("interim_dir", cfg)
    processed_dir = Path(processed_dir) if processed_dir else get_path("processed_dir", cfg)
    reports_dir = Path(reports_dir) if reports_dir else get_path("reports_dir", cfg)

    try:
        raw = read_raw(raw_path)
        result: CleaningResult = clean_transactions(raw, cfg)
        result.cleaned = add_features(result.cleaned)
        tables = build_star_schema(result.cleaned)
        checks = validate_star_schema(tables)
        validation = {c.name: c.passed for c in checks}
        assert_valid(checks)                       # blocking quality gate

        for d in (interim_dir, processed_dir, reports_dir):
            d.mkdir(parents=True, exist_ok=True)
        result.cleaned.to_csv(interim_dir / "cleaned_transactions.csv", index=False)
        result.rejected.to_csv(interim_dir / "rejected_records.csv", index=False)
        for name, frame in tables.items():
            frame.to_csv(processed_dir / f"{name}.csv", index=False)
        build_sales_flat(tables).to_csv(processed_dir / "sales_flat.csv", index=False)

        table_rows = {name: len(frame) for name, frame in tables.items()}
        summary = {
            "clean_rows": len(result.cleaned),
            "rejected_rows": len(result.rejected),
            "table_rows": table_rows,
            "cleaning_steps": result.report.steps,
            "validation": validation,
        }
        with open(reports_dir / "data_quality_report.json", "w", encoding="utf-8") as fh:
            json.dump({**result.report.steps, "clean_rows": summary["clean_rows"],
                       "table_rows": table_rows, "validation": validation}, fh, indent=2)
    except Exception:
        log.exception("ETL failed")
        raise
    log.info("ETL finished: %d clean rows, %d rejected", summary["clean_rows"], summary["rejected_rows"])
    return summary
