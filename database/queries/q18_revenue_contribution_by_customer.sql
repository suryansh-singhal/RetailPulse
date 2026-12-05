-- Q18 | Revenue concentration: Pareto / ABC classification of customers
-- Business question : How dependent are we on a small group of customers?
-- Why it matters    : If 20 % of customers drive 80 % of revenue, losing a few top accounts is a
--                     serious risk and they deserve dedicated account management.
-- Rule              : Customers sorted by revenue; cumulative share <= 80 % -> A, <= 95 % -> B,
--                     remainder -> C.
-- Techniques        : Cumulative SUM() OVER with ROWS frame, share-of-total window, CASE, summary.
WITH customer_rev AS (
    SELECT customer_key, SUM(sales) AS revenue
    FROM   vw_sales_completed
    GROUP  BY customer_key
),
ranked AS (
    SELECT customer_key, revenue,
           SUM(revenue) OVER (ORDER BY revenue DESC, customer_key
                              ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
             / SUM(revenue) OVER () AS cumulative_share
    FROM   customer_rev
),
classed AS (
    SELECT *, CASE WHEN cumulative_share <= 0.80 THEN 'A (top 80% of revenue)'
                   WHEN cumulative_share <= 0.95 THEN 'B (next 15%)'
                   ELSE                               'C (last 5%)' END AS abc_class
    FROM   ranked
)
SELECT abc_class,
       COUNT(*)                                                AS customers,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)      AS pct_of_customers,
       ROUND(SUM(revenue), 2)                                  AS revenue,
       ROUND(100 * SUM(revenue) / SUM(SUM(revenue)) OVER (), 1) AS pct_of_revenue,
       ROUND(AVG(revenue), 2)                                  AS avg_revenue_per_customer
FROM   classed
GROUP  BY abc_class
ORDER  BY abc_class;
