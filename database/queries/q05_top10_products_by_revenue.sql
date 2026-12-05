-- Q05 | Top 10 products by revenue
-- Business question : Which products bring in the most money?
-- Why it matters    : Protect availability and pricing of the revenue drivers.
--                     Compare with Q06: high revenue does not always mean high profit.
-- Techniques        : Join, aggregation, window SUM() OVER () for share of total, LIMIT.
SELECT product_id,
       product_name,
       category,
       SUM(quantity)                                            AS units_sold,
       ROUND(SUM(sales), 2)                                     AS revenue,
       ROUND(SUM(profit), 2)                                    AS profit,
       ROUND(100 * SUM(profit) / NULLIF(SUM(sales), 0), 2)      AS margin_pct,
       ROUND(100 * SUM(sales) / SUM(SUM(sales)) OVER (), 2)     AS pct_of_total_revenue
FROM   vw_sales_completed
GROUP  BY product_id, product_name, category
ORDER  BY revenue DESC
LIMIT  10;
