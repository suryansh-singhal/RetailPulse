-- Q02 | Monthly and yearly revenue trend in a single result using ROLLUP
-- Business question : How do revenue and profit move month by month and year by year?
-- Why it matters    : Shows growth and seasonality; the yearly subtotal rows give the annual
--                     picture without a second query.
-- Techniques        : GROUP BY ROLLUP, GROUPING(), CASE for readable period labels.
SELECT CASE WHEN GROUPING(year) = 1  THEN 'ALL YEARS'
            WHEN GROUPING(month) = 1 THEN year::text || ' TOTAL'
            ELSE year::text || '-' || LPAD(month::text, 2, '0') END       AS period,
       ROUND(SUM(sales), 2)                                               AS revenue,
       ROUND(SUM(profit), 2)                                              AS profit,
       ROUND(100 * SUM(profit) / NULLIF(SUM(sales), 0), 2)                AS margin_pct,
       COUNT(DISTINCT order_id)                                           AS orders
FROM   vw_sales_completed
GROUP  BY ROLLUP (year, month)
ORDER  BY year NULLS LAST, month NULLS LAST;
