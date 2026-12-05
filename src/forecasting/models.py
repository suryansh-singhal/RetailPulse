"""Time-series forecasting models for monthly revenue.

All models share one signature: ``fn(train: pd.Series, horizon: int) -> np.ndarray``
where ``train`` is a monthly series (month-start index). Keeping them plain
functions makes the rolling-origin backtest trivial.

Models
------
* ``seasonal_naive``  - baseline: each month equals the same month last year.
* ``naive_last``      - baseline: repeat the last observed month.
* ``holt_winters``    - additive Holt-Winters with damped trend, fitted on log(revenue)
                        (so seasonality is effectively multiplicative). Written from
                        scratch with scipy; no statsmodels dependency.
* ``log_linear_reg``  - scikit-learn linear regression of log(revenue) on a time index
                        and month-of-year dummies (trend + seasonality).
* ``seasonal_level``  - classical decomposition: recent deseasonalised level x month index.
* ``ensemble``        - simple average of Holt-Winters and seasonal_level.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.linear_model import Ridge

SEASON = 12


def seasonal_naive(train: pd.Series, horizon: int) -> np.ndarray:
    if len(train) < SEASON:
        raise ValueError("seasonal_naive needs at least 12 months of history")
    last_year = train.to_numpy()[-SEASON:]
    return np.array([last_year[i % SEASON] for i in range(horizon)], dtype=float)


def naive_last(train: pd.Series, horizon: int) -> np.ndarray:
    return np.repeat(float(train.iloc[-1]), horizon)


# --------------------------------------------------------------------------- #
# Damped additive Holt-Winters
# --------------------------------------------------------------------------- #
def _hw_filter(y: np.ndarray, params: np.ndarray, m: int = SEASON):
    """Run the Holt-Winters recursions; return SSE of 1-step errors and final state."""
    alpha, beta, gamma, phi = params
    level = y[:m].mean()
    trend = (y[m:2 * m].mean() - y[:m].mean()) / m
    season = list(y[:m] - level)
    sse = 0.0
    for t in range(m, len(y)):
        s_old = season[t - m]
        forecast = level + phi * trend + s_old
        err = y[t] - forecast
        sse += err * err
        new_level = alpha * (y[t] - s_old) + (1 - alpha) * (level + phi * trend)
        trend = beta * (new_level - level) + (1 - beta) * phi * trend
        season.append(gamma * (y[t] - level - phi * trend) + (1 - gamma) * s_old)
        level = new_level
    return sse, level, trend, season


def holt_winters(train: pd.Series, horizon: int) -> np.ndarray:
    """Damped-trend additive Holt-Winters on log(revenue)."""
    if len(train) < 2 * SEASON:
        raise ValueError("holt_winters needs at least 24 months of history")
    y = np.log(np.clip(train.to_numpy(dtype=float), 1.0, None))
    bounds = [(0.01, 0.99), (0.01, 0.5), (0.01, 0.99), (0.8, 1.0)]
    best = None
    for x0 in ([0.3, 0.1, 0.2, 0.95], [0.5, 0.05, 0.4, 0.9], [0.15, 0.02, 0.1, 1.0]):
        res = minimize(lambda p: _hw_filter(y, p)[0], x0, bounds=bounds, method="L-BFGS-B")
        if best is None or res.fun < best.fun:
            best = res
    _, level, trend, season = _hw_filter(y, best.x)
    phi = best.x[3]
    n = len(y)
    out = np.empty(horizon)
    for h in range(1, horizon + 1):
        damp = sum(phi ** i for i in range(1, h + 1))
        out[h - 1] = level + damp * trend + season[n - SEASON + ((h - 1) % SEASON)]
    return np.exp(out)


# --------------------------------------------------------------------------- #
# Log-linear regression (trend + month dummies)
# --------------------------------------------------------------------------- #
def _design(index: pd.DatetimeIndex, t0: int) -> np.ndarray:
    t = np.arange(t0, t0 + len(index)).reshape(-1, 1)
    months = np.eye(12)[index.month - 1][:, 1:]          # drop January (reference)
    return np.hstack([t / 12.0, months])


def log_linear_reg(train: pd.Series, horizon: int) -> np.ndarray:
    if len(train) < SEASON + 6:
        raise ValueError("log_linear_reg needs at least 18 months of history")
    X = _design(train.index, 0)
    y = np.log(np.clip(train.to_numpy(dtype=float), 1.0, None))
    model = Ridge(alpha=1e-3).fit(X, y)
    future_idx = pd.date_range(train.index[-1] + pd.offsets.MonthBegin(1), periods=horizon, freq="MS")
    return np.exp(model.predict(_design(future_idx, len(train))))


# --------------------------------------------------------------------------- #
# Seasonal index x recent level (classical decomposition)
# --------------------------------------------------------------------------- #
def seasonal_indices(train: pd.Series) -> pd.Series:
    """Month-of-year seasonal indices from ratio-to-centred-moving-average (mean = 1)."""
    ma12 = train.rolling(12).mean()
    centred = (ma12.shift(-5) + ma12.shift(-6)) / 2          # 2x12 centred moving average
    ratio = (train / centred).dropna()
    idx = ratio.groupby(ratio.index.month).median().reindex(range(1, 13))
    idx = idx.fillna(1.0)
    return idx / idx.mean()


def seasonal_level(train: pd.Series, horizon: int, recent_months: int = 6) -> np.ndarray:
    """Forecast = recent deseasonalised level x seasonal index (no trend extrapolation).

    Deliberately conservative: it assumes growth from the last few months stops, which
    suits a business whose growth is flattening.
    """
    if len(train) < 24:
        raise ValueError("seasonal_level needs at least 24 months of history")
    idx = seasonal_indices(train)
    deseason = train / idx.reindex(train.index.month).to_numpy()
    level = deseason.iloc[-recent_months:].mean()
    future = pd.date_range(train.index[-1] + pd.offsets.MonthBegin(1), periods=horizon, freq="MS")
    return level * idx.reindex(future.month).to_numpy()


def ensemble(train: pd.Series, horizon: int) -> np.ndarray:
    """Average of damped Holt-Winters and the seasonal-level model."""
    return (holt_winters(train, horizon) + seasonal_level(train, horizon)) / 2


MODELS = {
    "seasonal_naive": seasonal_naive,
    "naive_last": naive_last,
    "holt_winters": holt_winters,
    "log_linear_reg": log_linear_reg,
    "seasonal_level": seasonal_level,
    "ensemble": ensemble,
}
BASELINE = "seasonal_naive"
