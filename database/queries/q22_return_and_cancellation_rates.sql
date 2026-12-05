-- Q22 | Return and cancellation rates by category
-- Business question : Where are we losing revenue to returns and cancelled orders?
-- Why it matters    : Returns carry reverse-logistics cost; high rates point to quality, listing
--                     accuracy or delivery problems.
-- Scope             : Uses vw_sales (ALL statuses) because the other queries exclude these rows.
-- Techniques        : FILTER aggregates, ratio columns, ROLLUP for the overall row.
SELECT COALESCE(category, 'ALL CATEGORIES')                         AS category,
       COUNT(*)                                                     AS order_lines,
       COUNT(*) FILTER (WHERE order_status = 'Returned')            AS returned_lines,
       COUNT(*) FILTER (WHERE order_status = 'Cancelled')           AS cancelled_lines,
       ROUND(100.0 * COUNT(*) FILTER (WHERE order_status = 'Returned')  / COUNT(*), 2) AS return_rate_pct,
       ROUND(100.0 * COUNT(*) FILTER (WHERE order_status = 'Cancelled') / COUNT(*), 2) AS cancellation_rate_pct,
       ROUND(SUM(sales) FILTER (WHERE order_status = 'Returned'), 2)  AS returned_value,
       ROUND(SUM(sales) FILTER (WHERE order_status = 'Cancelled'), 2) AS cancelled_value
FROM   vw_sales
GROUP  BY ROLLUP (category)
ORDER  BY category NULLS LAST;
