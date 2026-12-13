import json
import os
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


def build_template_tags(tag_names):
    meta = {
        "anio": ("Año", "number"),
        "estado": ("Estado (UF)", "text"),
        "categoria": ("Categoría", "text"),
    }
    tags = {}
    for name in tag_names:
        display_name, tag_type = meta[name]
        tags[name] = {
            "id": str(uuid.uuid4()),
            "name": name,
            "display-name": display_name,
            "type": tag_type,
        }
    return tags


def get_cards_spec():
    return [
        # ---------------- TAB 1: KPIs ----------------
        {
            "key": "kpi_ventas",
            "tab": "KPIs",
            "name": "Ventas Totales (R$)",
            "display": "scalar",
            "tags": ["anio", "estado", "categoria"],
            "viz": {"scalar.prefix": "R$ "},
            "layout": (0, 0, 8, 4),
            "sql": """
                SELECT ROUND(SUM(f.total_item), 2) AS ventas_totales
                FROM olap.fact_order_items f
                JOIN olap.dim_date d     ON f.order_date  = d.date_key
                JOIN olap.dim_customer c ON f.customer_id = c.customer_id
                JOIN olap.dim_product p  ON f.product_id  = p.product_id
                WHERE f.order_status = 'delivered'
                  [[AND d.year = {{anio}}]]
                  [[AND c.state = {{estado}}]]
                  [[AND p.category = {{categoria}}]]
            """,
        },
        {
            "key": "kpi_ordenes",
            "tab": "KPIs",
            "name": "Órdenes Entregadas",
            "display": "scalar",
            "tags": ["anio", "estado", "categoria"],
            "viz": {},
            "layout": (0, 8, 8, 4),
            "sql": """
                SELECT COUNT(DISTINCT f.order_id) AS total_ordenes
                FROM olap.fact_order_items f
                JOIN olap.dim_date d     ON f.order_date  = d.date_key
                JOIN olap.dim_customer c ON f.customer_id = c.customer_id
                JOIN olap.dim_product p  ON f.product_id  = p.product_id
                WHERE f.order_status = 'delivered'
                  [[AND d.year = {{anio}}]]
                  [[AND c.state = {{estado}}]]
                  [[AND p.category = {{categoria}}]]
            """,
        },
        {
            "key": "kpi_ticket",
            "tab": "KPIs",
            "name": "Ticket Promedio (R$)",
            "display": "scalar",
            "tags": ["anio", "estado", "categoria"],
            "viz": {"scalar.prefix": "R$ "},
            "layout": (0, 16, 8, 4),
            "sql": """
                SELECT ROUND(SUM(f.total_item) / NULLIF(COUNT(DISTINCT f.order_id), 0), 2) AS ticket_promedio
                FROM olap.fact_order_items f
                JOIN olap.dim_date d     ON f.order_date  = d.date_key
                JOIN olap.dim_customer c ON f.customer_id = c.customer_id
                JOIN olap.dim_product p  ON f.product_id  = p.product_id
                WHERE f.order_status = 'delivered'
                  [[AND d.year = {{anio}}]]
                  [[AND c.state = {{estado}}]]
                  [[AND p.category = {{categoria}}]]
            """,
        },
        {
            "key": "kpi_clientes",
            "tab": "KPIs",
            "name": "Clientes Únicos",
            "display": "scalar",
            "tags": ["anio", "estado", "categoria"],
            "viz": {},
            "layout": (4, 0, 8, 4),
            "sql": """
                SELECT COUNT(DISTINCT c.customer_unique_id) AS clientes_unicos
                FROM olap.fact_order_items f
                JOIN olap.dim_date d     ON f.order_date  = d.date_key
                JOIN olap.dim_customer c ON f.customer_id = c.customer_id
                JOIN olap.dim_product p  ON f.product_id  = p.product_id
                WHERE f.order_status = 'delivered'
                  [[AND d.year = {{anio}}]]
                  [[AND c.state = {{estado}}]]
                  [[AND p.category = {{categoria}}]]
            """,
        },
        {
            "key": "kpi_score",
            "tab": "KPIs",
            "name": "Puntaje Promedio de Reseñas (1-5)",
            "display": "scalar",
            "tags": ["anio", "estado"],
            "viz": {"scalar.suffix": " / 5"},
            "layout": (4, 8, 8, 4),
            "sql": """
                SELECT ROUND(AVG(fo.review_score), 2) AS score_promedio
                FROM olap.fact_orders fo
                JOIN olap.dim_date d     ON fo.order_date  = d.date_key
                JOIN olap.dim_customer c ON fo.customer_id = c.customer_id
                WHERE fo.order_status = 'delivered'
                  [[AND d.year = {{anio}}]]
                  [[AND c.state = {{estado}}]]
            """,
        },
        {
            "key": "kpi_ontime",
            "tab": "KPIs",
            "name": "% Entregas a Tiempo",
            "display": "scalar",
            "tags": ["anio", "estado"],
            "viz": {"scalar.suffix": "%"},
            "layout": (4, 16, 8, 4),
            "sql": """
                SELECT ROUND(
                    100.0 * COUNT(*) FILTER (WHERE fo.is_late = FALSE)
                    / NULLIF(COUNT(*) FILTER (WHERE fo.is_late IS NOT NULL), 0),
                    2
                ) AS pct_entregas_a_tiempo
                FROM olap.fact_orders fo
                JOIN olap.dim_date d     ON fo.order_date  = d.date_key
                JOIN olap.dim_customer c ON fo.customer_id = c.customer_id
                WHERE fo.order_status = 'delivered'
                  [[AND d.year = {{anio}}]]
                  [[AND c.state = {{estado}}]]
            """,
        },
        # ---------------- TAB 2: TENDENCIAS ----------------
        {
            "key": "trend_ventas_mes",
            "tab": "Tendencias",
            "name": "Evolución Mensual de Ventas (R$)",
            "display": "line",
            "tags": ["anio", "estado", "categoria"],
            "viz": {
                "graph.dimensions": ["periodo"],
                "graph.metrics": ["ventas_totales"],
            },
            "layout": (0, 0, 12, 8),
            "sql": """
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
                ORDER BY periodo
            """,
        },
        {
            "key": "trend_ordenes_mes",
            "tab": "Tendencias",
            "name": "Evolución Mensual de Órdenes",
            "display": "line",
            "tags": ["anio", "estado", "categoria"],
            "viz": {
                "graph.dimensions": ["periodo"],
                "graph.metrics": ["total_ordenes"],
            },
            "layout": (0, 12, 12, 8),
            "sql": """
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
                ORDER BY periodo
            """,
        },
        {
            "key": "trend_estacionalidad",
            "tab": "Tendencias",
            "name": "Estacionalidad — Ventas por Mes del Año",
            "display": "bar",
            "tags": ["anio", "estado", "categoria"],
            "viz": {
                "graph.dimensions": ["mes"],
                "graph.metrics": ["ventas_totales"],
            },
            "layout": (8, 0, 14, 8),
            "sql": """
                SELECT
                    LPAD(d.month::text, 2, '0') || ' - ' || d.month_name AS mes,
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
                ORDER BY d.month
            """,
        },
        {
            "key": "trend_puntualidad_score",
            "tab": "Tendencias",
            "name": "Impacto de Puntualidad en Puntaje de Reseña",
            "display": "bar",
            "tags": ["anio", "estado"],
            "viz": {
                "graph.dimensions": ["puntualidad"],
                "graph.metrics": ["review_score_prom"],
            },
            "layout": (8, 14, 10, 8),
            "sql": """
                SELECT
                    CASE WHEN fo.is_late THEN 'Con demora' ELSE 'A tiempo' END AS puntualidad,
                    ROUND(AVG(fo.review_score), 2) AS review_score_prom
                FROM olap.fact_orders fo
                JOIN olap.dim_date d     ON fo.order_date  = d.date_key
                JOIN olap.dim_customer c ON fo.customer_id = c.customer_id
                WHERE fo.order_status = 'delivered'
                  AND fo.is_late IS NOT NULL
                  [[AND d.year = {{anio}}]]
                  [[AND c.state = {{estado}}]]
                GROUP BY 1
                ORDER BY review_score_prom DESC
            """,
        },
        # ---------------- TAB 3: RANKING ----------------
        {
            "key": "rank_categorias",
            "tab": "Ranking",
            "name": "Top 10 Categorías por Ventas (R$)",
            "display": "row",
            "tags": ["anio", "estado"],
            "viz": {
                "graph.dimensions": ["categoria"],
                "graph.metrics": ["ventas_totales"],
            },
            "layout": (0, 0, 12, 9),
            "sql": """
                SELECT
                    p.category                  AS categoria,
                    ROUND(SUM(f.total_item), 2) AS ventas_totales
                FROM olap.fact_order_items f
                JOIN olap.dim_date d     ON f.order_date  = d.date_key
                JOIN olap.dim_customer c ON f.customer_id = c.customer_id
                JOIN olap.dim_product p  ON f.product_id  = p.product_id
                WHERE f.order_status = 'delivered'
                  [[AND d.year = {{anio}}]]
                  [[AND c.state = {{estado}}]]
                GROUP BY p.category
                ORDER BY ventas_totales DESC
                LIMIT 10
            """,
        },
        {
            "key": "rank_vendedores",
            "tab": "Ranking",
            "name": "Top 10 Vendedores por Ventas (R$)",
            "display": "row",
            "tags": ["anio", "estado", "categoria"],
            "viz": {
                "graph.dimensions": ["vendedor"],
                "graph.metrics": ["ventas_totales"],
            },
            "layout": (0, 12, 12, 9),
            "sql": """
                SELECT
                    LEFT(s.seller_id, 8) || ' (' || s.city || '-' || s.state || ')' AS vendedor,
                    ROUND(SUM(f.total_item), 2) AS ventas_totales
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
                LIMIT 10
            """,
        },
        {
            "key": "rank_estados",
            "tab": "Ranking",
            "name": "Top 10 Estados (UF) por Ventas (R$)",
            "display": "row",
            "tags": ["anio", "categoria"],
            "viz": {
                "graph.dimensions": ["estado"],
                "graph.metrics": ["ventas_totales"],
            },
            "layout": (9, 0, 24, 8),
            "sql": """
                SELECT
                    c.state                     AS estado,
                    ROUND(SUM(f.total_item), 2) AS ventas_totales
                FROM olap.fact_order_items f
                JOIN olap.dim_date d     ON f.order_date  = d.date_key
                JOIN olap.dim_customer c ON f.customer_id = c.customer_id
                JOIN olap.dim_product p  ON f.product_id  = p.product_id
                WHERE f.order_status = 'delivered'
                  [[AND d.year = {{anio}}]]
                  [[AND p.category = {{categoria}}]]
                GROUP BY c.state
                ORDER BY ventas_totales DESC
                LIMIT 10
            """,
        },
        # ---------------- TAB 4: SEGMENTACION ----------------
        {
            "key": "seg_pagos",
            "tab": "Segmentación",
            "name": "Participación por Medio de Pago (R$)",
            "display": "pie",
            "tags": ["anio", "estado"],
            "viz": {
                "pie.dimension": "medio_pago",
                "pie.metric": "monto_pagado",
                "pie.show_total": True,
                "pie.show_legend": True,
            },
            "layout": (0, 0, 10, 8),
            "sql": """
                SELECT
                    fo.payment_type                 AS medio_pago,
                    ROUND(SUM(fo.payment_total), 2) AS monto_pagado
                FROM olap.fact_orders fo
                JOIN olap.dim_date d     ON fo.order_date  = d.date_key
                JOIN olap.dim_customer c ON fo.customer_id = c.customer_id
                WHERE fo.order_status = 'delivered'
                  AND fo.payment_total IS NOT NULL
                  [[AND d.year = {{anio}}]]
                  [[AND c.state = {{estado}}]]
                GROUP BY 1
                ORDER BY monto_pagado DESC
            """,
        },
        {
            "key": "seg_demografia",
            "tab": "Segmentación",
            "name": "Ventas por Rango Etario y Sexo (Datos Sintéticos)",
            "display": "bar",
            "tags": ["anio", "estado", "categoria"],
            "viz": {
                "graph.dimensions": ["rango_etario", "sexo"],
                "graph.metrics": ["ventas_totales"],
            },
            "layout": (0, 10, 14, 8),
            "sql": """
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
                ORDER BY c.age_group, c.sex
            """,
        },
        {
            "key": "seg_estados_tabla",
            "tab": "Segmentación",
            "name": "Resumen Geográfico por Estado de Brasil (UF)",
            "display": "table",
            "tags": ["anio", "categoria"],
            "viz": {},
            "layout": (8, 0, 24, 9),
            "sql": """
                SELECT
                    c.state                              AS estado,
                    COUNT(DISTINCT c.customer_unique_id) AS clientes_unicos,
                    COUNT(DISTINCT f.order_id)           AS ordenes_entregadas,
                    ROUND(SUM(f.total_item), 2)          AS ventas_totales_brl,
                    ROUND(SUM(f.total_item) / NULLIF(COUNT(DISTINCT f.order_id), 0), 2) AS ticket_promedio_brl
                FROM olap.fact_order_items f
                JOIN olap.dim_date d     ON f.order_date  = d.date_key
                JOIN olap.dim_customer c ON f.customer_id = c.customer_id
                JOIN olap.dim_product p  ON f.product_id  = p.product_id
                WHERE f.order_status = 'delivered'
                  [[AND d.year = {{anio}}]]
                  [[AND p.category = {{categoria}}]]
                GROUP BY c.state
                ORDER BY ventas_totales_brl DESC
            """,
        },
    ]


def ensure_database(client):
    dbs = client.request("GET", "/api/database")
    db_list = dbs.get("data", dbs)
    existing = next((d for d in db_list if d["name"] == "Olist DW"), None)
    if existing:
        print(f"Database 'Olist DW' already connected (id={existing['id']}).")
        return existing["id"]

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
    print(f"Connected database 'Olist DW' (id={created['id']}).")
    return created["id"]


def recreate_collection(client):
    cols = client.request("GET", "/api/collection")
    for col in cols:
        if col.get("name") == COLLECTION_NAME and not col.get("archived"):
            client.request("PUT", f"/api/collection/{col['id']}", {"archived": True})
    created = client.request("POST", "/api/collection", {"name": COLLECTION_NAME})
    print(f"Created collection '{COLLECTION_NAME}' (id={created['id']}).")
    return created["id"]


def main():
    print("=" * 55)
    print("OLIST - AUTOMATED METABASE BI SETUP")
    print("=" * 55)

    if not ADMIN_PASSWORD or not POSTGRES_PASSWORD:
        raise ValueError("Missing PGADMIN_PASSWORD or POSTGRES_PASSWORD in .env")

    client = MetabaseClient(METABASE_URL)
    client.authenticate_or_setup()
    db_id = ensure_database(client)
    collection_id = recreate_collection(client)

    specs = get_cards_spec()
    created_cards = {}

    print("\nCreating and validating 16 analytical questions...")
    for spec in specs:
        template_tags = build_template_tags(spec["tags"])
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
        qres = client.request("POST", f"/api/card/{card['id']}/query", {})
        if qres.get("error"):
            raise RuntimeError(f"Query error in '{spec['name']}': {qres['error']}")
        rows = qres.get("data", {}).get("rows", [])
        print(f"  [OK] {spec['tab']:<13} | {spec['name']:<48} ({len(rows)} row(s))")
        created_cards[spec["key"]] = (card["id"], spec)

    print(f"\nCreating 4-tab dashboard '{DASHBOARD_NAME}'...")
    parameters = [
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

    dash = client.request(
        "POST",
        "/api/dashboard",
        {
            "name": DASHBOARD_NAME,
            "description": "Tablero ejecutivo del Data Warehouse Olist (esquema estrella/constelación OLAP).",
            "collection_id": collection_id,
            "parameters": parameters,
        },
    )
    dash_id = dash["id"]

    tab_names = ["KPIs", "Tendencias", "Ranking", "Segmentación"]
    tab_temp_ids = {name: -(idx + 1) for idx, name in enumerate(tab_names)}
    tabs_payload = [
        {"id": tab_temp_ids[name], "name": name, "position": idx}
        for idx, name in enumerate(tab_names)
    ]

    param_map_by_tag = {
        "anio": "param_anio",
        "estado": "param_estado",
        "categoria": "param_categoria",
    }

    dashcards_payload = []
    for idx, spec in enumerate(specs):
        card_id, _ = created_cards[spec["key"]]
        row, col, size_x, size_y = spec["layout"]
        mappings = [
            {
                "parameter_id": param_map_by_tag[tag],
                "card_id": card_id,
                "target": ["variable", ["template-tag", tag]],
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
            "parameters": parameters,
            "tabs": tabs_payload,
            "dashcards": dashcards_payload,
        },
    )

    print(
        f"Dashboard created successfully! "
        f"URL: {METABASE_URL}/dashboard/{updated_dash['id']}"
    )
    print("=" * 55)


if __name__ == "__main__":
    main()
