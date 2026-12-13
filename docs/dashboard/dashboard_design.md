# Diseño del Dashboard en Metabase

- **Nombre del Tablero:** `Olist E-Commerce — Dashboard Ejecutivo`
- **Colección:** `Olist TP Final`
- **Fuente de datos conectada:** `Olist DW` → PostgreSQL (`olist_dw`, restringido exclusivamente al schema analítico `olap`)
- **Script de aprovisionamiento automático:** `scripts/setup_metabase.py`
- **Catálogo de consultas SQL:** `database/olap/03_dashboard_queries.sql`

---

## 1. Principios y Criterios Generales

1. **Conectado exclusivamente a la base analítica (`olap`):** Metabase nunca consulta el esquema transaccional `oltp`, evitando sobrecargar el modelo operativo y aprovechando las tablas preagregadas e indexadas del modelo estrella/constelación.
2. **Una métrica, una sola fórmula:**
   - **Ventas (GMV Entregado):** en todos los gráficos de facturación por producto/vendedor/estado/tiempo se calcula siempre como `ROUND(SUM(f.total_item), 2)` sobre `olap.fact_order_items` filtrando `f.order_status = 'delivered'`. Esto evita discrepancias entre pestañas y excluye pedidos cancelados o no concretados.
   - **Clientes únicos:** siempre `COUNT(DISTINCT c.customer_unique_id)` (ya que en Olist `customer_id` se genera por cada compra).
3. **Respeto estricto de la granularidad:**
   - Los indicadores de ventas por producto, categoría y vendedor consultan `olap.fact_order_items` (grano: 1 ítem de pedido).
   - Los indicadores de medios de pago, puntaje de reseñas (`review_score`) y puntualidad de entrega (`is_late`, `delivery_days`) consultan `olap.fact_orders` (grano: 1 pedido), impidiendo duplicar pagos o reseñas en órdenes con múltiples productos.
4. **Filtros comunes parametrizados:**
   - **`Año`** (`{{anio}}` → `dim_date.year`)
   - **`Estado (UF)`** (`{{estado}}` → `dim_customer.state`)
   - **`Categoría`** (`{{categoria}}` → `dim_product.category`)

---

## 2. Estructura en 4 Pestañas (de lo general a lo particular)

### Pestaña 1 — `KPIs` (Resumen Ejecutivo)
Responde *"¿Cuál es la escala y salud general del negocio?"* de un solo vistazo mediante **tarjetas numéricas (`scalar`)**:

| Tarjeta | Pregunta de negocio | Valor global validado |
| :--- | :--- | :--- |
| **Ventas Totales (R$)** | ¿Cuánto facturamos en órdenes entregadas (GMV)? | **R\$ 15.419.773,75** |
| **Órdenes Entregadas** | ¿Cuántos pedidos completamos exitosamente? | **96.478** |
| **Ticket Promedio (R$)** | ¿Cuánto gasta en promedio un cliente por pedido entregado? | **R\$ 159,83** |
| **Clientes Únicos** | ¿Cuántas personas reales compraron y recibieron pedidos? | **93.358** |
| **Puntaje Promedio de Reseñas** | ¿Qué nivel de satisfacción declaran los compradores (1 a 5)? | **4,16 / 5** |
| **% Entregas a Tiempo** | ¿Qué proporción de pedidos llegó en o antes de la fecha estimada? | **93,23%** |

### Pestaña 2 — `Tendencias` (Evolución y Operación en el Tiempo)
Responde *"¿Cómo evoluciona el negocio y cómo impacta la logística en la satisfacción?"*:

- **Evolución Mensual de Ventas (R$) — *Línea*:** muestra el crecimiento sostenido desde fines de 2016 hasta mediados de 2018 (con pico histórico en noviembre de 2017 por Black Friday). *Nota analítica:* 2016 tiene solo meses iniciales aislados y los datos entregados cierran en agosto de 2018.
- **Evolución Mensual de Órdenes — *Línea*:** acompaña la serie de ingresos para distinguir si las subas provienen de mayor volumen de pedidos o variaciones de ticket promedio.
- **Estacionalidad — Ventas por Mes del Año — *Barras verticales*:** compara los 12 meses entre sí para identificar estacionalidad comercial.
- **Impacto de Puntualidad en Puntaje de Reseña — *Barras verticales*:** evidencia uno de los hallazgos más críticos del dataset: las órdenes entregadas **a tiempo** promedian **4,29 / 5** (10,9 días de entrega), mientras que las órdenes **con demora** caen drásticamente a **2,27 / 5** (33,9 días promedio).

### Pestaña 3 — `Ranking` (Concentración Comercial)
Responde *"¿Qué categorías, vendedores y estados traccionan la mayor facturación?"* mediante **barras horizontales ordenadas de mayor a menor (`row`)**, limitadas al **Top 10** para facilitar la lectura de etiquetas largas sin saturar el gráfico:

- **Top 10 Categorías por Ventas (R$):** liderado por `health_beauty` (R\$ 1,41M), `watches_gifts` (R\$ 1,26M), `bed_bath_table` (R\$ 1,23M), `sports_leisure` (R\$ 1,12M) y `computers_accessories` (R\$ 1,03M).
- **Top 10 Vendedores por Ventas (R$):** identifica los sellers clave del marketplace junto con su ciudad y estado de origen.
- **Top 10 Estados (UF) por Ventas (R$):** muestra la fuerte concentración en el Sudeste brasileño: **SP** (R\$ 5,77M), **RJ** (R\$ 2,06M) y **MG** (R\$ 1,82M), seguidos por **RS** y **PR**.

### Pestaña 4 — `Segmentación` (Pagos, Demografía y Geografía)
Responde *"¿Cómo pagan nuestros clientes, cuál es su perfil demográfico y cómo se distribuyen en los 27 estados?"*:

- **Participación por Medio de Pago (R$) — *Gráfico de Dona (`pie` con total)*:** al tratarse de solo 4 categorías bien diferenciadas, la dona permite visualizar inmediatamente que **`credit_card`** concentra la amplia mayoría del volumen (R\$ 12,10M en 72.825 órdenes), seguido por **`boleto`** (R\$ 2,77M), **`voucher`** (R\$ 0,34M) y **`debit_card`** (R\$ 0,21M).
- **Ventas por Rango Etario y Sexo — *Barras agrupadas*:** aprovecha los atributos sintéticos `sex` y `age_group` en `dim_customer` para segmentar el consumo demográfico sin distorsiones (verificada consistencia 1:1 por `customer_unique_id`).
- **Resumen Geográfico por Estado de Brasil (UF) — *Tabla analítica completa*:** desglosa para las 27 unidades federativas de Brasil sus clientes únicos, órdenes entregadas, facturación total y ticket promedio (observándose que estados del Norte/Nordeste tienen menor volumen total pero tickets promedio más altos debido al peso del flete).
