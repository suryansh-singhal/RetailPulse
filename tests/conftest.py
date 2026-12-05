"""Shared pytest fixtures.

* ``pipeline_outputs`` runs the real generator + ETL on a small dataset in a temp dir,
  so unit/ETL tests never touch the project's own data files.
* ``db`` connects to the project's PostgreSQL; tests that need it are skipped
  (not failed) when the database is unreachable.
"""
from __future__ import annotations

import copy

import pandas as pd
import pytest

from src.analytics.data_access import _normalise
from src.config import get_path, load_config
from src.etl import run_etl
from src.ingestion.generate_dataset import generate_dataset


@pytest.fixture(scope="session")
def cfg() -> dict:
    return load_config()


@pytest.fixture(scope="session")
def small_cfg(cfg) -> dict:
    c = copy.deepcopy(cfg)
    c["dataset"].update(n_customers=500, target_orders=3500)
    return c


@pytest.fixture(scope="session")
def pipeline_outputs(tmp_path_factory, small_cfg) -> dict:
    root = tmp_path_factory.mktemp("retailpulse")
    raw = generate_dataset(small_cfg, write=False)
    raw_path = root / "raw.csv"
    raw.to_csv(raw_path, index=False)
    summary = run_etl(small_cfg, raw_path, root / "interim", root / "processed", root / "reports")
    return {"root": root, "raw": raw, "raw_path": raw_path, "summary": summary,
            "processed": root / "processed", "interim": root / "interim"}


@pytest.fixture(scope="session")
def small_sales_flat(pipeline_outputs) -> pd.DataFrame:
    return _normalise(pd.read_csv(pipeline_outputs["processed"] / "sales_flat.csv"))


@pytest.fixture(scope="session")
def db():
    try:
        from src.database.connection import Database
        database = Database()
    except Exception as exc:  # noqa: BLE001 - missing creds / client
        pytest.skip(f"Database not configured: {exc}")
    if not database.is_available():
        pytest.skip("PostgreSQL not reachable")
    try:
        database.query("SELECT 1 FROM fact_sales LIMIT 1")
    except Exception:  # noqa: BLE001
        pytest.skip("Schema not loaded - run `python main.py load-db`")
    return database


@pytest.fixture(scope="session")
def project_sales_flat() -> pd.DataFrame:
    """The project's own processed data (CSV), used to reconcile against the database."""
    path = get_path("processed_dir") / "sales_flat.csv"
    if not path.exists():
        pytest.skip("Run `python main.py etl` first")
    return _normalise(pd.read_csv(path))
