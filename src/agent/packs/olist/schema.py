"""Connaissance du domaine Olist : tables, grain, mesures, limites.

Ce module est spécifique au domaine et vit dans le pack. Le cœur ne l'importe
jamais : il reçoit ces informations via la déclaration de source.

Références : docs/schema.md, docs/metrics/revenue.md (approuvée 2026-12-09),
docs/data_quality_report.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

# Couverture réelle (min/max de olist.orders.purchase_ts, vérifiée 2026-12-11).
COVERAGE_START = date(2016, 9, 4)
COVERAGE_END = date(2018, 10, 17)

CURRENCY = "BRL"

ORDER_STATUSES = (
    "approved",
    "canceled",
    "created",
    "delivered",
    "invoiced",
    "processing",
    "shipped",
    "unavailable",
)

# Statuts exclus de l'indicateur revenu (définition approuvée).
EXCLUDED_STATUSES = ("canceled", "unavailable")

BRAZILIAN_STATES = (
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA",
    "MG", "MS", "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN",
    "RO", "RR", "RS", "SC", "SE", "SP", "TO",
)


@dataclass(frozen=True)
class TableContext:
    """Une table du schéma, avec son grain et ses pièges."""

    name: str
    grain: str
    description: str
    columns: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    notes: tuple[str, ...] = field(default_factory=tuple)


TABLES: dict[str, TableContext] = {
    "olist.orders": TableContext(
        name="olist.orders",
        grain="une ligne par commande (order_id)",
        description="Commandes, statut et horodatages du cycle de vie.",
        columns=(
            ("order_id", "text, PK"),
            ("customer_id", "text, FK -> olist.customers"),
            ("status", "text, 8 valeurs possibles"),
            ("purchase_ts", "timestamp, date d'achat (grain temporel de référence)"),
        ),
        notes=(
            "purchase_ts est la seule date d'attribution temporelle approuvée.",
            "delivered_customer_ts et approved_ts ne servent pas à l'indicateur.",
        ),
    ),
    "olist.order_items": TableContext(
        name="olist.order_items",
        grain="une ligne par (order_id, order_item_id)",
        description="Lignes d'article : prix produit et fret, par produit et vendeur.",
        columns=(
            ("order_id", "text, FK -> olist.orders"),
            ("order_item_id", "smallint"),
            ("product_id", "text, FK -> olist.products"),
            ("seller_id", "text, FK -> olist.sellers"),
            ("price", "numeric(12,2), montant produit en BRL"),
            ("freight_value", "numeric(12,2), fret en BRL, jamais ajouté au revenu"),
        ),
        notes=(
            "Grain de calcul du revenu : sommer price ici, une seule fois.",
            "Ne jamais joindre payments ou reviews avant d'avoir agrégé cette table.",
        ),
    ),
    "olist.products": TableContext(
        name="olist.products",
        grain="une ligne par product_id",
        description="Catalogue produit, avec la catégorie source (non traduite).",
        columns=(
            ("product_id", "text, PK"),
            ("category_name", "text, FK -> olist.product_category, NULL possible"),
        ),
        notes=("610 produits ont category_name NULL : seau « catégorie inconnue ».",),
    ),
    "olist.product_category": TableContext(
        name="olist.product_category",
        grain="une ligne par catégorie source",
        description="Référentiel des catégories et de leur traduction anglaise.",
        columns=(
            ("category_name", "text, PK, nom source en portugais"),
            ("category_name_en", "text, NULL si la traduction n'existe pas"),
        ),
        notes=(
            "73 catégories, dont 2 sans traduction (13 produits) : conserver le nom source.",
        ),
    ),
    "olist.customers": TableContext(
        name="olist.customers",
        grain="une ligne par customer_id de commande",
        description="Client rattaché à une commande (customer_unique_id = la personne).",
        columns=(
            ("customer_id", "text, PK"),
            ("customer_unique_id", "text, une personne peut avoir plusieurs customer_id"),
            ("state", "char(2), 27 unités fédératives"),
            ("city", "text"),
        ),
        notes=(
            "Compter les clients par customer_unique_id, pas par customer_id.",
            "Joindre orders -> customers est 1:1 : aucun risque de multiplication.",
        ),
    ),
    "olist.payments": TableContext(
        name="olist.payments",
        grain="une ligne par (order_id, payment_sequential)",
        description="Paiements par commande, en plusieurs séquences possibles.",
        columns=(
            ("order_id", "text, FK -> olist.orders"),
            ("payment_sequential", "smallint"),
            ("payment_value", "numeric(12,2)"),
        ),
        notes=(
            "Mesure de rapprochement uniquement, jamais une mesure de revenu.",
            "1 076 commandes présentent un écart > 0,01 avec les lignes d'article.",
        ),
    ),
    "olist.reviews": TableContext(
        name="olist.reviews",
        grain="une ligne par (review_id, order_id)",
        description="Avis client par commande.",
        columns=(
            ("order_id", "text, FK -> olist.orders"),
            ("score", "smallint, 1 à 5"),
        ),
        notes=("Ne jamais joindre aux lignes d'article avant agrégation.",),
    ),
    "olist.sellers": TableContext(
        name="olist.sellers",
        grain="une ligne par seller_id",
        description="Vendeurs et leur localisation.",
        columns=(
            ("seller_id", "text, PK"),
            ("state", "char(2)"),
        ),
    ),
    "olist.geolocation_zip": TableContext(
        name="olist.geolocation_zip",
        grain="une ligne par préfixe postal (agrégé depuis 1 000 163 lignes brutes)",
        description="Coordonnées moyennes par préfixe postal.",
        columns=(
            ("zip_code_prefix", "text, PK"),
            ("latitude", "numeric(9,6)"),
            ("longitude", "numeric(9,6)"),
        ),
        notes=("Hors périmètre du premier indicateur ; ne pas joindre sans besoin.",),
    ),
}

MEASURES: dict[str, str] = {
    "revenue": (
        "somme de olist.order_items.price, attribuée au mois de olist.orders.purchase_ts, "
        "hors commandes canceled et unavailable ; montant produit uniquement, en BRL"
    ),
    "freight": (
        "somme de olist.order_items.freight_value, agrégée séparément, jamais ajoutée au revenu"
    ),
    "order_count": (
        "nombre de commandes distinctes (count(distinct order_id)), hors canceled et "
        "unavailable par défaut"
    ),
    "payments_total": (
        "somme de olist.payments.payment_value ; sert uniquement au rapprochement, "
        "ce n'est pas un revenu"
    ),
}

GRAIN_RULES: tuple[str, ...] = (
    "Agréger olist.order_items au grain ligne d'article avant toute autre jointure.",
    "Ne jamais joindre payments ou reviews aux lignes d'article avant agrégation : "
    "cela dupliquerait les montants.",
    "Attribuer le temps via olist.orders.purchase_ts, jamais via une date de livraison.",
    "Joindre products pour la catégorie, mais garder les produits sans catégorie dans un "
    "seau « catégorie inconnue » pour conserver les totaux.",
    "Pour un État, joindre orders -> customers (1:1) puis agréger au grain commande.",
    "Compter les commandes avec count(distinct order_id), jamais count(*).",
)

KNOWN_LIMITATIONS: tuple[str, ...] = (
    "610 produits n'ont pas de catégorie : regroupés en « catégorie inconnue ».",
    "2 catégories n'ont pas de traduction anglaise (13 produits) : nom source conservé.",
    "1 076 commandes ont un écart > 0,01 BRL entre lignes d'article et paiements.",
    "775 commandes ont des paiements sans ligne d'article.",
    "Les premier et dernier mois de la couverture sont partiels : non comparables.",
    "Devise BRL supposée, non confirmée par une colonne de devise.",
)


def describe(table: str) -> str:
    """Décrit une table du domaine. Lève KeyError si elle n'existe pas."""
    context = TABLES[table]
    lines = [f"{context.name} — {context.grain}", f"  {context.description}"]
    lines.extend(f"  - {column}: {detail}" for column, detail in context.columns)
    lines.extend(f"  ! {note}" for note in context.notes)
    return "\n".join(lines)


def to_prompt_string(tables: tuple[str, ...] | None = None) -> str:
    """Contexte compact du domaine, prêt pour un futur prompt (aucun LLM ici)."""
    selected = tables or tuple(TABLES)
    unknown = [name for name in selected if name not in TABLES]
    if unknown:
        raise KeyError(f"table(s) hors du pack : {', '.join(unknown)}")

    blocks = [
        f"Couverture des données : {COVERAGE_START} → {COVERAGE_END}.",
        f"Devise : {CURRENCY}.",
        "Statuts exclus de l'indicateur revenu : " + ", ".join(EXCLUDED_STATUSES) + ".",
        "",
    ]
    blocks.extend(describe(name) for name in selected)
    blocks.append("")
    blocks.append("Mesures approuvées :")
    blocks.extend(f"  - {name}: {definition}" for name, definition in MEASURES.items())
    blocks.append("")
    blocks.append("Règles de grain :")
    blocks.extend(f"  - {rule}" for rule in GRAIN_RULES)
    blocks.append("")
    blocks.append("Limites à mentionner avec tout résultat :")
    blocks.extend(f"  - {limit}" for limit in KNOWN_LIMITATIONS)
    return "\n".join(blocks)
