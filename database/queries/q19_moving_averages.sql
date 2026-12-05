-- Q19 | 3-month and 6-month moving averages of revenue
-- Business question : What is the underlying trend once month-to-month noise is smoothed out?
-- Why it matters    : Moving averages reveal direction (and turning points) that raw monthly figures
--                   hide; the 3m vs 6m crossover is a simple momentum signal.
-- Note              : The first months have shorter windows (months_in_window shows how many).
-- Techniques        : AVG() OVER with ROWS BETWEEN n PRECEDING AND CURRENT ROW.
WITH monthly AS (
    SELECT date_trunc('month', order_date)::date AS month_start,
           SUM(sales) AS revenue
    FROM   vw_sales_completed
    GROUP  BY 1
)
SELECT month_start,
       ROUND(revenue, 2) AS revenue,
       ROUND(AVG(revenue) OVER (ORDER BY month_start ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS moving_avg_3m,
       ROUND(AVG(revenue) OVER (ORDER BY month_start ROWS BETWEEN 5 PRECEDING AND CURRENT ROW), 2) AS moving_avg_6m,
       COUNT(*) OVER (ORDER BY month_start ROWS BETWEEN 5 PRECEDING AND CURRENT ROW)              AS months_in_window,
       CASE WHEN AVG(revenue) OVER (ORDER BY month_start ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
                 > AVG(revenue) OVER (ORDER BY month_start ROWS BETWEEN 5 PRECEDING AND CURRENT ROW)
            THEN 'Momentum up' ELSE 'Momentum down' END AS trend_signal
FROM   monthly
ORDER  BY month_start;
