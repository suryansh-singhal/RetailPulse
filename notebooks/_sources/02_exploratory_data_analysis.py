# %% [markdown]
# # 02 - Exploratory Data Analysis
# Each section asks a business question, shows the evidence, and interprets it. All numbers are computed from the data
# (Indian omnichannel retailer, synthetic, Jan 2022 - Oct 2026). Revenue = **Completed** orders only.

# %%
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from src.analytics.data_access import load_sales_flat, completed
from src.analytics import kpis

sns.set_theme(style="whitegrid", context="notebook")
plt.rcParams["figure.dpi"] = 100
lakh = lambda x, _=None: f"₹{x/1e5:,.0f}L"
df = load_sales_flat("csv")
c = completed(df)
pd.Series(kpis.kpi_summary(c)).round(1).to_frame("value")

# %% [markdown]
# ## 1. Revenue and profit distribution
# *How big is a typical order line, and how skewed are the values?*

# %%
fig, ax = plt.subplots(1, 2, figsize=(12, 4))
sns.histplot(np.log10(c["sales"]), bins=40, ax=ax[0], color="#2a6f97")
ax[0].set_xlabel("log10(line sales, ₹)"); ax[0].set_title("Line sales (log scale)")
sns.histplot(c["profit"].clip(-20000, 40000), bins=60, ax=ax[1], color="#52b788")
ax[1].axvline(0, color="red", lw=1); ax[1].set_title("Line profit (clipped at -20k / 40k)")
plt.tight_layout()
c[["sales", "profit"]].describe().round(0)

# %% [markdown]
# **Interpretation.** Order values are heavily right-skewed: many cheap supplies lines and a few very large machine/copier lines.
# That is why we report medians alongside means and flag outliers instead of letting a handful of bulk orders drive averages.
# The profit histogram has a visible mass **left of zero** - loss-making lines are common, which we explain in section 6.

# %% [markdown]
# ## 2. Sales trend over time

# %%
m = c.groupby("year_month")[["sales", "profit"]].sum()
m.index = pd.to_datetime(m.index)
fig, ax = plt.subplots(figsize=(12, 4))
ax.plot(m.index, m["sales"], label="Revenue", color="#2a6f97", lw=2)
ax.plot(m.index, m["profit"], label="Profit", color="#52b788", lw=2)
ax.plot(m.index, m["sales"].rolling(12).mean(), "--", color="grey", label="12-mo average revenue")
ax.yaxis.set_major_formatter(lakh); ax.legend(); ax.set_title("Monthly revenue and profit")
plt.tight_layout()
yearly = c.groupby("year").agg(revenue=("sales", "sum"), profit=("profit", "sum"), months=("month", "nunique"))
yearly["margin_%"] = (yearly["profit"] / yearly["revenue"] * 100).round(1)
yearly["revenue_growth_%"] = (yearly["revenue"].pct_change() * 100).round(1)
yearly

# %% [markdown]
# **Interpretation.** Revenue climbs year over year with a strong repeating annual wave. 2026 is a partial year (10 months),
# so compare full years only. Profit grows **more slowly than revenue**, so margin does not improve with scale -
# the first hint that growth is partly bought with discounts and rising costs.

# %% [markdown]
# ## 3. Seasonality

# %%
full = c[c["year"].isin(c.groupby("year")["month"].nunique().loc[lambda s: s == 12].index)]
idx = full.groupby(["year", "month"])["sales"].sum().groupby("month").mean()
idx = idx / idx.mean()
fig, ax = plt.subplots(figsize=(9, 3.5))
ax.bar(idx.index, idx.values, color=["#e76f51" if v > 1.2 else "#2a6f97" for v in idx.values])
ax.axhline(1, color="black", lw=1); ax.set_xticks(range(1, 13)); ax.set_ylabel("Seasonal index (1 = average month)")
ax.set_title("Average monthly seasonality (complete years)")
idx.round(2).to_frame("seasonal_index").T

# %% [markdown]
# **Interpretation.** October and November (festive season) sit well above an average month; February and the mid-year months are the troughs.
# Inventory, staffing and promotions should follow this curve - and any forecast must model it (see notebook 04).

# %% [markdown]
# ## 4. Category and sub-category performance

# %%
sub = c.groupby(["category", "subcategory"]).agg(revenue=("sales", "sum"), profit=("profit", "sum"), units=("quantity", "sum"))
sub["margin_%"] = sub["profit"] / sub["revenue"] * 100
sub = sub.sort_values("revenue", ascending=False)
fig, ax = plt.subplots(figsize=(10, 6))
colors = ["#e76f51" if v < 5 else "#2a6f97" for v in sub["margin_%"]]
ax.barh([f"{s}" for _, s in sub.index][::-1], sub["revenue"][::-1], color=colors[::-1])
ax.xaxis.set_major_formatter(lakh); ax.set_title("Revenue by sub-category (red = margin below 5%)")
plt.tight_layout()
sub.round(1).head(10)

# %% [markdown]
# **Interpretation.** Technology and Furniture sub-categories such as Phones, Machines, Tables and Bookcases bring large revenue at razor-thin or negative margin,
# while small Office Supplies lines (labels, envelopes, fasteners, binders) earn high margins on low revenue.
# Revenue rank and profit rank tell different stories - managing on revenue alone would push the business toward its least profitable lines.

# %% [markdown]
# ## 5. Regional performance

# %%
reg = c.groupby(["year", "region"])["sales"].sum().unstack()
reg_pct = reg.div(reg.sum(axis=1), axis=0) * 100
fig, ax = plt.subplots(figsize=(9, 4))
reg_pct.plot(kind="bar", stacked=True, ax=ax, colormap="viridis")
ax.set_ylabel("% of revenue"); ax.set_title("Regional revenue mix by year"); ax.legend(bbox_to_anchor=(1, 1))
plt.tight_layout()
reg_pct.round(1)

# %% [markdown]
# **Interpretation.** The East's share shrinks steadily while the West's grows - this is a change in *mix*, not just noise.
# A region that is slowing while the rest of the business expands deserves a dedicated diagnosis (pricing, coverage, competition).

# %% [markdown]
# ## 6. Discount vs profitability

# %%
bands = kpis.discount_band_table(c)
fig, ax = plt.subplots(1, 2, figsize=(12, 4))
sns.barplot(data=bands, x="discount_band", y="margin_pct", ax=ax[0], color="#2a6f97")
ax[0].axhline(0, color="red"); ax[0].set_title("Profit margin by discount band"); ax[0].set_ylabel("margin %")
sns.barplot(data=bands, x="discount_band", y="lines", ax=ax[1], color="#adb5bd"); ax[1].set_title("Number of lines")
plt.tight_layout()
bands.round(1)

# %% [markdown]
# **Interpretation.** Margin falls steadily as the discount deepens and turns **negative above ~20%** - we sell at a loss.
# Roughly a fifth of lines sit in the deep-discount bands. This is the single largest controllable profit leak in the dataset
# (quantified in `docs/business_insights.md`).

# %%
heat = c.assign(deep=c["discount"] > 0.2).groupby("subcategory").apply(
    lambda g: pd.Series({"deep_discount_share_%": g["deep"].mean() * 100, "margin_%": g["profit"].sum() / g["sales"].sum() * 100}),
    include_groups=False).sort_values("margin_%")
heat.round(1).head(8)

# %% [markdown]
# ## 7. Top and bottom products

# %%
prod = c.groupby("product_name").agg(revenue=("sales", "sum"), profit=("profit", "sum"))
pd.concat([prod.nlargest(5, "profit").assign(group="Top 5 by profit"),
           prod.nsmallest(5, "profit").assign(group="Bottom 5 by profit")]).round(0)

# %% [markdown]
# **Interpretation.** The bottom products by profit are *loss-making despite meaningful revenue* - candidates for repricing or discount caps, not delisting.

# %% [markdown]
# ## 8. Customer purchase frequency and concentration

# %%
cust = c.groupby("customer_key").agg(orders=("order_id", "nunique"), revenue=("sales", "sum")).sort_values("revenue", ascending=False)
cust["cum_share_%"] = cust["revenue"].cumsum() / cust["revenue"].sum() * 100
fig, ax = plt.subplots(1, 2, figsize=(12, 4))
sns.histplot(cust["orders"].clip(upper=40), bins=40, ax=ax[0], color="#2a6f97"); ax[0].set_title("Orders per customer (clipped at 40)")
ax[1].plot(np.arange(1, len(cust) + 1) / len(cust) * 100, cust["cum_share_%"], color="#e76f51")
ax[1].set_xlabel("% of customers (best first)"); ax[1].set_ylabel("cumulative % of revenue"); ax[1].set_title("Customer concentration (Pareto)")
plt.tight_layout()
top20 = cust["cum_share_%"].iloc[int(len(cust) * 0.2) - 1]
print(f"Median orders per customer: {cust['orders'].median():.0f}; mean: {cust['orders'].mean():.1f}")
print(f"Top 20% of customers generate {top20:.0f}% of revenue")

# %% [markdown]
# **Interpretation.** Purchase frequency is uneven: the median customer has a handful of orders while a small group buys dozens of times.
# The top 20% of customers generate roughly two-thirds of revenue - a real concentration (milder than a strict 80/20), so protecting the top tier
# matters more than acquiring one more occasional buyer.

# %% [markdown]
# ## 9. Returns and cancellations

# %%
status = df.groupby("order_status").agg(lines=("sales_key", "count"), value=("sales", "sum"))
status["share_of_lines_%"] = status["lines"] / status["lines"].sum() * 100
status.round(1)

# %% [markdown]
# **Summary of EDA findings:** (1) strong seasonality, (2) growth with flat margin, (3) discount >20% destroys profit,
# (4) revenue rank != profit rank by sub-category, (5) East declining / West growing, (6) concentrated, heterogeneous customer base.
# Notebook 03 turns finding 6 into actionable customer segments.
