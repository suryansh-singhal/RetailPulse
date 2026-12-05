# Interview Presentation Outline (8-10 minutes)

**One-liner:** "RetailPulse is an end-to-end analytics platform: messy transactions -> validated ETL -> PostgreSQL star schema -> advanced SQL, RFM segmentation and forecasting -> dashboards that produce recommendations computed from the data."

## 1. Problem (45 s)
A retailer has sales data but no single view of growth, profitability, customers or what to expect next. Goal: turn raw transactions into decisions (what to reprice, where to intervene, who to win back).

## 2. Data (45 s)
* ~29k raw order lines (Indian retailer, 2022-2026). **Synthetic on purpose** - public Superstore data is overused and US-centric; I generated data with documented patterns *and* injected realistic dirt (mixed date formats, duplicates, junk values) so the cleaning is real work. Say this openly.

## 3. Pipeline (90 s)
raw -> interim -> processed layers; 566 duplicates removed, 174 invalid rows **rejected with reasons**, 578 rows' Sales/Profit recomputed, outliers flagged not deleted; validation gate blocks bad loads; star schema with PK/FK/CHECK constraints in PostgreSQL.
*Talking point:* "I never drop rows silently - every reject has a reason code."

## 4. SQL (60 s)
23 queries: CTEs, window functions (LAG, running totals, moving averages, RANK), cohort retention, RFM with NTILE, YoY on equal 12-month windows. Cross-checked against pandas in tests.

## 5. Findings (2 min) - use the generated `docs/business_insights.md`
1. Discounts above 20% make loss-making sales (negative margin) - cap them.
2. Phones, Machines, Tables have under ~5% margin despite big revenue - reprice.
3. East shrinking and losing margin while South/West grow.
4. 'At Risk' customers: ~19% of customers, ~20% of revenue, silent for ~2 years - win-back list.
5. Top 20% of customers = ~2/3 of revenue; Oct-Nov = ~25% of revenue.

## 6. Forecasting (90 s)
Six models, rolling-origin backtest, baseline = same month last year. Winner (seasonal level) cut MAPE from 27.9% to 18.6%. Intervals from backtest errors. **Be candid:** 58 months of history, ~19% typical error, no promotions/price drivers, synthetic data.

## 7. Dashboards (45 s)
Power BI (primary): 5 pages, star-schema model, DAX time intelligence, RFM, drill-through. Streamlit: filters, RFM, forecast, data explorer. **Honest note:** the PBIX is not included; the guide and DAX are.

## 8. Engineering quality (30 s)
59 pytest tests (cleaning, ETL idempotency, DB constraints, SQL vs pandas reconciliation, forecasting, input validation), credentials via env vars, logging, modular code.

## 9. What I'd do next
Real data source, incremental loads/Airflow, price-elasticity model for discount caps, statsmodels/Prophet comparison, CI with GitHub Actions.

## Likely questions - prepare answers
* *Why a star schema?* Grain, joins, Power BI relationships, DAX.
* *Why recompute Sales instead of trusting the file?* Components are authoritative; CHECK constraint enforces it.
* *How did you avoid data leakage in forecasting?* Model chosen on backtests that only use data before each forecast origin.
* *Why not statsmodels?* Implemented Holt-Winters from scratch to understand it (and it ran in a locked-down environment); a statsmodels comparison is future work.
* *Is the data real?* No - synthetic, and the generator's patterns are documented, so I can show the analysis recovers them.
