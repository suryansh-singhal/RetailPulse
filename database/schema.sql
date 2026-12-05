-- =============================================================================
-- RetailPulse - PostgreSQL star schema
-- Table names are lower-case in PostgreSQL (Fact_Sales == fact_sales).
-- Run:  psql -U retailpulse -d retailpulse -f database/schema.sql
-- =============================================================================

DROP VIEW  IF EXISTS vw_sales_completed;
DROP VIEW  IF EXISTS vw_sales;
DROP TABLE IF EXISTS fact_sales   CASCADE;
DROP TABLE IF EXISTS dim_date     CASCADE;
DROP TABLE IF EXISTS dim_customer CASCADE;
DROP TABLE IF EXISTS dim_product  CASCADE;
DROP TABLE IF EXISTS dim_region   CASCADE;

-- ----------------------------------------------------------------------------
-- Dimensions
-- ----------------------------------------------------------------------------
CREATE TABLE dim_date (
    date_key          INTEGER      PRIMARY KEY,          -- yyyymmdd
    full_date         DATE         NOT NULL UNIQUE,
    year              SMALLINT     NOT NULL,
    quarter           SMALLINT     NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    month             SMALLINT     NOT NULL CHECK (month BETWEEN 1 AND 12),
    month_name        VARCHAR(12)  NOT NULL,
    year_month        CHAR(7)      NOT NULL,             -- 'YYYY-MM'
    week_of_year      SMALLINT     NOT NULL,
    day_of_month      SMALLINT     NOT NULL,
    day_of_week       SMALLINT     NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),  -- 1 = Monday
    day_name          VARCHAR(10)  NOT NULL,
    is_weekend        BOOLEAN      NOT NULL,
    is_festive_season BOOLEAN      NOT NULL              -- October-November
);

CREATE TABLE dim_customer (
    customer_key      INTEGER      PRIMARY KEY,
    customer_id       VARCHAR(20)  NOT NULL UNIQUE,
    customer_name     VARCHAR(100) NOT NULL,
    first_order_date  DATE         NOT NULL,
    cohort_month      CHAR(7)      NOT NULL
);

CREATE TABLE dim_product (
    product_key       INTEGER      PRIMARY KEY,
    product_id        VARCHAR(20)  NOT NULL UNIQUE,
    product_name      VARCHAR(150) NOT NULL,
    category          VARCHAR(50)  NOT NULL,
    subcategory       VARCHAR(50)  NOT NULL,
    avg_unit_price    NUMERIC(12,2) NOT NULL CHECK (avg_unit_price > 0)
);

CREATE TABLE dim_region (
    region_key        INTEGER      PRIMARY KEY,
    region            VARCHAR(20)  NOT NULL,
    state             VARCHAR(50)  NOT NULL,
    city              VARCHAR(50)  NOT NULL,
    CONSTRAINT uq_region_state_city UNIQUE (state, city)
);

-- ----------------------------------------------------------------------------
-- Fact table (grain: one product line within one order)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_sales (
    sales_key         INTEGER      PRIMARY KEY,
    order_id          VARCHAR(20)  NOT NULL,
    order_line_no     SMALLINT     NOT NULL CHECK (order_line_no > 0),
    date_key          INTEGER      NOT NULL REFERENCES dim_date(date_key),
    customer_key      INTEGER      NOT NULL REFERENCES dim_customer(customer_key),
    product_key       INTEGER      NOT NULL REFERENCES dim_product(product_key),
    region_key        INTEGER      NOT NULL REFERENCES dim_region(region_key),
    quantity          INTEGER      NOT NULL CHECK (quantity > 0),
    unit_price        NUMERIC(12,2) NOT NULL CHECK (unit_price > 0),
    discount          NUMERIC(4,2) NOT NULL CHECK (discount BETWEEN 0 AND 1),
    sales             NUMERIC(14,2) NOT NULL,
    cost              NUMERIC(14,2) NOT NULL,
    profit            NUMERIC(14,2) NOT NULL,
    payment_method    VARCHAR(30)  NOT NULL
        CHECK (payment_method IN ('UPI','Credit Card','Debit Card','Net Banking','Cash on Delivery','Wallet','Unknown')),
    order_status      VARCHAR(15)  NOT NULL
        CHECK (order_status IN ('Completed','Returned','Cancelled')),
    is_outlier        BOOLEAN      NOT NULL DEFAULT FALSE,
    CONSTRAINT uq_order_product UNIQUE (order_id, product_key),
    CONSTRAINT ck_sales_formula  CHECK (ABS(sales  - quantity * unit_price * (1 - discount)) < 0.011),
    CONSTRAINT ck_profit_formula CHECK (ABS(profit - (sales - cost)) < 0.011)
);

-- Indexes on every foreign key (join performance) + common filter columns
CREATE INDEX idx_fact_date     ON fact_sales (date_key);
CREATE INDEX idx_fact_customer ON fact_sales (customer_key);
CREATE INDEX idx_fact_product  ON fact_sales (product_key);
CREATE INDEX idx_fact_region   ON fact_sales (region_key);
CREATE INDEX idx_fact_order    ON fact_sales (order_id);
CREATE INDEX idx_fact_status   ON fact_sales (order_status);
CREATE INDEX idx_product_cat   ON dim_product (category, subcategory);
CREATE INDEX idx_region_region ON dim_region (region);
CREATE INDEX idx_date_ym       ON dim_date (year_month);

-- ----------------------------------------------------------------------------
-- Convenience views (denormalised star join)
-- vw_sales            : every order line, all statuses
-- vw_sales_completed  : revenue-recognised lines only (status = 'Completed')
-- ----------------------------------------------------------------------------
CREATE VIEW vw_sales AS
SELECT f.sales_key, f.order_id, f.order_line_no,
       d.full_date AS order_date, d.year, d.quarter, d.month, d.month_name, d.year_month,
       d.day_name, d.is_weekend, d.is_festive_season,
       c.customer_key, c.customer_id, c.customer_name, c.first_order_date, c.cohort_month,
       p.product_key, p.product_id, p.product_name, p.category, p.subcategory,
       r.region_key, r.region, r.state, r.city,
       f.quantity, f.unit_price, f.discount, f.sales, f.cost, f.profit,
       f.payment_method, f.order_status, f.is_outlier
FROM   fact_sales   f
JOIN   dim_date     d ON d.date_key     = f.date_key
JOIN   dim_customer c ON c.customer_key = f.customer_key
JOIN   dim_product  p ON p.product_key  = f.product_key
JOIN   dim_region   r ON r.region_key   = f.region_key;

CREATE VIEW vw_sales_completed AS
SELECT * FROM vw_sales WHERE order_status = 'Completed';
