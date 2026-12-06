# Olist Data Warehouse & Business Intelligence

End-to-end Data Engineering and Business Intelligence project based on the Brazilian E-Commerce Public Dataset by Olist.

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

- PostgreSQL
- SQL
- pgAdmin
- Docker & Docker Compose
- Metabase
- Git & GitHub
- Linux
- Amazon Web Services (AWS)

## Repository Structure

```text
datasets/       Source dataset documentation and raw files
database/       SQL scripts for OLTP and OLAP
docs/           Architecture, data model, dashboard and project documentation
notes/          Technical notes and development references
