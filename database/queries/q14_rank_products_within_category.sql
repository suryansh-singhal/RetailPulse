-- Q14 | Top 5 products inside each category (ranking within partitions)
-- Business question : What are the best sellers in each category?
-- Why it matters    : Category managers need their own leaderboard, not a global one that
--                     Technology (high ticket prices) would dominate.
-- Techniques        : RANK() and DENSE_RANK() OVER (PARTITION BY ...), CTE + outer filter.
WITH product_rev AS (
    SELECT category, product_id, product_name,
           SUM(sales) AS revenue, SUM(profit) AS profit
    FROM   vw_sales_completed
    GROUP  BY category, product_id, product_name
),
ranked AS (
    SELECT *,
           RANK()       OVER (PARTITION BY category ORDER BY revenue DESC) AS revenue_rank,
           DENSE_RANK() OVER (PARTITION BY category ORDER BY profit DESC)  AS profit_rank
    FROM   product_rev
)
SELECT category, revenue_rank, product_name,
       ROUND(revenue, 2) AS revenue,
       ROUND(profit, 2)  AS profit,
       ROUND(100 * profit / NULLIF(revenue, 0), 2) AS margin_pct,
       profit_rank
FROM   ranked
WHERE  revenue_rank <= 5
ORDER  BY category, revenue_rank;
