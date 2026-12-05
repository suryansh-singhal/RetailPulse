-- Q20 | Declining regions and products: last 12 months vs the 12 months before
-- Business question : Where is revenue falling, and is profit falling with it?
-- Why it matters    : An early-warning list for turnaround plans (pricing, promotion, delisting).
-- Method            : Windows are anchored on the latest order date in the data, not on today's date,
--                     so the query stays correct as new data is loaded.
--                     Regions: all are listed. Products: the 10 steepest declines (min. 3 units
--                     in the prior period to avoid noise from tiny sellers).
-- Techniques        : CTEs, CROSS JOIN to a one-row bounds table, CASE period tagging,
--                     UNION ALL, FILTER, ROW_NUMBER() per entity type.
WITH bounds AS (
    SELECT MAX(order_date) AS max_date FROM vw_sales_completed
),
tagged AS (
    SELECT s.*,
           CASE WHEN s.order_date >  b.max_date - INTERVAL '1 year' THEN 'recent'
                WHEN s.order_date >  b.max_date - INTERVAL '2 years' THEN 'prior' END AS period
    FROM   vw_sales_completed s CROSS JOIN bounds b
),
entities AS (
    SELECT 'Region'  AS entity_type, region       AS entity, period, sales, profit, quantity FROM tagged WHERE period IS NOT NULL
    UNION ALL
    SELECT 'Product' AS entity_type, product_name AS entity, period, sales, profit, quantity FROM tagged WHERE period IS NOT NULL
),
agg AS (
    SELECT entity_type, entity,
           SUM(sales)  FILTER (WHERE period = 'recent') AS recent_revenue,
           SUM(sales)  FILTER (WHERE period = 'prior')  AS prior_revenue,
           SUM(profit) FILTER (WHERE period = 'recent') AS recent_profit,
           SUM(profit) FILTER (WHERE period = 'prior')  AS prior_profit,
           SUM(quantity) FILTER (WHERE period = 'prior') AS prior_units
    FROM   entities
    GROUP  BY entity_type, entity
),
growth AS (
    SELECT *,
           100 * (COALESCE(recent_revenue, 0) - prior_revenue) / NULLIF(prior_revenue, 0) AS revenue_growth_pct,
           100 * (COALESCE(recent_profit, 0)  - prior_profit)  / NULLIF(prior_profit, 0)  AS profit_growth_pct
    FROM   agg
    WHERE  prior_revenue > 0 AND (entity_type = 'Region' OR prior_units >= 3)
),
numbered AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY entity_type ORDER BY revenue_growth_pct) AS decline_rank
    FROM   growth
)
SELECT entity_type, entity,
       ROUND(prior_revenue, 2)  AS prior_12m_revenue,
       ROUND(COALESCE(recent_revenue, 0), 2) AS recent_12m_revenue,
       ROUND(revenue_growth_pct, 1)          AS revenue_growth_pct,
       ROUND(profit_growth_pct, 1)           AS profit_growth_pct,
       CASE WHEN revenue_growth_pct <= -10 THEN 'Declining'
            WHEN revenue_growth_pct <   0  THEN 'Softening'
            ELSE 'Growing' END               AS status
FROM   numbered
WHERE  entity_type = 'Region' OR decline_rank <= 10
ORDER  BY entity_type, revenue_growth_pct;
