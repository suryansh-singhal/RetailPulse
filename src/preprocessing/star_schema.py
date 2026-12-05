"""Build the star-schema tables (Dim_Date, Dim_Customer, Dim_Product, Dim_Region,
Fact_Sales) from the cleaned, feature-enriched transaction frame.

Surrogate keys are assigned deterministically here so the CSVs that feed
PostgreSQL *and* Power BI carry identical keys.
"""
from __future__ import annotations

import pandas as pd

FACT_COLUMNS = [
    "sales_key", "order_id", "order_line_no", "date_key", "customer_key", "product_key",
    "region_key", "quantity", "unit_price", "discount", "sales", "cost", "profit",
    "payment_method", "order_status", "is_outlier",
]


def build_dim_date(start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Continuous calendar covering whole years (required for time intelligence)."""
    days = pd.date_range(f"{start.year}-01-01", f"{end.year}-12-31", freq="D")
    dim = pd.DataFrame({"full_date": days})
    dim["date_key"] = dim["full_date"].dt.strftime("%Y%m%d").astype(int)
    dim["year"] = dim["full_date"].dt.year
    dim["quarter"] = dim["full_date"].dt.quarter
    dim["month"] = dim["full_date"].dt.month
    dim["month_name"] = dim["full_date"].dt.strftime("%B")
    dim["year_month"] = dim["full_date"].dt.strftime("%Y-%m")
    dim["week_of_year"] = dim["full_date"].dt.isocalendar().week.astype(int)
    dim["day_of_month"] = dim["full_date"].dt.day
    dim["day_of_week"] = dim["full_date"].dt.dayofweek + 1          # 1 = Monday
    dim["day_name"] = dim["full_date"].dt.strftime("%A")
    dim["is_weekend"] = dim["day_of_week"] >= 6
    dim["is_festive_season"] = dim["month"].isin([10, 11])
    return dim[["date_key", "full_date", "year", "quarter", "month", "month_name", "year_month",
                "week_of_year", "day_of_month", "day_of_week", "day_name", "is_weekend",
                "is_festive_season"]]


def build_dim_customer(df: pd.DataFrame) -> pd.DataFrame:
    first = df.groupby("customer_id")["order_date"].min().rename("first_order_date")
    names = df.groupby("customer_id")["customer_name"].agg(lambda s: s.mode().iat[0]).rename("customer_name")
    dim = pd.concat([names, first], axis=1).reset_index().sort_values("customer_id", ignore_index=True)
    dim.insert(0, "customer_key", range(1, len(dim) + 1))
    dim["cohort_month"] = dim["first_order_date"].dt.strftime("%Y-%m")
    return dim


def build_dim_product(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("product_id")
    dim = pd.DataFrame({
        "product_name": g["product_name"].agg(lambda s: s.mode().iat[0]),
        "category": g["category"].agg(lambda s: s.mode().iat[0]),
        "subcategory": g["subcategory"].agg(lambda s: s.mode().iat[0]),
        "avg_unit_price": g["unit_price"].mean().round(2),
    }).reset_index().sort_values("product_id", ignore_index=True)
    dim.insert(0, "product_key", range(1, len(dim) + 1))
    return dim


def build_dim_region(df: pd.DataFrame) -> pd.DataFrame:
    dim = (df[["region", "state", "city"]].drop_duplicates()
           .sort_values(["region", "state", "city"], ignore_index=True))
    dim.insert(0, "region_key", range(1, len(dim) + 1))
    return dim


def build_fact_sales(df: pd.DataFrame, dim_customer: pd.DataFrame, dim_product: pd.DataFrame,
                     dim_region: pd.DataFrame) -> pd.DataFrame:
    fact = df.sort_values(["order_date", "order_id", "product_id"], ignore_index=True).copy()
    fact["date_key"] = fact["order_date"].dt.strftime("%Y%m%d").astype(int)
    fact = fact.merge(dim_customer[["customer_key", "customer_id"]], on="customer_id", how="left")
    fact = fact.merge(dim_product[["product_key", "product_id"]], on="product_id", how="left")
    fact = fact.merge(dim_region[["region_key", "state", "city"]], on=["state", "city"], how="left")
    fact["order_line_no"] = fact.groupby("order_id").cumcount() + 1
    fact["sales_key"] = range(1, len(fact) + 1)
    return fact[FACT_COLUMNS]


def build_star_schema(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Return all five star-schema tables keyed by table name."""
    dim_customer = build_dim_customer(df)
    dim_product = build_dim_product(df)
    dim_region = build_dim_region(df)
    return {
        "dim_date": build_dim_date(df["order_date"].min(), df["order_date"].max()),
        "dim_customer": dim_customer,
        "dim_product": dim_product,
        "dim_region": dim_region,
        "fact_sales": build_fact_sales(df, dim_customer, dim_product, dim_region),
    }


def build_sales_flat(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Denormalised view of the star schema (mirrors SQL view ``vw_sales``)."""
    f = tables["fact_sales"]
    flat = (f.merge(tables["dim_date"], on="date_key")
             .merge(tables["dim_customer"], on="customer_key")
             .merge(tables["dim_product"], on="product_key")
             .merge(tables["dim_region"], on="region_key"))
    return flat.sort_values("sales_key", ignore_index=True)
