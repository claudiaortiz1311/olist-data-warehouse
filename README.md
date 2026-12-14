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
│   ├── architecture/  # End-to-end architecture and AWS EC2 deployment guide
│   ├── dashboard/     # Metabase Dashboard 2.0 design, filters, and KPIs
│   ├── data_model/    # OLTP and OLAP ERDs and denormalization criteria
│   └── report/        # Final Bootcamp report (Informe TP Final)
├── scripts/           # Python ETL, OLAP validation, and Metabase provisioning scripts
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

This script creates the normalized OLTP schema and its relational constraints. *(Note: `scripts/load_oltp.py` also executes `01_create_oltp.sql` automatically using `IF NOT EXISTS` before importing the CSVs).*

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
| `olap.dim_customer` | One customer per order | City, state, full state label (`state_name`), average postal coordinates (`lat`, `lng`), unique person ID, and synthetic sex, birth date, age and age group |
| `olap.dim_product` | One product | Category (translated with fallback), clean display label (`category_name`), weight and volume |
| `olap.dim_seller` | One seller | City and state |

Payments and reviews are kept in `fact_orders` because they are recorded per order; joining them with order items would duplicate values.

### 10. Provision the Metabase BI Dashboard

Once `olist_metabase` is up on `http://localhost:4000`, run:

```bash
python scripts/setup_metabase.py
```

This script initializes Metabase (using `PGADMIN_DEFAULT_EMAIL` and `PGADMIN_PASSWORD` from `.env`), connects the `Olist DW` database scoped to the `olap` schema, registers the custom GeoJSON map of Brazil's 27 states, creates 17 validated analytical questions, and builds the 4-tab interactive dashboard (**1. Resumen & Salud**, **2. Tendencias & Logística**, **3. Pareto & Rankings**, **4. Mapa & Segmentos**) with 4 native dropdown *Field Filters* (**Fecha de Compra**, **Año**, **Estado (UF)**, **Categoría**). All SQL queries are also documented in `database/olap/03_dashboard_queries.sql`.

### 11. Deploy to AWS EC2

The same Docker Compose setup runs on an Amazon EC2 instance. The steps below were validated for this project. Credentials, the public IP and the dashboard link are **not** stored in this repository: they are delivered separately.

#### 11.1 Create the EC2 instance

| Setting | Value |
| --- | --- |
| AMI | Amazon Linux 2023 |
| Instance type | `t3.small` (2 GB RAM, the minimum Metabase needs) |
| Storage | 20 GiB gp3 |
| Key pair | New RSA `.pem` key (keep it private, never commit it) |
| Network | Default VPC, auto-assign public IP enabled |

Security Group inbound rules:

| Port | Source | Purpose |
| --- | --- | --- |
| 22 (SSH) | My IP only | Administration |
| 4000 (TCP) | Anywhere | Metabase |
| 5050 (TCP) | Anywhere | pgAdmin |

Do **not** open port `5433`: PostgreSQL stays reachable only through the internal Docker network. The services use plain HTTP, so open them with `http://`, not `https://`.

#### 11.2 Install Git, Docker and Docker Compose

Connect with `ssh -i <your-key>.pem ec2-user@<EC2_PUBLIC_IP>` and run:

```bash
sudo dnf update -y
sudo dnf install git docker python3 -y
sudo systemctl enable --now docker
sudo usermod -aG docker ec2-user
sudo mkdir -p /usr/local/lib/docker/cli-plugins
sudo curl -SL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64 \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
```

Log out and back in so the `docker` group applies, then check `git --version`, `docker --version` and `docker compose version`.

#### 11.3 Clone the project, add swap and start the services

```bash
git clone https://github.com/claudiaortiz1311/olist-data-warehouse.git
cd olist-data-warehouse
cp .env.sample .env
nano .env
```

Replace every password in `.env` with long, unique, alphanumeric values (the instance is exposed to the internet). Then add swap, because 2 GB of RAM is tight for three services, and start the stack:

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
docker compose up -d
docker ps
```

`docker ps` should list `olist_postgres` (healthy), `olist_pgadmin` and `olist_metabase`.

#### 11.4 Load the database

The raw CSV files are not in Git, so the database is moved as a compressed backup. On the local machine, with the OLAP model already built and validated, create the dump (do not use shell redirection `>` in Windows PowerShell, it corrupts binary files):

```bash
docker exec olist_postgres pg_dump -U olist_user -Fc -f /tmp/olist_dw.dump olist_dw
docker cp olist_postgres:/tmp/olist_dw.dump .
scp -i <your-key>.pem olist_dw.dump ec2-user@<EC2_PUBLIC_IP>:~/
```

On the EC2 instance, restore it:

```bash
docker cp ~/olist_dw.dump olist_postgres:/tmp/olist_dw.dump
docker exec olist_postgres pg_restore -U olist_user -d olist_dw --no-owner /tmp/olist_dw.dump
docker exec olist_postgres psql -U olist_user -d olist_dw -c "SELECT COUNT(*) FROM olap.fact_orders;"
```

The last query must return `99441`. The `.dump` file must never be committed to Git.

Alternative: copy the nine CSV files to `datasets/raw/` with `scp` and run steps 7 to 9 on the instance.

#### 11.5 Provision the dashboard

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install python-dotenv
python scripts/setup_metabase.py
```

The script creates the Metabase admin account (`PGADMIN_DEFAULT_EMAIL` and `PGADMIN_PASSWORD` from `.env`), connects the database and builds the dashboard. It prints a `localhost` URL: on the instance the dashboard is available at `http://<EC2_PUBLIC_IP>:4000/dashboard/2`.

#### 11.6 Read-only user for viewers

To share the dashboard without letting viewers modify the charts, create a second Metabase user from **Admin settings > People**: keep it only in the **All Users** group (not Administrators) and give that group **View** (not Curate) access to the `Olist TP Final` collection from **Admin settings > Permissions**. Do not publish these credentials in this repository.

#### 11.7 Operation notes

- Without an Elastic IP, the public IP changes every time the instance is restarted. Update the dashboard link when that happens.
- Keep the instance running while the project is being evaluated, and stop or terminate it afterwards to avoid charges.
- Never commit `.env`, the `.pem` key, database dumps, or the dashboard credentials.

## Documentation

- **Final Project Report (Informe TP Final):** [`docs/report/informe_tp_final.md`](docs/report/informe_tp_final.md)
- **Solution Architecture & AWS Deployment:** [`docs/architecture/architecture.md`](docs/architecture/architecture.md)
- **Data Models (OLTP & OLAP ERDs):** [`docs/data_model/data_models.md`](docs/data_model/data_models.md)
- **Dashboard Design & KPIs (v2.0):** [`docs/dashboard/dashboard_design.md`](docs/dashboard/dashboard_design.md)
- **Raw Dataset & Synthetic Attributes Guide:** [`datasets/raw/README.md`](datasets/raw/README.md)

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
- [x] AWS deployment (EC2 + Docker Compose, see section 11).

## Data Source and License

Dataset: Brazilian E-Commerce Public Dataset by Olist.

Source: [Kaggle – Olist Brazilian E-Commerce Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)

License: CC BY-NC-SA 4.0.

This project is intended for educational and non-commercial purposes. The original dataset is attributed to Olist and remains subject to its original license terms.
