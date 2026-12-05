-- Q08 | Regional sales comparison by year with growth and share
-- Business question : Which regions are growing, which are shrinking, and how profitable is each?
-- Why it matters    : Drives regional budgets, store openings and sales-team targets.
-- Caution           : The last year in the data is PARTIAL (see months_of_data), so its YoY growth
--                     compares 10 months with 12 and is understated. Q20 compares equal 12-month windows.
-- Techniques        : CTE, LAG() partitioned by region, window share-of-total per year.
WITH region_year AS (
    SELECT region, year,
           SUM(sales)  AS revenue,
           SUM(profit) AS profit,
           COUNT(DISTINCT order_id)    AS orders,
           COUNT(DISTINCT customer_key) AS customers,
           COUNT(DISTINCT month)        AS months_of_data
    FROM   vw_sales_completed
    GROUP  BY region, year
)
SELECT region,
       year,
       ROUND(revenue, 2)                                       AS revenue,
       ROUND(profit, 2)                                        AS profit,
       ROUND(100 * profit / NULLIF(revenue, 0), 2)             AS margin_pct,
       orders,
       customers,
       months_of_data,
       ROUND(100 * revenue / SUM(revenue) OVER (PARTITION BY year), 2) AS pct_of_year_revenue,
       ROUND(100 * (revenue - LAG(revenue) OVER (PARTITION BY region ORDER BY year))
             / NULLIF(LAG(revenue) OVER (PARTITION BY region ORDER BY year), 0), 2) AS yoy_growth_pct
FROM   region_year
ORDER  BY region, year;
