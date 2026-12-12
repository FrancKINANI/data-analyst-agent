"""Répartition d'une mesure par dimension versionnée (US2, T013/T014).

La dimension est déclarée dans `dimensions.json` (colonne, grain, seau inconnu,
version). Ce module fournit le fragment SQL correspondant et refuse une dimension
non déclarée : le modèle ou l'appelant ne peut pas demander un regroupement
arbitraire.

Règles de grain :

  - on agrège `order_items` une seule fois, avant toute jointure 1:1 ;
  - `orders → customers` est 1:1, elle ne multiplie pas les montants ;
  - les produits sans catégorie restent visibles dans un seau explicite, sinon la
    somme des segments ne réconcilierait plus le total.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agent.core.semantic import DimensionDefinition, get_dimension
from agent.core.types import ToolInputError
from agent.packs.olist import schema
from agent.packs.olist.sql import expression, select_expression, status_clause
from agent.packs.olist.tools import (
    _period_clause,
    _validate_period,
    _validate_status,
)


@dataclass(frozen=True)
class DimensionSql:
    """Fragment SQL d'une dimension : libellé, jointures, regroupement."""

    label: str
    extra_select: str
    joins: str
    group_by: str


FRAGMENTS: dict[str, DimensionSql] = {
    "category": DimensionSql(
        label="coalesce(pc.category_name, %(unknown_bucket)s)",
        extra_select="pc.category_name_en AS category_en",
        joins=(
            "LEFT JOIN olist.products p ON p.product_id = i.product_id\n"
            "LEFT JOIN olist.product_category pc ON pc.category_name = p.category_name\n"
        ),
        group_by="1",
    ),
    "customer_state": DimensionSql(
        label="coalesce(c.state, %(unknown_bucket)s)",
        extra_select="",
        joins="JOIN olist.customers c ON c.customer_id = o.customer_id\n",
        group_by="1",
    ),
}


def _definition_or_refuse(dimension: str) -> DimensionDefinition:
    definition = get_dimension(dimension)
    if not definition.usable:
        raise ToolInputError(
            f"Dimension {definition.id!r} non disponible : statut "
            f"{definition.status!r}. {definition.notes}"
        )
    if definition.id not in FRAGMENTS:
        raise ToolInputError(
            f"Aucun fragment SQL pour la dimension {definition.id!r} : le registre "
            "et le code divergent."
        )
    return definition


def get_dimension_distribution(
    dimension: str,
    start_date: Any,
    end_date: Any,
    status_filter: Any = None,
    *,
    dsn: str | None = None,
    max_rows: int | None = None,
):
    """Répartition du revenu, du fret et des commandes par dimension déclarée."""
    from agent.core.postgres import execute

    definition = _definition_or_refuse(dimension)
    fragment = FRAGMENTS[definition.id]
    start, end, warnings = _validate_period(start_date, end_date)
    status = _validate_status(status_filter)

    aliases = {"orders": "o", "order_items": "i"}
    extra = f",\n       {fragment.extra_select}" if fragment.extra_select else ""
    group_by = fragment.group_by + (", 2" if fragment.extra_select else "")

    params: dict[str, Any] = {
        "start": start,
        "end": end,
        "unknown_bucket": definition.unknown_bucket or "inconnu",
    }
    if status is not None:
        params["status"] = status

    sql = (
        f"SELECT {fragment.label} AS segment{extra},\n"
        f"       round({expression('revenue', aliases)}, 2) AS revenu_produits,\n"
        f"       round({expression('freight', aliases)}, 2) AS fret,\n"
        f"       {select_expression('order_count', aliases, output='commandes')}\n"
        "FROM olist.orders o\n"
        "JOIN olist.order_items i USING (order_id)\n"
        + fragment.joins
        + "WHERE " + _period_clause("o") + "\n"
        "  " + status_clause("revenue", "o", status) + "\n"
        f"GROUP BY {group_by}\n"
        "ORDER BY revenu_produits DESC, segment"
    )

    return execute(
        _OLIST,
        sql,
        params,
        tool="get_dimension_distribution",
        payload={
            "dimension": definition.id,
            "dimension_version": definition.version,
            "start_date": start,
            "end_date": end,
            "status_filter": status,
        },
        warnings=warnings,
        dsn=dsn,
        max_rows=max_rows,
    )


# Import tardif : `tools` enregistre les outils au chargement, et ce module doit
# pouvoir importer ses validations sans créer de cycle avec l'enregistrement.
from agent.packs.olist.source import OLIST as _OLIST  # noqa: E402


def register() -> None:
    """Enregistre l'outil dans le registre du cœur (appelé par le pack)."""
    from agent.core.registry import ToolSpec, register_tool

    register_tool(
        ToolSpec(
            name="get_dimension_distribution",
            source_id=_OLIST.id,
            description=(
                "Répartition du revenu, du fret et des commandes par catégorie "
                "produit ou par État du client, seau inconnu conservé."
            ),
            measures=("revenue", "freight", "order_count"),
            inputs=("dimension", "start_date", "end_date", "status_filter?"),
            func=get_dimension_distribution,
        )
    )
