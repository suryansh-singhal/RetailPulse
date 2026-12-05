-- Q07 | Category and sub-category performance
-- Business question : Which parts of the catalogue earn their keep, and which dilute margin?
-- Why it matters    : Guides range, pricing and discount policy by sub-category.
-- Techniques        : CTE, window SUM() OVER (PARTITION BY ...), RANK() on margin.
WITH sub AS (
    SELECT category, subcategory,
           SUM(sales) AS revenue, SUM(profit) AS profit, SUM(quantity) AS units
    FROM   vw_sales_completed
    GROUP  BY category, subcategory
)
SELECT category,
       subcategory,
       ROUND(revenue, 2)                                          AS revenue,
       ROUND(profit, 2)                                           AS profit,
       ROUND(100 * profit / NULLIF(revenue, 0), 2)                AS margin_pct,
       units,
       ROUND(100 * revenue / SUM(revenue) OVER (PARTITION BY category), 2) AS pct_of_category_revenue,
       ROUND(100 * revenue / SUM(revenue) OVER (), 2)             AS pct_of_total_revenue,
       RANK() OVER (ORDER BY profit / NULLIF(revenue, 0) DESC)    AS margin_rank
FROM   sub
ORDER  BY category, revenue DESC;
