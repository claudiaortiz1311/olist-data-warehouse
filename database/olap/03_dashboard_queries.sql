-- =====================================================
-- OLIST DATA WAREHOUSE
-- Consultas analiticas para Metabase (Schema: olap)
-- Regla: una metrica, una sola formula.
--   * Ventas (GMV entregado) = SUM(f.total_item) con f.order_status = 'delivered'
--   * Clientes unicos        = COUNT(DISTINCT c.customer_unique_id)
-- Sintaxis Metabase: [[ AND ... = {{variable}} ]] para filtros opcionales.
-- =====================================================

-- =====================================================
-- TAB 1: KPIs EJECUTIVOS (Visualizacion: Numero)
-- =====================================================

-- 1.1 Ventas Totales (R$)
SELECT
    ROUND(SUM(f.total_item), 2) AS ventas_totales
FROM olap.fact_order_items f
JOIN olap.dim_date d     ON f.order_date  = d.date_key
JOIN olap.dim_customer c ON f.customer_id = c.customer_id
JOIN olap.dim_product p  ON f.product_id  = p.product_id
WHERE f.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]]
  [[AND p.category = {{categoria}}]];

-- 1.2 Cantidad de Ordenes Entregadas
SELECT
    COUNT(DISTINCT f.order_id) AS total_ordenes
FROM olap.fact_order_items f
JOIN olap.dim_date d     ON f.order_date  = d.date_key
JOIN olap.dim_customer c ON f.customer_id = c.customer_id
JOIN olap.dim_product p  ON f.product_id  = p.product_id
WHERE f.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]]
  [[AND p.category = {{categoria}}]];

-- 1.3 Ticket Promedio por Orden (R$)
SELECT
    ROUND(SUM(f.total_item) / NULLIF(COUNT(DISTINCT f.order_id), 0), 2) AS ticket_promedio
FROM olap.fact_order_items f
JOIN olap.dim_date d     ON f.order_date  = d.date_key
JOIN olap.dim_customer c ON f.customer_id = c.customer_id
JOIN olap.dim_product p  ON f.product_id  = p.product_id
WHERE f.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]]
  [[AND p.category = {{categoria}}]];

-- 1.4 Clientes Unicos
SELECT
    COUNT(DISTINCT c.customer_unique_id) AS clientes_unicos
FROM olap.fact_order_items f
JOIN olap.dim_date d     ON f.order_date  = d.date_key
JOIN olap.dim_customer c ON f.customer_id = c.customer_id
JOIN olap.dim_product p  ON f.product_id  = p.product_id
WHERE f.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]]
  [[AND p.category = {{categoria}}]];

-- 1.5 Puntaje Promedio de Resenas (1 a 5)
SELECT
    ROUND(AVG(fo.review_score), 2) AS score_promedio
FROM olap.fact_orders fo
JOIN olap.dim_date d     ON fo.order_date  = d.date_key
JOIN olap.dim_customer c ON fo.customer_id = c.customer_id
WHERE fo.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]];

-- 1.6 Porcentaje de Entregas a Tiempo (%)
SELECT
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE fo.is_late = FALSE)
        / NULLIF(COUNT(*) FILTER (WHERE fo.is_late IS NOT NULL), 0),
        2
    ) AS pct_entregas_a_tiempo
FROM olap.fact_orders fo
JOIN olap.dim_date d     ON fo.order_date  = d.date_key
JOIN olap.dim_customer c ON fo.customer_id = c.customer_id
WHERE fo.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]];


-- =====================================================
-- TAB 2: TENDENCIAS (Visualizacion: Lineas / Barras)
-- =====================================================

-- 2.1 Evolucion Mensual de Ventas (Linea)
SELECT
    TO_CHAR(d.date_key, 'YYYY-MM') AS periodo,
    ROUND(SUM(f.total_item), 2)    AS ventas_totales
FROM olap.fact_order_items f
JOIN olap.dim_date d     ON f.order_date  = d.date_key
JOIN olap.dim_customer c ON f.customer_id = c.customer_id
JOIN olap.dim_product p  ON f.product_id  = p.product_id
WHERE f.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]]
  [[AND p.category = {{categoria}}]]
GROUP BY TO_CHAR(d.date_key, 'YYYY-MM')
ORDER BY periodo;

-- 2.2 Evolucion Mensual de Ordenes (Linea)
SELECT
    TO_CHAR(d.date_key, 'YYYY-MM') AS periodo,
    COUNT(DISTINCT f.order_id)     AS total_ordenes
FROM olap.fact_order_items f
JOIN olap.dim_date d     ON f.order_date  = d.date_key
JOIN olap.dim_customer c ON f.customer_id = c.customer_id
JOIN olap.dim_product p  ON f.product_id  = p.product_id
WHERE f.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]]
  [[AND p.category = {{categoria}}]]
GROUP BY TO_CHAR(d.date_key, 'YYYY-MM')
ORDER BY periodo;

-- 2.3 Estacionalidad: Ventas por Mes del Anio (Barras)
SELECT
    d.month                     AS num_mes,
    d.month_name                AS mes,
    ROUND(SUM(f.total_item), 2) AS ventas_totales
FROM olap.fact_order_items f
JOIN olap.dim_date d     ON f.order_date  = d.date_key
JOIN olap.dim_customer c ON f.customer_id = c.customer_id
JOIN olap.dim_product p  ON f.product_id  = p.product_id
WHERE f.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]]
  [[AND p.category = {{categoria}}]]
GROUP BY d.month, d.month_name
ORDER BY d.month;

-- 2.4 Impacto de la Puntualidad de Entrega en la Satisfaccion (Barras)
SELECT
    CASE WHEN fo.is_late THEN 'Con demora' ELSE 'A tiempo' END AS puntualidad,
    COUNT(*)                        AS ordenes,
    ROUND(AVG(fo.delivery_days), 1) AS dias_entrega_prom,
    ROUND(AVG(fo.review_score), 2)  AS review_score_prom
FROM olap.fact_orders fo
JOIN olap.dim_date d     ON fo.order_date  = d.date_key
JOIN olap.dim_customer c ON fo.customer_id = c.customer_id
WHERE fo.order_status = 'delivered'
  AND fo.is_late IS NOT NULL
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]]
GROUP BY 1
ORDER BY review_score_prom DESC;


-- =====================================================
-- TAB 3: RANKING (Visualizacion: Barras Horizontales)
-- =====================================================

-- 3.1 Top 10 Categorias por Ventas
SELECT
    p.category                  AS categoria,
    ROUND(SUM(f.total_item), 2) AS ventas_totales,
    COUNT(DISTINCT f.order_id)  AS ordenes
FROM olap.fact_order_items f
JOIN olap.dim_date d     ON f.order_date  = d.date_key
JOIN olap.dim_customer c ON f.customer_id = c.customer_id
JOIN olap.dim_product p  ON f.product_id  = p.product_id
WHERE f.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]]
GROUP BY p.category
ORDER BY ventas_totales DESC
LIMIT 10;

-- 3.2 Top 10 Vendedores (Sellers) por Ventas
SELECT
    LEFT(s.seller_id, 8) || ' (' || s.city || '-' || s.state || ')' AS vendedor,
    ROUND(SUM(f.total_item), 2) AS ventas_totales,
    COUNT(DISTINCT f.order_id)  AS ordenes
FROM olap.fact_order_items f
JOIN olap.dim_date d     ON f.order_date  = d.date_key
JOIN olap.dim_customer c ON f.customer_id = c.customer_id
JOIN olap.dim_product p  ON f.product_id  = p.product_id
JOIN olap.dim_seller s   ON f.seller_id   = s.seller_id
WHERE f.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]]
  [[AND p.category = {{categoria}}]]
GROUP BY s.seller_id, s.city, s.state
ORDER BY ventas_totales DESC
LIMIT 10;

-- 3.3 Top 10 Estados de Clientes por Ventas
SELECT
    c.state                     AS estado,
    ROUND(SUM(f.total_item), 2) AS ventas_totales,
    COUNT(DISTINCT f.order_id)  AS ordenes
FROM olap.fact_order_items f
JOIN olap.dim_date d     ON f.order_date  = d.date_key
JOIN olap.dim_customer c ON f.customer_id = c.customer_id
JOIN olap.dim_product p  ON f.product_id  = p.product_id
WHERE f.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND p.category = {{categoria}}]]
GROUP BY c.state
ORDER BY ventas_totales DESC
LIMIT 10;


-- =====================================================
-- TAB 4: SEGMENTACION (Visualizacion: Dona / Barras / Mapa)
-- =====================================================

-- 4.1 Ventas por Medio de Pago Principal (Dona)
SELECT
    fo.payment_type                 AS medio_pago,
    ROUND(SUM(fo.payment_total), 2) AS monto_pagado,
    COUNT(*)                        AS ordenes
FROM olap.fact_orders fo
JOIN olap.dim_date d     ON fo.order_date  = d.date_key
JOIN olap.dim_customer c ON fo.customer_id = c.customer_id
WHERE fo.order_status = 'delivered'
  AND fo.payment_total IS NOT NULL
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]]
GROUP BY 1
ORDER BY monto_pagado DESC;

-- 4.2 Ventas por Rango Etario y Sexo (Datos Sinteticos - Barras Agrupadas)
SELECT
    c.age_group                 AS rango_etario,
    c.sex                       AS sexo,
    ROUND(SUM(f.total_item), 2) AS ventas_totales
FROM olap.fact_order_items f
JOIN olap.dim_date d     ON f.order_date  = d.date_key
JOIN olap.dim_customer c ON f.customer_id = c.customer_id
JOIN olap.dim_product p  ON f.product_id  = p.product_id
WHERE f.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND c.state = {{estado}}]]
  [[AND p.category = {{categoria}}]]
GROUP BY c.age_group, c.sex
ORDER BY c.age_group, c.sex;

-- 4.3 Distribucion de Ventas por Estado de Brasil (Tabla / Mapa)
SELECT
    'BR-' || c.state                     AS iso_estado,
    c.state                              AS estado,
    COUNT(DISTINCT c.customer_unique_id) AS clientes_unicos,
    COUNT(DISTINCT f.order_id)           AS ordenes,
    ROUND(SUM(f.total_item), 2)          AS ventas_totales
FROM olap.fact_order_items f
JOIN olap.dim_date d     ON f.order_date  = d.date_key
JOIN olap.dim_customer c ON f.customer_id = c.customer_id
JOIN olap.dim_product p  ON f.product_id  = p.product_id
WHERE f.order_status = 'delivered'
  [[AND d.year = {{anio}}]]
  [[AND p.category = {{categoria}}]]
GROUP BY c.state
ORDER BY ventas_totales DESC;
