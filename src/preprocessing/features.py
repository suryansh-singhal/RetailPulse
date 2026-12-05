"""Feature engineering on the cleaned transaction table."""
from __future__ import annotations

import numpy as np
import pandas as pd

DISCOUNT_BANDS = ["No discount", "1-10%", "11-20%", "21-30%", "Over 30%"]


def discount_band(discount: pd.Series) -> pd.Series:
    """Bucket a discount fraction into labelled bands (right-closed bins)."""
    bins = [-0.001, 0.0, 0.10, 0.20, 0.30, 1.0]
    return pd.cut(discount, bins=bins, labels=DISCOUNT_BANDS).astype("string")


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add analysis-ready columns (all vectorised)."""
    df = df.copy()
    d = df["order_date"]
    df["year"] = d.dt.year
    df["quarter"] = d.dt.quarter
    df["month"] = d.dt.month
    df["year_month"] = d.dt.strftime("%Y-%m")
    df["day_of_week"] = d.dt.dayofweek
    df["is_weekend"] = df["day_of_week"] >= 5
    df["is_festive_season"] = d.dt.month.isin([10, 11])
    df["unit_cost"] = (df["cost"] / df["quantity"]).round(2)
    df["profit_margin"] = np.where(df["sales"] > 0, df["profit"] / df["sales"], np.nan)
    df["is_loss_making"] = df["profit"] < 0
    df["discount_band"] = discount_band(df["discount"])
    df["is_revenue"] = df["order_status"].eq("Completed")
    return df
