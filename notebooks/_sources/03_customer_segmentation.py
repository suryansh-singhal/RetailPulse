# %% [markdown]
# # 03 - Customer segmentation with RFM
# **RFM** scores every customer on **R**ecency (days since last order), **F**requency (number of orders) and **M**onetary value (total spend).
# Scores are 1-5 quintiles (5 = best; for recency, 5 = most recent). Rules then map score pairs to business segments.

# %%
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from src.analytics.data_access import load_sales_flat, completed
from src.analytics.rfm import compute_rfm, summarize_segments

sns.set_theme(style="whitegrid")
c = completed(load_sales_flat("csv"))
rfm = compute_rfm(c)
print(f"Snapshot date = day after last order ({c['order_date'].max().date()}); {len(rfm)} customers scored")
rfm.head()

# %% [markdown]
# ## 1. Distribution of the three signals

# %%
fig, ax = plt.subplots(1, 3, figsize=(14, 3.6))
sns.histplot(rfm["recency_days"], bins=40, ax=ax[0], color="#2a6f97"); ax[0].set_title("Recency (days)")
sns.histplot(rfm["frequency"].clip(upper=40), bins=40, ax=ax[1], color="#52b788"); ax[1].set_title("Frequency (orders, clipped)")
sns.histplot(rfm["monetary"].clip(upper=rfm["monetary"].quantile(0.98)), bins=40, ax=ax[2], color="#e76f51"); ax[2].set_title("Monetary (₹, clipped at p98)")
plt.tight_layout()
rfm[["recency_days", "frequency", "monetary"]].describe().round(0)

# %% [markdown]
# Recency is right-skewed - many recently active customers plus a long tail silent for a year or more (the 75th percentile is already ~1.5 years). Frequency and spend are strongly skewed,
# which is exactly why quintile *ranks* are used: raw values would let a few whales dominate.

# %% [markdown]
# ## 2. Segments and their value

# %%
seg = summarize_segments(rfm)
seg

# %%
fig, ax = plt.subplots(figsize=(9, 4))
seg.set_index("segment")[["pct_customers", "pct_revenue"]].plot(kind="bar", ax=ax, color=["#adb5bd", "#2a6f97"])
ax.set_ylabel("%"); ax.set_title("Share of customers vs share of revenue by segment"); plt.xticks(rotation=25, ha="right")
plt.tight_layout()

# %% [markdown]
# ## 3. Business implications
# | Segment | Meaning | Recommended action |
# |---|---|---|
# | **Champions** | Recent, frequent, high spend | Reward and protect; never over-discount |
# | **Loyal Customers** | Regular, healthy recency | Upsell higher-margin items, loyalty programme |
# | **Potential Loyalists** | Recent, few orders (many new) | Onboarding and second-purchase incentive |
# | **Needs Attention** | Drifting, low frequency | Time-limited, margin-safe reactivation offers |
# | **At Risk** | Once frequent, now silent | **Win-back now** - the most valuable group to save |
# | **Lost Customers** | Low frequency, long inactive | Low-cost reactivation; ask why they left |

# %% [markdown]
# ## 4. The high-value win-back list

# %%
at_risk = rfm[rfm["segment"] == "At Risk"].nlargest(10, "monetary")[["customer_key", "recency_days", "frequency", "monetary"]]
cust_names = c.drop_duplicates("customer_key").set_index("customer_key")[["customer_id", "customer_name", "region"]]
at_risk.merge(cust_names, left_on="customer_key", right_index=True).round(0)

# %% [markdown]
# ## 5. Cohort retention
# Cohort = month of a customer's first completed order. The heatmap shows the % of each cohort still ordering N months later.

# %%
first = c.groupby("customer_key")["order_date"].min().dt.to_period("M").rename("cohort")
x = c.assign(period=c["order_date"].dt.to_period("M")).join(first, on="customer_key")
x["age"] = (x["period"] - x["cohort"]).apply(lambda p: p.n)
act = x.groupby(["cohort", "age"])["customer_key"].nunique().unstack(fill_value=0)
ret = act.div(act[0], axis=0) * 100
fig, ax = plt.subplots(figsize=(11, 6))
sns.heatmap(ret.iloc[:36, :25], cmap="YlGnBu", vmax=60, ax=ax, cbar_kws={"label": "% of cohort active"})
ax.set_title("Monthly cohort retention (first 36 cohorts, 24 months)"); ax.set_ylabel("cohort"); ax.set_xlabel("months since first order")
plt.tight_layout()
ret.iloc[:, 1:13].mean().round(1).to_frame("avg % active").T

# %% [markdown]
# **Interpretation.** Retention in any single month is low because customers buy a few times a year, not monthly -
# so judge cohorts by *whether customers come back over the year*, not by month-1 alone.
# Combined with the RFM view, the actionable lever is reactivating high-value At Risk customers before they become Lost.
