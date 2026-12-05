# RetailPulse - Retail Sales & Business Intelligence Platform

An end-to-end retail analytics project: messy transaction data -> validated ETL -> PostgreSQL star schema -> advanced SQL, RFM customer segmentation and sales forecasting -> Power BI / Streamlit dashboards and **data-generated** business recommendations.

> **Read this first (honesty notes).**
> * The dataset is **synthetic** (an Indian office-supplies/furniture/technology retailer, Jan 2022 - Oct 2026) with documented patterns and deliberately injected data-quality problems. Findings describe *this dataset*; they demonstrate the method, not a real company.
> * **Power BI:** no `.pbix` is included. Power BI Desktop was unavailable when this was built, so the DAX has **not been executed in Power BI**. The complete data model, DAX, theme and a page-by-page build guide are provided ([docs/powerbi_guide.md](docs/powerbi_guide.md)).
> * **Streamlit:** the app's logic is covered by an automated smoke test (stubbed Streamlit/Plotly), and the dashboard layout was reviewed manually in a browser.

## 1. Problem statement
Retail managers have transaction data but no single, trustworthy view of growth, profit, customers and what comes next. Spreadsheets break on dirty data, and revenue growth can hide margin erosion.

## 2. Business objectives
1. Track revenue, profit and margin by time, product, region and customer.
2. Find where profit leaks (discounts, low-margin lines, declining regions).
3. Segment customers (RFM) and flag high-value customers at risk.
4. Forecast the next 6 months of revenue with honest uncertainty.
5. Turn findings into specific, data-backed recommendations.

## 3. Technology stack
Python 3.10+ (built and tested on 3.13; pandas, NumPy, SciPy, scikit-learn), PostgreSQL (tested on 16), SQL, Matplotlib/Seaborn (static EDA), Plotly + Streamlit (interactive app), Power BI (primary BI deliverable, guide + DAX), pytest, Git/GitHub. Forecasting uses scikit-learn and a from-scratch Holt-Winters; statsmodels is not required.

## 4. Architecture
```mermaid
flowchart LR
    G[Generator] --> RAW[(raw CSV)] --> CLEAN[Clean + validate] --> INT[(interim + rejects)]
    CLEAN --> STAR[Star schema] --> PROC[(processed CSVs)] --> PG[(PostgreSQL)]
    PG --> SQL[23 SQL queries]
    PG --> PY[RFM, insights, EDA, forecast]
    PG --> ST[Streamlit]
    PROC --> PBI[Power BI]
    PY --> DOCS[(reports, docs, charts)]
```
Details: [docs/architecture.md](docs/architecture.md).

## 5. Database schema
Star schema: `fact_sales` (grain: product line in an order) with `dim_date`, `dim_customer`, `dim_product`, `dim_region`. PK/FK on every key, indexes on all foreign keys, CHECK constraints (positive quantity/price, discount 0-1, Sales and Profit formulas, valid status and payment method), unique `(order_id, product_key)`, plus views `vw_sales` and `vw_sales_completed`.

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_SALES : date_key
    DIM_CUSTOMER ||--o{ FACT_SALES : customer_key
    DIM_PRODUCT ||--o{ FACT_SALES : product_key
    DIM_REGION ||--o{ FACT_SALES : region_key
```
Full column-level ER diagram: [docs/architecture.md](docs/architecture.md). Dictionary: [docs/data_dictionary.md](docs/data_dictionary.md).

## 6. ETL workflow
`read raw as text -> remove exact duplicates -> normalise text -> parse mixed dates -> fix numbers/discounts -> fill missing values -> reject invalid rows (with reason) -> recompute Sales/Profit -> flag outliers -> engineer features -> build star schema -> validation gate -> write interim/processed -> load PostgreSQL`

Result on the shipped data (`reports/data_quality_report.json`):

| Step | Rows |
|---|---|
| Raw rows | 28,878 |
| Exact duplicates removed | 566 |
| Rejected (invalid date 47, quantity <= 0 78, extreme quantity 28, price <= 0 21) | 174 |
| Sales/Profit recomputed (did not reconcile) | 578 |
| Missing discount / sales / cost derived | 150 / 103 / 155 |
| Outliers flagged (kept) | 512 |
| **Clean rows loaded** | **28,138** |

## 7. Analytical methodology
* **KPIs:** revenue = Completed orders only; margin = profit / revenue.
* **EDA:** distributions, trends, seasonality index, sub-category margin, regional mix, discount bands, Pareto, cohort retention (4 notebooks in `notebooks/`, executed with outputs).
* **RFM:** quintile scores (recency reversed), rule-based segments: Champions, Loyal, Potential Loyalists, Needs Attention, At Risk, Lost.
* **Forecast:** rolling-origin backtest of 6 models vs a seasonal-naive baseline; MAE / RMSE / MAPE; empirical intervals.
* **Recommendations:** computed by `src/analytics/insights.py`; text and numbers change if the data changes.

## 8. SQL capabilities (23 queries, `database/queries/`, catalog in [docs/sql_query_catalog.md](docs/sql_query_catalog.md))
Each file states the business question, why it matters, the method and the techniques used.

| Area | Queries |
|---|---|
| KPIs and trends | Q01 totals, Q02 monthly/yearly, Q03 MoM, Q04 YoY, Q11 AOV |
| Products | Q05/Q06 top 10 by revenue/profit, Q07 category, Q14 rank within category, Q23 market basket |
| Customers | Q09 CLV, Q10 repeat rate, Q12 RFM (NTILE), Q17 cohort retention, Q18 contribution/Pareto, Q21 new vs returning |
| Regions / time | Q08 regions, Q13 running totals, Q15 best periods, Q19 moving averages, Q20 declining products and regions |
| Profitability | Q16 discount impact, Q22 returns and cancellations |

Techniques: CTEs, window functions (LAG, SUM OVER, RANK/ROW_NUMBER, NTILE, moving frames), CASE, FILTER, date functions, self-joins, UNION ALL.

## 9. Dashboards
| Deliverable | Status |
|---|---|
| Power BI report | Spec + DAX + theme + guide ([guide](docs/powerbi_guide.md), [DAX](dashboards/powerbi/dax_measures.md)). **PBIX not included.** |
| Streamlit app | `dashboards/streamlit_app.py`: KPI cards with period-over-period deltas, trends, products, regions, RFM, forecast, data explorer, sidebar filters. Reads PostgreSQL, falls back to CSV. |

### Streamlit dashboard
| Revenue trend | Products |
|---|---|
| ![Revenue trend](docs/images/streamlit_revenue_trend.png) | ![Products](docs/images/streamlit_products.png) |

| Regions | Customer segments (RFM) |
|---|---|
| ![Regions](docs/images/streamlit_regions.png) | ![RFM](docs/images/streamlit_rfm.png) |

| Forecast | Data explorer |
|---|---|
| ![Forecast](docs/images/streamlit_forecast.png) | ![Data explorer](docs/images/streamlit_data_explorer.png) |

Power BI screenshots (add yours after building the report): `docs/images/powerbi_executive_overview.png`, `docs/images/powerbi_customer_analytics.png`.

Generated charts (`visualizations/`, 15 PNGs), e.g.:

![Revenue and profit](visualizations/01_revenue_profit_trend.png)
![Discount vs margin](visualizations/06_discount_vs_margin.png)
![RFM segments](visualizations/11_rfm_segments.png)
![Forecast](visualizations/14_sales_forecast.png)

## 10. Key findings (computed from the data - see [docs/business_insights.md](docs/business_insights.md))
Headline (Jan 2022 - Oct 2026, completed orders): revenue **₹14.78 crore**, profit **₹1.86 crore** (margin **12.6%**), **13,442** orders, **1,897** customers, AOV **₹10,993**.

1. **Deep discounts destroy profit.** Lines discounted above 20% earned ₹2.27 crore of revenue at a **-20.2% margin** (-₹45.96 lakh profit). Margin by band: no discount 25.2%, 1-10% 19.2%, 11-20% 9.1%, 21-30% -7.9%, over 30% -35.7%.
2. **High-revenue, low-margin sub-categories:** Phones (3.9% margin, 34% of revenue), Machines (4.2%), Tables (-2.9%), Bookcases (0.1%).
3. **East declining:** last-12-month revenue -9.2% and profit -36.6% vs the prior 12 months, while South grew +62%.
4. **Win-back opportunity:** 368 At Risk customers hold ₹3.02 crore of historical revenue and have been silent ~694 days on average.
5. **Concentration and seasonality:** top 20% of customers = 67% of revenue; Oct-Nov = 25% of revenue.
6. **Growth with flat margin:** margin fell from 15.9% (2022) to 11.7% (2025).

## 11. Forecasting methodology and evaluation
Monthly revenue, 58 months. Models: seasonal naive (baseline), naive-last, Holt-Winters (own implementation, parameters fitted with SciPy), log-linear regression with month dummies (scikit-learn), seasonal-level, ensemble. Evaluated with a rolling-origin backtest (138 forecasts per model, 6-month horizon):

| Model | MAE (₹) | RMSE (₹) | MAPE % |
|---|---|---|---|
| **seasonal_level (selected)** | 677,454 | 829,997 | **18.6** |
| ensemble | 732,155 | 863,827 | 20.1 |
| naive_last | 795,334 | 1,033,891 | 21.1 |
| holt_winters | 842,039 | 1,038,527 | 23.3 |
| seasonal_naive (baseline) | 1,070,595 | 1,241,359 | 27.9 |
| log_linear_reg | 1,475,900 | 1,708,207 | 41.6 |

Selected model beats the baseline by ~33% in MAPE. Forecast Nov 2026 - Apr 2027 with 80% intervals is in `reports/sales_forecast.csv` (e.g. Nov 2026 ≈ ₹60.3 lakh, range ₹47.5-75.7 lakh). **Limits:** a typical error of ~19% is large; only ~4 observations per calendar month; intervals are empirical; no promotion/price/macro drivers; synthetic data.

## 12. Installation
```bash
git clone https://github.com/suryansh-singhal/RetailPulse.git && cd RetailPulse
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # Windows: copy .env.example .env  -> then edit DB_PASSWORD
```

## 13. Database setup (PostgreSQL; tested on 16)
```bash
psql -U postgres -c "CREATE ROLE retailpulse LOGIN PASSWORD 'choose_a_password';"
psql -U postgres -c "CREATE DATABASE retailpulse OWNER retailpulse;"
# put the same password in .env as DB_PASSWORD
```

## 14. Run the pipeline
```bash
python main.py generate     # create data/raw/retail_transactions_raw.csv
python main.py etl          # clean -> data/interim, star schema -> data/processed
python main.py load-db      # create schema.sql objects and bulk-load; verifies row counts
python main.py analyze      # charts, forecast, insights, reports (--source csv to skip the DB)
python main.py all          # everything above in one go
```
Manual SQL alternative (run from the project root):
```bash
psql -U retailpulse -d retailpulse -f database/schema.sql
psql -U retailpulse -d retailpulse -f database/seed.sql
psql -U retailpulse -d retailpulse -f database/queries/q12_rfm_segmentation.sql
```

Notebooks (pre-executed, viewable on GitHub) are built from `notebooks/_sources/*.py` by `python scripts/build_notebooks.py`; or open the `.ipynb` files in Jupyter/VS Code.

## 15. Tests
```bash
python -m pytest -q
```
59 tests: cleaning units, input-schema validation, ETL (separate layers, idempotency, rejects have reasons), star-schema validation, database connectivity and constraint enforcement (bad payment method, orphan foreign key...), every SQL query executes and key SQL results reconcile with independent pandas calculations, RFM and KPI maths, forecasting metrics/backtest behaviour, and a Streamlit smoke test. Database tests are **skipped, not failed,** when PostgreSQL is unreachable.

## 16. Launch the Streamlit dashboard
```bash
streamlit run dashboards/streamlit_app.py
```

## 17. Power BI setup (manual)
Follow [docs/powerbi_guide.md](docs/powerbi_guide.md): load `data/processed/*.csv` (or connect to PostgreSQL), create the four relationships, mark `dim_date` as the date table, paste the measures from `dashboards/powerbi/dax_measures.md`, import `dashboards/powerbi/retailpulse_theme.json`, and build the five pages. Reconcile the cards with the numbers in section 10.

## 18. Project structure
```
RetailPulse/
├── config/config.yaml            # pipeline settings (no secrets)
├── data/{raw,interim,processed,sample}
├── database/{schema.sql, seed.sql, queries/q01..q23.sql}
├── notebooks/                    # 01 cleaning, 02 EDA, 03 segmentation, 04 forecasting (+ _sources)
├── src/{ingestion,preprocessing,analytics,forecasting,database}, etl.py, config.py
├── dashboards/{streamlit_app.py, powerbi/{dax_measures.md, retailpulse_theme.json}}
├── visualizations/  reports/  docs/  scripts/  tests/
├── main.py  requirements.txt  .env.example  .gitignore  pytest.ini
```

## 19. Limitations and future improvements
* Synthetic data: patterns were designed in, so "finding" them proves the method works, not that the business insights generalise.
* Power BI file not included; DAX unexecuted in Power BI. Streamlit visuals were reviewed manually, not by automated UI tests.
* The psycopg2 code path is written to standard usage but was verified here through the `psql` fallback backend only.
* Forecast accuracy is moderate (MAPE ~19%); no external drivers; short history.
* Discount-cap savings in the insights are an upper bound (assume unchanged volume).
* Next steps: real data source, incremental loading/orchestration (Airflow/cron), price-elasticity modelling, statsmodels/Prophet comparison, CI (GitHub Actions), churn model on RFM features.

## 20. Interview material
[docs/interview_outline.md](docs/interview_outline.md).

## Author
Suryansh Singhal – MCA student targeting Data Analyst / BI Analyst roles.
[LinkedIn]([<your-linkedin-url>](https://www.linkedin.com/in/suryansh-singhal/)) · [GitHub](https://github.com/suryansh-singhal)
