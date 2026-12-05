# Architecture

## System overview

```mermaid
flowchart LR
    G[Synthetic generator<br/>src/ingestion] --> RAW[(data/raw<br/>dirty CSV)]
    RAW --> CLEAN[Cleaning<br/>src/preprocessing/cleaning.py]
    CLEAN --> REJ[(data/interim<br/>rejected_records.csv)]
    CLEAN --> FEAT[Feature engineering<br/>features.py]
    FEAT --> INT[(data/interim<br/>cleaned_transactions.csv)]
    FEAT --> STAR[Star schema builder<br/>star_schema.py]
    STAR --> VAL{Validation gate<br/>validation.py}
    VAL -- pass --> PROC[(data/processed<br/>dim_*.csv, fact_sales.csv)]
    PROC --> LOAD[Loader<br/>src/database]
    LOAD --> PG[(PostgreSQL<br/>star schema + views)]
    PG --> SQL[23 analytical SQL queries<br/>database/queries]
    PG --> PY[Python analytics<br/>RFM, insights, EDA]
    PG --> FC[Forecasting<br/>src/forecasting]
    PROC --> PBI[Power BI<br/>CSV or PostgreSQL import]
    PG --> ST[Streamlit app<br/>dashboards/streamlit_app.py]
    PY --> OUT[(reports/, docs/,<br/>visualizations/)]
    FC --> OUT
```

## Layers

| Layer | Location | Rule |
|---|---|---|
| Raw | `data/raw` | Immutable, never edited |
| Interim | `data/interim` | Cleaned transactions + rejected rows with a reason |
| Processed | `data/processed` | Star-schema tables, identical keys for PostgreSQL and Power BI |
| Warehouse | PostgreSQL | Constraints enforce the same business rules as the validation gate |
| Serving | Power BI, Streamlit, notebooks, reports | Read-only consumers |

## ER diagram

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_SALES : date_key
    DIM_CUSTOMER ||--o{ FACT_SALES : customer_key
    DIM_PRODUCT ||--o{ FACT_SALES : product_key
    DIM_REGION ||--o{ FACT_SALES : region_key
    FACT_SALES {
        int sales_key PK
        varchar order_id
        smallint order_line_no
        int date_key FK
        int customer_key FK
        int product_key FK
        int region_key FK
        int quantity
        numeric unit_price
        numeric discount
        numeric sales
        numeric cost
        numeric profit
        varchar payment_method
        varchar order_status
        boolean is_outlier
    }
    DIM_DATE {
        int date_key PK
        date full_date
        smallint year
        smallint quarter
        smallint month
        char year_month
        boolean is_festive_season
    }
    DIM_CUSTOMER {
        int customer_key PK
        varchar customer_id UK
        varchar customer_name
        date first_order_date
        char cohort_month
    }
    DIM_PRODUCT {
        int product_key PK
        varchar product_id UK
        varchar product_name
        varchar category
        varchar subcategory
        numeric avg_unit_price
    }
    DIM_REGION {
        int region_key PK
        varchar region
        varchar state
        varchar city
    }
```

## Design decisions

* **Star schema, one fact table.** Grain = product line within an order, so basket, product and customer questions all work without re-aggregation. Payment method and order status are degenerate attributes on the fact (low cardinality, no extra attributes) rather than separate dimensions.
* **Surrogate keys assigned in Python**, deterministically, so PostgreSQL and Power BI load identical keys from the same CSVs.
* **Constraints as a second line of defence.** CHECKs on quantity, price, discount range, the Sales and Profit formulas, payment method and status; foreign keys; unique `(order_id, product_key)`.
* **Revenue = Completed orders only**, centralised in the `vw_sales_completed` view and the Power BI measures so the definition cannot drift.
* **No silent drops.** Every rejected row is written with a reason; every repair is counted in `reports/data_quality_report.json`.
* **Database layer works without psycopg2.** `src/database/connection.py` uses psycopg2 and falls back to the `psql` client; both expose the same API.
* **Forecasting is model-selected by backtest, not by eye.** Candidate models are compared with a rolling-origin backtest against a seasonal-naive baseline; intervals come from backtest error ratios.
* **Insights are generated** by `src/analytics/insights.py` from the loaded data and written to `docs/business_insights.md`; nothing in it is typed by hand.

## Module map

| Package | Responsibility |
|---|---|
| `src/ingestion` | Synthetic dataset generator (with deliberate dirt) |
| `src/preprocessing` | `cleaning`, `features`, `star_schema`, `validation` |
| `src/etl.py` | Orchestrates read -> clean -> enrich -> star schema -> validate -> write |
| `src/database` | Connection (psycopg2 / psql), schema setup, bulk load and row-count verification |
| `src/analytics` | KPIs, RFM, insight engine, EDA charts, SQL runner, report writers |
| `src/forecasting` | Models (incl. from-scratch Holt-Winters), backtest, metrics, forecast with intervals |
| `dashboards` | Streamlit app, DAX measures, Power BI theme |
