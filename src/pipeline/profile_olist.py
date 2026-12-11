#!/usr/bin/env python3
"""Profilage des CSV Olist avec la bibliothèque standard uniquement.

Usage :
    python3 src/pipeline/profile_olist.py [--data DIR] [--out FICHIER]

Produit un rapport Markdown (docs/data_quality_report.md) : colonnes, types
observés, clés candidates, valeurs manquantes, doublons et anomalies.

Aucune écriture en base : le script ne fait que lire data/raw/olist/.
"""

from __future__ import annotations

import argparse
import csv
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA = ROOT / "data" / "raw" / "olist"
DEFAULT_OUT = ROOT / "docs" / "data_quality_report.md"

MAX_DISTINCT = 200_000  # au-delà, on cesse de stocker les valeurs distinctes
MAX_TOP = 2_000  # au-delà, on cesse de compter les modalités

FILENAMES = {
    "customers": "olist_customers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "translation": "product_category_name_translation.csv",
}

ORDER = [
    "customers",
    "orders",
    "order_items",
    "payments",
    "reviews",
    "products",
    "sellers",
    "translation",
    "geolocation",
]

CANDIDATE_COMPOSITES = {
    "order_items": [("order_id", "order_item_id")],
    "payments": [("order_id", "payment_sequential")],
    "reviews": [("review_id", "order_id")],
    "geolocation": [
        ("geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng")
    ],
}

INT_RE = re.compile(r"^-?\d+$")
DEC_RE = re.compile(r"^-?\d+\.\d+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}$")

KIND_LABEL = {
    "int": "entier",
    "decimal": "décimal",
    "date": "date",
    "timestamp": "timestamp",
    "text": "texte",
}
SQL_TYPE = {
    "int": "bigint",
    "decimal": "numeric",
    "date": "date",
    "timestamp": "timestamp",
    "text": "text",
}


def fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def classify(value: str) -> str:
    if INT_RE.match(value):
        return "int"
    if DEC_RE.match(value):
        return "decimal"
    if DATE_RE.match(value):
        return "date"
    if TS_RE.match(value):
        return "timestamp"
    return "text"


def parse_dt(value: str | None) -> datetime | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def iter_rows(path: Path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        yield from csv.DictReader(handle)


def profile_file(name: str, path: Path) -> dict:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames or []
        stats = {
            column: {
                "nulls": 0,
                "values": 0,
                "kinds": Counter(),
                "seen": set(),
                "truncated": False,
                "min": None,
                "max": None,
                "samples": [],
                "top": Counter(),
                "top_truncated": False,
            }
            for column in columns
        }
        rows = 0
        row_hashes: set[int] = set()
        duplicates = 0
        dup_truncated = False

        for row in reader:
            rows += 1
            values = [row.get(column) or "" for column in columns]

            row_hash = hash(tuple(values))
            if not dup_truncated:
                if row_hash in row_hashes:
                    duplicates += 1
                else:
                    row_hashes.add(row_hash)
                    if len(row_hashes) > MAX_DISTINCT:
                        dup_truncated = True

            for column, raw in zip(columns, values):
                state = stats[column]
                value = raw.strip()
                if not value:
                    state["nulls"] += 1
                    continue
                state["values"] += 1
                if len(state["samples"]) < 2:
                    state["samples"].append(value)

                kind = classify(value)
                state["kinds"][kind] += 1

                if not state["top_truncated"]:
                    state["top"][value] += 1
                    if len(state["top"]) > MAX_TOP:
                        state["top_truncated"] = True

                if not state["truncated"]:
                    state["seen"].add(hash(value))
                    if len(state["seen"]) > MAX_DISTINCT:
                        state["truncated"] = True

                if kind in ("int", "decimal"):
                    number = float(value)
                    if state["min"] is None or number < state["min"]:
                        state["min"] = number
                    if state["max"] is None or number > state["max"]:
                        state["max"] = number
                elif kind in ("date", "timestamp"):
                    if state["min"] is None or value < state["min"]:
                        state["min"] = value
                    if state["max"] is None or value > state["max"]:
                        state["max"] = value

    return {
        "name": name,
        "path": str(path),
        "filename": path.name,
        "columns": columns,
        "rows": rows,
        "stats": stats,
        "duplicates": duplicates,
        "duplicates_truncated": dup_truncated,
    }


def column_sql_type(state: dict) -> tuple[str, str]:
    kinds = state["kinds"]
    if not kinds:
        return "text", "colonne vide"
    kind, _ = kinds.most_common(1)[0]
    detail = ""
    if len(kinds) > 1:
        detail = "mixte : " + ", ".join(
            f"{KIND_LABEL[k]} {fmt(v)}" for k, v in kinds.most_common()
        )
    return SQL_TYPE[kind], detail


def single_keys(profile: dict) -> list[str]:
    keys = []
    for column in profile["columns"]:
        state = profile["stats"][column]
        if (
            profile["rows"] > 0
            and state["nulls"] == 0
            and not state["truncated"]
            and len(state["seen"]) == profile["rows"]
        ):
            keys.append(column)
    return keys


def composite_key(path: Path, columns: tuple[str, ...]) -> tuple[int, int, int]:
    rows = 0
    seen: set[int] = set()
    duplicates = 0
    for row in iter_rows(path):
        rows += 1
        key_hash = hash(tuple((row.get(column) or "").strip() for column in columns))
        if key_hash in seen:
            duplicates += 1
        else:
            seen.add(key_hash)
    return rows, len(seen), duplicates


def analyse(data_dir: Path) -> dict[str, list[str]]:
    """Contrôles ciblés : intégrité référentielle, chronologie, montants."""
    path = lambda key: data_dir / FILENAMES[key]  # noqa: E731
    out: dict[str, list[str]] = defaultdict(list)

    # --- ensembles d'identifiants (petits volumes)
    order_ids = {r["order_id"].strip() for r in iter_rows(path("orders"))}
    customer_ids = {r["customer_id"].strip() for r in iter_rows(path("customers"))}
    product_ids = {r["product_id"].strip() for r in iter_rows(path("products"))}
    seller_ids = {r["seller_id"].strip() for r in iter_rows(path("sellers"))}
    categories = {
        (r["product_category_name"] or "").strip()
        for r in iter_rows(path("translation"))
    } - {""}

    # --- orders : statuts, nulls, chronologie
    statuses: Counter[str] = Counter()
    null_dates: Counter[str] = Counter()
    chrono: Counter[str] = Counter()
    purchase: dict[str, datetime] = {}
    delivered_at: dict[str, datetime | None] = {}
    years: Counter[int] = Counter()
    customer_orphans = 0
    missing_delivery_date = 0
    late_deliveries = 0

    for row in iter_rows(path("orders")):
        order_id = row["order_id"].strip()
        status = (row["order_status"] or "").strip()
        statuses[status] += 1
        customer_id = (row["customer_id"] or "").strip()
        if customer_id not in customer_ids:
            customer_orphans += 1

        purchased = parse_dt(row["order_purchase_timestamp"])
        approved = parse_dt(row["order_approved_at"])
        carrier = parse_dt(row["order_delivered_carrier_date"])
        delivered = parse_dt(row["order_delivered_customer_date"])
        estimated = parse_dt(row["order_estimated_delivery_date"])

        purchase[order_id] = purchased
        delivered_at[order_id] = delivered

        for label, value in (
            ("order_approved_at", row["order_approved_at"]),
            ("order_delivered_carrier_date", row["order_delivered_carrier_date"]),
            ("order_delivered_customer_date", row["order_delivered_customer_date"]),
            ("order_estimated_delivery_date", row["order_estimated_delivery_date"]),
        ):
            if not (value or "").strip():
                null_dates[label] += 1

        if purchased:
            years[purchased.year] += 1
        if approved and purchased and approved < purchased:
            chrono["approbation avant achat"] += 1
        if carrier and approved and carrier < approved:
            chrono["expédition avant approbation"] += 1
        if delivered and carrier and delivered < carrier:
            chrono["livraison avant expédition"] += 1
        if delivered and purchased and delivered < purchased:
            chrono["livraison avant achat"] += 1
        if delivered and estimated and delivered > estimated:
            late_deliveries += 1
        if status == "delivered" and delivered is None:
            missing_delivery_date += 1

    out["orders"] += [
        f"Statuts : " + ", ".join(f"`{k}` {fmt(v)}" for k, v in statuses.most_common()),
        f"Commandes par année d'achat : "
        + ", ".join(f"{y} : {fmt(n)}" for y, n in sorted(years.items())),
        f"`customer_id` absents de `customers` : {fmt(customer_orphans)}",
        f"Statut `delivered` sans date de livraison : {fmt(missing_delivery_date)}",
        "Valeurs manquantes : "
        + ", ".join(f"`{k}` {fmt(v)}" for k, v in null_dates.most_common()),
        "Incohérences de dates : "
        + (", ".join(f"{k} {fmt(v)}" for k, v in chrono.most_common()) or "aucune"),
        f"Livraisons après la date estimée (retard) : {fmt(late_deliveries)}",
    ]

    # --- order_items
    item_orphan_order = item_orphan_product = item_orphan_seller = 0
    price_nonpos = freight_negative = freight_zero = 0
    shipping_before_purchase = 0
    item_rows = 0
    order_item_max: dict[str, int] = {}
    order_item_count: Counter[str] = Counter()
    item_seen: set[int] = set()
    item_duplicates = 0
    items_total: dict[str, float] = defaultdict(float)

    for row in iter_rows(path("order_items")):
        item_rows += 1
        order_id = (row["order_id"] or "").strip()
        product_id = (row["product_id"] or "").strip()
        seller_id = (row["seller_id"] or "").strip()
        if order_id not in order_ids:
            item_orphan_order += 1
        if product_id not in product_ids:
            item_orphan_product += 1
        if seller_id not in seller_ids:
            item_orphan_seller += 1

        try:
            item_id = int((row["order_item_id"] or "").strip())
        except ValueError:
            item_id = 0
        key_hash = hash((order_id, item_id))
        if key_hash in item_seen:
            item_duplicates += 1
        else:
            item_seen.add(key_hash)
        order_item_count[order_id] += 1
        order_item_max[order_id] = max(order_item_max.get(order_id, 0), item_id)

        price = float((row["price"] or "0").strip() or 0)
        freight = float((row["freight_value"] or "0").strip() or 0)
        items_total[order_id] += price + freight
        if price <= 0:
            price_nonpos += 1
        if freight < 0:
            freight_negative += 1
        if freight == 0:
            freight_zero += 1

        limit = parse_dt(row["shipping_limit_date"])
        purchased = purchase.get(order_id)
        if limit and purchased and limit < purchased:
            shipping_before_purchase += 1

    orders_with_gaps = sum(
        1
        for order_id, count in order_item_count.items()
        if order_item_max.get(order_id, 0) != count
    )
    out["order_items"] += [
        f"`order_id` absents de `orders` : {fmt(item_orphan_order)}",
        f"`product_id` absents de `products` : {fmt(item_orphan_product)}",
        f"`seller_id` absents de `sellers` : {fmt(item_orphan_seller)}",
        f"Doublons sur (`order_id`, `order_item_id`) : {fmt(item_duplicates)}",
        f"Commandes dont la numérotation des articles n'est pas continue : {fmt(orders_with_gaps)}",
        f"Prix <= 0 : {fmt(price_nonpos)}",
        f"Fret < 0 : {fmt(freight_negative)} (fret nul : {fmt(freight_zero)})",
        f"`shipping_limit_date` antérieure à l'achat : {fmt(shipping_before_purchase)}",
    ]

    # --- payments
    payment_types: Counter[str] = Counter()
    installments_bad = value_nonpos = payment_orphans = 0
    payments_total: dict[str, float] = defaultdict(float)
    payment_seen: set[int] = set()
    payment_duplicates = 0

    for row in iter_rows(path("payments")):
        order_id = (row["order_id"] or "").strip()
        payment_types[(row["payment_type"] or "").strip()] += 1
        if order_id not in order_ids:
            payment_orphans += 1
        key_hash = hash((order_id, (row["payment_sequential"] or "").strip()))
        if key_hash in payment_seen:
            payment_duplicates += 1
        else:
            payment_seen.add(key_hash)

        try:
            installments = int((row["payment_installments"] or "").strip())
        except ValueError:
            installments = 0
        if installments <= 0:
            installments_bad += 1
        value = float((row["payment_value"] or "0").strip() or 0)
        payments_total[order_id] += value
        if value <= 0:
            value_nonpos += 1

    mismatched = 0
    compared = 0
    for order_id, total in payments_total.items():
        if order_id in items_total:
            compared += 1
            if abs(total - items_total[order_id]) > 0.01:
                mismatched += 1
    items_without_payment = sum(1 for oid in items_total if oid not in payments_total)

    out["payments"] += [
        "Types de paiement : "
        + ", ".join(f"`{k}` {fmt(v)}" for k, v in payment_types.most_common()),
        f"`order_id` absents de `orders` : {fmt(payment_orphans)}",
        f"Doublons sur (`order_id`, `payment_sequential`) : {fmt(payment_duplicates)}",
        f"`payment_installments` <= 0 : {fmt(installments_bad)}",
        f"`payment_value` <= 0 : {fmt(value_nonpos)}",
        f"Somme des paiements != somme(prix + fret) : {fmt(mismatched)} sur {fmt(compared)} commandes comparées",
        f"Commandes avec articles mais sans paiement : {fmt(items_without_payment)}",
    ]

    # --- reviews
    scores: Counter[int] = Counter()
    review_orphans = 0
    reviews_before_delivery = 0
    review_ids: Counter[str] = Counter()
    order_reviews: Counter[str] = Counter()
    answer_before_creation = 0

    for row in iter_rows(path("reviews")):
        order_id = (row["order_id"] or "").strip()
        review_id = (row["review_id"] or "").strip()
        review_ids[review_id] += 1
        order_reviews[order_id] += 1
        if order_id not in order_ids:
            review_orphans += 1
        try:
            score = int((row["review_score"] or "").strip())
        except ValueError:
            score = -1
        scores[score] += 1

        created = parse_dt(row["review_creation_date"])
        answered = parse_dt(row["review_answer_timestamp"])
        delivered = delivered_at.get(order_id)
        if created and delivered and created < delivered:
            reviews_before_delivery += 1
        if created and answered and answered < created:
            answer_before_creation += 1

    duplicate_review_ids = sum(1 for count in review_ids.values() if count > 1)
    extra_review_rows = sum(count - 1 for count in review_ids.values() if count > 1)
    multi_review_orders = sum(1 for count in order_reviews.values() if count > 1)
    out_of_range_scores = sum(
        count for score, count in scores.items() if score < 1 or score > 5
    )

    out["reviews"] += [
        "Scores : " + ", ".join(f"{k} : {fmt(v)}" for k, v in sorted(scores.items())),
        f"Scores hors 1–5 : {fmt(out_of_range_scores)}",
        f"`order_id` absents de `orders` : {fmt(review_orphans)}",
        f"`review_id` en doublon : {fmt(duplicate_review_ids)} identifiants, {fmt(extra_review_rows)} lignes excédentaires",
        f"Commandes avec plusieurs avis : {fmt(multi_review_orders)}",
        f"Avis créés avant la livraison : {fmt(reviews_before_delivery)}",
        f"Réponse antérieure à la création : {fmt(answer_before_creation)}",
    ]

    # --- products
    null_category = category_unknown = bad_weight = bad_dimension = 0
    null_text_len = 0
    for row in iter_rows(path("products")):
        category = (row["product_category_name"] or "").strip()
        if not category:
            null_category += 1
        elif category not in categories:
            category_unknown += 1
        for column in (
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
        ):
            if not (row[column] or "").strip():
                null_text_len += 1
        try:
            weight = int((row["product_weight_g"] or "").strip())
        except ValueError:
            weight = 0
        if weight <= 0:
            bad_weight += 1
        dimensions = []
        for column in ("product_length_cm", "product_height_cm", "product_width_cm"):
            try:
                dimensions.append(int((row[column] or "").strip()))
            except ValueError:
                dimensions.append(0)
        if any(value <= 0 for value in dimensions):
            bad_dimension += 1

    out["products"] += [
        f"`product_category_name` vide : {fmt(null_category)}",
        f"Catégories absentes de la table de traduction : {fmt(category_unknown)}",
        f"Poids <= 0 : {fmt(bad_weight)}",
        f"Au moins une dimension <= 0 : {fmt(bad_dimension)}",
        f"Longueurs / nombre de photos manquants : {fmt(null_text_len)} champs",
    ]

    # --- customer / seller geography
    def geo_checks(key: str, zip_col: str, state_col: str) -> None:
        bad_zip = 0
        by_state: Counter[str] = Counter()
        for row in iter_rows(path(key)):
            zip_code = (row[zip_col] or "").strip()
            if len(zip_code) != 5 or not zip_code.isdigit():
                bad_zip += 1
            by_state[(row[state_col] or "").strip()] += 1
        out[key].append(
            f"Codes postaux non conformes (5 chiffres) : {fmt(bad_zip)}"
        )
        out[key].append(
            "États : " + ", ".join(f"{k} {fmt(v)}" for k, v in by_state.most_common())
        )

    geo_checks("customers", "customer_zip_code_prefix", "customer_state")
    geo_checks("sellers", "seller_zip_code_prefix", "seller_state")

    unique_ids: Counter[str] = Counter()
    customer_zips: set[str] = set()
    for row in iter_rows(path("customers")):
        unique_ids[(row["customer_unique_id"] or "").strip()] += 1
        customer_zips.add((row["customer_zip_code_prefix"] or "").strip())
    out["customers"].insert(
        0,
        f"`customer_id` distincts : {fmt(len(customer_ids))} pour {fmt(sum(unique_ids.values()))} lignes ; "
        f"`customer_unique_id` distincts : {fmt(len(unique_ids))} "
        f"(max {fmt(max(unique_ids.values()))} commandes pour un même client)",
    )

    # --- geolocation (streaming, 1 M de lignes)
    geo_zips: set[str] = set()
    zip_states: dict[str, set[str]] = defaultdict(set)
    zip_city_count: Counter[str] = Counter()
    geo_rows = 0
    geo_duplicates = 0
    geo_seen: set[int] = set()
    lat_min = lon_min = float("inf")
    lat_max = lon_max = float("-inf")
    lat_out = lon_out = 0
    for row in iter_rows(path("geolocation")):
        geo_rows += 1
        zip_code = (row["geolocation_zip_code_prefix"] or "").strip()
        geo_zips.add(zip_code)
        state = (row["geolocation_state"] or "").strip()
        city = (row["geolocation_city"] or "").strip()
        zip_states[zip_code].add(state)
        zip_city_count[(zip_code, city)] += 1

        key_hash = hash(
            (
                zip_code,
                (row["geolocation_lat"] or "").strip(),
                (row["geolocation_lng"] or "").strip(),
                city,
                state,
            )
        )
        if key_hash in geo_seen:
            geo_duplicates += 1
        else:
            geo_seen.add(key_hash)

        try:
            lat = float((row["geolocation_lat"] or "").strip())
            lon = float((row["geolocation_lng"] or "").strip())
        except ValueError:
            continue
        lat_min = min(lat_min, lat)
        lat_max = max(lat_max, lat)
        lon_min = min(lon_min, lon)
        lon_max = max(lon_max, lon)
        if not (-34.0 <= lat <= 6.0):
            lat_out += 1
        if not (-74.0 <= lon <= -34.0):
            lon_out += 1

    zip_multi_state = sum(1 for states in zip_states.values() if len(states) > 1)
    seller_zips: set[str] = set()
    for row in iter_rows(path("sellers")):
        seller_zips.add((row["seller_zip_code_prefix"] or "").strip())

    out["geolocation"] += [
        f"Lignes lues : {fmt(geo_rows)} ; doublons exacts : {fmt(geo_duplicates)}",
        f"Préfixes postaux distincts : {fmt(len(geo_zips))}",
        f"Préfixes rattachés à plusieurs États : {fmt(zip_multi_state)}",
        f"Latitude hors Brésil [-34, 6] : {fmt(lat_out)} ; longitude hors [-74, -34] : {fmt(lon_out)}",
        f"Emprise observée : lat [{lat_min:.4f}, {lat_max:.4f}], lng [{lon_min:.4f}, {lon_max:.4f}]",
        f"Préfixes `customers` absents de `geolocation` : {fmt(len(customer_zips - geo_zips))} sur {fmt(len(customer_zips))}",
        f"Préfixes `sellers` absents de `geolocation` : {fmt(len(seller_zips - geo_zips))} sur {fmt(len(seller_zips))}",
    ]

    return out


def build_report(profiles: list[dict], anomalies: dict[str, list[str]]) -> str:
    lines: list[str] = []
    add = lines.append

    add("# Rapport d'exploration des données Olist")
    add("")
    add(
        "Rapport généré par `src/pipeline/profile_olist.py` à partir de `data/raw/olist/`. "
        "Les comptages sont exacts ; les valeurs distinctes sont plafonnées à "
        f"{fmt(MAX_DISTINCT)} par colonne et les modalités à {fmt(MAX_TOP)}."
    )
    add("")

    add("## Vue d'ensemble")
    add("")
    add("| Fichier | Lignes | Colonnes | Doublons exacts |")
    add("|---|---:|---:|---:|")
    for profile in profiles:
        dup = fmt(profile["duplicates"])
        if profile["duplicates_truncated"]:
            dup = f">= {dup}"
        add(
            f"| {profile['filename']} | {fmt(profile['rows'])} | "
            f"{len(profile['columns'])} | {dup} |"
        )
    add("")

    # Clés candidates
    add("## Clés candidates")
    add("")
    add("| Table | Colonne(s) | Lignes | Valeurs distinctes | Doublons |")
    add("|---|---|---:|---:|---:|")
    for profile in profiles:
        for column in single_keys(profile):
            add(
                f"| {profile['name']} | `{column}` | {fmt(profile['rows'])} | "
                f"{fmt(profile['rows'])} | 0 |"
            )
    for name, composites in CANDIDATE_COMPOSITES.items():
        profile = next(p for p in profiles if p["name"] == name)
        for columns in composites:
            rows, distinct, duplicates = composite_key(
                Path(profile["path"]), columns
            )
            label = ", ".join(f"`{column}`" for column in columns)
            status = "unique" if duplicates == 0 and distinct == rows else f"{fmt(duplicates)} doublons"
            add(
                f"| {name} | {label} | {fmt(rows)} | {fmt(distinct)} | {status} |"
            )
    add("")

    # Détail par fichier
    add("## Profil détaillé")
    for profile in profiles:
        add("")
        add(
            f"### `{profile['filename']}` — {fmt(profile['rows'])} lignes, "
            f"{len(profile['columns'])} colonnes"
        )
        add("")
        add("| Colonne | Type proposé | Manquants | Distincts | Min | Max | Exemples | Commentaire |")
        add("|---|---|---:|---:|---|---|---|---|")
        for column in profile["columns"]:
            state = profile["stats"][column]
            sql_type, detail = column_sql_type(state)
            missing = (
                f"{fmt(state['nulls'])} ({state['nulls'] / profile['rows'] * 100:.1f} %)"
                if profile["rows"]
                else "0"
            )
            distinct = (
                f"> {fmt(MAX_DISTINCT)}"
                if state["truncated"]
                else fmt(len(state["seen"]))
            )
            samples = ", ".join(f"`{sample[:40]}`" for sample in state["samples"])
            minimum = state["min"]
            maximum = state["max"]
            if isinstance(minimum, float):
                minimum = f"{minimum:g}"
            if isinstance(maximum, float):
                maximum = f"{maximum:g}"
            add(
                f"| `{column}` | {sql_type} | {missing} | {distinct} | "
                f"{minimum if minimum is not None else ''} | "
                f"{maximum if maximum is not None else ''} | {samples} | {detail} |"
            )

        tops = [
            (column, state)
            for column, state in profile["stats"].items()
            if state["top"] and not state["top_truncated"] and len(state["top"]) <= 20
        ]
        if tops:
            add("")
            add("Modalités (colonnes à faible cardinalité) :")
            for column, state in tops:
                values = ", ".join(
                    f"`{value}` ({fmt(count)})"
                    for value, count in state["top"].most_common()
                )
                add(f"- `{column}` : {values}")

    # Anomalies
    add("")
    add("## Anomalies et points de vigilance")
    for name in ORDER:
        if name not in anomalies:
            continue
        add("")
        add(f"### {name}")
        for item in anomalies[name]:
            add(f"- {item}")

    add("")
    add("## Recommandations de modélisation")
    add("")
    add(
        "- Charger les CSV tels quels dans un schéma `staging` (tout en `text`), "
        "puis convertir vers `olist` : les rejets éventuels restent visibles et traçables."
    )
    add(
        "- Les identifiants Olist sont des chaînes hexadecimales de 32 caractères ; "
        "les conserver en `text` plutôt qu'en `uuid` (aucun tiret, format non UUID)."
    )
    add(
        "- Les codes postaux sont des chaînes à 5 chiffres (zéros initiaux) ; "
        "ne jamais les caster en entier."
    )
    add(
        "- `customers.customer_id` est propre à une commande : utiliser "
        "`customer_unique_id` pour les analyses de récurrence ou de rétention."
    )
    add(
        "- `geolocation` est agrégée par préfixe postal dans la table finale "
        "`olist.geolocation_zip` (latitude/longitude médianes, ville et État majoritaires)."
    )
    add(
        "- Les ventes se calculent sur `order_items.price + freight_value`, "
        "pas sur `payments` (paiements fractionnés, vouchers)."
    )
    add("")

    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data",
        type=Path,
        default=DEFAULT_DATA,
        help="répertoire des CSV Olist (défaut : data/raw/olist)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help="fichier Markdown de sortie (défaut : docs/data_quality_report.md)",
    )
    args = parser.parse_args()

    missing = [
        FILENAMES[name] for name in FILENAMES if not (args.data / FILENAMES[name]).exists()
    ]
    if missing:
        print("Fichiers manquants dans", args.data, ":", ", ".join(missing))
        return 1

    profiles = []
    for name in ORDER:
        path = args.data / FILENAMES[name]
        print(f"Profilage de {path.name} ...", flush=True)
        profiles.append(profile_file(name, path))

    print("Contrôles d'intégrité et de cohérence ...", flush=True)
    anomalies = analyse(args.data)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(build_report(profiles, anomalies), encoding="utf-8")

    total_rows = sum(profile["rows"] for profile in profiles)
    print(
        f"Rapport écrit dans {args.out} "
        f"({len(profiles)} fichiers, {fmt(total_rows)} lignes au total)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
