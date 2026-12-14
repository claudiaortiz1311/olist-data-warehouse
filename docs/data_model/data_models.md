# Modelos de Datos: Transaccional (OLTP) y Analítico (OLAP)

## 1. Modelo Transaccional (`oltp`)

El esquema `oltp` implementa en **PostgreSQL 16** el modelo relacional normalizado del **Brazilian E-Commerce Public Dataset by Olist** (~100.000 órdenes reales entre 2016 y 2018 en Brasil), enriquecido con dos atributos demográficos sintéticos en `customers` (`customer_birth_date` y `customer_sex`, consistentes por `customer_unique_id`).

### Diagrama Entidad-Relación (`oltp`)

```mermaid
erDiagram
    customers ||--o{ orders : "realiza (1:N)"
    orders ||--|{ order_items : "contiene (1:N)"
    products ||--o{ order_items : "se vende en (1:N)"
    sellers ||--o{ order_items : "despacha (1:N)"
    category_translation ||--o{ products : "traduce categoria (1:N)"
    orders ||--o{ payments : "se abona con (1:N)"
    orders ||--o{ reviews : "recibe resena (1:N)"

    customers {
        varchar customer_id PK "ID por pedido"
        varchar customer_unique_id "ID persona real"
        int customer_zip_code_prefix
        varchar customer_city
        varchar customer_state
        date customer_birth_date "Sintetico"
        varchar customer_sex "Sintetico"
    }

    orders {
        varchar order_id PK
        varchar customer_id FK
        varchar order_status
        timestamp order_purchase_timestamp
        timestamp order_approved_at
        timestamp order_delivered_carrier_date
        timestamp order_delivered_customer_date
        timestamp order_estimated_delivery_date
    }

    order_items {
        varchar order_id PK, FK
        int order_item_id PK
        varchar product_id FK
        varchar seller_id FK
        timestamp shipping_limit_date
        numeric price
        numeric freight_value
    }

    products {
        varchar product_id PK
        varchar product_category_name FK
        int product_name_lenght
        int product_description_lenght
        int product_photos_qty
        numeric product_weight_g
        numeric product_length_cm
        numeric product_height_cm
        numeric product_width_cm
    }

    category_translation {
        varchar product_category_name PK
        varchar product_category_name_english
    }

    sellers {
        varchar seller_id PK
        int seller_zip_code_prefix
        varchar seller_city
        varchar seller_state
    }

    payments {
        varchar order_id PK, FK
        int payment_sequential PK
        varchar payment_type
        int payment_installments
        numeric payment_value
    }

    reviews {
        varchar review_id PK
        varchar order_id PK, FK
        smallint review_score
        text review_comment_title
        text review_comment_message
        timestamp review_creation_date
        timestamp review_answer_timestamp
    }

    geolocation {
        bigint geolocation_id PK
        int geolocation_zip_code_prefix
        numeric geolocation_lat
        numeric geolocation_lng
        varchar geolocation_city
        varchar geolocation_state
    }
```

### Relaciones N:N y Volumen de Datos

- **Relaciones N:N resueltas en `oltp.order_items`:**
  - Un pedido (`orders`) puede incluir múltiples productos (`products`) y un producto aparece en múltiples pedidos.
  - En un marketplace como Olist, un mismo pedido puede involucrar múltiples vendedores (`sellers`) y un mismo producto puede ser vendido por distintos vendedores.
- **Volumen cargado:** **1.550.924 filas totales** distribuidas en las 9 tablas (`99.441` pedidos, `112.650` ítems, `103.886` pagos, `99.224` reseñas, `99.441` registros de cliente correspondientes a `96.096` personas reales, `32.951` productos, `3.095` vendedores, `73` categorías y `1.000.163` puntos de geolocalización).

---

## 2. Modelo Dimensional (`olap`) — Esquema Constelación de Hechos

Para evitar repetir múltiples `JOIN` complejos y proteger la granularidad de cada métrica, se construyó el esquema `olap` mediante `CREATE TABLE ... AS SELECT` (CTAS) con **dos tablas de hechos que comparten dimensiones conformadas** (*Fact Constellation* / *Galaxy Schema*, extensión natural del esquema estrella):

### Diagrama Dimensional (`olap`)

```mermaid
erDiagram
    dim_date ||--o{ fact_order_items : "order_date"
    dim_customer ||--o{ fact_order_items : "customer_id"
    dim_product ||--o{ fact_order_items : "product_id"
    dim_seller ||--o{ fact_order_items : "seller_id"

    dim_date ||--o{ fact_orders : "order_date"
    dim_customer ||--o{ fact_orders : "customer_id"

    fact_order_items {
        varchar order_id PK
        int order_item_id PK
        date order_date FK
        varchar customer_id FK
        varchar product_id FK
        varchar seller_id FK
        varchar order_status
        numeric price
        numeric freight_value
        numeric total_item "price + freight_value"
    }

    fact_orders {
        varchar order_id PK
        date order_date FK
        varchar customer_id FK
        varchar order_status
        numeric payment_total
        varchar payment_type "Medio principal por monto"
        int installments
        numeric review_score
        int delivery_days
        boolean is_late "Comparacion por fecha (::date)"
    }

    dim_date {
        date date_key PK
        int year
        int quarter
        int month
        text month_name
        int day
        int weekday
        text weekday_name
    }

    dim_customer {
        varchar customer_id PK
        varchar customer_unique_id
        varchar city
        varchar state
        varchar state_name "Ej: SP - Sao Paulo"
        numeric lat "Promedio por codigo postal"
        numeric lng "Promedio por codigo postal"
        varchar sex
        date birth_date
        int age
        text age_group
    }

    dim_product {
        varchar product_id PK
        varchar category "Traducida al ingles + fallback"
        varchar category_name "Etiqueta legible sin guiones bajos"
        numeric weight_g
        numeric volume_cm3
    }

    dim_seller {
        varchar seller_id PK
        varchar city
        varchar state
    }
```

### Decisiones Clave de Desnormalización y Calidad

1. **Separación por granularidad (`fact_order_items` vs. `fact_orders`):**
   - `price` y `freight_value` en Olist vienen registrados por línea de pedido (`112.650` filas) → viven en `fact_order_items`.
   - Los pagos (`payments`) y las reseñas (`reviews`) corresponden al **pedido completo** (`99.441` filas). Si se copiaran en `fact_order_items`, todo pedido con 2 o más ítems duplicaría o triplicaría el monto pagado al hacer `SUM(payment_total)` y distorsionaría el promedio de `review_score`. Por eso se consolidan a grano 1 fila = 1 pedido en `fact_orders`.
2. **Desnormalización de categorías y etiquetas legibles (`dim_product`):**
   - Une `oltp.products` y `oltp.category_translation` en una sola tabla, aplicando `COALESCE(product_category_name_english, product_category_name, 'sin_categoria')` para conservar tanto las 2 categorías sin traducción al inglés (`pc_gamer` y `portateis_cozinha_e_preparadores_de_alimentos`) como los `610` productos sin categoría que registran ventas reales, genera `category_name` formateada sin guiones bajos (`INITCAP(REPLACE(..., '_', ' '))`) para filtros desplegables de BI, y precalcula `volume_cm3`.
3. **Cálculo preciso de puntualidad (`is_late`) y medio de pago principal (`payment_type`):**
   - En `oltp.orders`, `order_estimated_delivery_date` tiene hora `00:00:00`. Comparar `TIMESTAMP > TIMESTAMP` marcaba erróneamente como atrasados **1.292 pedidos** entregados durante el mismo día estimado. En `fact_orders` se compara a nivel calendario (`::date > ::date`).
   - Para los **2.246 pedidos** con pagos combinados (p. ej. tarjeta + voucher), `fact_orders` selecciona el `payment_type` de mayor importe abonado mediante `ARRAY_AGG(payment_type ORDER BY payment_value DESC, payment_sequential ASC)[1]` en lugar de orden alfabético.
4. **Enriquecimiento geográfico y demográfico (`dim_customer`):**
   - Normaliza `city` (`INITCAP`), mapea las 27 siglas UF a su etiqueta completa `state_name` (`SP - São Paulo`, `RJ - Rio de Janeiro`, etc.) e incorpora coordenadas promedio por código postal (`lat`, `lng`) agregadas desde `oltp.geolocation`.
   - Conserva `customer_unique_id` para métricas de clientes únicos (`COUNT(DISTINCT customer_unique_id)`) y precalcula `age` y `age_group` (`18-25`, `26-35`, `36-45`, `46-60`, `60+`) al cierre del dataset (`2018-12-31`).
5. **Integridad referencial, indexación analítica y reconciliación automática:**
   - Declara claves primarias y foráneas tras los CTAS para habilitar la navegación relacional en pgAdmin y los *Field Filters* en Metabase, crea 8 índices B-tree (`idx_foi_*`, `idx_fo_*`) sobre claves foráneas y `order_status`, y valida automáticamente mediante `scripts/build_olap.py` y `database/olap/02_validate_olap.sql` cero discrepancias monetarias/de conteos contra `oltp` y cero claves huérfanas.
