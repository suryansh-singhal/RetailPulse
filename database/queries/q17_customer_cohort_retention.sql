-- Q17 | Customer cohort analysis: quarterly retention
-- Business question : Of the customers we acquired in a given quarter, how many are still buying
--                     1, 2, 3... quarters later?
-- Why it matters    : Shows whether newer cohorts retain better or worse than older ones - the
--                     clearest test of whether the business is getting healthier.
-- Notes             : Cohort = quarter of a customer's first completed order. The final quarter in
--                     the data is partial (see the data end date), so its retention is understated.
-- Techniques        : CTEs, date_trunc, age() arithmetic, DISTINCT activity table, retention %.
WITH first_order AS (
    SELECT customer_key,
           date_trunc('quarter', MIN(order_date))::date AS cohort_quarter
    FROM   vw_sales_completed
    GROUP  BY customer_key
),
activity AS (
    SELECT DISTINCT customer_key,
           date_trunc('quarter', order_date)::date AS activity_quarter
    FROM   vw_sales_completed
),
cohort_size AS (
    SELECT cohort_quarter, COUNT(*) AS cohort_customers
    FROM   first_order
    GROUP  BY cohort_quarter
)
SELECT f.cohort_quarter,
       (EXTRACT(YEAR  FROM age(a.activity_quarter, f.cohort_quarter)) * 4
        + EXTRACT(MONTH FROM age(a.activity_quarter, f.cohort_quarter)) / 3)::int AS quarters_since_first,
       cs.cohort_customers,
       COUNT(*)                                              AS active_customers,
       ROUND(100.0 * COUNT(*) / cs.cohort_customers, 1)      AS retention_pct
FROM   first_order f
JOIN   activity    a  ON a.customer_key = f.customer_key
JOIN   cohort_size cs ON cs.cohort_quarter = f.cohort_quarter
GROUP  BY f.cohort_quarter, quarters_since_first, cs.cohort_customers
ORDER  BY f.cohort_quarter, quarters_since_first;
