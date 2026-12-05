# %% [markdown]
# # 04 - Sales forecasting
# **Question:** what will monthly revenue be over the next 6 months, and how much should we trust it?
# **Method:** several candidate models are compared with a *rolling-origin backtest* (train on months 1..t, predict the next h months, roll forward)
# and judged against a **seasonal-naive baseline** ("same month last year"). Only then is the winner used for the real forecast.

# %%
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from src.analytics.data_access import load_sales_flat, monthly_revenue
from src.config import load_config
from src.forecasting import models
from src.forecasting.evaluate import make_forecast, mae, rmse, mape

sns.set_theme(style="whitegrid")
cfg = load_config()["forecasting"]
series = monthly_revenue(load_sales_flat("csv"))
print(f"{len(series)} months: {series.index[0]:%b %Y} to {series.index[-1]:%b %Y}")
series.tail(6).round(0).to_frame("revenue")

# %% [markdown]
# ## 1. Candidate models
# * **seasonal_naive** (baseline) - repeat the same month of last year.
# * **naive_last** - repeat the last observed value.
# * **holt_winters** - exponential smoothing with trend and seasonality, implemented from scratch (parameters fitted with SciPy).
# * **log_linear_reg** - scikit-learn regression on a time trend plus month dummies, on log revenue.
# * **seasonal_level** - seasonal indices from history, scaled to the recent revenue level.
# * **ensemble** - average of the stronger models.

# %%
res = make_forecast(series, cfg["horizon_months"], cfg["min_train_months"], cfg["confidence_level"])
res["scores"].round(1)

# %% [markdown]
# ## 2. How to read the scores
# **MAE** = typical absolute miss (₹); **RMSE** punishes big misses more; **MAPE** = typical % miss (scale-free).
# Each score averages many backtest forecasts, so one lucky month cannot win. The model chosen is the one with the lowest backtest error -
# chosen *before* looking at the future, which avoids picking the model that merely looks good on the final chart.

# %%
print("Selected model:", res["best_model"])
bt = res["backtest"]
print("Backtest forecasts per model:", bt["model"].value_counts().iloc[0] if "model" in bt.columns else len(bt))

# %% [markdown]
# ## 3. The forecast with uncertainty

# %%
fc = res["forecast"].set_index("month")
fig, ax = plt.subplots(figsize=(12, 4.5))
ax.plot(series.index, series.values, color="#2a6f97", lw=2, label="Actual")
ax.plot(fc.index, fc["forecast"], color="#e76f51", lw=2, marker="o", label=f"Forecast ({res['best_model']})")
ax.fill_between(fc.index, fc["lower"], fc["upper"], color="#e76f51", alpha=0.2, label=f"{int(res['interval_level']*100)}% interval")
ax.plot(fc.index, fc["baseline_seasonal_naive"], color="grey", ls="--", label="Baseline (same month LY)")
ax.yaxis.set_major_formatter(lambda x, _: f"₹{x/1e5:,.0f}L"); ax.legend(); ax.set_title("Monthly revenue: history and 6-month forecast")
plt.tight_layout()
(fc[["forecast", "lower", "upper", "baseline_seasonal_naive"]] / 1e5).round(1).rename(columns=lambda c: c + " (₹ lakh)")

# %% [markdown]
# ## 4. Limitations (read before using the numbers)
# * **Short history:** ~58 months gives only ~4 observations per calendar month, so seasonal estimates are noisy.
# * **Intervals are empirical, not guaranteed:** they come from backtest error ratios and will be too narrow if the future is more volatile than the past.
# * **Lumpy revenue:** a few large copier/machine orders can swing a month; single-month forecasts are uncertain even when the average is right.
# * **No drivers:** promotions, price changes, stock-outs and macro conditions are not modelled; the model assumes the recent level persists.
# * **Synthetic data:** the evaluation shows the *method*; a real business would need its own validation.
