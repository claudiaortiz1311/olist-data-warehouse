
import os
import csv
from pathlib import Path

import psycopg2
from dotenv import load_dotenv


# ==================================================
# CONFIGURATION
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "datasets" / "raw"
OLTP_SCHEMA_SQL = PROJECT_ROOT / "database" / "oltp" / "01_create_oltp.sql"

load_dotenv(PROJECT_ROOT / ".env")

DB_CONFIG = {
    "host": os.getenv("POSTGRES_HOST", "localhost"),
    "port": int(os.getenv("POSTGRES_PORT", "5433")),
    "dbname": os.getenv("POSTGRES_DB", "olist_dw"),
    "user": os.getenv("POSTGRES_USER", "olist_user"),
    "password": os.getenv("POSTGRES_PASSWORD"),
}

# Tables are loaded in foreign key dependency order.
LOAD_ORDER = [
    ("category_translation", "product_category_name_translation.csv"),
    ("customers", "olist_customers_dataset.csv"),
    ("sellers", "olist_sellers_dataset.csv"),
    ("products", "olist_products_dataset.csv"),
    ("orders", "olist_orders_dataset.csv"),
    ("order_items", "olist_order_items_dataset.csv"),
    ("payments", "olist_order_payments_dataset.csv"),
    ("reviews", "olist_order_reviews_dataset.csv"),
    ("geolocation", "olist_geolocation_dataset.csv"),
]


# ==================================================
# VALIDATION
# ==================================================

def validate_environment():
    """Validate configuration and source files."""

    if not DB_CONFIG["password"]:
        raise ValueError("POSTGRES_PASSWORD is missing from .env")

    for _, filename in LOAD_ORDER:
        file_path = DATA_DIR / filename

        if not file_path.exists():
            raise FileNotFoundError(
                f"Source file not found: {file_path}"
            )


def validate_empty_tables(cursor):
    """Prevent accidental duplicate imports."""

    for table_name, _ in LOAD_ORDER:
        cursor.execute(
            f'SELECT COUNT(*) FROM oltp."{table_name}"'
        )

        row_count = cursor.fetchone()[0]

        if row_count > 0:
            raise RuntimeError(
                f"Table oltp.{table_name} is not empty "
                f"({row_count:,} existing rows). "
                "Import cancelled."
            )


# ==================================================
# CSV LOADING
# ==================================================

def load_csv(cursor, table_name, filename):
    """Import a CSV file using PostgreSQL COPY."""

    file_path = DATA_DIR / filename

    with file_path.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as csv_file:

        reader = csv.reader(csv_file)
        columns = next(reader)

        column_list = ", ".join(
            f'"{column}"' for column in columns
        )

        copy_sql = f"""
            COPY oltp."{table_name}" ({column_list})
            FROM STDIN
            WITH (
                FORMAT CSV,
                HEADER TRUE,
                NULL '',
                ENCODING 'UTF8'
            )
        """

        csv_file.seek(0)
        cursor.copy_expert(copy_sql, csv_file)

    cursor.execute(
        f'SELECT COUNT(*) FROM oltp."{table_name}"'
    )

    row_count = cursor.fetchone()[0]

    print(f"  {table_name}: {row_count:,} rows imported")


def load_missing_categories(cursor):
    """Insert product categories without an English translation."""

    products_file = DATA_DIR / "olist_products_dataset.csv"

    with products_file.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as csv_file:

        reader = csv.DictReader(csv_file)

        categories = {
            row["product_category_name"]
            for row in reader
            if row["product_category_name"]
        }

    cursor.execute("""
        SELECT product_category_name
        FROM oltp.category_translation
    """)

    existing_categories = {
        row[0] for row in cursor.fetchall()
    }

    missing_categories = categories - existing_categories

    for category in sorted(missing_categories):
        cursor.execute("""
            INSERT INTO oltp.category_translation (
                product_category_name,
                product_category_name_english
            )
            VALUES (%s, NULL)
            ON CONFLICT (product_category_name) DO NOTHING
        """, (category,))

    print(
        f"  Additional categories registered: "
        f"{len(missing_categories)}"
    )

    if missing_categories:
        print("  Categories without translation:")
        for category in sorted(missing_categories):
            print(f"    - {category}")

# ==================================================
# MAIN PROCESS
# ==================================================

def main():

    print("=" * 50)
    print("OLIST - OLTP DATA LOADING")
    print("=" * 50)

    validate_environment()

    print("\nConnecting to PostgreSQL...")

    connection = psycopg2.connect(**DB_CONFIG)

    try:
        with connection:
            with connection.cursor() as cursor:

                print("Connection successful.")

                print("\nEnsuring OLTP schema and tables exist...")
                cursor.execute(OLTP_SCHEMA_SQL.read_text(encoding="utf-8"))

                print("Checking target tables...")
                validate_empty_tables(cursor)

                print("All target tables are empty.")

                print("\nStarting CSV import...\n")

                for table_name, filename in LOAD_ORDER:
                    load_csv(cursor, table_name, filename)
                    
                    if table_name == "category_translation":
                        load_missing_categories(cursor)

        print("\n" + "=" * 50)
        print("DATA LOADING COMPLETED SUCCESSFULLY")
        print("=" * 50)

    finally:
        connection.close()


if __name__ == "__main__":
    main()
