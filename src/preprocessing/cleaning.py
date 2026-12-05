"""Data-cleaning building blocks for RetailPulse.

Every function is small, pure (returns a new frame) and unit-tested. The
orchestrating function :func:`clean_transactions` strings them together and
returns both the clean rows and a *rejected* table that records why each
discarded row was dropped - nothing disappears silently.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src.utils.logger import get_logger

log = get_logger("cleaning")

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y")   # day-first: Indian convention
STATE_ALIASES = {"tamilnadu": "Tamil Nadu", "orissa": "Odisha"}
STATUS_ALIASES = {"completed": "Completed", "complete": "Completed", "returned": "Returned",
                  "cancelled": "Cancelled", "canceled": "Cancelled"}
REQUIRED_RAW_COLUMNS = [
    "Order ID", "Order Date", "Customer ID", "Customer Name", "Product ID", "Product Name",
    "Category", "Subcategory", "Quantity", "Unit Price", "Sales", "Discount", "Cost",
    "Profit", "Region", "State", "City", "Payment Method", "Order Status",
]


class SchemaError(ValueError):
    """Raised when the raw file does not have the expected columns."""


@dataclass
class CleaningReport:
    """Counts of what each cleaning step did (also saved as JSON by the ETL)."""
    steps: dict[str, int] = field(default_factory=dict)

    def add(self, name: str, count: int) -> None:
        self.steps[name] = int(count)
        log.info("%-38s %7d", name, count)


@dataclass
class CleaningResult:
    cleaned: pd.DataFrame
    rejected: pd.DataFrame
    report: CleaningReport


# --------------------------------------------------------------------------- #
# Input validation & column handling
# --------------------------------------------------------------------------- #
def validate_raw_schema(df: pd.DataFrame) -> None:
    """Fail fast if mandatory raw columns are missing or the frame is empty."""
    missing = [c for c in REQUIRED_RAW_COLUMNS if c not in df.columns]
    if missing:
        raise SchemaError(f"Raw data is missing required columns: {missing}")
    if df.empty:
        raise SchemaError("Raw data contains no rows.")


def to_snake_case(name: str) -> str:
    return re.sub(r"\s+", "_", name.strip().lower())


def standardize_columns(df: pd.DataFrame) -> pd.DataFrame:
    return df.rename(columns={c: to_snake_case(c) for c in df.columns})


# --------------------------------------------------------------------------- #
# Text normalisation
# --------------------------------------------------------------------------- #
def clean_text(series: pd.Series) -> pd.Series:
    """Trim and collapse internal whitespace; empty strings become missing."""
    out = series.astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
    return out.mask(out == "")


def _compact(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def normalize_payment_method(series: pd.Series, valid_methods: list[str]) -> pd.Series:
    lookup = {_compact(m): m for m in valid_methods}
    cleaned = clean_text(series)
    mapped = cleaned.map(lambda v: lookup.get(_compact(v), pd.NA) if pd.notna(v) else pd.NA)
    return mapped.astype("string").fillna("Unknown")


def normalize_status(series: pd.Series) -> pd.Series:
    cleaned = clean_text(series).str.lower()
    return cleaned.map(lambda v: STATUS_ALIASES.get(v, pd.NA) if pd.notna(v) else pd.NA).astype("string")


def normalize_state(series: pd.Series) -> pd.Series:
    cleaned = clean_text(series)
    return cleaned.map(
        lambda v: STATE_ALIASES.get(_compact(v), v.title()) if pd.notna(v) else pd.NA
    ).astype("string")


# --------------------------------------------------------------------------- #
# Type correction
# --------------------------------------------------------------------------- #
def parse_dates(series: pd.Series) -> pd.Series:
    """Parse mixed-format dates; anything unparseable becomes NaT."""
    text = clean_text(series)
    result = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    for fmt in DATE_FORMATS:
        parsed = pd.to_datetime(text, format=fmt, errors="coerce").astype("datetime64[ns]")
        result = result.fillna(parsed)
    return result


def to_number(series: pd.Series) -> pd.Series:
    """Convert strings like '₹1,234.50' to floats; invalid values become NaN."""
    cleaned = series.astype("string").str.replace(r"[₹,\s]", "", regex=True)
    return pd.to_numeric(cleaned, errors="coerce").astype(float)


def normalize_discount(series: pd.Series) -> pd.Series:
    """Discounts must be fractions in [0, 1]; values in (1, 100] are percentages."""
    d = to_number(series)
    return d.where(~((d > 1) & (d <= 100)), d / 100)


# --------------------------------------------------------------------------- #
# Duplicates
# --------------------------------------------------------------------------- #
def remove_exact_duplicates(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    before = len(df)
    out = df.drop_duplicates(keep="first").reset_index(drop=True)
    return out, before - len(out)


def remove_key_duplicates(df: pd.DataFrame, keys: tuple[str, ...] = ("order_id", "product_id")):
    """A product can appear once per order; keep the first occurrence."""
    before = len(df)
    out = df.drop_duplicates(subset=list(keys), keep="first").reset_index(drop=True)
    return out, before - len(out)


# --------------------------------------------------------------------------- #
# Missing values
# --------------------------------------------------------------------------- #
def _fill_from_group_mode(df: pd.DataFrame, key: str, col: str) -> pd.Series:
    """Fill ``col`` with the most common non-null value seen for the same ``key``."""
    mode = df.dropna(subset=[col]).groupby(key)[col].agg(lambda s: s.mode().iat[0])
    return df[col].fillna(df[key].map(mode))


def fill_missing_values(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Treat missing values with the most defensible source for each column.

    * Customer name / state / city / region -> the customer's other rows.
    * Product name / category / subcategory -> the product's other rows.
    * Discount -> implied by Sales vs Quantity x Unit Price.
    * Sales -> Quantity x Unit Price x (1 - Discount).
    * Cost -> Sales - Profit.
    * Payment method -> 'Unknown' (done during normalisation).
    """
    df = df.copy()
    filled: dict[str, int] = {}
    for col in ["customer_name", "state", "city", "region"]:
        before = df[col].isna().sum()
        df[col] = _fill_from_group_mode(df, "customer_id", col)
        filled[f"{col}_from_customer"] = int(before - df[col].isna().sum())
    # Geography still missing (customer seen once): infer state from city, region
    # from state; a city that cannot be recovered becomes an explicit 'Unknown'.
    before = df["state"].isna().sum()
    df["state"] = _fill_from_group_mode(df, "city", "state")
    filled["state_from_city"] = int(before - df["state"].isna().sum())
    before = df["region"].isna().sum()
    df["region"] = _fill_from_group_mode(df, "state", "region")
    filled["region_from_state"] = int(before - df["region"].isna().sum())
    for col in ["city", "state"]:
        filled[f"{col}_unknown"] = int(df[col].isna().sum())
        df[col] = df[col].fillna("Unknown")
    for col in ["product_name", "category", "subcategory"]:
        before = df[col].isna().sum()
        df[col] = _fill_from_group_mode(df, "product_id", col)
        filled[f"{col}_from_product"] = int(before - df[col].isna().sum())

    gross = df["quantity"] * df["unit_price"]
    implied = (1 - df["sales"] / gross).clip(0, 0.9)
    implied = (implied * 20).round() / 20                     # snap to 5 % steps
    missing_disc = df["discount"].isna()
    df.loc[missing_disc, "discount"] = implied[missing_disc].fillna(0.0)
    filled["discount_implied"] = int(missing_disc.sum())

    missing_sales = df["sales"].isna()
    df.loc[missing_sales, "sales"] = (gross * (1 - df["discount"]))[missing_sales]
    filled["sales_recomputed"] = int(missing_sales.sum())

    missing_cost = df["cost"].isna() & df["profit"].notna()
    df.loc[missing_cost, "cost"] = (df["sales"] - df["profit"])[missing_cost]
    filled["cost_from_profit"] = int(missing_cost.sum())

    df["customer_name"] = df["customer_name"].fillna("Unknown")
    return df, filled


# --------------------------------------------------------------------------- #
# Financial consistency & invalid transactions
# --------------------------------------------------------------------------- #
def recompute_financials(df: pd.DataFrame, tolerance: float = 1.0) -> tuple[pd.DataFrame, int]:
    """Sales = Qty x Price x (1 - Discount); Profit = Sales - Cost.

    Returns the frame with authoritative Sales/Profit and the number of rows
    whose source Sales or Profit disagreed beyond ``tolerance`` INR.
    """
    df = df.copy()
    expected_sales = (df["quantity"] * df["unit_price"] * (1 - df["discount"])).round(2)
    mismatch = ((df["sales"] - expected_sales).abs() > tolerance) | \
               (((df["sales"] - df["cost"]) - df["profit"]).abs() > tolerance)
    df["sales"] = expected_sales
    df["profit"] = (df["sales"] - df["cost"]).round(2)
    return df, int(mismatch.sum())


def split_invalid(df: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Separate valid rows from invalid ones, tagging each reject with a reason."""
    c = cfg["cleaning"]
    min_date, max_date = pd.Timestamp(c["min_date"]), pd.Timestamp(c["max_date"])
    rules = [
        ("missing_key", df[["order_id", "customer_id", "product_id"]].isna().any(axis=1)),
        ("invalid_date", df["order_date"].isna() | (df["order_date"] < min_date) | (df["order_date"] > max_date)),
        ("non_positive_quantity", df["quantity"].isna() | (df["quantity"] <= 0)),
        ("extreme_quantity", df["quantity"] > c["max_plausible_quantity"]),
        ("non_positive_price", df["unit_price"].isna() | (df["unit_price"] <= 0)),
        ("invalid_discount", df["discount"].isna() | (df["discount"] < 0) | (df["discount"] > 1)),
        ("missing_financials", df[["sales", "cost", "profit"]].isna().any(axis=1)),
        ("invalid_status", df["order_status"].isna() | ~df["order_status"].isin(c["valid_statuses"])),
    ]
    reason = pd.Series(pd.NA, index=df.index, dtype="string")
    for name, mask in reversed(rules):          # first matching rule wins
        reason = reason.mask(mask.fillna(True), name)
    bad = reason.notna()
    rejected = df[bad].assign(reject_reason=reason[bad])
    return df[~bad].copy(), rejected


# --------------------------------------------------------------------------- #
# Outliers
# --------------------------------------------------------------------------- #
def flag_outliers(df: pd.DataFrame, multiplier: float = 3.0,
                  group_col: str = "subcategory", value_col: str = "sales") -> pd.DataFrame:
    """Flag unusually large line items using a per-group Tukey fence.

    Outliers are *flagged, not removed*: big bulk orders are legitimate, but
    analysts should be able to exclude them from averages.
    """
    df = df.copy()
    q1 = df.groupby(group_col)[value_col].transform(lambda s: s.quantile(0.25))
    q3 = df.groupby(group_col)[value_col].transform(lambda s: s.quantile(0.75))
    df["is_outlier"] = df[value_col] > (q3 + multiplier * (q3 - q1))
    return df


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def clean_transactions(raw: pd.DataFrame, cfg: dict) -> CleaningResult:
    """Run the full cleaning sequence on the raw frame."""
    validate_raw_schema(raw)
    report = CleaningReport()
    report.add("raw_rows", len(raw))

    df = standardize_columns(raw.astype("string"))
    df, n = remove_exact_duplicates(df)
    report.add("exact_duplicates_removed", n)

    # text
    df["order_id"] = clean_text(df["order_id"]).str.upper()
    df["customer_id"] = clean_text(df["customer_id"]).str.upper()
    df["product_id"] = clean_text(df["product_id"]).str.upper()
    for col in ["customer_name", "product_name", "subcategory", "city"]:
        df[col] = clean_text(df[col])
    df["category"] = clean_text(df["category"]).str.title()
    df["region"] = clean_text(df["region"]).str.title()
    df["state"] = normalize_state(df["state"])
    df["payment_method"] = normalize_payment_method(df["payment_method"], cfg["cleaning"]["valid_payment_methods"])
    df["order_status"] = normalize_status(df["order_status"])

    # types
    df["order_date"] = parse_dates(df["order_date"])
    df["quantity"] = to_number(df["quantity"])
    for col in ["unit_price", "sales", "cost", "profit"]:
        df[col] = to_number(df[col])
    pct_rows = int(((to_number(df["discount"]) > 1)).sum())
    df["discount"] = normalize_discount(df["discount"])
    report.add("discount_percent_to_fraction", pct_rows)

    # missing values
    report.add("missing_before_fill", int(df[["customer_name", "city", "state", "discount", "sales", "cost"]].isna().sum().sum()))
    df, filled = fill_missing_values(df)
    for k, v in filled.items():
        report.add(f"filled_{k}", v)
    report.add("payment_method_unknown", int((df["payment_method"] == "Unknown").sum()))

    # remove invalid rows *before* recomputing money columns
    df, rejected = split_invalid(df, cfg)
    for reason, count in rejected["reject_reason"].value_counts().items():
        report.add(f"rejected_{reason}", count)

    df, n_mismatch = recompute_financials(df, cfg["cleaning"]["money_tolerance"])
    report.add("financial_mismatch_recomputed", n_mismatch)

    df, n = remove_key_duplicates(df)
    report.add("key_duplicates_removed", n)

    df["quantity"] = df["quantity"].astype(int)
    df = flag_outliers(df, cfg["cleaning"]["outlier_iqr_multiplier"])
    report.add("outliers_flagged", int(df["is_outlier"].sum()))
    report.add("clean_rows", len(df))
    return CleaningResult(df.reset_index(drop=True), rejected.reset_index(drop=True), report)
