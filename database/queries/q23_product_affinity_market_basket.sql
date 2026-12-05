-- Q23 | Product affinity (market-basket analysis): which products are bought together?
-- Business question : Which pairs of products appear in the same order more often than chance?
-- Why it matters    : Powers bundles, cross-sell recommendations and shelf/website placement.
-- Metrics           : support    = share of orders containing both products
--                     confidence = P(B in order | A in order)
--                     lift       = confidence / P(B); lift > 1 means they co-occur more than chance.
-- Caution           : With few orders per pair, lift is noisy - hence the minimum-support filter.
-- Techniques        : CTEs, self-join on order_id with an inequality to avoid mirrored pairs.
WITH basket AS (
    SELECT DISTINCT order_id, product_key FROM vw_sales_completed
),
totals AS (SELECT COUNT(DISTINCT order_id) AS n_orders FROM basket),
product_orders AS (
    SELECT product_key, COUNT(*) AS orders_with_product FROM basket GROUP BY product_key
),
pairs AS (
    SELECT a.product_key AS product_a, b.product_key AS product_b, COUNT(*) AS orders_together
    FROM   basket a
    JOIN   basket b ON a.order_id = b.order_id AND a.product_key < b.product_key
    GROUP  BY a.product_key, b.product_key
    HAVING COUNT(*) >= 3
)
SELECT pa.product_name AS product_a,
       pb.product_name AS product_b,
       p.orders_together,
       ROUND(100.0 * p.orders_together / t.n_orders, 3)                      AS support_pct,
       ROUND(100.0 * p.orders_together / oa.orders_with_product, 1)          AS confidence_a_to_b_pct,
       ROUND((p.orders_together::numeric / t.n_orders)
             / ((oa.orders_with_product::numeric / t.n_orders)
                * (ob.orders_with_product::numeric / t.n_orders)), 2)        AS lift
FROM   pairs p
CROSS  JOIN totals t
JOIN   product_orders oa ON oa.product_key = p.product_a
JOIN   product_orders ob ON ob.product_key = p.product_b
JOIN   dim_product pa    ON pa.product_key = p.product_a
JOIN   dim_product pb    ON pb.product_key = p.product_b
ORDER  BY lift DESC, orders_together DESC
LIMIT  15;
