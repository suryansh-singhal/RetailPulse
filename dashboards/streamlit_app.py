"""RetailPulse - Streamlit analytics dashboard (supplementary to the Power BI report).

Run from the project root:   streamlit run dashboards/streamlit_app.py

Data comes from PostgreSQL (view vw_sales) when DB_* variables are set and the
server is reachable; otherwise it falls back to data/processed/sales_flat.csv.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from src.analytics import kpis  # noqa: E402
from src.analytics.data_access import completed, load_sales_flat, monthly_revenue  # noqa: E402
from src.analytics.rfm import SEGMENT_ORDER, SEGMENT_PLAYBOOK, compute_rfm, summarize_segments  # noqa: E402
from src.config import load_config  # noqa: E402
from src.forecasting.evaluate import make_forecast  # noqa: E402

PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]

st.set_page_config(page_title="RetailPulse", page_icon="📈", layout="wide")


@st.cache_data(show_spinner="Loading data...")
def get_data() -> tuple[pd.DataFrame, str]:
    try:
        from src.database.connection import Database
        source = "PostgreSQL (vw_sales)" if Database().is_available() else "CSV fallback (data/processed)"
    except Exception:  # noqa: BLE001 - missing credentials etc.
        source = "CSV fallback (data/processed)"
    return load_sales_flat("auto"), source


@st.cache_data(show_spinner="Fitting forecasting models...")
def get_forecast(series: pd.Series) -> dict:
    f = load_config()["forecasting"]
    return make_forecast(series, f["horizon_months"], f["min_train_months"], f["confidence_level"])


def style(fig, height: int = 380):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=40, b=10), legend_title_text="",
                      colorway=PALETTE, plot_bgcolor="rgba(0,0,0,0)")
    return fig


def inr_short(x: float) -> str:
    """Compact rupee format for narrow KPI cards (Cr = crore, L = lakh)."""
    ax, sign = abs(x), "-" if x < 0 else ""
    if ax >= 1e7:
        return f"{sign}₹{ax / 1e7:.2f} Cr"
    if ax >= 1e5:
        return f"{sign}₹{ax / 1e5:.1f} L"
    return f"{sign}₹{ax:,.0f}"


def kpi_row(cur: dict, prev: dict | None) -> None:
    # Smaller metric font so values such as "₹14.78 Cr" are not cut off in narrow cards.
    st.markdown("<style>[data-testid='stMetricValue']{font-size:1.7rem}</style>", unsafe_allow_html=True)
    cols = st.columns(6)
    items = [("Revenue", inr_short(cur["revenue"]), "revenue"), ("Profit", inr_short(cur["profit"]), "profit"),
             ("Profit margin", f"{cur['margin_pct']:.1f}%", "margin_pct"), ("Orders", f"{cur['orders']:,}", "orders"),
             ("Customers", f"{cur['customers']:,}", "customers"), ("Avg order value", inr_short(cur["aov"]), "aov")]
    for col, (label, value, key) in zip(cols, items):
        delta = None
        if prev:
            if key == "margin_pct":
                delta = f"{cur[key] - prev[key]:+.1f} pp"
            else:
                ch = kpis.pct_change(cur[key], prev[key])
                delta = None if ch is None else f"{ch:+.1f}%"
        col.metric(label, value, delta)


def main() -> None:
    st.title("RetailPulse - Retail Sales & Business Intelligence")
    all_lines, source = get_data()
    c_all = completed(all_lines)

    # ---------------- sidebar filters ----------------
    st.sidebar.header("Filters")
    st.sidebar.caption(f"Data source: {source}")
    min_d, max_d = c_all["order_date"].min().date(), c_all["order_date"].max().date()
    date_range = st.sidebar.date_input("Order date range", value=(min_d, max_d), min_value=min_d, max_value=max_d)
    start, end = (date_range if isinstance(date_range, (tuple, list)) and len(date_range) == 2 else (min_d, max_d))
    regions = st.sidebar.multiselect("Region", sorted(c_all["region"].unique()), default=sorted(c_all["region"].unique()))
    categories = st.sidebar.multiselect("Category", sorted(c_all["category"].unique()), default=sorted(c_all["category"].unique()))

    c = kpis.apply_filters(c_all, start, end, regions, categories)
    if c.empty:
        st.warning("No data for the selected filters.")
        return
    prev = kpis.previous_period(c_all, start, end, regions, categories)
    kpi_row(kpis.kpi_summary(c), kpis.kpi_summary(prev) if len(prev) else None)
    st.caption("Deltas compare with the equal-length period immediately before the selected range. Completed orders only.")

    tabs = st.tabs(["Overview", "Products", "Regions", "Customers (RFM)", "Forecast", "Data explorer"])

    # ---------------- Overview ----------------
    with tabs[0]:
        trend = kpis.monthly_trend(c)
        fig = go.Figure()
        fig.add_scatter(x=trend["month"], y=trend["revenue"], name="Revenue", line=dict(color=PALETTE[0]))
        fig.add_scatter(x=trend["month"], y=trend["profit"], name="Profit", line=dict(color=PALETTE[1]))
        fig.add_scatter(x=trend["month"], y=trend["revenue_ma3"], name="Revenue (3-mo avg)", line=dict(color="#8a8985", dash="dash"))
        fig.update_layout(title="Monthly revenue and profit")
        st.plotly_chart(style(fig), use_container_width=True)
        a, b = st.columns(2)
        a.plotly_chart(style(px.bar(trend, x="month", y="mom_growth_pct", title="Month-over-month revenue growth (%)")), use_container_width=True)
        yr = kpis.breakdown(c.assign(year=c["order_date"].dt.year), "year")
        b.plotly_chart(style(px.bar(yr, x="year", y=["revenue", "profit"], barmode="group", title="Revenue and profit by year")), use_container_width=True)

    # ---------------- Products ----------------
    with tabs[1]:
        sub = kpis.breakdown(c, ["category", "subcategory"])
        a, b = st.columns(2)
        a.plotly_chart(style(px.treemap(sub, path=["category", "subcategory"], values="revenue", title="Revenue by category and sub-category")), use_container_width=True)
        sub["margin_color"] = sub["margin_pct"].map(lambda m: "Below 5% margin" if m < 5 else "5% margin or higher")
        b.plotly_chart(style(px.bar(sub.sort_values("margin_pct"), x="margin_pct", y="subcategory", orientation="h", color="margin_color",
                                    color_discrete_map={"Below 5% margin": PALETTE[1], "5% margin or higher": PALETTE[0]},
                                    title="Profit margin by sub-category")), use_container_width=True)
        prod = kpis.breakdown(c, ["product_name", "category"])
        a, b = st.columns(2)
        a.subheader("Top 10 products by revenue")
        a.dataframe(prod.head(10)[["product_name", "category", "revenue", "profit", "margin_pct", "units"]], hide_index=True)
        b.subheader("10 least profitable products")
        b.dataframe(prod.sort_values("profit").head(10)[["product_name", "category", "revenue", "profit", "margin_pct", "units"]], hide_index=True)
        disc = kpis.discount_band_table(c)
        st.plotly_chart(style(px.bar(disc, x="discount_band", y="margin_pct", title="Profit margin by discount band (%)")), use_container_width=True)

    # ---------------- Regions ----------------
    with tabs[2]:
        reg = kpis.breakdown(c, "region")
        a, b = st.columns(2)
        a.plotly_chart(style(px.bar(reg, x="region", y=["revenue", "profit"], barmode="group", title="Revenue and profit by region")), use_container_width=True)
        ry = kpis.breakdown(c.assign(year=c["order_date"].dt.year), ["year", "region"]).sort_values(["region", "year"])
        b.plotly_chart(style(px.line(ry, x="year", y="revenue", color="region", markers=True, title="Revenue by region and year (last year may be partial)")), use_container_width=True)
        st.subheader("State and city performance")
        st.dataframe(kpis.breakdown(c, ["region", "state", "city"]), hide_index=True)

    # ---------------- Customers ----------------
    with tabs[3]:
        rfm = compute_rfm(c)
        seg = summarize_segments(rfm).set_index("segment").reindex(SEGMENT_ORDER).dropna(how="all").reset_index()
        a, b = st.columns(2)
        a.plotly_chart(style(px.bar(seg, x="segment", y=["pct_customers", "pct_revenue"], barmode="group", title="Share of customers vs share of revenue (%)")), use_container_width=True)
        b.dataframe(seg[["segment", "customers", "pct_customers", "pct_revenue", "avg_recency_days", "avg_orders"]].round(1), hide_index=True)
        chosen = st.selectbox("Segment playbook", SEGMENT_ORDER)
        st.info(f"**{chosen}** - {SEGMENT_PLAYBOOK[chosen][0]}  \n**Action:** {SEGMENT_PLAYBOOK[chosen][1]}")
        names = c.drop_duplicates("customer_key").set_index("customer_key")["customer_name"]
        top = rfm.assign(customer=rfm["customer_key"].map(names)).sort_values("monetary", ascending=False).head(15)
        st.subheader("Top customers by revenue")
        st.dataframe(top[["customer", "segment", "frequency", "monetary", "recency_days"]].round(0), hide_index=True)
        st.caption("RFM is recomputed on the filtered data, with scores relative to the filtered customer base.")

    # ---------------- Forecast ----------------
    with tabs[4]:
        hist = monthly_revenue(all_lines)
        result = get_forecast(hist)
        fc = result["forecast"]
        fig = go.Figure()
        fig.add_scatter(x=hist.index, y=hist.values, name="Actual", line=dict(color=PALETTE[0]))
        fig.add_scatter(x=fc["month"], y=fc["upper"], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
        fig.add_scatter(x=fc["month"], y=fc["lower"], mode="lines", fill="tonexty", fillcolor="rgba(235,104,52,0.18)", line=dict(width=0), name="80% band")
        fig.add_scatter(x=fc["month"], y=fc["forecast"], name=f"Forecast ({result['best_model']})", mode="lines+markers", line=dict(color=PALETTE[1]))
        fig.add_scatter(x=fc["month"], y=fc["baseline_seasonal_naive"], name="Baseline", mode="lines", line=dict(color="#8a8985", dash="dash"))
        fig.update_layout(title="Monthly revenue forecast (whole business - sidebar filters do not apply)")
        st.plotly_chart(style(fig, 420), use_container_width=True)
        st.subheader("Backtest accuracy (rolling origin, lower is better)")
        st.dataframe(result["scores"].round(2))
        st.warning("Forecasts carry wide uncertainty: ~5 years of history, volatile big-ticket orders, no promotion or price drivers.")

    # ---------------- Data explorer ----------------
    with tabs[5]:
        cols = st.multiselect("Columns", list(c.columns), default=["order_id", "order_date", "customer_name", "product_name", "category", "region", "quantity", "discount", "sales", "profit"])
        search = st.text_input("Search product or customer name")
        view = c[cols] if cols else c
        if search:
            m = c["product_name"].str.contains(search, case=False) | c["customer_name"].str.contains(search, case=False)
            view = view[m]
        st.write(f"{len(view):,} rows")
        st.dataframe(view.head(1000), hide_index=True)
        st.download_button("Download filtered data (CSV)", view.to_csv(index=False).encode("utf-8"), "retailpulse_filtered.csv", "text/csv")


main()
