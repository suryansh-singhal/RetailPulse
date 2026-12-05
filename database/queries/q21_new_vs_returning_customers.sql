-- Q21 | New vs returning customers per month
-- Business question : Is growth coming from acquiring new customers or from existing ones buying again?
-- Why it matters    : A business living only on new customers is fragile; a healthy mix means
--                     acquisition and retention are both working (Power BI page 3).
-- Definition        : A customer is "new" in the month of their first completed order and
--                     "returning" in any later month in which they order again.
-- Techniques        : CTEs, DISTINCT customer-month table, FILTER, ratio columns.
WITH first_order AS (
    SELECT customer_key, date_trunc('month', MIN(order_date))::date AS first_month
    FROM   vw_sales_completed
    GROUP  BY customer_key
),
customer_month AS (
    SELECT DISTINCT s.customer_key,
           date_trunc('month', s.order_date)::date AS order_month,
           f.first_month
    FROM   vw_sales_completed s
    JOIN   first_order f ON f.customer_key = s.customer_key
)
SELECT order_month,
       COUNT(*) FILTER (WHERE order_month = first_month) AS new_customers,
       COUNT(*) FILTER (WHERE order_month > first_month) AS returning_customers,
       COUNT(*)                                          AS active_customers,
       ROUND(100.0 * COUNT(*) FILTER (WHERE order_month > first_month) / COUNT(*), 1) AS pct_returning
FROM   customer_month
GROUP  BY order_month
ORDER  BY order_month;
