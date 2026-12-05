-- Q01 | Headline KPIs: revenue, profit, margin, orders, customers, AOV
-- Business question : How big is the business and how profitable is it overall?
-- Why it matters    : These are the numbers on every executive dashboard (Power BI page 1).
-- Techniques        : Aggregation, COUNT(DISTINCT), NULLIF for safe division.
-- Scope             : Completed orders only (vw_sales_completed). Returned/Cancelled are excluded.
SELECT ROUND(SUM(sales), 2)                                   AS total_revenue,
       ROUND(SUM(profit), 2)                                  AS total_profit,
       ROUND(100 * SUM(profit) / NULLIF(SUM(sales), 0), 2)    AS profit_margin_pct,
       COUNT(DISTINCT order_id)                               AS total_orders,
       COUNT(DISTINCT customer_key)                           AS total_customers,
       SUM(quantity)                                          AS units_sold,
       ROUND(SUM(sales) / COUNT(DISTINCT order_id), 2)        AS avg_order_value
FROM   vw_sales_completed;
