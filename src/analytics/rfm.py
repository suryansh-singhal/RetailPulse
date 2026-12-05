"""RFM customer segmentation.

Mirrors ``database/queries/q12_rfm_segmentation.sql`` exactly (same NTILE
bucketing and tie-breakers) so the Python and SQL results can be reconciled.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SEGMENT_ORDER = ["Champions", "Loyal Customers", "Potential Loyalists",
                 "Needs Attention", "At Risk", "Lost Customers"]

# What each segment means and what to do - used by docs and the dashboard.
SEGMENT_PLAYBOOK = {
    "Champions": ("Bought recently and often; the revenue backbone.",
                  "Reward and protect: early access, loyalty perks, referral asks. Never over-discount them."),
    "Loyal Customers": ("Buy regularly and recently enough to be healthy.",
                        "Upsell and cross-sell higher-margin items; invite into the loyalty programme."),
    "Potential Loyalists": ("Recent buyers with few orders so far (many are new).",
                            "Nurture: onboarding emails, second-purchase incentive, product education."),
    "Needs Attention": ("Average recency, low frequency; at risk of drifting.",
                        "Reactivate with time-limited, margin-safe offers and reminders."),
    "At Risk": ("Used to buy often but have gone quiet.",
                "Win-back outreach now (personal call/email, replenishment reminders); highest-value group to save."),
    "Lost Customers": ("Low frequency and long inactive.",
                       "Low-cost reactivation only; learn why they left (survey) rather than discounting heavily."),
}


def ntile(n_rows: int, n_buckets: int = 5) -> np.ndarray:
    """SQL NTILE: first ``n_rows % n_buckets`` buckets get one extra row."""
    base, extra = divmod(n_rows, n_buckets)
    sizes = [base + 1] * extra + [base] * (n_buckets - extra)
    return np.repeat(np.arange(1, n_buckets + 1), sizes)


def _score(df: pd.DataFrame, sort_cols: list[str], ascending: list[bool], n_bins: int) -> pd.Series:
    ordered = df.sort_values(sort_cols, ascending=ascending, kind="mergesort")
    return pd.Series(ntile(len(ordered), n_bins), index=ordered.index)


def assign_segment(r: pd.Series, f: pd.Series) -> pd.Series:
    """Segment rules (R and F scores, 5 = best)."""
    conditions = [
        (r >= 4) & (f >= 4),
        (r >= 3) & (f >= 3),
        (r >= 4),
        (r == 3),
        (f >= 3),
    ]
    return pd.Series(np.select(conditions, SEGMENT_ORDER[:5], default="Lost Customers"), index=r.index)


def compute_rfm(completed_sales: pd.DataFrame, n_bins: int = 5) -> pd.DataFrame:
    """Per-customer RFM table with scores and segment.

    Args:
        completed_sales: order lines with ``customer_key, order_id, order_date, sales``
            (completed orders only).
    """
    ref_date = completed_sales["order_date"].max() + pd.Timedelta(days=1)
    base = completed_sales.groupby("customer_key").agg(
        last_order=("order_date", "max"),
        frequency=("order_id", "nunique"),
        monetary=("sales", "sum"),
    )
    base["recency_days"] = (ref_date - base["last_order"]).dt.days
    base["monetary"] = base["monetary"].round(2)
    base = base.reset_index()

    base["r_score"] = _score(base, ["recency_days", "customer_key"], [False, True], n_bins)
    base["f_score"] = _score(base, ["frequency", "monetary", "customer_key"], [True, True, True], n_bins)
    base["m_score"] = _score(base, ["monetary", "frequency", "customer_key"], [True, True, True], n_bins)
    base["segment"] = assign_segment(base["r_score"], base["f_score"])
    base["rfm_score"] = base["r_score"].astype(str) + base["f_score"].astype(str) + base["m_score"].astype(str)
    return base


def summarize_segments(rfm: pd.DataFrame) -> pd.DataFrame:
    """Segment-level summary (same columns as the SQL query)."""
    g = rfm.groupby("segment").agg(
        customers=("customer_key", "count"), revenue=("monetary", "sum"),
        avg_recency_days=("recency_days", "mean"), avg_orders=("frequency", "mean"),
        avg_revenue_per_customer=("monetary", "mean"),
    )
    g["pct_customers"] = 100 * g["customers"] / g["customers"].sum()
    g["pct_revenue"] = 100 * g["revenue"] / g["revenue"].sum()
    return g.sort_values("revenue", ascending=False).reset_index()
