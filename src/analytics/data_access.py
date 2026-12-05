"""Load the denormalised sales table for Python analytics.

Source order: PostgreSQL view ``vw_sales`` when reachable, otherwise the
``sales_flat.csv`` written by the ETL. Both hold identical data (tests check
that), so notebooks and the dashboard also work without a database.
"""
from __future__ import annotations

import pandas as pd

from src.config import get_path
from src.utils.logger import get_logger

log = get_logger("data_access")


def load_sales_flat(source: str = "auto") -> pd.DataFrame:
    """Return all order lines (every status) with dimension attributes joined.

    Args:
        source: ``"db"``, ``"csv"`` or ``"auto"`` (DB if reachable, else CSV).
    """
    df = None
    if source in ("auto", "db"):
        try:
            from src.database.connection import Database
            db = Database()
            if db.is_available():
                df = db.query("SELECT * FROM vw_sales ORDER BY sales_key")
                log.info("Loaded %d rows from PostgreSQL", len(df))
            elif source == "db":
                raise RuntimeError("PostgreSQL is not reachable")
        except Exception as exc:  # noqa: BLE001 - fall back to CSV in auto mode
            if source == "db":
                raise
            log.warning("Database unavailable (%s); using CSV", exc)
    if df is None:
        path = get_path("processed_dir") / "sales_flat.csv"
        df = pd.read_csv(path)
        log.info("Loaded %d rows from %s", len(df), path.name)
    return _normalise(df)


def _normalise(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    date_col = "order_date" if "order_date" in df.columns else "full_date"
    df["order_date"] = pd.to_datetime(df[date_col])
    for col in ["sales", "cost", "profit", "unit_price", "discount"]:
        df[col] = df[col].astype(float)
    for col in ["is_weekend", "is_festive_season", "is_outlier"]:
        if col in df.columns and df[col].dtype == object:
            df[col] = df[col].astype(str).str.lower().isin(["true", "t", "1"])
    return df


def completed(df: pd.DataFrame) -> pd.DataFrame:
    """Revenue-recognised lines only (mirrors ``vw_sales_completed``)."""
    return df[df["order_status"] == "Completed"].copy()


def monthly_revenue(df: pd.DataFrame) -> pd.Series:
    """Monthly revenue series (month-start index) from completed lines."""
    c = completed(df)
    s = c.groupby(c["order_date"].dt.to_period("M").dt.to_timestamp())["sales"].sum()
    full = pd.date_range(s.index.min(), s.index.max(), freq="MS")
    return s.reindex(full, fill_value=0.0).rename("revenue")
