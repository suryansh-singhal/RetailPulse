"""Analytical calculation validation: KPIs, RFM, insights and forecasting."""
import numpy as np
import pandas as pd
import pytest

from src.analytics import kpis
from src.analytics.data_access import completed, monthly_revenue
from src.analytics.insights import build_insights, inr
from src.analytics.rfm import SEGMENT_ORDER, compute_rfm, ntile, summarize_segments
from src.forecasting import evaluate as ev
from src.forecasting import models as fm


# ----------------------------- KPIs ----------------------------------------- #
def tiny_sales():
    return pd.DataFrame({
        "order_id": ["O1", "O1", "O2", "O3"], "customer_key": [1, 1, 2, 1],
        "order_date": pd.to_datetime(["2024-01-05", "2024-01-05", "2024-02-10", "2024-03-01"]),
        "sales": [100.0, 50.0, 200.0, 150.0], "profit": [20.0, 10.0, -10.0, 30.0], "quantity": [1, 2, 1, 3],
        "region": ["N", "N", "S", "N"], "category": ["A", "A", "B", "A"],
    })


def test_kpi_summary_hand_calculated():
    k = kpis.kpi_summary(tiny_sales())
    assert k["revenue"] == 500 and k["profit"] == 50 and k["orders"] == 3 and k["customers"] == 2 and k["units"] == 7
    assert k["margin_pct"] == pytest.approx(10.0) and k["aov"] == pytest.approx(500 / 3)


def test_filters_and_previous_period():
    df = tiny_sales()
    assert len(kpis.apply_filters(df, "2024-02-01", "2024-03-31")) == 2
    assert kpis.apply_filters(df, regions=["S"])["order_id"].tolist() == ["O2"]
    prev = kpis.previous_period(df, "2024-02-01", "2024-02-29")        # 29-day window -> 2024-01-03..01-31
    assert prev["order_id"].tolist() == ["O1", "O1"]


def test_monthly_trend_growth_and_running_total():
    t = kpis.monthly_trend(tiny_sales())
    assert t["revenue"].tolist() == [150, 200, 150]
    assert t["mom_growth_pct"].round(2).tolist()[1:] == [33.33, -25.0]
    assert t["running_revenue"].tolist() == [150, 350, 500]


def test_pct_change_handles_zero_base():
    assert kpis.pct_change(110, 100) == pytest.approx(10) and kpis.pct_change(5, 0) is None


# ----------------------------- RFM ------------------------------------------ #
def test_ntile_matches_sql_semantics():
    assert ntile(10, 5).tolist() == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
    assert ntile(7, 5).tolist() == [1, 1, 2, 2, 3, 4, 5]            # first buckets get the extra rows
    assert len(ntile(1897, 5)) == 1897


def test_rfm_scores_and_segments(small_sales_flat):
    c = completed(small_sales_flat)
    rfm = compute_rfm(c)
    assert rfm["customer_key"].is_unique and len(rfm) == c["customer_key"].nunique()
    for col in ("r_score", "f_score", "m_score"):
        assert rfm[col].between(1, 5).all()
        counts = rfm[col].value_counts()
        assert counts.max() - counts.min() <= 1                    # NTILE buckets are near-equal
    assert set(rfm["segment"]) <= set(SEGMENT_ORDER)
    # a customer who bought most recently has the best recency score
    best = rfm.sort_values("recency_days").iloc[0]
    assert best["r_score"] == 5
    assert rfm["monetary"].sum() == pytest.approx(c["sales"].sum(), rel=1e-6)
    summary = summarize_segments(rfm)
    assert summary["customers"].sum() == len(rfm) and summary["pct_revenue"].sum() == pytest.approx(100)


# ----------------------------- Insights ------------------------------------- #
def test_insights_are_data_driven(small_sales_flat):
    insights, k = build_insights(small_sales_flat)
    c = completed(small_sales_flat)
    assert k["revenue"] == pytest.approx(c["sales"].sum())
    assert {i.area for i in insights} >= {"Discount strategy", "Pricing", "Regions", "Customers", "Growth"}
    disc = next(i for i in insights if i.area == "Discount strategy")
    deep = c[c["discount"] > 0.20]
    assert inr(deep["sales"].sum()) in disc.evidence                  # numbers come from the data
    # changing the data changes the narrative
    halved = small_sales_flat.assign(sales=small_sales_flat["sales"] / 2, profit=small_sales_flat["profit"] / 2)
    disc2 = next(i for i in build_insights(halved)[0] if i.area == "Discount strategy")
    assert disc2.evidence != disc.evidence


def test_inr_formatting():
    assert inr(12_345_678) == "₹1.23 crore" and inr(250_000) == "₹2.50 lakh" and inr(-4_500) == "-₹4,500"


# ----------------------------- Forecasting ---------------------------------- #
def synthetic_series(n=60, noise=0.0, seed=1):
    idx = pd.date_range("2021-01-01", periods=n, freq="MS")
    season = 1 + 0.3 * np.sin(2 * np.pi * (idx.month - 1) / 12)
    trend = 1000 * (1 + 0.01 * np.arange(n))
    rng = np.random.default_rng(seed)
    return pd.Series(trend * season * (1 + noise * rng.standard_normal(n)), index=idx)


def test_error_metrics_known_values():
    a, p = [100, 200, 300], [110, 190, 330]
    assert ev.mae(a, p) == pytest.approx(16.6667, abs=1e-3)
    assert ev.rmse(a, p) == pytest.approx(np.sqrt((100 + 100 + 900) / 3))
    assert ev.mape(a, p) == pytest.approx((10 + 5 + 10) / 3)
    assert ev.mape([0, 100], [5, 110]) == pytest.approx(10)          # zero actuals excluded


def test_seasonal_naive_and_input_validation():
    y = synthetic_series(24)
    assert fm.seasonal_naive(y, 3).tolist() == y.iloc[-12:-9].tolist()
    with pytest.raises(ValueError):
        fm.seasonal_naive(y.iloc[:6], 3)
    with pytest.raises(ValueError):
        fm.holt_winters(y.iloc[:20], 3)


@pytest.mark.parametrize("model", ["holt_winters", "log_linear_reg", "seasonal_level", "ensemble"])
def test_models_recover_clean_seasonal_trend(model):
    y = synthetic_series(60)
    pred = fm.MODELS[model](y.iloc[:48], 6)
    assert len(pred) == 6 and np.all(pred > 0)
    assert ev.mape(y.iloc[48:54], pred) < 12                          # clean signal -> low error


def test_backtest_has_no_leakage_and_beats_baseline_on_trending_data():
    y = synthetic_series(60, noise=0.03)
    bt = ev.backtest(y, horizon=3, min_train=30)
    assert (bt["origin"] < bt["date"]).all()                           # forecasts only for the future
    assert bt.groupby(["model", "origin"]).size().eq(3).all()
    scores = ev.score(bt)
    assert scores.loc["log_linear_reg", "MAPE_%"] < scores.loc["seasonal_naive", "MAPE_%"]   # trend-aware model wins
    assert ev.select_best_model(scores) != "seasonal_naive"


def test_make_forecast_on_project_like_data(small_sales_flat):
    y = monthly_revenue(small_sales_flat)
    res = ev.make_forecast(y, horizon=6, min_train=30)
    fc = res["forecast"]
    assert len(fc) == 6 and fc["month"].iloc[0] == y.index[-1] + pd.offsets.MonthBegin(1)
    assert (fc["lower"] <= fc["forecast"]).all() and (fc["forecast"] <= fc["upper"]).all()
    assert {"MAE", "RMSE", "MAPE_%"} <= set(res["scores"].columns)
    best = res["scores"].loc[res["best_model"], "MAPE_%"]
    assert best <= res["scores"].loc[fm.BASELINE, "MAPE_%"]            # never worse than the baseline
