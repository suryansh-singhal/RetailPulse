"""Rolling-origin backtesting, error metrics and the final forecast."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.forecasting.models import BASELINE, MODELS


def mae(actual, pred) -> float:
    a, p = np.asarray(actual, float), np.asarray(pred, float)
    return float(np.mean(np.abs(a - p)))


def rmse(actual, pred) -> float:
    a, p = np.asarray(actual, float), np.asarray(pred, float)
    return float(np.sqrt(np.mean((a - p) ** 2)))


def mape(actual, pred) -> float:
    """Mean absolute percentage error (%); zero actuals are excluded."""
    a, p = np.asarray(actual, float), np.asarray(pred, float)
    mask = a != 0
    return float(np.mean(np.abs((a[mask] - p[mask]) / a[mask])) * 100)


def backtest(series: pd.Series, horizon: int, min_train: int, models: dict | None = None) -> pd.DataFrame:
    """Expanding-window backtest: refit at every origin and forecast ``horizon`` months.

    Returns one row per (model, origin, step) with actual and forecast values.
    """
    models = models or MODELS
    rows = []
    for end in range(min_train, len(series) - horizon + 1):
        train, test = series.iloc[:end], series.iloc[end:end + horizon]
        for name, fn in models.items():
            try:
                pred = fn(train, horizon)
            except ValueError:
                continue
            for step, (date, actual) in enumerate(test.items(), start=1):
                rows.append({"model": name, "origin": train.index[-1], "step": step,
                             "date": date, "actual": float(actual), "forecast": float(pred[step - 1])})
    return pd.DataFrame(rows)


def score(bt: pd.DataFrame) -> pd.DataFrame:
    """MAE / RMSE / MAPE per model plus improvement over the baseline."""
    out = bt.groupby("model").apply(
        lambda g: pd.Series({"MAE": mae(g["actual"], g["forecast"]),
                             "RMSE": rmse(g["actual"], g["forecast"]),
                             "MAPE_%": mape(g["actual"], g["forecast"]),
                             "n_forecasts": len(g)}),
        include_groups=False,
    ).sort_values("MAPE_%")
    if BASELINE in out.index:
        out["MAPE_improvement_vs_baseline_%"] = 100 * (out.loc[BASELINE, "MAPE_%"] - out["MAPE_%"]) / out.loc[BASELINE, "MAPE_%"]
    return out


def interval_factors(bt: pd.DataFrame, model: str, level: float = 0.80) -> pd.DataFrame:
    """Empirical prediction-interval multipliers per forecast step.

    For each step ahead we take the backtest ratio actual / forecast and measure its
    *spread* (lower/upper quantile relative to the median ratio), so the band is centred
    on the point forecast. The median ratio itself (the historical bias, which reflects
    the faster-growth early years) is deliberately not applied. Honest but rough: it
    assumes future errors look like past ones, and each step has only ~20-30 observations.
    """
    g = bt[bt["model"] == model].assign(ratio=lambda d: d["actual"] / d["forecast"])
    lo, hi = (1 - level) / 2, 1 - (1 - level) / 2
    q = g.groupby("step")["ratio"].quantile([lo, 0.5, hi]).unstack()
    return pd.DataFrame({"low": q[lo] / q[0.5], "high": q[hi] / q[0.5]})


def select_best_model(scores: pd.DataFrame) -> str:
    """Lowest backtest MAPE among the non-baseline candidates, if it beats the baseline."""
    candidates = scores.drop(index=[BASELINE, "naive_last"], errors="ignore")
    best = candidates["MAPE_%"].idxmin()
    if BASELINE in scores.index and scores.loc[best, "MAPE_%"] >= scores.loc[BASELINE, "MAPE_%"]:
        return BASELINE
    return best


def make_forecast(series: pd.Series, horizon: int, min_train: int, level: float = 0.80) -> dict:
    """Backtest all models, pick the best, and forecast ``horizon`` months ahead."""
    bt = backtest(series, horizon, min_train)
    scores = score(bt)
    best = select_best_model(scores)
    point = MODELS[best](series, horizon)
    factors = interval_factors(bt, best, level)
    dates = pd.date_range(series.index[-1] + pd.offsets.MonthBegin(1), periods=horizon, freq="MS")
    fc = pd.DataFrame({"month": dates, "forecast": point,
                       "lower": point * factors["low"].to_numpy(),
                       "upper": point * factors["high"].to_numpy(), "model": best})
    baseline_fc = MODELS[BASELINE](series, horizon)
    fc["baseline_seasonal_naive"] = baseline_fc
    return {"forecast": fc, "scores": scores, "backtest": bt, "best_model": best, "interval_level": level}
