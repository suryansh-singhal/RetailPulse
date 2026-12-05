-- Q03 | Month-over-month (MoM) revenue growth
-- Business question : Is revenue accelerating or slowing from one month to the next?
-- Why it matters    : MoM growth flags sudden drops (stock-outs, campaign gaps) early.
--                     Note it is distorted by seasonality - read it together with Q04 (YoY).
-- Techniques        : CTE, LAG() window function, NULLIF.
WITH monthly AS (
    SELECT date_trunc('month', order_date)::date AS month_start,
           SUM(sales)  AS revenue,
           SUM(profit) AS profit
    FROM   vw_sales_completed
    GROUP  BY 1
)
SELECT month_start,
       ROUND(revenue, 2)                                              AS revenue,
       ROUND(LAG(revenue) OVER (ORDER BY month_start), 2)             AS previous_month_revenue,
       ROUND(100 * (revenue - LAG(revenue) OVER (ORDER BY month_start))
             / NULLIF(LAG(revenue) OVER (ORDER BY month_start), 0), 2) AS mom_growth_pct
FROM   monthly
ORDER  BY month_start;
