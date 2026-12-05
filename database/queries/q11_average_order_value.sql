-- Q11 | Average order value (AOV), median order value and basket size by year
-- Business question : Are customers spending more per order, or just ordering more often?
-- Why it matters    : AOV is a lever for upsell / bundle / free-shipping-threshold strategy.
--                     Mean vs median shows how much bulk orders skew the average.
-- Techniques        : Two-level aggregation (line -> order -> year), percentile_cont, ROLLUP.
WITH orders AS (
    SELECT order_id, year,
           SUM(sales)    AS order_value,
           SUM(quantity) AS units,
           COUNT(*)      AS lines
    FROM   vw_sales_completed
    GROUP  BY order_id, year
)
SELECT COALESCE(year::text, 'ALL')                                  AS year,
       COUNT(*)                                                     AS orders,
       ROUND(AVG(order_value), 2)                                   AS avg_order_value,
       ROUND(percentile_cont(0.5) WITHIN GROUP (ORDER BY order_value)::numeric, 2) AS median_order_value,
       ROUND(AVG(lines), 2)                                         AS avg_lines_per_order,
       ROUND(AVG(units), 2)                                         AS avg_units_per_order
FROM   orders
GROUP  BY ROLLUP (year)
ORDER  BY year NULLS LAST;
