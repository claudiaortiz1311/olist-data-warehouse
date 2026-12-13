-- =====================================================
-- OLIST DATA WAREHOUSE
-- OLAP schema: modelo estrella (se ejecuta despues de cargar el OLTP)
-- =====================================================

DROP SCHEMA IF EXISTS olap CASCADE;
CREATE SCHEMA olap;

-- 1. DIM_DATE: una fila por cada dia con compras
CREATE TABLE olap.dim_date AS
SELECT DISTINCT
    order_purchase_timestamp::date                       AS date_key,
    EXTRACT(YEAR    FROM order_purchase_timestamp)::int  AS year,
    EXTRACT(QUARTER FROM order_purchase_timestamp)::int  AS quarter,
    EXTRACT(MONTH   FROM order_purchase_timestamp)::int  AS month,
    TO_CHAR(order_purchase_timestamp, 'FMMonth')         AS month_name,
    EXTRACT(DAY     FROM order_purchase_timestamp)::int  AS day,
    EXTRACT(DOW     FROM order_purchase_timestamp)::int  AS weekday,
    TO_CHAR(order_purchase_timestamp, 'FMDay')           AS weekday_name
FROM oltp.orders
WHERE order_purchase_timestamp IS NOT NULL;

-- 2. DIM_CUSTOMER: una fila por customer_id (Olist crea uno por pedido).
--    customer_unique_id identifica a la persona real: usarlo para contar clientes.
--    Incluye nombre completo del estado, coordenadas promedio por codigo postal (para mapas)
--    y atributos demograficos SIMULADOS agregados por el grupo (referencia: cierre dataset 2018).
CREATE TABLE olap.dim_customer AS
WITH geo_zip AS (
    SELECT
        geolocation_zip_code_prefix AS zip_prefix,
        ROUND(AVG(geolocation_lat), 6) AS lat,
        ROUND(AVG(geolocation_lng), 6) AS lng
    FROM oltp.geolocation
    GROUP BY geolocation_zip_code_prefix
)
SELECT
    c.customer_id,
    c.customer_unique_id,
    INITCAP(c.customer_city) AS city,
    c.customer_state         AS state,
    CASE c.customer_state
        WHEN 'AC' THEN 'AC - Acre'
        WHEN 'AL' THEN 'AL - Alagoas'
        WHEN 'AM' THEN 'AM - Amazonas'
        WHEN 'AP' THEN 'AP - Amapá'
        WHEN 'BA' THEN 'BA - Bahia'
        WHEN 'CE' THEN 'CE - Ceará'
        WHEN 'DF' THEN 'DF - Distrito Federal'
        WHEN 'ES' THEN 'ES - Espírito Santo'
        WHEN 'GO' THEN 'GO - Goiás'
        WHEN 'MA' THEN 'MA - Maranhão'
        WHEN 'MG' THEN 'MG - Minas Gerais'
        WHEN 'MS' THEN 'MS - Mato Grosso do Sul'
        WHEN 'MT' THEN 'MT - Mato Grosso'
        WHEN 'PA' THEN 'PA - Pará'
        WHEN 'PB' THEN 'PB - Paraíba'
        WHEN 'PE' THEN 'PE - Pernambuco'
        WHEN 'PI' THEN 'PI - Piauí'
        WHEN 'PR' THEN 'PR - Paraná'
        WHEN 'RJ' THEN 'RJ - Rio de Janeiro'
        WHEN 'RN' THEN 'RN - Rio Grande do Norte'
        WHEN 'RO' THEN 'RO - Rondônia'
        WHEN 'RR' THEN 'RR - Roraima'
        WHEN 'RS' THEN 'RS - Rio Grande do Sul'
        WHEN 'SC' THEN 'SC - Santa Catarina'
        WHEN 'SE' THEN 'SE - Sergipe'
        WHEN 'SP' THEN 'SP - São Paulo'
        WHEN 'TO' THEN 'TO - Tocantins'
        ELSE c.customer_state
    END                      AS state_name,
    g.lat,
    g.lng,
    c.customer_sex           AS sex,
    c.customer_birth_date    AS birth_date,
    EXTRACT(YEAR FROM AGE(DATE '2018-12-31', c.customer_birth_date))::int AS age,
    CASE
        WHEN c.customer_birth_date IS NULL THEN 'Sin dato'
        WHEN EXTRACT(YEAR FROM AGE(DATE '2018-12-31', c.customer_birth_date)) < 26 THEN '18-25'
        WHEN EXTRACT(YEAR FROM AGE(DATE '2018-12-31', c.customer_birth_date)) < 36 THEN '26-35'
        WHEN EXTRACT(YEAR FROM AGE(DATE '2018-12-31', c.customer_birth_date)) < 46 THEN '36-45'
        WHEN EXTRACT(YEAR FROM AGE(DATE '2018-12-31', c.customer_birth_date)) < 61 THEN '46-60'
        ELSE '60+'
    END                      AS age_group
FROM oltp.customers c
LEFT JOIN geo_zip g
    ON c.customer_zip_code_prefix = g.zip_prefix;

-- 3. DIM_PRODUCT: producto + categoria traducida y etiqueta legible sin guiones bajos
CREATE TABLE olap.dim_product AS
SELECT
    p.product_id,
    COALESCE(t.product_category_name_english, p.product_category_name, 'sin_categoria') AS category,
    INITCAP(REPLACE(COALESCE(t.product_category_name_english, p.product_category_name, 'sin_categoria'), '_', ' ')) AS category_name,
    p.product_weight_g AS weight_g,
    (p.product_length_cm * p.product_height_cm * p.product_width_cm) AS volume_cm3
FROM oltp.products p
LEFT JOIN oltp.category_translation t
    ON p.product_category_name = t.product_category_name;

-- 4. DIM_SELLER
CREATE TABLE olap.dim_seller AS
SELECT
    seller_id,
    seller_city  AS city,
    seller_state AS state
FROM oltp.sellers;

-- 5. FACT_ORDER_ITEMS: granularidad = 1 producto dentro de un pedido
--    Pagos y resenas NO van aca: son por pedido y se duplicarian al sumar.
CREATE TABLE olap.fact_order_items AS
SELECT
    oi.order_id,
    oi.order_item_id,
    o.order_purchase_timestamp::date AS order_date,
    o.customer_id,
    oi.product_id,
    oi.seller_id,
    o.order_status,
    oi.price,
    oi.freight_value,
    (oi.price + oi.freight_value) AS total_item
FROM oltp.order_items oi
JOIN oltp.orders o ON oi.order_id = o.order_id;

-- 6. FACT_ORDERS: granularidad = 1 pedido (entregas, pagos y puntaje)
--    payment_type toma el medio de pago principal (mayor monto del pedido).
--    is_late compara fechas (::date) porque order_estimated_delivery_date viene a las 00:00:00.
CREATE TABLE olap.fact_orders AS
SELECT
    o.order_id,
    o.order_purchase_timestamp::date AS order_date,
    o.customer_id,
    o.order_status,
    p.payment_total,
    p.payment_type,
    p.installments,
    r.review_score,
    (o.order_delivered_customer_date::date - o.order_purchase_timestamp::date) AS delivery_days,
    (o.order_delivered_customer_date::date > o.order_estimated_delivery_date::date) AS is_late
FROM oltp.orders o
LEFT JOIN (
    SELECT order_id,
           SUM(payment_value)        AS payment_total,
           (ARRAY_AGG(payment_type ORDER BY payment_value DESC, payment_sequential ASC))[1] AS payment_type,
           MAX(payment_installments) AS installments
    FROM oltp.payments
    GROUP BY order_id
) p ON o.order_id = p.order_id
LEFT JOIN (
    SELECT order_id, ROUND(AVG(review_score), 2) AS review_score
    FROM oltp.reviews
    GROUP BY order_id
) r ON o.order_id = r.order_id
WHERE o.order_purchase_timestamp IS NOT NULL;

-- 7. CLAVES E INDICES (despues del CTAS, para que el ERD de pgAdmin muestre las relaciones y BI consulte rapido)
ALTER TABLE olap.dim_date     ADD PRIMARY KEY (date_key);
ALTER TABLE olap.dim_customer ADD PRIMARY KEY (customer_id);
ALTER TABLE olap.dim_product  ADD PRIMARY KEY (product_id);
ALTER TABLE olap.dim_seller   ADD PRIMARY KEY (seller_id);
ALTER TABLE olap.fact_order_items ADD PRIMARY KEY (order_id, order_item_id);
ALTER TABLE olap.fact_orders      ADD PRIMARY KEY (order_id);

ALTER TABLE olap.fact_order_items
    ADD FOREIGN KEY (order_date)  REFERENCES olap.dim_date(date_key),
    ADD FOREIGN KEY (customer_id) REFERENCES olap.dim_customer(customer_id),
    ADD FOREIGN KEY (product_id)  REFERENCES olap.dim_product(product_id),
    ADD FOREIGN KEY (seller_id)   REFERENCES olap.dim_seller(seller_id);

ALTER TABLE olap.fact_orders
    ADD FOREIGN KEY (order_date)  REFERENCES olap.dim_date(date_key),
    ADD FOREIGN KEY (customer_id) REFERENCES olap.dim_customer(customer_id);

CREATE INDEX idx_foi_order_date ON olap.fact_order_items(order_date);
CREATE INDEX idx_foi_customer   ON olap.fact_order_items(customer_id);
CREATE INDEX idx_foi_product    ON olap.fact_order_items(product_id);
CREATE INDEX idx_foi_seller     ON olap.fact_order_items(seller_id);
CREATE INDEX idx_foi_status     ON olap.fact_order_items(order_status);
CREATE INDEX idx_fo_order_date  ON olap.fact_orders(order_date);
CREATE INDEX idx_fo_customer    ON olap.fact_orders(customer_id);
CREATE INDEX idx_fo_status      ON olap.fact_orders(order_status);