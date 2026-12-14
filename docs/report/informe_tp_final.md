# Informe Trabajo Práctico Final — Bootcamp Data & Cloud
## Proyecto: Olist Data Warehouse & Business Intelligence

---

## 1. Base de Datos Transaccional (`oltp`)

Elegimos el **Brazilian E-Commerce Public Dataset by Olist** (publicado por Olist en Kaggle), que registra operaciones reales de comercio electrónico en Brasil entre **2016 y 2018**. Olist opera como un *marketplace* que conecta pequeños y medianos comercios vendedores (*sellers*) de todo Brasil con compradores finales a través de múltiples canales de venta.

Implementamos la base transaccional normalizada en **PostgreSQL 16** bajo el esquema `oltp` (`database/oltp/01_create_oltp.sql`), cargando de forma atómica **1.550.924 registros totales** distribuidos en **9 tablas** mediante `scripts/load_oltp.py`:

- **`orders` (99.441 filas) y `order_items` (112.650 filas):** cabecera de cada pedido (cliente, estado del pedido y marcas de tiempo de compra, aprobación, despacho al transportista, entrega real al cliente y fecha estimada) y su detalle línea por línea (producto, vendedor, precio unitario y valor del flete).
- **`customers` (99.441 filas / 96.096 personas únicas):** ubicación del comprador (`city`, `state`, `zip_code_prefix`), identificador por orden (`customer_id`) e identificador real de la persona (`customer_unique_id`). Adicionalmente, el grupo incorporó dos atributos demográficos **sintéticos** (`customer_birth_date` y `customer_sex`, generados de forma consistente por `customer_unique_id`) exclusivamente con fines educativos para practicar análisis demográficos.
- **`products` (32.951 filas) y `category_translation` (73 filas):** catálogo de productos con dimensiones físicas, peso y categoría en portugués vinculada por clave foránea a su tabla de traducción al inglés (registrando automáticamente durante la ingesta las 2 categorías sin traducción en el CSV original: `pc_gamer` y `portateis_cozinha_e_preparadores_de_alimentos`).
- **`sellers` (3.095 filas):** comercios vendedores y su código postal, ciudad y estado de origen.
- **`payments` (103.886 filas):** pagos asociados a cada orden (secuencia, medio de pago —tarjeta de crédito, boleto bancario, voucher, tarjeta de débito—, cantidad de cuotas e importe).
- **`reviews` (99.224 filas):** encuestas de satisfacción post-compra (puntaje de 1 a 5, título, comentario y fechas).
- **`geolocation` (1.000.163 filas):** coordenadas geográficas (`lat`, `lng`) por prefijo de código postal brasileño.

**Cumplimiento de relaciones N:N y escala:** el modelo supera ampliamente el requisito de miles de registros y posee relaciones **N:N** reales resueltas a través de la tabla asociativa `order_items`: un pedido puede contener múltiples productos y un producto aparece en múltiples pedidos; del mismo modo, un mismo pedido puede involucrar múltiples vendedores (`sellers`) y cada vendedor despacha en múltiples pedidos.

---

## 2. Criterios de Desnormalización y Modelo Analítico (`olap`)

Antes de escribir las transformaciones SQL (`database/olap/01_create_olap.sql`), definimos las preguntas de negocio a responder:
*¿Cuánto facturamos por categoría, por vendedor, por ciudad/estado de Brasil, por rango etario/sexo y a lo largo del tiempo? ¿Qué categorías concentran el 80% del negocio (Pareto)? ¿Qué medios de pago eligen los clientes? ¿Cómo evoluciona el embudo operativo de pedidos y cuánto impacta una demora logística en la calificación del cliente?*

A partir de estas preguntas diseñamos en el esquema separado `olap` (construido con `CREATE TABLE ... AS SELECT`, claves primarias/foráneas e índices analíticos B-tree) un **modelo estrella / constelación de hechos** compuesto por **2 tablas de hechos** y **4 dimensiones conformadas**:

### Respeto estricto de la granularidad (¿Por qué dos tablas de hechos?)
En Olist coexisten métricas con **dos niveles de detalle distintos**:
1. **`olap.fact_order_items` (112.650 filas — grano: 1 ítem dentro de un pedido):** almacena `price`, `freight_value` y `total_item` (`price + freight_value`), junto con `order_status` y las claves foráneas hacia `dim_date`, `dim_customer`, `dim_product` y `dim_seller`.
2. **`olap.fact_orders` (99.441 filas — grano: 1 pedido):** almacena `payment_total`, `payment_type` (medio de pago principal por monto abonado), `installments`, `review_score` promedio del pedido, `delivery_days` y el indicador booleano de atraso `is_late`, vinculado a `dim_date` y `dim_customer`.

**Criterio clave:** los pagos, las reseñas y los tiempos de entrega se registran **por pedido completo**, no por producto. Si los hubiéramos copiado dentro de `fact_order_items`, cualquier pedido con 2 o 3 productos habría duplicado o triplicado su pago al ejecutar `SUM(payment_total)` y habría sesgado el promedio de `review_score`. Separar ambas tablas de hechos compartiendo dimensiones conformadas garantiza reconciliación exacta al centavo (`diff = 0,00` verificado automáticamente contra `oltp` mediante `scripts/build_olap.py` y `database/olap/02_validate_olap.sql`).

### Dimensiones, desnormalización y enriquecimiento para BI
- **`olap.dim_product` (32.951 filas):** **desnormaliza** en una sola tabla `products` + `category_translation`, resolviendo valores faltantes con `COALESCE(product_category_name_english, product_category_name, 'sin_categoria')` (para no perder en los reportes las ventas de los 610 productos sin categoría), genera la etiqueta legible `category_name` sin guiones bajos (`Health Beauty`, `Watches Gifts`, etc.) para filtros desplegables y gráficos, y precalcula el volumen físico en $\text{cm}^3$ (`volume_cm3`).
- **`olap.dim_customer` (99.441 filas):** normaliza el nombre de ciudad (`INITCAP`), traduce las 27 siglas estaduales al nombre completo `state_name` (`SP - São Paulo`, `RJ - Rio de Janeiro`, etc.), incorpora coordenadas geográficas promedio por código postal (`lat`, `lng`) desnormalizadas desde `oltp.geolocation`, conserva `customer_unique_id` y precalcula `age` y `age_group` (`18-25`, `26-35`, `36-45`, `46-60`, `60+`) al cierre del dataset (`2018-12-31`).
- **`olap.dim_seller` (3.095 filas):** ciudad y estado de origen de cada vendedor.
- **`olap.dim_date` (634 filas):** calendario generado desde las fechas de compra con `year`, `quarter`, `month`, `month_name`, `day`, `weekday` y `weekday_name` para evitar recalcular funciones temporales en cada consulta.

### Decisiones de calidad de datos e indexación durante la transformación
- **Puntualidad por fecha calendario (`is_late`):** en Olist `order_estimated_delivery_date` viene truncada a las `00:00:00`. Comparar `TIMESTAMP > TIMESTAMP` marcaba falsamente como atrasados **1.292 pedidos** entregados durante el mismo día estimado; al comparar `::date > ::date` obtuvimos la tasa real de entregas a tiempo (**93,23%**).
- **Medio de pago principal (`payment_type`):** para los **2.246 pedidos** abonados con combinación de medios (por ejemplo, tarjeta + voucher), se seleccionó el método de mayor importe pagado (`ARRAY_AGG(... ORDER BY payment_value DESC)[1]`) en lugar de un `MAX()` alfabético.
- **Índices analíticos:** se crearon 8 índices sobre las claves foráneas y `order_status` en ambas tablas de hechos para acelerar los `JOIN` y filtros interactivos desde Metabase.

---

## 3. Criterios de Creación del Dashboard en Metabase

Conectamos **Metabase** exclusivamente al esquema analítico **`olap`** (sin tocar la base transaccional `oltp`) y automatizamos su construcción mediante la API REST (`scripts/setup_metabase.py`, consultas documentadas en `database/olap/03_dashboard_queries.sql`).

Estructuramos el tablero **`Olist E-Commerce — Dashboard Ejecutivo`** en **cuatro pestañas** con **17 visualizaciones** que van de la salud general del negocio al detalle temporal, rankings y segmentación geográfica/demográfica, aplicando:
- **Cuatro filtros globales desplegables nativos (*Field Filters*):** **`Fecha de Compra`** (`dim_date.date_key`), **`Año`** (`dim_date.year`), **`Estado (UF)`** (`dim_customer.state_name`) y **`Categoría`** (`dim_product.category_name`), con buscador y selección múltiple para evitar errores de tipeo en cajas de texto libre.
- **Una métrica, una sola fórmula:** toda venta comercial (GMV entregado) se calcula siempre como `ROUND(SUM(total_item), 2)` sobre `fact_order_items` con `order_status = 'delivered'`; los clientes reales se cuentan con `COUNT(DISTINCT customer_unique_id)`; y los pagos, reseñas y tiempos de entrega se consultan siempre sobre `fact_orders`.

### Elección de visualizaciones por pestaña (primero la pregunta, después el gráfico)

1. **Pestaña `1. Resumen & Salud` (*Número*, *Velocímetro* y *Embudo*):**
   - **4 Tarjetas KPI (`scalar`):** lectura instantánea en un único valor para Facturación Entregada (**R\$ 15.419.773,75**), Órdenes Entregadas (**96.478**), Ticket Promedio (**R\$ 159,83**) y Clientes Únicos (**93.358**).
   - **2 Velocímetros con semáforo (`gauge`):** permiten evaluar de un vistazo metas operativas con umbrales rojo/ámbar/verde para `% Entregas a Tiempo` (**93,23%**, meta `>92%`) y `Satisfacción del Cliente` (**4,16 / 5**, meta `>4,0`).
   - **Embudo Operativo (`funnel`):** visualiza la conversión y caída entre etapas (*1. Creados* → *2. Con Pago Registrado* → *3. Despachados* → *4. Entregados*).
2. **Pestaña `2. Tendencias & Logística` (*Gráficos combinados de doble eje* y *Barras*):**
   - **Evolución Mensual Dual (`combo` barras + línea):** combina en doble eje la facturación en R\$ y el volumen de órdenes a lo largo del tiempo, destacando el crecimiento 2017–2018 y el pico histórico de Black Friday (noviembre de 2017).
   - **Ritmo Semanal de Compras (`bar` vertical):** compara los 7 días de la semana (mayor actividad de lunes a miércoles frente al fin de semana).
   - **Escalera de Demora Logística vs. Puntaje (`combo`):** cruza la cantidad de pedidos en 5 tramos de entrega contra la línea de satisfacción promedio, evidenciando que los envíos a tiempo superan **4,29 ★**, mientras que las entregas atrasadas caen a **2,27 ★** (y perforan **< 2 ★** en demoras críticas mayores a 25 días).
3. **Pestaña `3. Pareto & Rankings` (*Curva de Pareto combinada* y *Barras horizontales*):**
   - **Curva de Pareto 80/20 de Categorías (`combo` doble eje):** barras con las 20 categorías líderes (`Health Beauty`, `Watches Gifts`, `Bed Bath Table`, etc.) + curva del `% acumulado`, demostrando que ~18 de las 74 categorías concentran cerca del 80% de las ventas.
   - **Top 10 Vendedores y Top 10 Ciudades (`row` — barras horizontales ordenadas):** elegidas para leer cómodamente etiquetas largas de ciudades y vendedores sin truncamiento ni saturación visual.
4. **Pestaña `4. Mapa & Segmentos` (*Mapa coroplético*, *Dona*, *Barras agrupadas* y *Tabla con formato condicional*):**
   - **Mapa Coroplético de Calor de Brasil (`map` con GeoJSON `brazil_states`):** la concentración regional (fuerte dominio del Sudeste: `SP`, `RJ` y `MG`) se interpreta mucho más rápido sobre los polígonos geográficos de los 27 estados que en una lista plana.
   - **Mix de Medios de Pago (`pie` dona):** al tratarse de solo 4 categorías (*Tarjeta de Crédito* ~R\$ 12,10M, *Boleto Bancario* ~R\$ 2,77M, *Voucher / Cupón* y *Tarjeta de Débito*), las proporciones sobre el total se distinguen limpiamente.
   - **Segmentación Demográfica (`bar` agrupado):** compara facturación por rango etario y sexo (atributos sintéticos).
   - **Radiografía Regional por Estado (`table` con minibarras y semáforo):** tabla comparativa de las 27 unidades federativas con barras integradas en ventas/órdenes/`% de atraso` y semáforo condicional en días de entrega y puntaje de reseñas.

---

## 4. Herramientas, Servicios y Lenguajes Utilizados

| Herramienta / Lenguaje | Para qué se utilizó en el proyecto |
| :--- | :--- |
| **PostgreSQL 16 y SQL** | Motor relacional para alojar el esquema transaccional (`oltp`) y construir el Data Warehouse dimensional (`olap`) mediante CTAS, claves primarias/foráneas, funciones de ventana e índices analíticos. |
| **Python 3 (`pandas`, `psycopg2`, `python-dotenv`, `urllib`)** | Perfilado exploratorio (`notebooks/01_data_profiling.ipynb`), ingesta transaccional atómica vía `COPY` (`scripts/load_oltp.py`), construcción y reconciliación automática del DW (`scripts/build_olap.py`) y aprovisionamiento completo del dashboard y mapa GeoJSON por API REST (`scripts/setup_metabase.py`). |
| **Jupyter Notebook (`matplotlib`, `seaborn`)** | Exploración inicial de calidad de datos sobre los 9 CSVs crudos (conteos, nulos, duplicados y categorías sin traducción). |
| **pgAdmin 4** | Administración web de PostgreSQL, ejecución de consultas e inspección visual de diagramas DER. |
| **Metabase (`v0.64.9.3`)** | Plataforma de Business Intelligence conectada exclusivamente al esquema `olap` para publicar las 17 visualizaciones, filtros desplegables y permisos de solo lectura para evaluadores. |
| **Docker y Docker Compose** | Contenerización reproducible de PostgreSQL, pgAdmin y Metabase con red interna aislada, *healthchecks* y volúmenes persistentes. |
| **Git y GitHub** | Versionado colaborativo del código mediante ramas y Pull Requests, excluyendo secretos (`.env`, `.pem`), dumps y datasets crudos (`datasets/raw/*.csv`). |
| **AWS EC2 (Amazon Linux 2023) y Security Groups** | Despliegue en la nube sobre instancia `t3.small` (con swap de 2 GB), migración de base mediante backup comprimido (`pg_dump -Fc` / `scp` / `pg_restore`) y apertura controlada de puertos (`22` restringido a IP propia, `4000` Metabase y `5050` pgAdmin, manteniendo `5433` cerrado a Internet). |

---

## 5. Diagrama Resumen del Trabajo Práctico

```mermaid
flowchart LR
    A["CSVs Olist (Kaggle) - datasets/raw/*.csv"] -->|"Python ETL: load_oltp.py (COPY)"| B[("PostgreSQL 16 - Schema oltp (9 tablas, 1.55M filas)")]
    B -->|"SQL CTAS + Validacion: build_olap.py"| C[("PostgreSQL 16 - Schema olap (2 hechos + 4 dimensiones)")]
    B <--> D["pgAdmin 4 (Puerto 5050)"]
    C <--> D
    C -->|"17 Consultas + 4 Field Filters"| E["Metabase BI - Dashboard 4 Pestanas (Puerto 4000)"]
    G["setup_metabase.py (API REST + GeoJSON Brasil)"] --> E
    F["Docker Compose en AWS EC2 (Amazon Linux 2023 + Security Group)"] --- B
    F --- D
    F --- E
```
