import os
from decimal import Decimal
from pathlib import Path

import psycopg2
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
OLAP_SQL_FILE = PROJECT_ROOT / "database" / "olap" / "01_create_olap.sql"

load_dotenv(PROJECT_ROOT / ".env")

DB_CONFIG = {
    "host": os.getenv("POSTGRES_HOST", "localhost"),
    "port": int(os.getenv("POSTGRES_PORT", "5433")),
    "dbname": os.getenv("POSTGRES_DB", "olist_dw"),
    "user": os.getenv("POSTGRES_USER", "olist_user"),
    "password": os.getenv("POSTGRES_PASSWORD"),
}


def validate_oltp_not_empty(cursor):
    """Ensure OLTP data has been loaded before building OLAP."""
    cursor.execute("SELECT COUNT(*) FROM oltp.orders")
    orders_count = cursor.fetchone()[0]
    if orders_count == 0:
        raise RuntimeError(
            "oltp.orders is empty. Run 'python scripts/load_oltp.py' first."
        )


def run_olap_build(cursor):
    """Execute the dimensional model CTAS + constraints + indexes."""
    sql_script = OLAP_SQL_FILE.read_text(encoding="utf-8")
    cursor.execute(sql_script)


def validate_integrity(cursor):
    """Run automated OLTP <-> OLAP reconciliation and FK checks."""
    print("\n1. OLAP table row counts:")
    olap_tables = [
        "dim_date",
        "dim_customer",
        "dim_product",
        "dim_seller",
        "fact_orders",
        "fact_order_items",
    ]
    for table in olap_tables:
        cursor.execute(f"SELECT COUNT(*) FROM olap.{table}")
        count = cursor.fetchone()[0]
        print(f"  olap.{table:<18} {count:>10,} rows")
        if count == 0:
            raise AssertionError(f"olap.{table} is empty!")

    print("\n2. Reconciling counts and monetary totals (OLTP vs OLAP):")
    cursor.execute("""
        SELECT
            (SELECT COUNT(*) FROM oltp.orders) - (SELECT COUNT(*) FROM olap.fact_orders),
            (SELECT COUNT(*) FROM oltp.order_items) - (SELECT COUNT(*) FROM olap.fact_order_items),
            (SELECT SUM(price) FROM oltp.order_items) - (SELECT SUM(price) FROM olap.fact_order_items),
            (SELECT SUM(freight_value) FROM oltp.order_items) - (SELECT SUM(freight_value) FROM olap.fact_order_items),
            (SELECT SUM(payment_value) FROM oltp.payments) - (SELECT SUM(payment_total) FROM olap.fact_orders)
    """)
    diffs = cursor.fetchone()
    labels = [
        "Orders count diff",
        "Order items count diff",
        "Items price sum diff",
        "Items freight sum diff",
        "Payments total sum diff",
    ]
    for label, diff in zip(labels, diffs):
        print(f"  {label:<26} {diff}")
        if diff != 0 and diff != Decimal("0.00"):
            raise AssertionError(f"Reconciliation failed for {label}: {diff}")

    print("\n3. Checking foreign key integrity (orphan keys):")
    cursor.execute("""
        SELECT
            (SELECT COUNT(*) FROM olap.fact_order_items f LEFT JOIN olap.dim_date d     ON f.order_date  = d.date_key    WHERE d.date_key IS NULL),
            (SELECT COUNT(*) FROM olap.fact_order_items f LEFT JOIN olap.dim_customer c ON f.customer_id = c.customer_id WHERE c.customer_id IS NULL),
            (SELECT COUNT(*) FROM olap.fact_order_items f LEFT JOIN olap.dim_product p  ON f.product_id  = p.product_id  WHERE p.product_id IS NULL),
            (SELECT COUNT(*) FROM olap.fact_order_items f LEFT JOIN olap.dim_seller s   ON f.seller_id   = s.seller_id   WHERE s.seller_id IS NULL),
            (SELECT COUNT(*) FROM olap.fact_orders f      LEFT JOIN olap.dim_date d     ON f.order_date  = d.date_key    WHERE d.date_key IS NULL),
            (SELECT COUNT(*) FROM olap.fact_orders f      LEFT JOIN olap.dim_customer c ON f.customer_id = c.customer_id WHERE c.customer_id IS NULL)
    """)
    orphans = cursor.fetchone()
    if any(count != 0 for count in orphans):
        raise AssertionError(f"Orphan foreign keys detected: {orphans}")
    print("  0 orphan keys across all fact-dimension relationships.")

    print("\n4. Checking synthetic demographic consistency per customer_unique_id:")
    cursor.execute("""
        SELECT
            COUNT(*) FILTER (WHERE distinct_sex > 1),
            COUNT(*) FILTER (WHERE distinct_birth > 1)
        FROM (
            SELECT
                customer_unique_id,
                COUNT(DISTINCT sex) AS distinct_sex,
                COUNT(DISTINCT birth_date) AS distinct_birth
            FROM olap.dim_customer
            GROUP BY customer_unique_id
        ) t
    """)
    sex_inconsistent, birth_inconsistent = cursor.fetchone()
    if sex_inconsistent != 0 or birth_inconsistent != 0:
        raise AssertionError(
            f"Inconsistent demographics: sex={sex_inconsistent}, birth={birth_inconsistent}"
        )
    print("  0 demographic inconsistencies across unique customers.")


def main():
    print("=" * 55)
    print("OLIST - OLAP BUILD & DATA INTEGRITY VALIDATION")
    print("=" * 55)

    if not DB_CONFIG["password"]:
        raise ValueError("POSTGRES_PASSWORD is missing from .env")

    connection = psycopg2.connect(**DB_CONFIG)
    try:
        with connection:
            with connection.cursor() as cursor:
                validate_oltp_not_empty(cursor)
                print("\nBuilding OLAP star/constellation schema...")
                run_olap_build(cursor)
                print("OLAP schema created successfully.")
                validate_integrity(cursor)

        print("\n" + "=" * 55)
        print("OLAP BUILD & VALIDATION COMPLETED SUCCESSFULLY")
        print("=" * 55)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
