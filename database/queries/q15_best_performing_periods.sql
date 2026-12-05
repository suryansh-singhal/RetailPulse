-- Q15 | Best-performing months, with a seasonality index
-- Business question : Which months are our peaks, and how far above a normal month are they?
-- Why it matters    : Tells inventory, staffing and marketing when to ramp up.
-- Definition        : seasonality_index = month revenue / average monthly revenue of that same
--                     calendar year (1.00 = average month; 1.40 = 40 % above average).
--                     Dividing by the year's own average neutralises overall growth.
--                     Years with fewer than 12 months of data are skipped to keep the index fair.
--                     Caveat: in a fast-growing business, late-year months are flattered by growth
--                     itself; Q04 (YoY) and the forecasting model give growth-neutral views.
-- Techniques        : CTEs, AVG() OVER (PARTITION BY year), RANK(), HAVING-style filtering.
WITH monthly AS (
    SELECT date_trunc('month', order_date)::date AS month_start,
           year,
           SUM(sales) AS revenue
    FROM   vw_sales_completed
    GROUP  BY 1, 2
),
indexed AS (
    SELECT *,
           COUNT(*) OVER (PARTITION BY year)  AS months_in_year,
           revenue / AVG(revenue) OVER (PARTITION BY year) AS seasonality_index
    FROM   monthly
)
SELECT RANK() OVER (ORDER BY seasonality_index DESC) AS rank,
       TO_CHAR(month_start, 'Mon YYYY')              AS month,
       ROUND(revenue, 2)                             AS revenue,
       ROUND(seasonality_index, 2)                   AS seasonality_index
FROM   indexed
WHERE  months_in_year = 12
ORDER  BY rank
LIMIT  10;
