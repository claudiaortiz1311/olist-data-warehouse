import json
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

METABASE_URL = os.getenv("METABASE_URL", f"http://localhost:{os.getenv('METABASE_PORT', '4000')}")
ADMIN_EMAIL = os.getenv("PGADMIN_DEFAULT_EMAIL", "admin@olist.com")
ADMIN_PASSWORD = os.getenv("PGADMIN_PASSWORD")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD")

COLLECTION_NAME = "Olist TP Final"
DASHBOARD_NAME = "Olist E-Commerce — Dashboard Ejecutivo"


class MetabaseClient:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")
        self.session_id = None

    def request(self, method, path, body=None):
        headers = {"Content-Type": "application/json"}
        if self.session_id:
            headers["X-Metabase-Session"] = self.session_id
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(req) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as err:
            detail = err.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Metabase API {method} {path} failed ({err.code}): {detail}") from err

    def authenticate_or_setup(self):
        props = self.request("GET", "/api/session/properties")
        if not props.get("has-user-setup"):
            print("Initializing Metabase admin account...")
            res = self.request(
                "POST",
                "/api/setup",
                {
                    "token": props["setup-token"],
                    "user": {
                        "email": ADMIN_EMAIL,
                        "first_name": "Olist",
                        "last_name": "Admin",
                        "password": ADMIN_PASSWORD,
                        "site_name": "Olist Analytics",
                    },
                    "prefs": {"site_name": "Olist Analytics", "site_locale": "es"},
                },
            )
            self.session_id = res["id"]
        else:
            res = self.request(
                "POST",
                "/api/session",
                {"username": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
            )
            self.session_id = res["id"]


def ensure_database_and_fields(client):
    dbs = client.request("GET", "/api/database")
    db_list = dbs.get("data", dbs)
    existing = next((d for d in db_list if d["name"] == "Olist DW"), None)
    if existing:
        db_id = existing["id"]
        print(f"Database 'Olist DW' connected (id={db_id}). Syncing schema...")
    else:
        created = client.request(
            "POST",
            "/api/database",
            {
                "engine": "postgres",
                "name": "Olist DW",
                "details": {
                    "host": os.getenv("METABASE_PG_HOST", "postgres"),
                    "port": 5432,
                    "dbname": os.getenv("POSTGRES_DB", "olist_dw"),
                    "user": os.getenv("POSTGRES_USER", "olist_user"),
                    "password": POSTGRES_PASSWORD,
                    "schema-filters-type": "inclusion",
                    "schema-filters-patterns": "olap",
                    "ssl": False,
                },
            },
        )
        db_id = created["id"]
        print(f"Connected database 'Olist DW' (id={db_id}). Syncing schema...")

    client.request("POST", f"/api/database/{db_id}/sync_schema")

    required_cols = [
        ("dim_date", "date_key"),
        ("dim_date", "year"),
        ("dim_customer", "state_name"),
        ("dim_customer", "lat"),
        ("dim_customer", "lng"),
        ("dim_product", "category_name"),
    ]

    fields = {}
    for _ in range(20):
        meta = client.request("GET", f"/api/database/{db_id}/metadata")
        fields = {}
        for table in meta.get("tables", []):
            tname = table["name"]
            for field in table.get("fields", []):
                fields[(tname, field["name"])] = field["id"]
        if all(col in fields for col in required_cols):
            break
        time.sleep(1)

    missing = [col for col in required_cols if col not in fields]
    if missing:
        raise RuntimeError(f"Missing synced OLAP columns in Metabase metadata: {missing}")

    # Configure semantic types and enable searchable dropdown lists
    client.request("PUT", f"/api/field/{fields[('dim_customer', 'lat')]}", {"semantic_type": "type/Latitude"})
    client.request("PUT", f"/api/field/{fields[('dim_customer', 'lng')]}", {"semantic_type": "type/Longitude"})
    client.request(
        "PUT",
        f"/api/field/{fields[('dim_customer', 'state_name')]}",
        {"semantic_type": "type/State", "has_field_values": "list"},
    )
    client.request(
        "PUT",
        f"/api/field/{fields[('dim_product', 'category_name')]}",
        {"semantic_type": "type/Category", "has_field_values": "list"},
    )
    client.request(
        "PUT",
        f"/api/field/{fields[('dim_date', 'year')]}",
        {"semantic_type": "type/Category", "has_field_values": "list"},
    )

    for col in [("dim_customer", "state_name"), ("dim_product", "category_name"), ("dim_date", "year")]:
        client.request("POST", f"/api/field/{fields[col]}/rescan_values")

    # Register Brazil 27-states GeoJSON for Choropleth Region Heatmap
    client.request(
        "PUT",
        "/api/setting/custom-geojson",
        {
            "value": {
                "brazil_states": {
                    "name": "Brasil (Estados UF)",
                    "url": "https://raw.githubusercontent.com/codeforamerica/click_that_hood/master/public/data/brazil-states.geojson",
                    "region_key": "sigla",
                    "region_name": "name",
                }
            }
        },
    )

    print("Dropdown field lists and Brazil GeoJSON region map configured.")
    return db_id, fields


def build_field_filter_tags(tag_names, fields):
    """Build native Metabase Field Filter template-tags (enables searchable multi-select dropdowns)."""
    spec_map = {
        "fecha": ("Fecha de Compra", ("dim_date", "date_key"), "date/all-options"),
        "anio": ("Año", ("dim_date", "year"), "number/="),
        "estado": ("Estado (UF)", ("dim_customer", "state_name"), "string/="),
        "categoria": ("Categoría", ("dim_product", "category_name"), "string/="),
    }
    tags = {}
    for name in tag_names:
        display_name, col_key, widget_type = spec_map[name]
        tags[name] = {
            "id": str(uuid.uuid4()),
            "name": name,
            "display-name": display_name,
            "type": "dimension",
            "dimension": ["field", fields[col_key], None],
            "widget-type": widget_type,
        }
    return tags


def make_text_dashcard(dashcard_id, tab_id, row, col, size_x, size_y, markdown_text):
    return {
        "id": dashcard_id,
        "card_id": None,
        "dashboard_tab_id": tab_id,
        "row": row,
        "col": col,
        "size_x": size_x,
        "size_y": size_y,
        "parameter_mappings": [],
        "visualization_settings": {
            "dashcard.background": True,
            "text": markdown_text,
            "virtual_card": {
                "name": None,
                "display": "text",
                "visualization_settings": {},
                "dataset_query": {},
                "archived": False,
            },
        },
    }


def get_banners_spec():
    return [
        {
            "tab": "1. Resumen & Salud",
            "layout": (0, 0, 24, 2),
            "text": (
                "### 🇧🇷 Panorama Ejecutivo del Marketplace Olist\n"
                "Indicadores consolidados sobre órdenes efectivamente entregadas (`delivered`). "
                "Usá los **menús desplegables superiores** para filtrar simultáneamente por múltiples **años, estados o categorías**."
            ),
        },
        {
            "tab": "2. Tendencias & Logística",
            "layout": (0, 0, 24, 2),
            "text": (
                "### 📈 Crecimiento Comercial e Impacto de la Puntualidad Logística\n"
                "El pico histórico ocurre en **noviembre de 2017 (Black Friday, R$ 1,15M)**. "
                "Abajo a la derecha se observa el hallazgo clave del negocio: pasar de entrega a tiempo (**4,29 ★**) a demora crítica (+7 días) desploma la reseña a **1,72 ★**."
            ),
        },
        {
            "tab": "3. Pareto & Rankings",
            "layout": (0, 0, 24, 2),
            "text": (
                "### 🏆 Concentración Comercial (Regla de Pareto 80/20)\n"
                "De las **74 categorías** del catálogo, apenas **18 categorías concentran casi el 80% de la facturación total**, "
                "lideradas por *Health Beauty*, *Watches Gifts* y *Bed Bath Table*."
            ),
        },
        {
            "tab": "4. Mapa & Segmentos",
            "layout": (0, 0, 24, 2),
            "text": (
                "### 🌎 Mapa de Calor Regional, Medios de Pago y Demografía\n"
                "Mapa coroplético de calor sobre las **27 Unidades Federativas de Brasil**: el Sudeste (**SP, RJ, MG**) concentra la mayor temperatura comercial, "
                "mientras que el Norte/Nordeste presenta mayores tiempos de envío y tickets promedio más altos por el peso del flete."
            ),
        },
    ]


def get_cards_spec():
    # NOTE: With Metabase Field Filters (type='dimension'), referenced dimension tables
    # in FROM/JOIN must NOT use SQL aliases so PostgreSQL resolves "olap"."dim_..."."col" cleanly.
    return [
        # ==================== TAB 1: 1. Resumen & Salud ====================
        {
            "key": "kpi_ventas",
            "tab": "1. Resumen & Salud",
            "name": "💰 Facturación Entregada (GMV)",
            "display": "scalar",
            "tags": ["fecha", "anio", "estado", "categoria"],
            "viz": {"scalar.prefix": "R$ "},
            "layout": (2, 0, 6, 4),
            "sql": """
                SELECT ROUND(SUM(f.total_item), 2) AS ventas_totales
                FROM olap.fact_order_items f
                JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
                JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
                JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
                WHERE f.order_status = 'delivered'
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                  [[AND {{categoria}}]]
            """,
        },
        {
            "key": "kpi_ordenes",
            "tab": "1. Resumen & Salud",
            "name": "📦 Órdenes Entregadas",
            "display": "scalar",
            "tags": ["fecha", "anio", "estado", "categoria"],
            "viz": {},
            "layout": (2, 6, 6, 4),
            "sql": """
                SELECT COUNT(DISTINCT f.order_id) AS total_ordenes
                FROM olap.fact_order_items f
                JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
                JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
                JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
                WHERE f.order_status = 'delivered'
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                  [[AND {{categoria}}]]
            """,
        },
        {
            "key": "kpi_ticket",
            "tab": "1. Resumen & Salud",
            "name": "🧾 Ticket Promedio por Orden",
            "display": "scalar",
            "tags": ["fecha", "anio", "estado", "categoria"],
            "viz": {"scalar.prefix": "R$ "},
            "layout": (2, 12, 6, 4),
            "sql": """
                SELECT ROUND(SUM(f.total_item) / NULLIF(COUNT(DISTINCT f.order_id), 0), 2) AS ticket_promedio
                FROM olap.fact_order_items f
                JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
                JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
                JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
                WHERE f.order_status = 'delivered'
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                  [[AND {{categoria}}]]
            """,
        },
        {
            "key": "kpi_clientes",
            "tab": "1. Resumen & Salud",
            "name": "👥 Clientes Únicos",
            "display": "scalar",
            "tags": ["fecha", "anio", "estado", "categoria"],
            "viz": {},
            "layout": (2, 18, 6, 4),
            "sql": """
                SELECT COUNT(DISTINCT olap.dim_customer.customer_unique_id) AS clientes_unicos
                FROM olap.fact_order_items f
                JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
                JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
                JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
                WHERE f.order_status = 'delivered'
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                  [[AND {{categoria}}]]
            """,
        },
        {
            "key": "gauge_ontime",
            "tab": "1. Resumen & Salud",
            "name": "🎯 Nivel de Servicio: % Entregas a Tiempo",
            "display": "gauge",
            "tags": ["fecha", "anio", "estado"],
            "viz": {
                "gauge.segments": [
                    {"min": 0, "max": 85, "color": "#EF4444", "label": "Crítico (<85%)"},
                    {"min": 85, "max": 92, "color": "#F59E0B", "label": "Aceptable (85-92%)"},
                    {"min": 92, "max": 100, "color": "#10B981", "label": "Óptimo (>92%)"},
                ]
            },
            "layout": (6, 0, 7, 8),
            "sql": """
                SELECT ROUND(
                    100.0 * COUNT(*) FILTER (WHERE fo.is_late = FALSE)
                    / NULLIF(COUNT(*) FILTER (WHERE fo.is_late IS NOT NULL), 0),
                    2
                ) AS pct_a_tiempo
                FROM olap.fact_orders fo
                JOIN olap.dim_date     ON fo.order_date  = olap.dim_date.date_key
                JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
                WHERE fo.order_status = 'delivered'
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
            """,
        },
        {
            "key": "gauge_score",
            "tab": "1. Resumen & Salud",
            "name": "⭐ Satisfacción del Cliente (Reseñas 1 a 5)",
            "display": "gauge",
            "tags": ["fecha", "anio", "estado"],
            "viz": {
                "gauge.segments": [
                    {"min": 1, "max": 3.2, "color": "#EF4444", "label": "Bajo"},
                    {"min": 3.2, "max": 4.0, "color": "#F59E0B", "label": "Medio"},
                    {"min": 4.0, "max": 5.0, "color": "#10B981", "label": "Excelente"},
                ]
            },
            "layout": (6, 7, 7, 8),
            "sql": """
                SELECT ROUND(AVG(fo.review_score), 2) AS puntaje_promedio
                FROM olap.fact_orders fo
                JOIN olap.dim_date     ON fo.order_date  = olap.dim_date.date_key
                JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
                WHERE fo.order_status = 'delivered'
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
            """,
        },
        {
            "key": "funnel_ordenes",
            "tab": "1. Resumen & Salud",
            "name": "🔻 Embudo Operativo de Conversión de Pedidos",
            "display": "funnel",
            "tags": ["fecha", "anio", "estado"],
            "viz": {
                "funnel.dimension": "etapa",
                "funnel.metric": "pedidos",
            },
            "layout": (6, 14, 10, 8),
            "sql": """
                SELECT etapa, pedidos
                FROM (
                    SELECT 1 AS orden, '1. Creados / Recibidos' AS etapa,
                           COUNT(*) AS pedidos
                    FROM olap.fact_orders fo
                    JOIN olap.dim_date     ON fo.order_date  = olap.dim_date.date_key
                    JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
                    WHERE 1=1 [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]]

                    UNION ALL

                    SELECT 2 AS orden, '2. Con Pago Registrado' AS etapa,
                           COUNT(*) FILTER (WHERE fo.payment_total IS NOT NULL AND fo.order_status <> 'canceled') AS pedidos
                    FROM olap.fact_orders fo
                    JOIN olap.dim_date     ON fo.order_date  = olap.dim_date.date_key
                    JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
                    WHERE 1=1 [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]]

                    UNION ALL

                    SELECT 3 AS orden, '3. Despachados / En Tránsito' AS etapa,
                           COUNT(*) FILTER (WHERE fo.order_status IN ('shipped', 'delivered')) AS pedidos
                    FROM olap.fact_orders fo
                    JOIN olap.dim_date     ON fo.order_date  = olap.dim_date.date_key
                    JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
                    WHERE 1=1 [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]]

                    UNION ALL

                    SELECT 4 AS orden, '4. Entregados al Cliente' AS etapa,
                           COUNT(*) FILTER (WHERE fo.order_status = 'delivered') AS pedidos
                    FROM olap.fact_orders fo
                    JOIN olap.dim_date     ON fo.order_date  = olap.dim_date.date_key
                    JOIN olap.dim_customer ON fo.customer_id = olap.dim_customer.customer_id
                    WHERE 1=1 [[AND {{fecha}}]] [[AND {{anio}}]] [[AND {{estado}}]]
                ) sub
                ORDER BY orden
            """,
        },

        # ==================== TAB 2: 2. Tendencias & Logística ====================
        {
            "key": "combo_mensual",
            "tab": "2. Tendencias & Logística",
            "name": "📊📈 Evolución Mensual: Facturación R$ (Barras) vs. Órdenes (Línea)",
            "display": "combo",
            "tags": ["fecha", "anio", "estado", "categoria"],
            "viz": {
                "graph.dimensions": ["periodo"],
                "graph.metrics": ["ventas_brl", "ordenes"],
                "graph.y_axis.axis_enabled": True,
                "series_settings": {
                    "ventas_brl": {"display": "bar", "color": "#10B981", "title": "Ventas (R$)"},
                    "ordenes": {"display": "line", "color": "#4F46E5", "title": "Órdenes", "axis": "right"},
                },
            },
            "layout": (2, 0, 24, 9),
            "sql": """
                SELECT
                    TO_CHAR(olap.dim_date.date_key, 'YYYY-MM') AS periodo,
                    ROUND(SUM(f.total_item), 2)                AS ventas_brl,
                    COUNT(DISTINCT f.order_id)                 AS ordenes
                FROM olap.fact_order_items f
                JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
                JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
                JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
                WHERE f.order_status = 'delivered'
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                  [[AND {{categoria}}]]
                GROUP BY TO_CHAR(olap.dim_date.date_key, 'YYYY-MM')
                ORDER BY periodo
            """,
        },
        {
            "key": "bar_dias_semana",
            "tab": "2. Tendencias & Logística",
            "name": "🗓️ Ritmo Semanal: ¿Qué días de la semana se vende más?",
            "display": "bar",
            "tags": ["fecha", "anio", "estado", "categoria"],
            "viz": {
                "graph.dimensions": ["dia_semana"],
                "graph.metrics": ["ventas_brl"],
                "graph.show_values": True,
                "series_settings": {
                    "ventas_brl": {"color": "#6366F1", "title": "Ventas (R$)"}
                },
            },
            "layout": (11, 0, 12, 8),
            "sql": """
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
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                  [[AND {{categoria}}]]
                GROUP BY 1
                ORDER BY 1
            """,
        },
        {
            "key": "combo_demora_score",
            "tab": "2. Tendencias & Logística",
            "name": "🚚 Escalera de Demora Logística vs. Puntaje de Reseña (★)",
            "display": "combo",
            "tags": ["fecha", "anio", "estado"],
            "viz": {
                "graph.dimensions": ["tramo_entrega"],
                "graph.metrics": ["ordenes", "puntaje_promedio"],
                "graph.show_values": True,
                "series_settings": {
                    "ordenes": {"display": "bar", "color": "#94A3B8", "title": "Cantidad de Órdenes"},
                    "puntaje_promedio": {
                        "display": "line",
                        "color": "#EF4444",
                        "title": "Puntaje Reseña (1-5 ★)",
                        "axis": "right",
                    },
                },
            },
            "layout": (11, 12, 12, 8),
            "sql": """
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
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                GROUP BY 1
                ORDER BY 1
            """,
        },

        # ==================== TAB 3: 3. Pareto & Rankings ====================
        {
            "key": "pareto_categorias",
            "tab": "3. Pareto & Rankings",
            "name": "📊📈 Curva de Pareto (Top 20 Categorías y % Acumulado del Total)",
            "display": "combo",
            "tags": ["fecha", "anio", "estado"],
            "viz": {
                "graph.dimensions": ["categoria"],
                "graph.metrics": ["ventas_brl", "pct_acumulado"],
                "graph.goal_value": 80,
                "graph.show_goal": False,
                "series_settings": {
                    "ventas_brl": {"display": "bar", "color": "#2563EB", "title": "Ventas (R$)"},
                    "pct_acumulado": {
                        "display": "line",
                        "color": "#F59E0B",
                        "title": "% Acumulado del Total",
                        "axis": "right",
                    },
                },
            },
            "layout": (2, 0, 24, 9),
            "sql": """
                WITH cat_sales AS (
                    SELECT
                        olap.dim_product.category_name AS categoria,
                        SUM(f.total_item)              AS ventas
                    FROM olap.fact_order_items f
                    JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
                    JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
                    JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
                    WHERE f.order_status = 'delivered'
                      [[AND {{fecha}}]]
                      [[AND {{anio}}]]
                      [[AND {{estado}}]]
                    GROUP BY olap.dim_product.category_name
                ),
                ranked AS (
                    SELECT
                        categoria,
                        ROUND(ventas, 2) AS ventas_brl,
                        ROUND(
                            100.0 * SUM(ventas) OVER (ORDER BY ventas DESC)
                            / NULLIF(SUM(ventas) OVER (), 0),
                            2
                        ) AS pct_acumulado
                    FROM cat_sales
                )
                SELECT categoria, ventas_brl, pct_acumulado
                FROM ranked
                ORDER BY ventas_brl DESC
                LIMIT 20
            """,
        },
        {
            "key": "rank_vendedores",
            "tab": "3. Pareto & Rankings",
            "name": "🏪 Top 10 Vendedores del Marketplace (R$)",
            "display": "row",
            "tags": ["fecha", "anio", "estado", "categoria"],
            "viz": {
                "graph.dimensions": ["vendedor"],
                "graph.metrics": ["ventas_brl"],
                "graph.show_values": True,
                "series_settings": {
                    "ventas_brl": {"color": "#0EA5E9", "title": "Ventas (R$)"}
                },
            },
            "layout": (11, 0, 12, 9),
            "sql": """
                SELECT
                    'Seller ' || LEFT(s.seller_id, 6) || ' · ' || INITCAP(s.city) || ' (' || s.state || ')' AS vendedor,
                    ROUND(SUM(f.total_item), 2) AS ventas_brl
                FROM olap.fact_order_items f
                JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
                JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
                JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
                JOIN olap.dim_seller s ON f.seller_id   = s.seller_id
                WHERE f.order_status = 'delivered'
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                  [[AND {{categoria}}]]
                GROUP BY s.seller_id, s.city, s.state
                ORDER BY ventas_brl DESC
                LIMIT 10
            """,
        },
        {
            "key": "rank_ciudades",
            "tab": "3. Pareto & Rankings",
            "name": "🏙️ Top 10 Ciudades de Brasil por Facturación (R$)",
            "display": "row",
            "tags": ["fecha", "anio", "estado", "categoria"],
            "viz": {
                "graph.dimensions": ["ciudad"],
                "graph.metrics": ["ventas_brl"],
                "graph.show_values": True,
                "series_settings": {
                    "ventas_brl": {"color": "#8B5CF6", "title": "Ventas (R$)"}
                },
            },
            "layout": (11, 12, 12, 9),
            "sql": """
                SELECT
                    olap.dim_customer.city || ' (' || olap.dim_customer.state || ')' AS ciudad,
                    ROUND(SUM(f.total_item), 2) AS ventas_brl
                FROM olap.fact_order_items f
                JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
                JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
                JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
                WHERE f.order_status = 'delivered'
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                  [[AND {{categoria}}]]
                GROUP BY olap.dim_customer.city, olap.dim_customer.state
                ORDER BY ventas_brl DESC
                LIMIT 10
            """,
        },

        # ==================== TAB 4: 4. Mapa & Segmentos ====================
        {
            "key": "mapa_brasil_calor",
            "tab": "4. Mapa & Segmentos",
            "name": "🔥 Mapa de Calor de Ventas por Estado de Brasil (R$)",
            "display": "map",
            "tags": ["fecha", "anio", "estado", "categoria"],
            "viz": {
                "map.type": "region",
                "map.region": "brazil_states",
                "map.dimension": "uf",
                "map.metric": "ventas_brl",
                "map.colors": ["#FEF9C3", "#FBBF24", "#F97316", "#DC2626", "#7F1D1D"],
            },
            "layout": (2, 0, 14, 10),
            "sql": """
                SELECT
                    olap.dim_customer.state     AS uf,
                    ROUND(SUM(f.total_item), 2) AS ventas_brl
                FROM olap.fact_order_items f
                JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
                JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
                JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
                WHERE f.order_status = 'delivered'
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                  [[AND {{categoria}}]]
                GROUP BY olap.dim_customer.state
                ORDER BY ventas_brl DESC
            """,
        },
        {
            "key": "dona_pagos",
            "tab": "4. Mapa & Segmentos",
            "name": "💳 Mix de Medios de Pago (R$)",
            "display": "pie",
            "tags": ["fecha", "anio", "estado"],
            "viz": {
                "pie.dimension": "medio_pago",
                "pie.metric": "monto_brl",
                "pie.show_total": True,
                "pie.show_legend": True,
                "pie.percent_visibility": "inside",
                "pie.colors": {
                    "Tarjeta de Crédito": "#4F46E5",
                    "Boleto Bancario": "#10B981",
                    "Voucher / Cupón": "#F59E0B",
                    "Tarjeta de Débito": "#06B6D4",
                },
            },
            "layout": (2, 14, 10, 10),
            "sql": """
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
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                GROUP BY 1
                ORDER BY monto_brl DESC
            """,
        },
        {
            "key": "bar_demografia",
            "tab": "4. Mapa & Segmentos",
            "name": "👥 Segmentación Demográfica: Rango Etario y Sexo (Datos Sintéticos)",
            "display": "bar",
            "tags": ["fecha", "anio", "estado", "categoria"],
            "viz": {
                "graph.dimensions": ["rango_etario", "sexo"],
                "graph.metrics": ["ventas_brl"],
                "series_settings": {
                    "Feminino": {"color": "#EC4899"},
                    "Masculino": {"color": "#3B82F6"},
                },
            },
            "layout": (12, 0, 11, 9),
            "sql": """
                SELECT
                    olap.dim_customer.age_group AS rango_etario,
                    olap.dim_customer.sex       AS sexo,
                    ROUND(SUM(f.total_item), 2) AS ventas_brl
                FROM olap.fact_order_items f
                JOIN olap.dim_date     ON f.order_date  = olap.dim_date.date_key
                JOIN olap.dim_customer ON f.customer_id = olap.dim_customer.customer_id
                JOIN olap.dim_product  ON f.product_id  = olap.dim_product.product_id
                WHERE f.order_status = 'delivered'
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                  [[AND {{categoria}}]]
                GROUP BY olap.dim_customer.age_group, olap.dim_customer.sex
                ORDER BY olap.dim_customer.age_group, olap.dim_customer.sex
            """,
        },
        {
            "key": "tabla_estados_heatmap",
            "tab": "4. Mapa & Segmentos",
            "name": "🔥 Radiografía Regional por Estado (Ventas, Tiempos de Envío y Reseñas)",
            "display": "table",
            "tags": ["fecha", "anio", "estado"],
            "viz": {
                "column_settings": {
                    '["name","ventas_brl"]': {"show_mini_bar": True, "prefix": "R$ "},
                    '["name","ordenes"]': {"show_mini_bar": True},
                    '["name","ticket_prom_brl"]': {"prefix": "R$ "},
                    '["name","pct_atraso"]': {"suffix": "%", "show_mini_bar": True},
                },
                "table.column_formatting": [
                    {
                        "columns": ["dias_entrega_prom"],
                        "type": "range",
                        "colors": ["#D1FAE5", "#FEF3C7", "#FEE2E2"],
                        "min_type": "all",
                        "max_type": "all",
                    },
                    {
                        "columns": ["score_prom"],
                        "type": "range",
                        "colors": ["#FEE2E2", "#FEF3C7", "#D1FAE5"],
                        "min_type": "all",
                        "max_type": "all",
                    },
                ],
            },
            "layout": (12, 11, 13, 9),
            "sql": """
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
                  [[AND {{fecha}}]]
                  [[AND {{anio}}]]
                  [[AND {{estado}}]]
                GROUP BY olap.dim_customer.state_name
                ORDER BY ventas_brl DESC
            """,
        },
    ]


def recreate_or_get_dashboard(client, collection_id, parameters):
    # Archive old collections with same name to keep UI clean
    cols = client.request("GET", "/api/collection")
    for col in cols:
        if col.get("name") == COLLECTION_NAME and not col.get("archived") and col["id"] != collection_id:
            client.request("PUT", f"/api/collection/{col['id']}", {"archived": True})

    # Reuse the active non-archived dashboard if one already exists so open browser URLs update in-place!
    dash_list = client.request("GET", "/api/dashboard")
    for d in (dash_list.get("data", dash_list) if isinstance(dash_list, dict) else dash_list):
        if d.get("name") == DASHBOARD_NAME and not d.get("archived"):
            client.request(
                "PUT",
                f"/api/dashboard/{d['id']}",
                {
                    "name": DASHBOARD_NAME,
                    "collection_id": collection_id,
                    "parameters": parameters,
                },
            )
            return d["id"]

    dash = client.request(
        "POST",
        "/api/dashboard",
        {
            "name": DASHBOARD_NAME,
            "description": "Tablero ejecutivo interactivo 2.0 del Data Warehouse Olist (esquema estrella/constelación OLAP).",
            "collection_id": collection_id,
            "parameters": parameters,
        },
    )
    return dash["id"]


def main():
    print("=" * 60)
    print("OLIST - AUTOMATED METABASE BI SETUP (DASHBOARD 2.0)")
    print("=" * 60)

    if not ADMIN_PASSWORD or not POSTGRES_PASSWORD:
        raise ValueError("Missing PGADMIN_PASSWORD or POSTGRES_PASSWORD in .env")

    client = MetabaseClient(METABASE_URL)
    client.authenticate_or_setup()
    db_id, fields = ensure_database_and_fields(client)

    created_col = client.request("POST", "/api/collection", {"name": COLLECTION_NAME})
    collection_id = created_col["id"]

    specs = get_cards_spec()
    created_cards = {}

    print(f"\nCreating and validating {len(specs)} visual questions with Field Filters...")
    for spec in specs:
        template_tags = build_field_filter_tags(spec["tags"], fields)
        card = client.request(
            "POST",
            "/api/card",
            {
                "name": spec["name"],
                "collection_id": collection_id,
                "display": spec["display"],
                "visualization_settings": spec["viz"],
                "dataset_query": {
                    "lib/type": "mbql/query",
                    "database": db_id,
                    "stages": [
                        {
                            "lib/type": "mbql.stage/native",
                            "native": spec["sql"].strip(),
                            "template-tags": template_tags,
                        }
                    ],
                },
            },
        )
        # Set latitude/longitude metadata explicitly if map pin query returns numeric lat/lng
        qres = client.request("POST", f"/api/card/{card['id']}/query", {})
        if qres.get("error"):
            raise RuntimeError(f"Query error in '{spec['name']}': {qres['error']}")
        rows = qres.get("data", {}).get("rows", [])
        print(f"  [OK] {spec['display']:<7} | {spec['name']:<58} ({len(rows)} row(s))")
        created_cards[spec["key"]] = (card["id"], spec)

    parameters = [
        {
            "id": "param_fecha",
            "name": "Fecha de Compra",
            "slug": "fecha",
            "type": "date/all-options",
            "sectionId": "date",
        },
        {
            "id": "param_anio",
            "name": "Año",
            "slug": "anio",
            "type": "number/=",
            "sectionId": "number",
        },
        {
            "id": "param_estado",
            "name": "Estado (UF)",
            "slug": "estado",
            "type": "string/=",
            "sectionId": "string",
        },
        {
            "id": "param_categoria",
            "name": "Categoría",
            "slug": "categoria",
            "type": "string/=",
            "sectionId": "string",
        },
    ]

    dash_id = recreate_or_get_dashboard(client, collection_id, parameters)

    tab_names = [
        "1. Resumen & Salud",
        "2. Tendencias & Logística",
        "3. Pareto & Rankings",
        "4. Mapa & Segmentos",
    ]
    tab_temp_ids = {name: -(idx + 1) for idx, name in enumerate(tab_names)}
    tabs_payload = [
        {"id": tab_temp_ids[name], "name": name, "position": idx}
        for idx, name in enumerate(tab_names)
    ]

    param_map_by_tag = {
        "fecha": "param_fecha",
        "anio": "param_anio",
        "estado": "param_estado",
        "categoria": "param_categoria",
    }

    dashcards_payload = []

    # Add Markdown narrative banners at the top of each tab
    for b_idx, banner in enumerate(get_banners_spec()):
        row, col, size_x, size_y = banner["layout"]
        dashcards_payload.append(
            make_text_dashcard(
                -(b_idx + 10),
                tab_temp_ids[banner["tab"]],
                row,
                col,
                size_x,
                size_y,
                banner["text"],
            )
        )

    # Add all data cards wired to Field Filter dropdowns (target = ["dimension", ["template-tag", tag]])
    for idx, spec in enumerate(specs):
        card_id, _ = created_cards[spec["key"]]
        row, col, size_x, size_y = spec["layout"]
        mappings = [
            {
                "parameter_id": param_map_by_tag[tag],
                "card_id": card_id,
                "target": ["dimension", ["template-tag", tag]],
            }
            for tag in spec["tags"]
        ]
        dashcards_payload.append(
            {
                "id": -(idx + 100),
                "card_id": card_id,
                "dashboard_tab_id": tab_temp_ids[spec["tab"]],
                "row": row,
                "col": col,
                "size_x": size_x,
                "size_y": size_y,
                "parameter_mappings": mappings,
                "visualization_settings": {},
            }
        )

    updated_dash = client.request(
        "PUT",
        f"/api/dashboard/{dash_id}",
        {
            "name": DASHBOARD_NAME,
            "width": "full",
            "parameters": parameters,
            "tabs": tabs_payload,
            "dashcards": dashcards_payload,
        },
    )

    print(
        f"\nDashboard 2.0 updated in-place! "
        f"URL: {METABASE_URL}/dashboard/{updated_dash['id']}"
    )
    print("=" * 60)


if __name__ == "__main__":
    main()
