"""Reusable KPI and aggregation helpers (used by the Streamlit app, notebooks and tests).

All functions take the *completed* sales table (see ``data_access.completed``).
Definitions match the SQL queries and the DAX measures, so the three layers agree.
"""
from __future__ import annotations

import pandas as pd


def apply_filters(c: pd.DataFrame, start=None, end=None, regions=None, categories=None) -> pd.DataFrame:
    """Filter by inclusive date range, regions and categories (None = no filter)."""
    mask = pd.Series(True, index=c.index)
    if start is not None:
        mask &= c["order_date"] >= pd.Timestamp(start)
    if end is not None:
        mask &= c["order_date"] <= pd.Timestamp(end)
    if regions:
        mask &= c["region"].isin(regions)
    if categories:
        mask &= c["category"].isin(categories)
    return c[mask]


def kpi_summary(c: pd.DataFrame) -> dict[str, float]:
    """Headline KPIs (revenue, profit, margin %, orders, customers, AOV, units)."""
    orders = c["order_id"].nunique()
    revenue, profit = float(c["sales"].sum()), float(c["profit"].sum())
    return {
        "revenue": revenue,
        "profit": profit,
        "margin_pct": 100 * profit / revenue if revenue else 0.0,
        "orders": orders,
        "customers": c["customer_key"].nunique(),
        "aov": revenue / orders if orders else 0.0,
        "units": int(c["quantity"].sum()),
    }


def previous_period(c_all: pd.DataFrame, start, end, regions=None, categories=None) -> pd.DataFrame:
    """Lines from the equal-length window immediately before ``[start, end]``."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    length = end - start + pd.Timedelta(days=1)
    return apply_filters(c_all, start - length, start - pd.Timedelta(days=1), regions, categories)


def pct_change(new: float, old: float) -> float | None:
    return None if not old else 100 * (new - old) / abs(old)


def monthly_trend(c: pd.DataFrame) -> pd.DataFrame:
    g = c.groupby(c["order_date"].dt.to_period("M").dt.to_timestamp()).agg(
        revenue=("sales", "sum"), profit=("profit", "sum"), orders=("order_id", "nunique"))
    g["margin_pct"] = 100 * g["profit"] / g["revenue"]
    g["mom_growth_pct"] = 100 * g["revenue"].pct_change()
    g["revenue_ma3"] = g["revenue"].rolling(3, min_periods=1).mean()
    g["running_revenue"] = g["revenue"].cumsum()
    return g.reset_index().rename(columns={"order_date": "month"})


def breakdown(c: pd.DataFrame, by: str | list[str]) -> pd.DataFrame:
    g = c.groupby(by).agg(revenue=("sales", "sum"), profit=("profit", "sum"),
                          units=("quantity", "sum"), orders=("order_id", "nunique")).reset_index()
    g["margin_pct"] = 100 * g["profit"] / g["revenue"]
    return g.sort_values("revenue", ascending=False, ignore_index=True)


def discount_band_table(c: pd.DataFrame) -> pd.DataFrame:
    bands = pd.cut(c["discount"], [-0.01, 0, 0.10, 0.20, 0.30, 1.0],
                   labels=["No discount", "1-10%", "11-20%", "21-30%", "Over 30%"])
    g = c.groupby(bands, observed=True).agg(lines=("sales", "size"), revenue=("sales", "sum"), profit=("profit", "sum")).reset_index()
    g = g.rename(columns={"discount": "discount_band"})
    g["margin_pct"] = 100 * g["profit"] / g["revenue"]
    return g
