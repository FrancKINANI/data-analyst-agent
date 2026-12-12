"""initial schema from schema.sql

Revision ID: ca34742820ce
Revises: 
Create Date: 2026-12-12 20:26:45.683269

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ca34742820ce'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # STAGING SCHEMA
    op.execute("CREATE SCHEMA IF NOT EXISTS staging;")
    op.execute("CREATE SCHEMA IF NOT EXISTS olist;")

    # Staging tables (all text, no constraints)
    op.execute("""
    CREATE TABLE IF NOT EXISTS staging.customers (
        customer_id                text,
        customer_unique_id         text,
        customer_zip_code_prefix   text,
        customer_city              text,
        customer_state             text
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS staging.orders (
        order_id                        text,
        customer_id                     text,
        order_status                    text,
        order_purchase_timestamp        text,
        order_approved_at               text,
        order_delivered_carrier_date    text,
        order_delivered_customer_date   text,
        order_estimated_delivery_date   text
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS staging.order_items (
        order_id             text,
        order_item_id        text,
        product_id           text,
        seller_id            text,
        shipping_limit_date  text,
        price                text,
        freight_value        text
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS staging.payments (
        order_id              text,
        payment_sequential    text,
        payment_type          text,
        payment_installments  text,
        payment_value         text
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS staging.reviews (
        review_id              text,
        order_id               text,
        review_score           text,
        review_comment_title   text,
        review_comment_message text,
        review_creation_date   text,
        review_answer_timestamp text
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS staging.products (
        product_id                  text,
        product_category_name       text,
        product_name_lenght         text,
        product_description_lenght  text,
        product_photos_qty          text,
        product_weight_g            text,
        product_length_cm           text,
        product_height_cm           text,
        product_width_cm            text
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS staging.sellers (
        seller_id               text,
        seller_zip_code_prefix  text,
        seller_city             text,
        seller_state            text
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS staging.geolocation (
        geolocation_zip_code_prefix text,
        geolocation_lat             text,
        geolocation_lng             text,
        geolocation_city            text,
        geolocation_state           text
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS staging.product_category_name_translation (
        product_category_name         text,
        product_category_name_english text
    );
    """)

    # OLIST SCHEMA - target model
    op.execute("""
    CREATE TABLE IF NOT EXISTS olist.product_category (
        category_name     text PRIMARY KEY,
        category_name_en  text
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS olist.customers (
        customer_id         text PRIMARY KEY,
        customer_unique_id  text,
        zip_code_prefix     text,
        city                text,
        state               char(2)
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS olist.sellers (
        seller_id        text PRIMARY KEY,
        zip_code_prefix  text,
        city             text,
        state            char(2)
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS olist.products (
        product_id          text PRIMARY KEY,
        category_name       text REFERENCES olist.product_category (category_name),
        name_length         smallint,
        description_length  integer,
        photos_qty          smallint,
        weight_g            integer,
        length_cm           smallint,
        height_cm           smallint,
        width_cm            smallint
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS olist.orders (
        order_id                text PRIMARY KEY,
        customer_id             text REFERENCES olist.customers (customer_id),
        status                  text,
        purchase_ts             timestamp,
        approved_ts             timestamp,
        delivered_carrier_ts    timestamp,
        delivered_customer_ts   timestamp,
        estimated_delivery_ts   timestamp
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS olist.order_items (
        order_id           text NOT NULL REFERENCES olist.orders (order_id),
        order_item_id      smallint NOT NULL,
        product_id         text NOT NULL REFERENCES olist.products (product_id),
        seller_id          text NOT NULL REFERENCES olist.sellers (seller_id),
        shipping_limit_ts  timestamp,
        price              numeric(12, 2),
        freight_value      numeric(12, 2),
        PRIMARY KEY (order_id, order_item_id)
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS olist.payments (
        order_id              text NOT NULL REFERENCES olist.orders (order_id),
        payment_sequential    smallint NOT NULL,
        payment_type          text,
        payment_installments  smallint,
        payment_value         numeric(12, 2),
        PRIMARY KEY (order_id, payment_sequential)
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS olist.reviews (
        review_id        text NOT NULL,
        order_id         text NOT NULL REFERENCES olist.orders (order_id),
        score            smallint,
        comment_title    text,
        comment_message  text,
        creation_ts      timestamp,
        answer_ts        timestamp,
        PRIMARY KEY (review_id, order_id)
    );
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS olist.geolocation_zip (
        zip_code_prefix  text PRIMARY KEY,
        latitude         numeric(9, 6),
        longitude        numeric(9, 6),
        city             text,
        state            char(2)
    );
    """)

    # Indexes
    op.execute("CREATE INDEX IF NOT EXISTS idx_orders_customer ON olist.orders (customer_id);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_orders_purchase_ts ON olist.orders (purchase_ts);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_orders_status ON olist.orders (status);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_items_product ON olist.order_items (product_id);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_items_seller ON olist.order_items (seller_id);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_reviews_order ON olist.reviews (order_id);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_customers_unique ON olist.customers (customer_unique_id);")


def downgrade() -> None:
    """Downgrade schema - drop all tables in reverse order."""
    # Drop indexes first
    op.execute("DROP INDEX IF EXISTS idx_orders_customer;")
    op.execute("DROP INDEX IF EXISTS idx_orders_purchase_ts;")
    op.execute("DROP INDEX IF EXISTS idx_orders_status;")
    op.execute("DROP INDEX IF EXISTS idx_items_product;")
    op.execute("DROP INDEX IF EXISTS idx_items_seller;")
    op.execute("DROP INDEX IF EXISTS idx_reviews_order;")
    op.execute("DROP INDEX IF EXISTS idx_customers_unique;")

    # Drop olist tables
    op.execute("DROP TABLE IF EXISTS olist.geolocation_zip;")
    op.execute("DROP TABLE IF EXISTS olist.reviews;")
    op.execute("DROP TABLE IF EXISTS olist.payments;")
    op.execute("DROP TABLE IF EXISTS olist.order_items;")
    op.execute("DROP TABLE IF EXISTS olist.orders;")
    op.execute("DROP TABLE IF EXISTS olist.products;")
    op.execute("DROP TABLE IF EXISTS olist.sellers;")
    op.execute("DROP TABLE IF EXISTS olist.customers;")
    op.execute("DROP TABLE IF EXISTS olist.product_category;")

    # Drop staging tables
    op.execute("DROP TABLE IF EXISTS staging.product_category_name_translation;")
    op.execute("DROP TABLE IF EXISTS staging.geolocation;")
    op.execute("DROP TABLE IF EXISTS staging.sellers;")
    op.execute("DROP TABLE IF EXISTS staging.products;")
    op.execute("DROP TABLE IF EXISTS staging.reviews;")
    op.execute("DROP TABLE IF EXISTS staging.payments;")
    op.execute("DROP TABLE IF EXISTS staging.order_items;")
    op.execute("DROP TABLE IF EXISTS staging.orders;")
    op.execute("DROP TABLE IF EXISTS staging.customers;")

    # Drop schemas
    op.execute("DROP SCHEMA IF EXISTS olist CASCADE;")
    op.execute("DROP SCHEMA IF EXISTS staging CASCADE;")
