-- Q04 | Year-over-year (YoY) growth, month vs same month last year
-- Business question : Are we growing compared with the same period last year?
-- Why it matters    : YoY removes seasonality, so it is the fairest growth measure for retail.
-- Techniques        : CTE, self-join on date arithmetic (robust to missing months, unlike LAG(12)).
WITH monthly AS (
    SELECT date_trunc('month', order_date)::date AS month_start,
           SUM(sales) AS revenue,
           SUM(profit) AS profit
    FROM   vw_sales_completed
    GROUP  BY 1
)
SELECT cur.month_start,
       ROUND(cur.revenue, 2)  AS revenue,
       ROUND(prev.revenue, 2) AS revenue_same_month_last_year,
       ROUND(100 * (cur.revenue - prev.revenue) / NULLIF(prev.revenue, 0), 2) AS yoy_growth_pct,
       ROUND(100 * (cur.profit  - prev.profit)  / NULLIF(prev.profit, 0), 2)  AS yoy_profit_growth_pct
FROM   monthly cur
LEFT   JOIN monthly prev ON prev.month_start = (cur.month_start - INTERVAL '1 year')::date
ORDER  BY cur.month_start;
