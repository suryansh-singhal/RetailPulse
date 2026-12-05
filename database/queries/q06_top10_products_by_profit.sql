-- Q06 | Top 10 products by profit
-- Business question : Which products actually make the company money?
-- Why it matters    : Profit, not revenue, should drive promotion and shelf-space decisions.
-- Techniques        : Aggregation, window function for share of total profit.
SELECT product_id,
       product_name,
       category,
       ROUND(SUM(profit), 2)                                    AS profit,
       ROUND(SUM(sales), 2)                                     AS revenue,
       ROUND(100 * SUM(profit) / NULLIF(SUM(sales), 0), 2)      AS margin_pct,
       ROUND(100 * SUM(profit) / SUM(SUM(profit)) OVER (), 2)   AS pct_of_total_profit
FROM   vw_sales_completed
GROUP  BY product_id, product_name, category
ORDER  BY profit DESC
LIMIT  10;
