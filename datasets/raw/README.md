# Raw Dataset

This directory contains the raw CSV files required by the Olist Data Warehouse project.

## Source

Brazilian E-Commerce Public Dataset by Olist:

https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce

License: CC BY-NC-SA 4.0.

## Required Files

The following nine CSV files must be placed in this directory:

- olist_customers_dataset.csv
- olist_geolocation_dataset.csv
- olist_order_items_dataset.csv
- olist_order_payments_dataset.csv
- olist_order_reviews_dataset.csv
- olist_orders_dataset.csv
- olist_products_dataset.csv
- olist_sellers_dataset.csv
- product_category_name_translation.csv

## Synthetic Attributes

The `olist_customers_dataset.csv` file includes two additional synthetic columns:

- `customer_birth_date`
- `customer_sex`

These attributes were generated for educational and analytical purposes. They are not included in the original Olist dataset and do not represent real customer demographic information.

## Data Storage

Raw CSV files are excluded from Git tracking because of their size.

Download the original dataset, apply the documented customer attribute additions, and place the resulting files in this directory before running the data loading script.
