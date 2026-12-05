"""Exploratory-analysis charts (saved to ``visualizations/``).

Each function builds one chart from the sales table and returns its path.
Design rules: one axis per chart (no dual axes), thin marks, direct labels on
lines, a legend whenever there are two or more series, and a title that states
the takeaway the data supports.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.analytics import viz
from src.analytics.data_access import completed, monthly_revenue
from src.analytics.rfm import SEGMENT_ORDER, compute_rfm, summarize_segments
from src.forecasting.models import seasonal_indices

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _monthly(c: pd.DataFrame, col: str) -> pd.Series:
    return c.groupby(c["order_date"].dt.to_period("M").dt.to_timestamp())[col].sum()


def revenue_profit_trend(c, out: Path) -> Path:
    rev, prof = _monthly(c, "sales"), _monthly(c, "profit")
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(rev.index, rev, color=viz.BLUE, label="Revenue")
    ax.plot(prof.index, prof, color=viz.ORANGE, label="Profit")
    ax.text(rev.index[-1], rev.iloc[-1], "  Revenue", color=viz.INK, va="center", fontsize=9)
    ax.text(prof.index[-1], prof.iloc[-1], "  Profit", color=viz.INK, va="center", fontsize=9)
    ax.yaxis.set_major_formatter(viz.rupee_formatter("L"))
    ax.set_title("Monthly revenue and profit (completed orders)")
    ax.legend(loc="upper left")
    ax.set_xlim(right=rev.index[-1] + pd.Timedelta(days=75))
    return viz.save(fig, out, "01_revenue_profit_trend")


def yearly_summary(c, out: Path) -> Path:
    g = c.groupby(c["order_date"].dt.year).agg(revenue=("sales", "sum"), profit=("profit", "sum"),
                                               months=("order_date", lambda s: s.dt.month.nunique()))
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = np.arange(len(g))
    ax.bar(x - 0.2, g["revenue"], 0.38, color=viz.BLUE, label="Revenue")
    ax.bar(x + 0.2, g["profit"], 0.38, color=viz.ORANGE, label="Profit")
    labels = [f"{y}\n({m} months)" if m < 12 else str(y) for y, m in zip(g.index, g["months"])]
    ax.set_xticks(x, labels)
    for xi, r, p in zip(x, g["revenue"], g["profit"]):
        ax.text(xi, r, f"{100 * p / r:.1f}%\nmargin", ha="center", va="bottom", fontsize=8, color=viz.INK_2)
    ax.yaxis.set_major_formatter(viz.rupee_formatter("Cr"))
    ax.set_ylim(top=g["revenue"].max() * 1.15)
    ax.set_title("Revenue and profit by year (latest year is partial)")
    ax.legend(loc="upper left")
    return viz.save(fig, out, "02_yearly_revenue_profit")


def order_value_distribution(c, out: Path) -> Path:
    order_value = c.groupby("order_id")["sales"].sum()
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.hist(np.log10(order_value), bins=40, color=viz.BLUE, edgecolor=viz.SURFACE, linewidth=1)
    ticks = [2, 3, 4, 5, 6]
    ax.set_xticks(ticks, [f"₹{10 ** t:,.0f}" for t in ticks])
    med = order_value.median()
    ax.axvline(np.log10(med), color=viz.ORANGE, lw=1.5)
    ax.text(np.log10(med), ax.get_ylim()[1] * 0.95, f"  median ₹{med:,.0f}", color=viz.INK, fontsize=9, va="top")
    ax.set_xlabel("Order value (log scale)")
    ax.set_ylabel("Orders")
    ax.set_title(f"Order values are heavily right-skewed (mean ₹{order_value.mean():,.0f} vs median ₹{med:,.0f})")
    return viz.save(fig, out, "03_order_value_distribution")


def subcategory_performance(c, out: Path) -> Path:
    g = c.groupby(["category", "subcategory"]).agg(revenue=("sales", "sum"), profit=("profit", "sum")).reset_index()
    g["margin"] = 100 * g["profit"] / g["revenue"]
    g = g.sort_values("margin")
    fig, ax = plt.subplots(figsize=(9, 6))
    colors = [viz.ORANGE if m < 5 else viz.BLUE for m in g["margin"]]
    ax.barh(g["subcategory"], g["margin"], color=colors, height=0.65)
    for y, (m, r) in enumerate(zip(g["margin"], g["revenue"])):
        ax.text(m + (0.6 if m >= 0 else -0.6), y, f"{m:.1f}%  (₹{r / 1e5:,.0f}L revenue)",
                va="center", ha="left" if m >= 0 else "right", fontsize=8.5, color=viz.INK_2)
    ax.axvline(0, color=viz.INK_2, lw=0.8)
    ax.set_xlim(g["margin"].min() - 25, g["margin"].max() + 30)
    ax.set_xlabel("Profit margin (%)")
    ax.set_title("Profit margin by sub-category (orange = margin below 5%)")
    ax.grid(axis="y", visible=False)
    return viz.save(fig, out, "04_subcategory_margin")


def regional_trend(c, out: Path) -> Path:
    g = c.groupby([c["order_date"].dt.year, "region"])["sales"].sum().unstack()
    months = c.groupby(c["order_date"].dt.year)["order_date"].apply(lambda s: s.dt.month.nunique())
    g = g[g.index.map(months) == 12]                       # complete years only
    order = g.iloc[-1].sort_values(ascending=False).index
    fig, ax = plt.subplots(figsize=(9, 4.8))
    for i, region in enumerate(order):
        ax.plot(g.index, g[region], marker="o", ms=5, color=viz.CAT[i], label=region)
        ax.text(g.index[-1] + 0.05, g[region].iloc[-1], f" {region}", va="center", fontsize=9)
    ax.set_xticks(g.index)
    ax.yaxis.set_major_formatter(viz.rupee_formatter("Cr"))
    ax.set_xlim(right=g.index[-1] + 0.7)
    ax.set_title("Revenue by region, complete years only")
    ax.legend(loc="upper left", ncol=2)
    return viz.save(fig, out, "05_regional_revenue_by_year")


def discount_vs_margin(c, out: Path) -> Path:
    bands = pd.cut(c["discount"], [-0.01, 0, 0.10, 0.20, 0.30, 1.0], labels=["None", "1-10%", "11-20%", "21-30%", ">30%"])
    g = c.groupby(bands, observed=True).agg(rev=("sales", "sum"), prof=("profit", "sum"))
    g["margin"] = 100 * g["prof"] / g["rev"]
    fig, ax = plt.subplots(figsize=(8, 4.6))
    ax.bar(g.index.astype(str), g["margin"], color=[viz.BLUE if m >= 0 else viz.ORANGE for m in g["margin"]], width=0.6)
    for i, m in enumerate(g["margin"]):
        ax.text(i, m + (1.2 if m >= 0 else -1.2), f"{m:.1f}%", ha="center", va="bottom" if m >= 0 else "top", fontsize=9)
    ax.axhline(0, color=viz.INK_2, lw=0.8)
    ax.set_ylim(g["margin"].min() - 8, g["margin"].max() + 8)
    ax.set_xlabel("Discount band")
    ax.set_ylabel("Profit margin (%)")
    neg = [str(b) for b, m in g["margin"].items() if m < 0]
    ax.set_title(f"Profit margin by discount band (negative from the {neg[0]} band)" if neg else "Profit margin by discount band")
    ax.grid(axis="x", visible=False)
    return viz.save(fig, out, "06_discount_vs_margin")


def discount_category_heatmap(c, out: Path) -> Path:
    bands = pd.cut(c["discount"], [-0.01, 0, 0.10, 0.20, 0.30, 1.0], labels=["None", "1-10%", "11-20%", "21-30%", ">30%"])
    piv = c.groupby([c["subcategory"], bands], observed=True).apply(
        lambda g: 100 * g["profit"].sum() / g["sales"].sum(), include_groups=False).unstack()
    piv = piv.loc[piv.mean(axis=1).sort_values().index]
    lim = 60
    fig, ax = plt.subplots(figsize=(8, 7))
    im = ax.imshow(piv.clip(-lim, lim), cmap=viz.DIV, vmin=-lim, vmax=lim, aspect="auto")
    ax.set_xticks(range(piv.shape[1]), piv.columns)
    ax.set_yticks(range(piv.shape[0]), piv.index)
    ax.grid(False)
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            v = piv.iloc[i, j]
            if pd.notna(v):
                ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=8, color=viz.INK)
    fig.colorbar(im, ax=ax, label="Profit margin (%), clipped at ±60", shrink=0.7)
    ax.set_title("Profit margin by sub-category and discount band")
    return viz.save(fig, out, "07_discount_subcategory_heatmap")


def seasonality(c, out: Path) -> Path:
    idx = seasonal_indices(monthly_revenue(c))
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    colors = [viz.ORANGE if i in (10, 11) else viz.BLUE for i in range(1, 13)]
    ax.bar(MONTHS, idx.to_numpy(), color=colors, width=0.65)
    ax.axhline(1, color=viz.INK_2, lw=0.8)
    for i, v in enumerate(idx.to_numpy()):
        ax.text(i, v + 0.02, f"{v:.2f}", ha="center", fontsize=8.5, color=viz.INK_2)
    ax.set_ylabel("Seasonal index (1.00 = average month)")
    ax.set_title(f"Seasonality, growth-adjusted: October {100 * (idx[10] - 1):+.0f}% and November {100 * (idx[11] - 1):+.0f}% vs an average month")
    ax.grid(axis="x", visible=False)
    return viz.save(fig, out, "08_seasonality_index")


def top_bottom_products(c, out: Path) -> Path:
    g = c.groupby("product_name").agg(rev=("sales", "sum"), prof=("profit", "sum"))
    top = g.sort_values("rev", ascending=False).head(10).iloc[::-1]
    bottom = g.sort_values("prof").head(10).iloc[::-1]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].barh(top.index, top["rev"], color=viz.BLUE, height=0.65)
    axes[0].xaxis.set_major_formatter(viz.rupee_formatter("L"))
    axes[0].set_title("Top 10 products by revenue")
    axes[1].barh(bottom.index, bottom["prof"], color=[viz.ORANGE if p < 0 else viz.BLUE for p in bottom["prof"]], height=0.65)
    axes[1].xaxis.set_major_formatter(viz.rupee_formatter("L"))
    axes[1].axvline(0, color=viz.INK_2, lw=0.8)
    axes[1].set_title("10 least profitable products (profit)")
    for ax in axes:
        ax.grid(axis="y", visible=False)
    fig.tight_layout()
    return viz.save(fig, out, "09_top_bottom_products")


def purchase_frequency(c, out: Path) -> Path:
    n = c.groupby("customer_key")["order_id"].nunique()
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    ax.hist(n, bins=np.arange(0.5, min(n.max(), 40) + 1.5, 1), color=viz.BLUE, edgecolor=viz.SURFACE)
    ax.set_xlabel("Completed orders per customer")
    ax.set_ylabel("Customers")
    ax.set_title(f"Purchase frequency: median {n.median():.0f} orders, but a long tail of heavy buyers (max {n.max()})")
    return viz.save(fig, out, "10_purchase_frequency")


def rfm_segments(c, out: Path) -> Path:
    s = summarize_segments(compute_rfm(c)).set_index("segment").reindex(SEGMENT_ORDER)
    fig, ax = plt.subplots(figsize=(9, 4.8))
    x = np.arange(len(s))
    ax.bar(x - 0.2, s["pct_customers"], 0.38, color=viz.BLUE, label="% of customers")
    ax.bar(x + 0.2, s["pct_revenue"], 0.38, color=viz.ORANGE, label="% of revenue")
    ax.set_xticks(x, [t.replace(" ", "\n", 1) for t in s.index])
    for xi, a, b in zip(x, s["pct_customers"], s["pct_revenue"]):
        ax.text(xi - 0.2, a + 0.8, f"{a:.0f}%", ha="center", fontsize=8.5)
        ax.text(xi + 0.2, b + 0.8, f"{b:.0f}%", ha="center", fontsize=8.5)
    ax.set_ylabel("Share (%)")
    ch = s.loc["Champions"]
    ax.set_title(f"RFM segments: Champions are {ch['pct_customers']:.0f}% of customers but {ch['pct_revenue']:.0f}% of revenue")
    ax.legend()
    ax.grid(axis="x", visible=False)
    return viz.save(fig, out, "11_rfm_segments")


def cohort_heatmap(c, out: Path) -> Path:
    first = c.groupby("customer_key")["order_date"].min().dt.to_period("Q")
    act = c.assign(q=c["order_date"].dt.to_period("Q"), cohort=c["customer_key"].map(first))[["customer_key", "q", "cohort"]].drop_duplicates()
    act["k"] = (act["q"] - act["cohort"]).apply(lambda d: d.n)
    size = first.value_counts()
    piv = act.groupby(["cohort", "k"]).size().unstack()
    piv = piv.div(size.reindex(piv.index), axis=0) * 100
    piv = piv[size.reindex(piv.index) >= 30]               # drop tiny cohorts
    fig, ax = plt.subplots(figsize=(11, 6))
    im = ax.imshow(piv, cmap=viz.SEQ, vmin=0, vmax=100, aspect="auto")
    ax.set_xticks(range(piv.shape[1]), piv.columns)
    ax.set_yticks(range(piv.shape[0]), [str(i) for i in piv.index])
    ax.grid(False)
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            if pd.notna(piv.iloc[i, j]):
                ax.text(j, i, f"{piv.iloc[i, j]:.0f}", ha="center", va="center", fontsize=7,
                        color="white" if piv.iloc[i, j] > 60 else viz.INK)
    ax.set_xlabel("Quarters since first purchase")
    ax.set_ylabel("Acquisition cohort")
    fig.colorbar(im, ax=ax, label="Customers still buying (%)", shrink=0.8)
    ax.set_title("Cohort retention: share of each cohort active in later quarters")
    return viz.save(fig, out, "12_cohort_retention")


def pareto_customers(c, out: Path) -> Path:
    s = c.groupby("customer_key")["sales"].sum().sort_values(ascending=False)
    cum = s.cumsum() / s.sum() * 100
    x = np.arange(1, len(s) + 1) / len(s) * 100
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    ax.plot(x, cum, color=viz.BLUE)
    ax.plot([0, 100], [0, 100], color=viz.GREY, lw=1, ls="--", label="Perfect equality")
    at20 = cum.iloc[int(0.2 * len(s)) - 1]
    ax.scatter([20], [at20], color=viz.ORANGE, zorder=3, s=40, label=f"Top 20% = {at20:.0f}% of revenue")
    ax.set_xlabel("Customers ranked by revenue (cumulative %)")
    ax.set_ylabel("Cumulative revenue (%)")
    ax.set_title("Revenue concentration (Pareto curve)")
    ax.legend(loc="lower right")
    return viz.save(fig, out, "13_customer_pareto")


def forecast_chart(history: pd.Series, result: dict, out: Path) -> Path:
    fc = result["forecast"]
    fig, ax = plt.subplots(figsize=(10.5, 4.8))
    ax.plot(history.index, history, color=viz.BLUE, label="Actual revenue")
    ax.plot(fc["month"], fc["forecast"], color=viz.ORANGE, marker="o", ms=5, label=f"Forecast ({result['best_model']})")
    ax.fill_between(fc["month"], fc["lower"], fc["upper"], color=viz.ORANGE, alpha=0.18,
                    label=f"{int(result['interval_level'] * 100)}% prediction band")
    ax.plot(fc["month"], fc["baseline_seasonal_naive"], color=viz.GREY, ls="--", lw=1.5, label="Baseline: same month last year")
    ax.yaxis.set_major_formatter(viz.rupee_formatter("L"))
    ax.set_title("Monthly revenue forecast with prediction band (uncertainty is wide)")
    ax.legend(loc="upper left")
    return viz.save(fig, out, "14_sales_forecast")


def backtest_chart(result: dict, out: Path) -> Path:
    s = result["scores"]["MAPE_%"].sort_values()
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.barh(s.index[::-1], s.to_numpy()[::-1], color=[viz.GREY if m == "seasonal_naive" else viz.BLUE for m in s.index[::-1]], height=0.6)
    for y, v in enumerate(s.to_numpy()[::-1]):
        ax.text(v + 0.4, y, f"{v:.1f}%", va="center", fontsize=9)
    ax.set_xlabel("Backtest MAPE (%) - lower is better")
    ax.set_title("Forecast model comparison (grey = baseline)")
    ax.grid(axis="y", visible=False)
    return viz.save(fig, out, "15_model_comparison")


def generate_all(all_lines: pd.DataFrame, out: Path, forecast_result: dict | None = None) -> list[Path]:
    """Generate every chart; returns the list of saved paths."""
    c = completed(all_lines)
    paths = [f(c, out) for f in (revenue_profit_trend, yearly_summary, order_value_distribution,
                                  subcategory_performance, regional_trend, discount_vs_margin,
                                  discount_category_heatmap, seasonality, top_bottom_products,
                                  purchase_frequency, rfm_segments, cohort_heatmap, pareto_customers)]
    if forecast_result is not None:
        paths.append(forecast_chart(monthly_revenue(all_lines), forecast_result, out))
        paths.append(backtest_chart(forecast_result, out))
    return paths
