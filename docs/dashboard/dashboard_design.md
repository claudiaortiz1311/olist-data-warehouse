# Diseño del Dashboard en Metabase (Versión 2.0)

- **Nombre del Tablero:** `Olist E-Commerce — Dashboard Ejecutivo`
- **Colección:** `Olist TP Final`
- **Fuente de datos conectada:** `Olist DW` → PostgreSQL (`olist_dw`, restringido exclusivamente al schema analítico `olap`)
- **Script de aprovisionamiento automático:** `scripts/setup_metabase.py`
- **Catálogo de consultas SQL:** `database/olap/03_dashboard_queries.sql`

---

## 1. Principios de Diseño y Experiencia de Usuario (UX)

1. **Conectado exclusivamente a la base analítica (`olap`):** Metabase nunca consulta el esquema transaccional `oltp`, evitando sobrecargar el modelo operativo y aprovechando las tablas desnormalizadas e indexadas del modelo estrella/constelación.
2. **Filtros desplegables nativos (*Field Filters*) con búsqueda y multi-selección:**
   - En lugar de cajas de texto libre propensas a errores de tipeo, los 4 filtros globales utilizan variables de tipo `dimension` vinculadas directamente a columnas indexadas con nombres legibles:
     - **`Fecha de Compra`** (`dim_date.date_key` — selector de rango / calendario).
     - **`Año`** (`dim_date.year` — menú desplegable con checkboxes `2016`, `2017`, `2018`).
     - **`Estado (UF)`** (`dim_customer.state_name` — desplegable con las 27 unidades federativas como `SP - São Paulo`, `RJ - Rio de Janeiro`).
     - **`Categoría`** (`dim_product.category_name` — desplegable con buscador para las 74 categorías limpias sin guiones bajos como `Health Beauty`, `Watches Gifts`).
3. **Una métrica, una sola fórmula y respeto de granularidad:**
   - **Ventas (GMV Entregado):** `ROUND(SUM(f.total_item), 2)` sobre `olap.fact_order_items` filtrando `f.order_status = 'delivered'`.
   - **Clientes únicos:** `COUNT(DISTINCT customer_unique_id)`.
   - **Pagos, reseñas y tiempos de envío:** consultados siempre sobre `olap.fact_orders` (1 fila = 1 pedido) para no duplicar importes ni distorsionar promedios.

---

## 2. Estructura Visual en 4 Pestañas (17 Visualizaciones + Banners Narrativos)

### Pestaña 1 — `1. Resumen & Salud`
- **4 Tarjetas KPI (`scalar`):** Facturación Entregada (**R\$ 15.419.773,75**), Órdenes Entregadas (**96.478**), Ticket Promedio (**R\$ 159,83**) y Clientes Únicos (**93.358**).
- **2 Velocímetros con semáforo (`gauge`):**
  - `% Entregas a Tiempo` (**93,23%**, umbrales rojo `<85%`, ámbar `85–92%`, verde `>92%`).
  - `Satisfacción del Cliente` (**4,16 / 5**, umbrales rojo `<3,2`, ámbar `3,2–4,0`, verde `>4,0`).
- **Embudo Operativo (`funnel`):** conversión de pedidos desde *Creados* → *Con Pago Registrado* → *Despachados* → *Entregados*.

### Pestaña 2 — `2. Tendencias & Logística`
- **Evolución Mensual Dual (`combo` doble eje):** barras verdes de Facturación (R\$) + línea índigo de Cantidad de Órdenes (destacando el récord de Black Friday en noviembre de 2017).
- **Ritmo Semanal (`bar` con etiquetas):** distribución de ventas de Lunes a Domingo.
- **Escalera de Demora Logística vs. Puntaje (`combo`):** cruza el volumen de órdenes en 5 tramos de tiempo de entrega contra la curva roja de satisfacción (cayendo desde **~4,3 ★** en entregas rápidas a tiempo hasta **< 2 ★** en demoras críticas).

### Pestaña 3 — `3. Pareto & Rankings`
- **Curva de Pareto 80/20 (`combo` doble eje):** barras azules con las 20 categorías principales + línea ámbar del `% acumulado` del total (demostrando que ~18 de las 74 categorías concentran casi el 80% de las ventas).
- **Top 10 Vendedores y Top 10 Ciudades (`row`):** barras horizontales ordenadas con etiquetas de valor visibles.

### Pestaña 4 — `4. Mapa & Segmentos`
- **Mapa Coroplético de Calor de Brasil (`map` — GeoJSON oficial `brazil_states`):** colorea los polígonos de los 27 estados brasileños según intensidad de facturación.
- **Mix de Medios de Pago (`pie` dona):** proporciones en español (*Tarjeta de Crédito*, *Boleto Bancario*, *Voucher / Cupón*, *Tarjeta de Débito*) con total central y porcentajes visibles.
- **Segmentación Demográfica (`bar` agrupado):** consumo por `age_group` y `sex` (datos sintéticos).
- **Radiografía Regional por Estado (`table` con minibarras y mapa de calor):** barras integradas en ventas, órdenes y % de atraso + formato condicional tipo semáforo en días promedio de entrega y score de reseñas.
