-- =====================================================
-- OLIST DATA WAREHOUSE
-- Validacion de integridad OLTP <-> OLAP
-- =====================================================

-- 1. Conteo de filas en todas las tablas OLTP y OLAP
SELECT 'oltp.customers'            AS tabla, COUNT(*) AS filas FROM oltp.customers
UNION ALL SELECT 'oltp.sellers',             COUNT(*) FROM oltp.sellers
UNION ALL SELECT 'oltp.category_translation',COUNT(*) FROM oltp.category_translation
UNION ALL SELECT 'oltp.products',            COUNT(*) FROM oltp.products
UNION ALL SELECT 'oltp.orders',              COUNT(*) FROM oltp.orders
UNION ALL SELECT 'oltp.order_items',         COUNT(*) FROM oltp.order_items
UNION ALL SELECT 'oltp.payments',            COUNT(*) FROM oltp.payments
UNION ALL SELECT 'oltp.reviews',             COUNT(*) FROM oltp.reviews
UNION ALL SELECT 'oltp.geolocation',         COUNT(*) FROM oltp.geolocation
UNION ALL SELECT 'olap.dim_date',            COUNT(*) FROM olap.dim_date
UNION ALL SELECT 'olap.dim_customer',        COUNT(*) FROM olap.dim_customer
UNION ALL SELECT 'olap.dim_product',         COUNT(*) FROM olap.dim_product
UNION ALL SELECT 'olap.dim_seller',          COUNT(*) FROM olap.dim_seller
UNION ALL SELECT 'olap.fact_orders',         COUNT(*) FROM olap.fact_orders
UNION ALL SELECT 'olap.fact_order_items',    COUNT(*) FROM olap.fact_order_items;

-- 2. Reconciliacion exacta de conteos y montos monetarios (diferencias deben ser 0)
SELECT
    (SELECT COUNT(*) FROM oltp.orders)           - (SELECT COUNT(*) FROM olap.fact_orders)            AS diff_orders_count,
    (SELECT COUNT(*) FROM oltp.order_items)      - (SELECT COUNT(*) FROM olap.fact_order_items)       AS diff_items_count,
    (SELECT SUM(price) FROM oltp.order_items)    - (SELECT SUM(price) FROM olap.fact_order_items)     AS diff_sum_price,
    (SELECT SUM(freight_value) FROM oltp.order_items) - (SELECT SUM(freight_value) FROM olap.fact_order_items) AS diff_sum_freight,
    (SELECT SUM(payment_value) FROM oltp.payments)    - (SELECT SUM(payment_total) FROM olap.fact_orders)      AS diff_sum_payments;

-- 3. Verificacion de claves foraneas huerfanas en OLAP (todas deben ser 0)
SELECT
    (SELECT COUNT(*) FROM olap.fact_order_items f LEFT JOIN olap.dim_date d     ON f.order_date  = d.date_key    WHERE d.date_key IS NULL)    AS orphan_foi_date,
    (SELECT COUNT(*) FROM olap.fact_order_items f LEFT JOIN olap.dim_customer c ON f.customer_id = c.customer_id WHERE c.customer_id IS NULL) AS orphan_foi_customer,
    (SELECT COUNT(*) FROM olap.fact_order_items f LEFT JOIN olap.dim_product p  ON f.product_id  = p.product_id  WHERE p.product_id IS NULL)  AS orphan_foi_product,
    (SELECT COUNT(*) FROM olap.fact_order_items f LEFT JOIN olap.dim_seller s   ON f.seller_id   = s.seller_id   WHERE s.seller_id IS NULL)   AS orphan_foi_seller,
    (SELECT COUNT(*) FROM olap.fact_orders f      LEFT JOIN olap.dim_date d     ON f.order_date  = d.date_key    WHERE d.date_key IS NULL)    AS orphan_fo_date,
    (SELECT COUNT(*) FROM olap.fact_orders f      LEFT JOIN olap.dim_customer c ON f.customer_id = c.customer_id WHERE c.customer_id IS NULL) AS orphan_fo_customer;

-- 4. Consistencia demografica de atributos sinteticos por persona real (debe ser 0 inconsistencias)
SELECT
    COUNT(*) FILTER (WHERE distinct_sex > 1)   AS clientes_con_sexo_inconsistente,
    COUNT(*) FILTER (WHERE distinct_birth > 1) AS clientes_con_fecha_nac_inconsistente
FROM (
    SELECT
        customer_unique_id,
        COUNT(DISTINCT sex)        AS distinct_sex,
        COUNT(DISTINCT birth_date) AS distinct_birth
    FROM olap.dim_customer
    GROUP BY customer_unique_id
) t;
