-- Q16 | Discount impact on profitability, overall and per category
-- Business question : At what discount level do we stop making money?
-- Why it matters    : Discounts buy volume but can destroy margin. This finds the break-even point
--                     and the categories where deep discounts are most damaging.
-- Techniques        : CASE banding, GROUPING SETS (band total + band x category), FILTER.
WITH banded AS (
    SELECT category, sales, profit,
           CASE WHEN discount = 0    THEN '0 No discount'
                WHEN discount <= 0.10 THEN '1 Up to 10%'
                WHEN discount <= 0.20 THEN '2 11-20%'
                WHEN discount <= 0.30 THEN '3 21-30%'
                ELSE                       '4 Over 30%' END AS discount_band
    FROM   vw_sales_completed
)
SELECT discount_band,
       COALESCE(category, 'ALL CATEGORIES')                        AS category,
       COUNT(*)                                                    AS order_lines,
       ROUND(SUM(sales), 2)                                        AS revenue,
       ROUND(SUM(profit), 2)                                       AS profit,
       ROUND(100 * SUM(profit) / NULLIF(SUM(sales), 0), 2)         AS margin_pct,
       ROUND(100.0 * COUNT(*) FILTER (WHERE profit < 0) / COUNT(*), 1) AS pct_lines_loss_making
FROM   banded
GROUP  BY GROUPING SETS ((discount_band), (discount_band, category))
ORDER  BY discount_band, (category IS NOT NULL), category;
