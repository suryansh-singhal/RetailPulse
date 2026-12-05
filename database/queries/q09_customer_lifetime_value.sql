-- Q09 | Customer lifetime value (historical, profit-based) with deciles
-- Business question : How much profit has each customer generated, and who are the top 10 %?
-- Why it matters    : Sets how much we can afford to spend to acquire or retain a customer.
-- Definition        : CLV here = cumulative PROFIT from completed orders (observed, not predicted).
-- Techniques        : CTE, NTILE(10), date arithmetic; the decile is computed over ALL customers
--                     before LIMIT trims the output to the top 100.
WITH customer AS (
    SELECT customer_key, customer_id, customer_name,
           COUNT(DISTINCT order_id) AS orders,
           SUM(sales)               AS revenue,
           SUM(profit)              AS profit,
           MIN(order_date)          AS first_order,
           MAX(order_date)          AS last_order
    FROM   vw_sales_completed
    GROUP  BY customer_key, customer_id, customer_name
)
SELECT customer_id,
       customer_name,
       orders,
       ROUND(revenue, 2)               AS revenue,
       ROUND(profit, 2)                AS lifetime_profit,
       ROUND(revenue / orders, 2)      AS avg_order_value,
       (last_order - first_order)      AS active_days,
       NTILE(10) OVER (ORDER BY profit DESC) AS clv_decile
FROM   customer
ORDER  BY profit DESC
LIMIT  100;
