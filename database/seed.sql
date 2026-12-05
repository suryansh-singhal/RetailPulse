-- =============================================================================
-- RetailPulse - bulk load of the processed star-schema CSVs.
-- Run from the PROJECT ROOT (the \copy paths are relative to your shell's cwd):
--     psql -U retailpulse -d retailpulse -f database/schema.sql
--     psql -U retailpulse -d retailpulse -f database/seed.sql
-- (python main.py load-db does the same thing through psycopg2.)
-- Dimensions are loaded first so the fact table's foreign keys resolve.
-- =============================================================================

\echo 'Loading dimensions...'
\copy dim_date     FROM 'data/processed/dim_date.csv'     WITH (FORMAT csv, HEADER true)
\copy dim_region   FROM 'data/processed/dim_region.csv'   WITH (FORMAT csv, HEADER true)
\copy dim_customer FROM 'data/processed/dim_customer.csv' WITH (FORMAT csv, HEADER true)
\copy dim_product  FROM 'data/processed/dim_product.csv'  WITH (FORMAT csv, HEADER true)

\echo 'Loading fact table...'
\copy fact_sales   FROM 'data/processed/fact_sales.csv'   WITH (FORMAT csv, HEADER true)

ANALYZE;

\echo 'Row counts:'
SELECT 'dim_date' AS tbl, COUNT(*) FROM dim_date
UNION ALL SELECT 'dim_customer', COUNT(*) FROM dim_customer
UNION ALL SELECT 'dim_product',  COUNT(*) FROM dim_product
UNION ALL SELECT 'dim_region',   COUNT(*) FROM dim_region
UNION ALL SELECT 'fact_sales',   COUNT(*) FROM fact_sales;
