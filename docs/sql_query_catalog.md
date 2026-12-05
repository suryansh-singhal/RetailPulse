# SQL Query Catalogue

Generated from the header comments of `database/queries/*.sql` by `python main.py analyze`. Run any file with `psql -U retailpulse -d retailpulse -f database/queries/<file>`.

## Q01 - Headline KPIs: revenue, profit, margin, orders, customers, AOV

`database/queries/q01_total_revenue_profit.sql`

- **Business question:** How big is the business and how profitable is it overall?
- **Why it matters:** These are the numbers on every executive dashboard (Power BI page 1).
- **Scope:** Completed orders only (vw_sales_completed). Returned/Cancelled are excluded.
- **SQL techniques:** Aggregation, COUNT(DISTINCT), NULLIF for safe division.

## Q02 - Monthly and yearly revenue trend in a single result using ROLLUP

`database/queries/q02_monthly_yearly_trends.sql`

- **Business question:** How do revenue and profit move month by month and year by year?
- **Why it matters:** Shows growth and seasonality; the yearly subtotal rows give the annual picture without a second query.
- **SQL techniques:** GROUP BY ROLLUP, GROUPING(), CASE for readable period labels.

## Q03 - Month-over-month (MoM) revenue growth

`database/queries/q03_month_over_month_growth.sql`

- **Business question:** Is revenue accelerating or slowing from one month to the next?
- **Why it matters:** MoM growth flags sudden drops (stock-outs, campaign gaps) early. Note it is distorted by seasonality - read it together with Q04 (YoY).
- **SQL techniques:** CTE, LAG() window function, NULLIF.

## Q04 - Year-over-year (YoY) growth, month vs same month last year

`database/queries/q04_year_over_year_growth.sql`

- **Business question:** Are we growing compared with the same period last year?
- **Why it matters:** YoY removes seasonality, so it is the fairest growth measure for retail.
- **SQL techniques:** CTE, self-join on date arithmetic (robust to missing months, unlike LAG(12)).

## Q05 - Top 10 products by revenue

`database/queries/q05_top10_products_by_revenue.sql`

- **Business question:** Which products bring in the most money?
- **Why it matters:** Protect availability and pricing of the revenue drivers. Compare with Q06: high revenue does not always mean high profit.
- **SQL techniques:** Join, aggregation, window SUM() OVER () for share of total, LIMIT.

## Q06 - Top 10 products by profit

`database/queries/q06_top10_products_by_profit.sql`

- **Business question:** Which products actually make the company money?
- **Why it matters:** Profit, not revenue, should drive promotion and shelf-space decisions.
- **SQL techniques:** Aggregation, window function for share of total profit.

## Q07 - Category and sub-category performance

`database/queries/q07_category_subcategory_performance.sql`

- **Business question:** Which parts of the catalogue earn their keep, and which dilute margin?
- **Why it matters:** Guides range, pricing and discount policy by sub-category.
- **SQL techniques:** CTE, window SUM() OVER (PARTITION BY ...), RANK() on margin.

## Q08 - Regional sales comparison by year with growth and share

`database/queries/q08_regional_sales_comparison.sql`

- **Business question:** Which regions are growing, which are shrinking, and how profitable is each?
- **Why it matters:** Drives regional budgets, store openings and sales-team targets.
- **Caution:** The last year in the data is PARTIAL (see months_of_data), so its YoY growth compares 10 months with 12 and is understated. Q20 compares equal 12-month windows.
- **SQL techniques:** CTE, LAG() partitioned by region, window share-of-total per year.

## Q09 - Customer lifetime value (historical, profit-based) with deciles

`database/queries/q09_customer_lifetime_value.sql`

- **Business question:** How much profit has each customer generated, and who are the top 10 %?
- **Why it matters:** Sets how much we can afford to spend to acquire or retain a customer.
- **Definition:** CLV here = cumulative PROFIT from completed orders (observed, not predicted).
- **SQL techniques:** CTE, NTILE(10), date arithmetic; the decile is computed over ALL customers before LIMIT trims the output to the top 100.

## Q10 - Repeat purchase rate overall and by acquisition year

`database/queries/q10_repeat_purchase_rate.sql`

- **Business question:** What share of customers come back for a second order?
- **Why it matters:** Retention is cheaper than acquisition; falling repeat rates warn of churn.
- **Definition:** repeat customer = 2 or more distinct completed orders.
- **SQL techniques:** CTEs, FILTER clause, ROLLUP to add the overall row.

## Q11 - Average order value (AOV), median order value and basket size by year

`database/queries/q11_average_order_value.sql`

- **Business question:** Are customers spending more per order, or just ordering more often?
- **Why it matters:** AOV is a lever for upsell / bundle / free-shipping-threshold strategy. Mean vs median shows how much bulk orders skew the average.
- **SQL techniques:** Two-level aggregation (line -> order -> year), percentile_cont, ROLLUP.

## Q12 - RFM customer segmentation (Recency, Frequency, Monetary)

`database/queries/q12_rfm_segmentation.sql`

- **Business question:** Which customers are our champions, and which are slipping away?
- **Why it matters:** Lets marketing target each group differently (reward, nurture, win back).
- **Method:** Reference date = day after the last order in the data. R = days since last order, F = number of orders, M = total revenue. Each is scored 1-5 with NTILE (5 = best). Ties are broken deterministically (frequency ties by monetary value) so the Python implementation in src/analytics/rfm.py reproduces these results exactly (see tests).
- **SQL techniques:** Multiple CTEs, NTILE(), CASE segmentation rules, aggregate summary.

## Q13 - Running (cumulative) revenue: all-time and year-to-date

`database/queries/q13_running_sales_totals.sql`

- **Business question:** How is revenue accumulating, and are we ahead of last year's pace at this point?
- **Why it matters:** YTD curves are the standard way to track progress toward annual targets.
- **SQL techniques:** SUM() OVER with an explicit ROWS frame, PARTITION BY year for YTD.

## Q14 - Top 5 products inside each category (ranking within partitions)

`database/queries/q14_rank_products_within_category.sql`

- **Business question:** What are the best sellers in each category?
- **Why it matters:** Category managers need their own leaderboard, not a global one that Technology (high ticket prices) would dominate.
- **SQL techniques:** RANK() and DENSE_RANK() OVER (PARTITION BY ...), CTE + outer filter.

## Q15 - Best-performing months, with a seasonality index

`database/queries/q15_best_performing_periods.sql`

- **Business question:** Which months are our peaks, and how far above a normal month are they?
- **Why it matters:** Tells inventory, staffing and marketing when to ramp up.
- **Definition:** seasonality_index = month revenue / average monthly revenue of that same calendar year (1.00 = average month; 1.40 = 40 % above average). Dividing by the year's own average neutralises overall growth. Years with fewer than 12 months of data are skipped to keep the index fair.
- **Caveat:** in a fast-growing business, late-year months are flattered by growth itself; Q04 (YoY) and the forecasting model give growth-neutral views.
- **SQL techniques:** CTEs, AVG() OVER (PARTITION BY year), RANK(), HAVING-style filtering.

## Q16 - Discount impact on profitability, overall and per category

`database/queries/q16_discount_impact_on_profit.sql`

- **Business question:** At what discount level do we stop making money?
- **Why it matters:** Discounts buy volume but can destroy margin. This finds the break-even point and the categories where deep discounts are most damaging.
- **SQL techniques:** CASE banding, GROUPING SETS (band total + band x category), FILTER.

## Q17 - Customer cohort analysis: quarterly retention

`database/queries/q17_customer_cohort_retention.sql`

- **Business question:** Of the customers we acquired in a given quarter, how many are still buying 1, 2, 3... quarters later?
- **Why it matters:** Shows whether newer cohorts retain better or worse than older ones - the clearest test of whether the business is getting healthier.
- **Notes:** Cohort = quarter of a customer's first completed order. The final quarter in the data is partial (see the data end date), so its retention is understated.
- **SQL techniques:** CTEs, date_trunc, age() arithmetic, DISTINCT activity table, retention %.

## Q18 - Revenue concentration: Pareto / ABC classification of customers

`database/queries/q18_revenue_contribution_by_customer.sql`

- **Business question:** How dependent are we on a small group of customers?
- **Why it matters:** If 20 % of customers drive 80 % of revenue, losing a few top accounts is a serious risk and they deserve dedicated account management.
- **Rule:** Customers sorted by revenue; cumulative share <= 80 % -> A, <= 95 % -> B, remainder -> C.
- **SQL techniques:** Cumulative SUM() OVER with ROWS frame, share-of-total window, CASE, summary.

## Q19 - 3-month and 6-month moving averages of revenue

`database/queries/q19_moving_averages.sql`

- **Business question:** What is the underlying trend once month-to-month noise is smoothed out?
- **Why it matters:** Moving averages reveal direction (and turning points) that raw monthly figures hide; the 3m vs 6m crossover is a simple momentum signal.
- **Note:** The first months have shorter windows (months_in_window shows how many).
- **SQL techniques:** AVG() OVER with ROWS BETWEEN n PRECEDING AND CURRENT ROW.

## Q20 - Declining regions and products: last 12 months vs the 12 months before

`database/queries/q20_declining_products_and_regions.sql`

- **Business question:** Where is revenue falling, and is profit falling with it?
- **Why it matters:** An early-warning list for turnaround plans (pricing, promotion, delisting).
- **Method:** Windows are anchored on the latest order date in the data, not on today's date, so the query stays correct as new data is loaded.
- **SQL techniques:** CTEs, CROSS JOIN to a one-row bounds table, CASE period tagging, UNION ALL, FILTER, ROW_NUMBER() per entity type.

## Q21 - New vs returning customers per month

`database/queries/q21_new_vs_returning_customers.sql`

- **Business question:** Is growth coming from acquiring new customers or from existing ones buying again?
- **Why it matters:** A business living only on new customers is fragile; a healthy mix means acquisition and retention are both working (Power BI page 3).
- **Definition:** A customer is "new" in the month of their first completed order and "returning" in any later month in which they order again.
- **SQL techniques:** CTEs, DISTINCT customer-month table, FILTER, ratio columns.

## Q22 - Return and cancellation rates by category

`database/queries/q22_return_and_cancellation_rates.sql`

- **Business question:** Where are we losing revenue to returns and cancelled orders?
- **Why it matters:** Returns carry reverse-logistics cost; high rates point to quality, listing accuracy or delivery problems.
- **Scope:** Uses vw_sales (ALL statuses) because the other queries exclude these rows.
- **SQL techniques:** FILTER aggregates, ratio columns, ROLLUP for the overall row.

## Q23 - Product affinity (market-basket analysis): which products are bought together?

`database/queries/q23_product_affinity_market_basket.sql`

- **Business question:** Which pairs of products appear in the same order more often than chance?
- **Why it matters:** Powers bundles, cross-sell recommendations and shelf/website placement.
- **Metrics:** support    = share of orders containing both products confidence = P(B in order | A in order) lift       = confidence / P(B); lift > 1 means they co-occur more than chance.
- **Caution:** With few orders per pair, lift is noisy - hence the minimum-support filter.
- **SQL techniques:** CTEs, self-join on order_id with an inequality to avoid mirrored pairs.
