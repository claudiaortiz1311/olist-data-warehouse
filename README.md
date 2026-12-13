# Olist Data Warehouse & Business Intelligence

End-to-end Data Engineering and Business Intelligence project based on the 🇧🇷 Brazilian E-Commerce Public Dataset by Olist.

## Project Overview

This project aims to design and implement an analytical data architecture using a real-world e-commerce dataset.

The solution covers the data lifecycle, from the construction of a normalized transactional database (OLTP) to the development of a dimensional Data Warehouse (OLAP) and interactive Business Intelligence dashboards.

## Project Goals

- Explore and profile the source datasets.
- Design and implement a relational OLTP database using PostgreSQL.
- Build a dimensional Data Warehouse using a star schema.
- Transform and load data from OLTP into OLAP.
- Develop business KPIs and interactive dashboards with Metabase.
- Containerize the environment with Docker and Docker Compose.
- Deploy the solution to AWS.

## Architecture

The planned architecture consists of:

1. **Data Source:** Brazilian E-Commerce Public Dataset by Olist.
2. **Transactional Database (OLTP):** Relational data model implemented in PostgreSQL.
3. **Data Warehouse (OLAP):** Dimensional model and analytical transformations using SQL.
4. **Business Intelligence:** KPI analysis and dashboards developed with Metabase.
5. **Deployment:** Docker-based environment and cloud deployment using AWS.

## Technologies

- PostgreSQL 16
- SQL
- Python
- Pandas
- psycopg2
- pgAdmin
- Docker & Docker Compose
- Metabase
- Git & GitHub
- Linux
- Amazon Web Services (AWS)

## Repository Structure

```text
olist-data-warehouse/
├── database/
│   ├── oltp/          # OLTP schema and database scripts
│   └── olap/          # OLAP schema and transformation scripts
├── datasets/
│   └── raw/           # Raw CSV files (not tracked by Git)
├── docs/
│   ├── architecture/
│   ├── dashboard/
│   ├── data_model/
│   └── report/
├── notes/             # Technical notes and development references
├── scripts/           # Python data loading scripts
├── notebooks/         # Data exploration and profiling notebooks
├── .env.sample        # Environment variable template
├── .gitignore
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## Dataset

The project uses the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce).

The source dataset contains information about customers, orders, products, sellers, payments, reviews, and geolocation.

The following CSV files are required:

- `olist_customers_dataset.csv`
- `olist_geolocation_dataset.csv`
- `olist_order_items_dataset.csv`
- `olist_order_payments_dataset.csv`
- `olist_order_reviews_dataset.csv`
- `olist_orders_dataset.csv`
- `olist_products_dataset.csv`
- `olist_sellers_dataset.csv`
- `product_category_name_translation.csv`

### Synthetic Customer Attributes

Two additional columns were introduced in the customers dataset to enable broader analytical queries:

- `customer_birth_date`
- `customer_sex`

These attributes are **synthetically generated** and are not part of the original Olist dataset. They do not represent real customer demographic information and are included exclusively for educational and analytical purposes.

The original source data is preserved separately.

### Data Availability

Raw CSV files are not committed to this repository because of their size.

To run the project, download the original dataset from Kaggle, apply the documented synthetic attribute additions to the customers file, and place all nine CSV files in `datasets/raw/`.

See `datasets/raw/README.md` for additional information.

## Local Setup and Data Loading

### Prerequisites

Make sure the following tools are installed:

- Git
- Docker Desktop
- Python 3.9 or higher

### 1. Clone the repository

```bash
git clone https://github.com/claudiaortiz1311/olist-data-warehouse.git
cd olist-data-warehouse
```

### 2. Configure environment variables

Create a local `.env` file from the example template:

```bash
cp .env.sample .env
```

Update the values in `.env` with your local credentials.

**Important:** Never commit the `.env` file or share its credentials.

### 3. Add the source datasets

Place all nine required CSV files inside:

```text
datasets/raw/
```

The directory should contain the files listed in the Dataset section.

### 4. Start PostgreSQL, pgAdmin, and Metabase

Start the Docker services:

```bash
docker compose up -d
```

The services will be available at:

| Service    | Address                 |
| ---------- | ----------------------- |
| PostgreSQL | `localhost:5433`        |
| pgAdmin    | `http://localhost:5050` |
| Metabase   | `http://localhost:4000` |

### 5. Configure the PostgreSQL server in pgAdmin

Open pgAdmin and register a new server using the following connection settings:

| Field                | Value                                        |
| -------------------- | -------------------------------------------- |
| Name                 | Olist PostgreSQL                             |
| Host                 | `postgres`                                   |
| Port                 | `5432`                                       |
| Maintenance database | `olist_dw`                                   |
| Username             | `olist_user`                                 |
| Password             | Value POSTGRES_PASSWORD configured in `.env` |

The hostname `postgres` is used for communication between Docker containers.

### 6. Create the OLTP schema

Open the pgAdmin Query Tool and execute:

```text
database/oltp/01_create_oltp.sql
```

This script creates the normalized OLTP schema and its relational constraints.

### 7. Set up the Python environment

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the project dependencies:

```bash
pip install -r requirements.txt
```

### 8. Load the CSV files into PostgreSQL

Run the Python loading script:

```bash
python scripts/load_oltp.py
```

The script:

- Validates the environment variables and source files.
- Connects to the PostgreSQL database.
- Checks that the target tables are empty before importing.
- Loads the CSV files in foreign-key dependency order.
- Registers product categories that are missing from the English translation lookup, keeping their translation as `NULL`.
- Uses a database transaction to ensure that the loading process is atomic.

If an error occurs, the transaction is rolled back.

The loader is designed for the initial import into empty tables. It does not perform incremental updates or overwrite existing records.

### 9. Build and validate the OLAP dimensional model

Run the automated OLAP builder and data integrity validator after the OLTP data has been loaded:

```bash
python scripts/build_olap.py
```

Or run the SQL scripts directly inside the container:

```bash
docker exec olist_postgres psql -U olist_user -d olist_dw -v ON_ERROR_STOP=1 -f /database/olap/01_create_olap.sql
docker exec olist_postgres psql -U olist_user -d olist_dw -v ON_ERROR_STOP=1 -f /database/olap/02_validate_olap.sql
```

The script creates the `olap` schema with a star/constellation schema (two fact tables sharing dimensions), primary/foreign keys, and analytical indexes, and verifies zero row/amount discrepancies against `oltp`:

| Table | Grain | Description |
| --- | --- | --- |
| `olap.fact_order_items` | One product within an order | Sales metrics: price, freight and total |
| `olap.fact_orders` | One order | Payments (primary method by amount), review score, delivery days and date-based late delivery flag |
| `olap.dim_date` | One day with purchases | Year, quarter, month and weekday |
| `olap.dim_customer` | One customer per order | City, state, unique person ID, and synthetic sex, birth date, age and age group |
| `olap.dim_product` | One product | Category (translated with fallback), weight and volume |
| `olap.dim_seller` | One seller | City and state |

Payments and reviews are kept in `fact_orders` because they are recorded per order; joining them with order items would duplicate values.

### 10. Provision the Metabase BI Dashboard

Once `olist_metabase` is up on `http://localhost:4000`, run:

```bash
python scripts/setup_metabase.py
```

This script initializes Metabase (using `PGADMIN_DEFAULT_EMAIL` and `PGADMIN_PASSWORD` from `.env`), connects the `Olist DW` database scoped to the `olap` schema, creates 16 validated analytical questions, and builds the 4-tab interactive dashboard (**KPIs**, **Tendencias**, **Ranking**, **Segmentación**) with global filters (**Año**, **Estado (UF)**, **Categoría**). All SQL queries are also documented in `database/olap/03_dashboard_queries.sql`.

## Documentation

- **Data Models (OLTP & OLAP ERDs):** `docs/data_model/data_models.md`
- **Dashboard Design & KPIs:** `docs/dashboard/dashboard_design.md`

## Current Project Status

- [x] Repository and project structure created.
- [x] Source datasets collected and documented.
- [x] Initial data exploration and profiling completed.
- [x] PostgreSQL OLTP schema implemented.
- [x] Docker environment configured (PostgreSQL + pgAdmin + Metabase).
- [x] Python CSV loading script implemented.
- [x] Initial OLTP data loading completed.
- [x] OLTP & OLAP data integrity validation automated (`02_validate_olap.sql` & `build_olap.py`).
- [x] OLAP dimensional model implementation & quality refinements.
- [x] ETL & BI provisioning scripts developed (`load_oltp.py`, `build_olap.py`, `setup_metabase.py`).
- [x] Metabase 4-tab dashboard and analytical SQL queries created.
- [x] Data model and dashboard design documentation (`docs/`).
- [ ] AWS deployment.

## Data Source and License

Dataset: Brazilian E-Commerce Public Dataset by Olist.

Source: [Kaggle – Olist Brazilian E-Commerce Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)

License: CC BY-NC-SA 4.0.

This project is intended for educational and non-commercial purposes. The original dataset is attributed to Olist and remains subject to its original license terms.
