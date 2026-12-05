-- Q10 | Repeat purchase rate overall and by acquisition year
-- Business question : What share of customers come back for a second order?
-- Why it matters    : Retention is cheaper than acquisition; falling repeat rates warn of churn.
-- Definition        : repeat customer = 2 or more distinct completed orders.
-- Techniques        : CTEs, FILTER clause, ROLLUP to add the overall row.
WITH customer_orders AS (
    SELECT customer_key,
           COUNT(DISTINCT order_id)              AS orders,
           EXTRACT(YEAR FROM MIN(order_date))::int AS acquisition_year
    FROM   vw_sales_completed
    GROUP  BY customer_key
)
SELECT COALESCE(acquisition_year::text, 'ALL')                       AS acquisition_year,
       COUNT(*)                                                      AS customers,
       COUNT(*) FILTER (WHERE orders >= 2)                           AS repeat_customers,
       ROUND(100.0 * COUNT(*) FILTER (WHERE orders >= 2) / COUNT(*), 2) AS repeat_rate_pct,
       ROUND(AVG(orders), 2)                                         AS avg_orders_per_customer
FROM   customer_orders
GROUP  BY ROLLUP (acquisition_year)
ORDER  BY acquisition_year NULLS LAST;
