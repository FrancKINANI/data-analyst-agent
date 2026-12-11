#!/usr/bin/env python3
"""Ingestion des CSV Olist dans PostgreSQL.

Étapes :
  1. création des schémas `staging` et `olist` (src/pipeline/sql/schema.sql) ;
  2. COPY de chaque CSV dans sa table `staging` (tout en text) ;
  3. transformation / typage vers `olist` (src/pipeline/sql/transform.sql), y compris
     l'agrégation de la géolocalisation par préfixe postal ;
  4. affichage des volumétries avant / après.

Le script ne crée pas la base : elle doit exister au préalable.
    createdb olist

Usage :
    python3 src/pipeline/ingest_olist.py --dsn postgresql:///olist
    DATABASE_URL=postgresql://user:pass@localhost/olist python3 src/pipeline/ingest_olist.py

Dépendance : psycopg 3 (voir src/pipeline/requirements.txt).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA = ROOT / "data" / "raw" / "olist"
DEFAULT_SCHEMA = ROOT / "src" / "pipeline" / "sql" / "schema.sql"
DEFAULT_TRANSFORM = ROOT / "src" / "pipeline" / "sql" / "transform.sql"

# table staging -> (fichier CSV, colonnes dans l'ordre du schéma)
SOURCES: dict[str, tuple[str, list[str]]] = {
    "customers": (
        "olist_customers_dataset.csv",
        [
            "customer_id",
            "customer_unique_id",
            "customer_zip_code_prefix",
            "customer_city",
            "customer_state",
        ],
    ),
    "orders": (
        "olist_orders_dataset.csv",
        [
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ],
    ),
    "order_items": (
        "olist_order_items_dataset.csv",
        [
            "order_id",
            "order_item_id",
            "product_id",
            "seller_id",
            "shipping_limit_date",
            "price",
            "freight_value",
        ],
    ),
    "payments": (
        "olist_order_payments_dataset.csv",
        [
            "order_id",
            "payment_sequential",
            "payment_type",
            "payment_installments",
            "payment_value",
        ],
    ),
    "reviews": (
        "olist_order_reviews_dataset.csv",
        [
            "review_id",
            "order_id",
            "review_score",
            "review_comment_title",
            "review_comment_message",
            "review_creation_date",
            "review_answer_timestamp",
        ],
    ),
    "products": (
        "olist_products_dataset.csv",
        [
            "product_id",
            "product_category_name",
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm",
        ],
    ),
    "sellers": (
        "olist_sellers_dataset.csv",
        [
            "seller_id",
            "seller_zip_code_prefix",
            "seller_city",
            "seller_state",
        ],
    ),
    "geolocation": (
        "olist_geolocation_dataset.csv",
        [
            "geolocation_zip_code_prefix",
            "geolocation_lat",
            "geolocation_lng",
            "geolocation_city",
            "geolocation_state",
        ],
    ),
    "product_category_name_translation": (
        "product_category_name_translation.csv",
        ["product_category_name", "product_category_name_english"],
    ),
}

FINAL_TABLES = [
    "product_category",
    "customers",
    "sellers",
    "products",
    "orders",
    "order_items",
    "payments",
    "reviews",
    "geolocation_zip",
]


def read_statements(path: Path) -> list[str]:
    """Découpe un fichier SQL en instructions (nos fichiers n'ont pas de ; littéraux)."""
    sql = path.read_text(encoding="utf-8")
    return [statement.strip() for statement in sql.split(";") if statement.strip()]


def run_sql_file(conn, path: Path) -> None:
    statements = read_statements(path)
    with conn.cursor() as cur:
        for statement in statements:
            cur.execute(statement)
    print(f"  {path.name} : {len(statements)} instructions exécutées.")


def copy_csv(conn, table: str, columns: list[str], path: Path) -> int:
    """COPY le CSV dans staging.<table>, en sautant la ligne d'en-tête."""
    column_list = ", ".join(columns)
    statement = (
        f"COPY staging.{table} ({column_list}) FROM STDIN "
        "WITH (FORMAT csv, ENCODING 'UTF8')"
    )
    with open(path, encoding="utf-8-sig", newline="") as handle:
        handle.readline()  # en-tête (gère aussi le BOM de la table de traduction)
        with conn.cursor() as cur, cur.copy(statement) as copy:
            while chunk := handle.read(1 << 20):
                copy.write(chunk)
    with conn.cursor() as cur:
        cur.execute(f"SELECT count(*) FROM staging.{table}")
        return cur.fetchone()[0]


def table_counts(conn, schema: str, tables: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    with conn.cursor() as cur:
        for table in tables:
            cur.execute(f"SELECT count(*) FROM {schema}.{table}")
            counts[table] = cur.fetchone()[0]
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Charge les CSV Olist dans PostgreSQL."
    )
    parser.add_argument(
        "--dsn",
        default=os.environ.get("DATABASE_URL", "postgresql:///olist"),
        help="chaîne de connexion psycopg (défaut : $DATABASE_URL ou postgresql:///olist)",
    )
    parser.add_argument(
        "--data", type=Path, default=DEFAULT_DATA, help="répertoire des CSV"
    )
    parser.add_argument(
        "--schema", type=Path, default=DEFAULT_SCHEMA, help="fichier DDL"
    )
    parser.add_argument(
        "--transform", type=Path, default=DEFAULT_TRANSFORM, help="fichier SQL de transformation"
    )
    args = parser.parse_args()

    try:
        import psycopg
    except ImportError:
        print(
            "psycopg 3 est requis : pip install -r src/pipeline/requirements.txt",
            file=sys.stderr,
        )
        return 1

    missing = [
        filename
        for filename, _ in SOURCES.values()
        if not (args.data / filename).exists()
    ]
    if missing:
        print(
            f"CSV introuvables dans {args.data} : {', '.join(missing)}",
            file=sys.stderr,
        )
        return 1

    print(f"Connexion à {args.dsn} ...")
    try:
        conn = psycopg.connect(args.dsn)
    except psycopg.Error as error:
        print(
            "Connexion impossible. La base existe-t-elle ? (createdb olist)\n"
            f"Détail : {error}",
            file=sys.stderr,
        )
        return 1

    try:
        with conn.transaction():
            print("[1/4] Création des schémas et tables ...")
            run_sql_file(conn, args.schema)

        with conn.transaction():
            print("[2/4] Chargement brut dans staging ...")
            for table in SOURCES:
                conn.execute(f"TRUNCATE staging.{table}")
            staged: dict[str, int] = {}
            for table, (filename, columns) in SOURCES.items():
                count = copy_csv(conn, table, columns, args.data / filename)
                staged[table] = count
                print(f"  {filename:<42} {count:>9,} lignes")
            print(f"  Total staging : {sum(staged.values()):>9,} lignes")

        with conn.transaction():
            print("[3/4] Transformation vers le schéma olist ...")
            run_sql_file(conn, args.transform)

        print("[4/4] Volumétries finales :")
        final = table_counts(conn, "olist", FINAL_TABLES)
        for table in FINAL_TABLES:
            print(f"  olist.{table:<22} {final[table]:>9,} lignes")

        review_delta = staged.get("reviews", 0) - final.get("reviews", 0)
        if review_delta > 0:
            print(
                f"  Note : {review_delta:,} ligne(s) d'avis fusionnée(s) "
                "(même couple review_id / order_id)."
            )
        print("  Note : geolocation (1 000 163 lignes) est agrégée par préfixe postal.")
        print("Ingestion terminée.")
        return 0
    except psycopg.Error as error:
        print(f"Échec PostgreSQL : {error}", file=sys.stderr)
        print(
            "La transaction en cours a été annulée : aucune écriture partielle "
            "n'a été conservée.",
            file=sys.stderr,
        )
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
