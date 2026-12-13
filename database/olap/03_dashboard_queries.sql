-- =====================================================
-- OLIST DATA WAREHOUSE
-- Consultas analiticas Dashboard 2.0 para Metabase (Schema: olap)
--
-- Filtros desplegables nativos (Field Filters - type: dimension):
--   * {{fecha}}     -> olap.dim_date.date_key       (Rango / calendario)
--   * {{anio}}      -> olap.dim_date.year           (Dropdown multi-seleccion: 2016, 2017, 2018)
--   * {{estado}}    -> olap.dim_customer.state_name (Dropdown multi-seleccion: SP - São Paulo, ...)
--   * {{categoria}} -> olap.dim_product.category_name (Dropdown multi-seleccion: Health Beauty, ...)
--
-- NOTA TECNICA POSTGRESQL + METABASE:
-- Con Field Filters, las tablas de dimension filtradas se referencian con su nombre completo
-- (sin alias SQL) para que Metabase inyecte "olap"."dim_..."."columna" IN (...) sin error.
-- =====================================================

-- =====================================================
-- TAB 1: 1. RESUMEN & SALUD (KPIs, Velocimetros y Embudo)
-- =====================================================

-- 1.1 Facturacion Entregada - GMV (R$) [scalar]
SELECT ROUND(SUM(f.total_item), 2) AS ventas_totales
FROM olap.fact_order_items f
JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
WHERE f.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]] [[AND {{categoria}}]];

-- 1.2 Ordenes Entregadas [scalar]
SELECT COUNT(DISTINCT f.order_id) AS total_ordenes
FROM olap.fact_order_items f
JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
WHERE f.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]] [[AND {{categoria}}]];

-- 1.3 Ticket Promedio por Orden (R$) [scalar]
SELECT ROUND(SUM(f.total_item) / NULLIF(COUNT(DISTINCT f.order_id), 0), 2) AS ticket_promedio
FROM olap.fact_order_items f
JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
WHERE f.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]] [[AND {{categoria}}]];

-- 1.4 Clientes Unicos [scalar]
SELECT COUNT(DISTINCT olap.dim_customer.customer_unique_id) AS clientes_unicos
FROM olap.fact_order_items f
JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
WHERE f.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]] [[AND {{categoria}}]];

-- 1.5 Velocimetro: % Entregas a Tiempo [gauge: <85 rojo, 85-92 ambar, >92 verde]
SELECT ROUND(
    100.0 * COUNT(*) FILTER (WHERE fo.is_late = FALSE)
    / NULLIF(COUNT(*) FILTER (WHERE fo.is_late IS NOT NULL), 0),
    2
) AS pct_a_tiempo
FROM olap.fact_orders fo
JOIN olap.dim_date     ON fo.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
WHERE fo.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]];

-- 1.6 Velocimetro: Satisfaccion del Cliente (1 a 5) [gauge: 1-3.2 rojo, 3.2-4 ambar, 4-5 verde]
SELECT ROUND(AVG(fo.review_score), 2) AS puntaje_promedio
FROM olap.fact_orders fo
JOIN olap.dim_date     ON fo.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
WHERE fo.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]];

-- 1.7 Embudo Operativo de Conversion de Pedidos [funnel]
SELECT etapa, pedidos
FROM (
    SELECT 1 AS orden, '1. Creados / Recibidos' AS etapa, COUNT(*) AS pedidos
    FROM olap.fact_orders fo
    JOIN olap.dim_date ON fo.order_date = olap.dim_date.date_key
    JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
    WHERE 1=1 [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]]
    UNION ALL
    SELECT 2, '2. Con Pago Registrado', COUNT(*) FILTER (WHERE fo.payment_total IS NOT NULL AND fo.order_status <> 'canceled')
    FROM olap.fact_orders fo
    JOIN olap.dim_date ON fo.order_date = olap.dim_date.date_key
    JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
    WHERE 1=1 [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]]
    UNION ALL
    SELECT 3, '3. Despachados / En Tránsito', COUNT(*) FILTER (WHERE fo.order_status IN ('shipped', 'delivered'))
    FROM olap.fact_orders fo
    JOIN olap.dim_date ON fo.order_date = olap.dim_date.date_key
    JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
    WHERE 1=1 [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]]
    UNION ALL
    SELECT 4, '4. Entregados al Cliente', COUNT(*) FILTER (WHERE fo.order_status = 'delivered')
    FROM olap.fact_orders fo
    JOIN olap.dim_date ON fo.order_date = olap.dim_date.date_key
    JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
    WHERE 1=1 [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]]
) sub
ORDER BY orden;


-- =====================================================
-- TAB 2: 2. TENDENCIAS & LOGISTICA (Combos de Doble Eje)
-- =====================================================

-- 2.1 Evolucion Mensual: Facturacion (Barras) vs Ordenes (Linea) [combo doble eje]
SELECT
    TO_CHAR(olap.dim_date.date_key, 'YYYY-MM') AS periodo,
    ROUND(SUM(f.total_item), 2)                AS ventas_brl,
    COUNT(DISTINCT f.order_id)                 AS ordenes
FROM olap.fact_order_items f
JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
WHERE f.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]] [[AND {{categoria}}]]
GROUP BY TO_CHAR(olap.dim_date.date_key, 'YYYY-MM')
ORDER BY periodo;

-- 2.2 Ritmo Semanal de Compras [bar con etiquetas]
SELECT
    CASE olap.dim_date.weekday
        WHEN 1 THEN '1 - Lunes'
        WHEN 2 THEN '2 - Martes'
        WHEN 3 THEN '3 - Miércoles'
        WHEN 4 THEN '4 - Jueves'
        WHEN 5 THEN '5 - Viernes'
        WHEN 6 THEN '6 - Sábado'
        WHEN 0 THEN '7 - Domingo'
    END AS dia_semana,
    ROUND(SUM(f.total_item), 2) AS ventas_brl
FROM olap.fact_order_items f
JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
WHERE f.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]] [[AND {{categoria}}]]
GROUP BY 1
ORDER BY 1;

-- 2.3 Escalera de Demora Logistica vs Puntaje de Resena [combo barras + linea]
SELECT
    CASE
        WHEN fo.is_late = FALSE AND fo.delivery_days <= 7  THEN '1. Rápido (≤7 días, a tiempo)'
        WHEN fo.is_late = FALSE AND fo.delivery_days <= 15 THEN '2. Normal (8-15 días, a tiempo)'
        WHEN fo.is_late = FALSE                            THEN '3. Largo (>15 días, pero a tiempo)'
        WHEN fo.is_late = TRUE  AND fo.delivery_days <= 25 THEN '4. Atrasado (≤25 días totales)'
        ELSE                                                    '5. Demora Crítica (>25 días + tarde)'
    END AS tramo_entrega,
    COUNT(*)                       AS ordenes,
    ROUND(AVG(fo.review_score), 2) AS puntaje_promedio
FROM olap.fact_orders fo
JOIN olap.dim_date     ON fo.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
WHERE fo.order_status = 'delivered'
  AND fo.is_late IS NOT NULL
  AND fo.delivery_days IS NOT NULL
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]]
GROUP BY 1
ORDER BY 1;


-- =====================================================
-- TAB 3: 3. PARETO & RANKINGS (Curva 80/20 y Top 10)
-- =====================================================

-- 3.1 Curva de Pareto: Top 20 Categorias + % Acumulado [combo barras + linea]
WITH cat_sales AS (
    SELECT
        olap.dim_product.category_name AS categoria,
        SUM(f.total_item)              AS ventas
    FROM olap.fact_order_items f
    JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
    JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
    JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
    WHERE f.order_status = 'delivered'
      [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]]
    GROUP BY olap.dim_product.category_name
),
ranked AS (
    SELECT
        categoria,
        ROUND(ventas, 2) AS ventas_brl,
        ROUND(100.0 * SUM(ventas) OVER (ORDER BY ventas DESC) / NULLIF(SUM(ventas) OVER (), 0), 2) AS pct_acumulado
    FROM cat_sales
)
SELECT categoria, ventas_brl, pct_acumulado
FROM ranked
ORDER BY ventas_brl DESC
LIMIT 20;

-- 3.2 Top 10 Vendedores del Marketplace [row]
SELECT
    'Seller ' || LEFT(s.seller_id, 6) || ' · ' || INITCAP(s.city) || ' (' || s.state || ')' AS vendedor,
    ROUND(SUM(f.total_item), 2) AS ventas_brl
FROM olap.fact_order_items f
JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
JOIN olap.dim_seller s ON f.seller_id   = s.seller_id
WHERE f.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]] [[AND {{categoria}}]]
GROUP BY s.seller_id, s.city, s.state
ORDER BY ventas_brl DESC
LIMIT 10;

-- 3.3 Top 10 Ciudades de Brasil por Facturacion [row]
SELECT
    olap.dim_customer.city || ' (' || olap.dim_customer.state || ')' AS ciudad,
    ROUND(SUM(f.total_item), 2) AS ventas_brl
FROM olap.fact_order_items f
JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
WHERE f.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]] [[AND {{categoria}}]]
GROUP BY olap.dim_customer.city, olap.dim_customer.state
ORDER BY ventas_brl DESC
LIMIT 10;


-- =====================================================
-- TAB 4: 4. MAPA & SEGMENTOS (Mapa GPS, Dona y Heatmap)
-- =====================================================

-- 4.1 Mapa de Calor Coropletico por Estado de Brasil [map - region brazil_states]
SELECT
    olap.dim_customer.state     AS uf,
    ROUND(SUM(f.total_item), 2) AS ventas_brl
FROM olap.fact_order_items f
JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
WHERE f.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]] [[AND {{categoria}}]]
GROUP BY olap.dim_customer.state
ORDER BY ventas_brl DESC;

-- 4.2 Mix de Medios de Pago [pie / dona]
SELECT
    CASE fo.payment_type
        WHEN 'credit_card' THEN 'Tarjeta de Crédito'
        WHEN 'boleto'      THEN 'Boleto Bancario'
        WHEN 'voucher'     THEN 'Voucher / Cupón'
        WHEN 'debit_card'  THEN 'Tarjeta de Débito'
        ELSE INITCAP(REPLACE(fo.payment_type, '_', ' '))
    END                             AS medio_pago,
    ROUND(SUM(fo.payment_total), 2) AS monto_brl
FROM olap.fact_orders fo
JOIN olap.dim_date     ON fo.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
WHERE fo.order_status = 'delivered'
  AND fo.payment_total IS NOT NULL
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]]
GROUP BY 1
ORDER BY monto_brl DESC;

-- 4.3 Segmentacion Demografica: Rango Etario y Sexo [bar agrupado]
SELECT
    olap.dim_customer.age_group AS rango_etario,
    olap.dim_customer.sex       AS sexo,
    ROUND(SUM(f.total_item), 2) AS ventas_brl
FROM olap.fact_order_items f
JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
WHERE f.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]] [[AND {{categoria}}]]
GROUP BY olap.dim_customer.age_group, olap.dim_customer.sex
ORDER BY olap.dim_customer.age_group, olap.dim_customer.sex;

-- 4.4 Radiografia Regional por Estado (Tabla con Minibarras y Semaforo) [table]
SELECT
    olap.dim_customer.state_name                            AS estado,
    COUNT(DISTINCT fo.order_id)                             AS ordenes,
    ROUND(SUM(fo.payment_total), 2)                         AS ventas_brl,
    ROUND(AVG(fo.payment_total), 2)                         AS ticket_prom_brl,
    ROUND(AVG(fo.delivery_days), 1)                         AS dias_entrega_prom,
    ROUND(100.0 * COUNT(*) FILTER (WHERE fo.is_late) / NULLIF(COUNT(*), 0), 1) AS pct_atraso,
    ROUND(AVG(fo.review_score), 2)                          AS score_prom
FROM olap.fact_orders fo
JOIN olap.dim_date     ON fo.order_date  = olap.dim_date.date_key
JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
WHERE fo.order_status = 'delivered'
  [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]]
GROUP BY olap.dim_customer.state_name
ORDER BY ventas_brl DESC;
