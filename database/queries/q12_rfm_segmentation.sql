-- Q12 | RFM customer segmentation (Recency, Frequency, Monetary)
-- Business question : Which customers are our champions, and which are slipping away?
-- Why it matters    : Lets marketing target each group differently (reward, nurture, win back).
-- Method            : Reference date = day after the last order in the data.
--                     R = days since last order, F = number of orders, M = total revenue.
--                     Each is scored 1-5 with NTILE (5 = best). Ties are broken deterministically
--                     (frequency ties by monetary value) so the Python implementation in
--                     src/analytics/rfm.py reproduces these results exactly (see tests).
-- Techniques        : Multiple CTEs, NTILE(), CASE segmentation rules, aggregate summary.
WITH ref AS (
    SELECT MAX(order_date) + 1 AS ref_date FROM vw_sales_completed
),
rfm_base AS (
    SELECT s.customer_key,
           (SELECT ref_date FROM ref) - MAX(s.order_date) AS recency_days,
           COUNT(DISTINCT s.order_id)                      AS frequency,
           SUM(s.sales)                                    AS monetary
    FROM   vw_sales_completed s
    GROUP  BY s.customer_key
),
scored AS (
    SELECT *,
           NTILE(5) OVER (ORDER BY recency_days DESC, customer_key)       AS r_score,
           NTILE(5) OVER (ORDER BY frequency, monetary, customer_key)     AS f_score,
           NTILE(5) OVER (ORDER BY monetary, frequency, customer_key)     AS m_score
    FROM   rfm_base
),
segmented AS (
    SELECT *,
           CASE WHEN r_score >= 4 AND f_score >= 4 THEN 'Champions'
                WHEN r_score >= 3 AND f_score >= 3 THEN 'Loyal Customers'
                WHEN r_score >= 4                  THEN 'Potential Loyalists'
                WHEN r_score = 3                   THEN 'Needs Attention'
                WHEN f_score >= 3                  THEN 'At Risk'
                ELSE                                    'Lost Customers' END AS segment
    FROM   scored
)
SELECT segment,
       COUNT(*)                                           AS customers,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct_customers,
       ROUND(SUM(monetary), 2)                            AS revenue,
       ROUND(100 * SUM(monetary) / SUM(SUM(monetary)) OVER (), 1) AS pct_revenue,
       ROUND(AVG(recency_days), 0)                        AS avg_recency_days,
       ROUND(AVG(frequency), 2)                           AS avg_orders,
       ROUND(AVG(monetary), 2)                            AS avg_revenue_per_customer
FROM   segmented
GROUP  BY segment
ORDER  BY revenue DESC;
