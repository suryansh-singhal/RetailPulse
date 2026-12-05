# %% [markdown]
# # 01 - Data Cleaning & ETL walkthrough
# **Goal:** show exactly what is wrong with the raw file, how each problem is fixed, and prove the result is trustworthy.
# The raw data is *deliberately* messy (the generator injects realistic problems), so every fix below has real work to do.
# The same functions power the production pipeline (`python main.py etl`), so this notebook documents what the pipeline does.

# %%
import pandas as pd
from src.config import load_config, get_path
from src.preprocessing import cleaning as c
from src.preprocessing.features import add_features
from src.preprocessing.star_schema import build_star_schema
from src.preprocessing.validation import validate_star_schema

cfg = load_config()
raw = pd.read_csv(get_path("raw_file"), dtype=str, keep_default_na=False, na_values=[""])
print(f"Raw shape: {raw.shape}")
raw.head()

# %% [markdown]
# ## 1. Profile the raw data
# We read everything as text so nothing is silently coerced. First question: what is broken?

# %%
profile = pd.DataFrame({
    "missing": raw.isna().sum(),
    "missing_%": (raw.isna().mean() * 100).round(2),
    "distinct": raw.nunique(),
})
profile[profile["missing"] > 0]

# %%
print("Exact duplicate rows:", int(raw.duplicated().sum()))
print("\nCategory spellings:", sorted(raw["Category"].dropna().unique())[:12])
print("Order status spellings:", sorted(raw["Order Status"].dropna().unique()))
print("Payment spellings:", sorted(raw["Payment Method"].dropna().unique())[:14])
date_shape = raw["Order Date"].fillna("<missing>").str.replace(r"\d", "9", regex=True).str.replace(r"[A-Za-z]{3}", "Mon", regex=True)
date_shape.value_counts().head(8)

# %% [markdown]
# **Findings.** Dates arrive in three formats plus junk values (`N/A`, 31/02, year 1900/2031); categories, regions, statuses and payment methods
# differ in case and whitespace; some money columns carry `,` or `₹`; discounts sometimes appear as percentages (`20` instead of `0.20`);
# there are duplicate rows and missing values. Left alone, each of these silently corrupts a KPI (e.g. `Canceled` vs `Cancelled`
# splits one status into two; a 1900 date breaks time series).

# %% [markdown]
# ## 2. Clean step by step
# Each cell applies one documented rule and shows before / after.

# %%
df = c.standardize_columns(raw)
df, n_dup = c.remove_exact_duplicates(df)
print(f"Exact duplicates removed: {n_dup}")

df["order_date"] = c.parse_dates(df["order_date"])
print("Unparseable dates ->", int(df["order_date"].isna().sum()), "(will be rejected, not guessed)")
df["order_date"].dt.year.value_counts().sort_index()

# %%
for col in ["unit_price", "sales", "cost", "profit", "quantity"]:
    df[col] = c.to_number(df[col])
before = pd.to_numeric(df["discount"], errors="coerce")
df["discount"] = c.normalize_discount(df["discount"])
print("Discounts given as percentages and converted:", int((before > 1).sum()))
df["discount"].describe().round(3)

# %%
df["order_status"] = c.normalize_status(df["order_status"])
df["payment_method"] = c.normalize_payment_method(df["payment_method"], cfg["cleaning"]["valid_payment_methods"])
df["category"] = c.clean_text(df["category"]).str.title()
df["region"] = c.clean_text(df["region"]).str.title()
print(df["order_status"].value_counts(dropna=False).to_dict())
print(df["payment_method"].value_counts().to_dict())

# %% [markdown]
# ## 3. Run the full production cleaner
# `clean_transactions` chains all of the above plus missing-value treatment, invalid-row rejection and financial recomputation.
# **Nothing disappears silently:** rejected rows are kept with a reason.

# %%
result = c.clean_transactions(raw, cfg)
steps = pd.Series(result.report.steps, name="rows").to_frame()
steps

# %%
result.rejected["reject_reason"].value_counts().to_frame("rows")

# %% [markdown]
# **Why these rules?**
# * *Missing customer name / city / state* are recovered from the same customer's other rows (they are attributes of the customer, so this is safe).
# * *Missing discount* is implied by Sales vs Quantity x Price; *missing cost* = Sales - Profit.
# * *Payment method* is never guessed - it becomes `Unknown`.
# * *Invalid dates, non-positive quantity or price, extreme quantity (typo outliers)* are **rejected**, not repaired - guessing would invent revenue.
# * *Sales that do not reconcile* with Quantity x Price x (1 - Discount) are recomputed, because the components are the authoritative values.

# %% [markdown]
# ## 4. Outliers: flag, don't delete
# Bulk orders are legitimate. We flag line sales above a per-sub-category Tukey fence (Q3 + 3 x IQR) so analysts can exclude them from averages.

# %%
clean = result.cleaned
flagged = clean[clean["is_outlier"]]
print(f"Flagged {len(flagged)} of {len(clean)} lines ({len(flagged)/len(clean):.1%}); they carry {flagged['sales'].sum()/clean['sales'].sum():.1%} of sales value")
flagged.groupby("subcategory")["sales"].agg(["count", "mean"]).round(0).sort_values("count", ascending=False).head(6)

# %% [markdown]
# ## 5. Feature engineering and star schema

# %%
enriched = add_features(clean)
enriched[["order_date", "discount", "discount_band", "profit_margin", "is_loss_making", "is_festive_season"]].head()

# %%
tables = build_star_schema(enriched)
pd.Series({k: len(v) for k, v in tables.items()}, name="rows").to_frame()

# %% [markdown]
# ## 6. Validation gate
# The pipeline refuses to write outputs unless every check passes (keys unique, no orphan foreign keys, Sales/Profit formulas hold, no nulls).

# %%
pd.DataFrame([(r.name, "PASS" if r.passed else "FAIL", r.detail) for r in validate_star_schema(tables)],
             columns=["check", "result", "detail"])

# %% [markdown]
# **Takeaway.** The raw file is reduced to a clean, reconciled fact table with a full audit trail of every dropped or repaired row.
