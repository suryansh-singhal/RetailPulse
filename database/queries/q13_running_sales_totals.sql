-- Q13 | Running (cumulative) revenue: all-time and year-to-date
-- Business question : How is revenue accumulating, and are we ahead of last year's pace at this point?
-- Why it matters    : YTD curves are the standard way to track progress toward annual targets.
-- Techniques        : SUM() OVER with an explicit ROWS frame, PARTITION BY year for YTD.
WITH monthly AS (
    SELECT date_trunc('month', order_date)::date AS month_start,
           EXTRACT(YEAR FROM order_date)::int    AS year,
           SUM(sales) AS revenue
    FROM   vw_sales_completed
    GROUP  BY 1, 2
)
SELECT month_start,
       year,
       ROUND(revenue, 2) AS revenue,
       ROUND(SUM(revenue) OVER (ORDER BY month_start
                                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW), 2) AS running_total_all_time,
       ROUND(SUM(revenue) OVER (PARTITION BY year ORDER BY month_start
                                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW), 2) AS year_to_date
FROM   monthly
ORDER  BY month_start;
