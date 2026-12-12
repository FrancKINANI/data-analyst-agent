"""Outils analytiques du pack Olist (contrat ADR-006).

Chaque outil valide ses entrées contre les vocabulaires déclarés par la source,
puis délègue l'exécution au cœur (`agent.core.postgres.execute`), qui applique le
linter, la transaction READ ONLY, le timeout et le plafond de lignes.

Aucun outil n'accède à la base autrement que par le cœur.
"""

from __future__ import annotations

import calendar
from datetime import date, datetime
from typing import Any

from agent.core.postgres import execute, fetch_one
from agent.core.registry import ToolSpec, register_tool
from agent.core.semantic import require_implemented
from agent.core.types import ToolInputError, ToolResult
from agent.packs.olist import schema
from agent.packs.olist.source import OLIST
from agent.packs.olist.sql import expression, select_expression, status_clause

# ---------------------------------------------------------------------------
# Validation des entrées, adossée aux vocabulaires de la source
# ---------------------------------------------------------------------------


def _parse_date(value: Any, label: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError as error:
            raise ToolInputError(
                f"{label} doit être une date ISO (AAAA-MM-JJ), reçu : {value!r}."
            ) from error
    raise ToolInputError(
        f"{label} doit être une date ISO (AAAA-MM-JJ), reçu : {type(value).__name__}."
    )


def _validate_period(start: Any, end: Any) -> tuple[date, date, tuple[str, ...]]:
    start_date = _parse_date(start, "start_date")
    end_date = _parse_date(end, "end_date")

    if start_date > end_date:
        raise ToolInputError(
            f"start_date ({start_date}) est postérieure à end_date ({end_date})."
        )
    if end_date < schema.COVERAGE_START or start_date > schema.COVERAGE_END:
        raise ToolInputError(
            f"Période hors couverture : les données vont de {schema.COVERAGE_START} "
            f"à {schema.COVERAGE_END}."
        )

    warnings: list[str] = []
    if start_date < schema.COVERAGE_START:
        warnings.append(
            f"Période élargie : les données ne commencent que le {schema.COVERAGE_START}."
        )
    if end_date > schema.COVERAGE_END:
        warnings.append(
            f"Période élargie : les données s'arrêtent le {schema.COVERAGE_END}."
        )
    if not _starts_month(start_date) or not _ends_month(end_date):
        warnings.append(
            "La période commence ou se termine en cours de mois : les mois partiels "
            "ne sont pas comparables à des mois complets."
        )
    return start_date, end_date, tuple(warnings)


def _starts_month(value: date) -> bool:
    return value.day == 1


def _ends_month(value: date) -> bool:
    """Vrai si la date est le dernier jour de son mois."""
    return value.day == calendar.monthrange(value.year, value.month)[1]


def _validate_status(status_filter: Any) -> str | None:
    if status_filter is None:
        return None
    if not isinstance(status_filter, str):
        raise ToolInputError("status_filter doit être une chaîne de caractères.")
    status = status_filter.strip().lower()
    allowed = OLIST.vocabularies["order_status"]
    if status not in allowed:
        raise ToolInputError(
            f"Statut inconnu : {status_filter!r}. Statuts possibles : "
            + ", ".join(sorted(allowed))
            + "."
        )
    return status


def _validate_state(state: Any) -> str | None:
    if state is None:
        return None
    if not isinstance(state, str):
        raise ToolInputError("state doit être un code à deux lettres (ex. 'SP').")
    code = state.strip().upper()
    allowed = OLIST.vocabularies["brazilian_state"]
    if code not in allowed:
        raise ToolInputError(
            f"État inconnu : {state!r}. Codes possibles : " + ", ".join(sorted(allowed)) + "."
        )
    return code


def _period_clause(alias: str) -> str:
    return (
        f"{alias}.purchase_ts >= %(start)s::timestamp\n"
        f"  AND {alias}.purchase_ts < %(end)s::timestamp + interval '1 day'"
    )


def _status_clause(alias: str, status: str | None) -> str:
    """Le statut demandé, sinon les exclusions déclarées par la définition."""
    return status_clause("revenue", alias, status)


def _resolve_category(category_name: str, dsn: str | None) -> tuple[str, str | None]:
    """Résout une catégorie par nom source ou par traduction anglaise."""
    if not isinstance(category_name, str) or not category_name.strip():
        raise ToolInputError(
            "category_name doit être une chaîne non vide (nom source ou anglais)."
        )
    row = fetch_one(
        OLIST,
        "SELECT category_name, category_name_en\n"
        "FROM olist.product_category\n"
        "WHERE lower(category_name) = lower(%(name)s)\n"
        "   OR lower(category_name_en) = lower(%(name)s)\n"
        "ORDER BY category_name\n"
        "LIMIT 1",
        {"name": category_name.strip()},
        dsn=dsn,
    )
    if row is None:
        raise ToolInputError(
            f"Catégorie inconnue : {category_name!r}. "
            "Utiliser un nom du référentiel olist.product_category."
        )
    return row[0], row[1]


# ---------------------------------------------------------------------------
# Outils (contrat ADR-006)
# ---------------------------------------------------------------------------


def get_monthly_revenue(
    start_date: Any,
    end_date: Any,
    status_filter: Any = None,
    *,
    dsn: str | None = None,
    max_rows: int | None = None,
) -> ToolResult:
    """Revenu mensuel approuvé : somme de order_items.price, fret séparé.

    Returns:
        Une ligne par mois : {mois, revenu_produits, fret, commandes}.
    """
    # Validation à l'exécution : un indicateur non implémenté ne sort jamais d'un
    # outil, même si celui-ci existe encore dans le code.
    require_implemented("revenue")
    start, end, warnings = _validate_period(start_date, end_date)
    status = _validate_status(status_filter)

    params: dict[str, Any] = {"start": start, "end": end}
    if status is not None:
        params["status"] = status

    aliases = {"orders": "o", "order_items": "i"}
    sql = (
        "SELECT date_trunc('month', o.purchase_ts)::date AS mois,\n"
        f"       round({expression('revenue', aliases)}, 2) AS revenu_produits,\n"
        f"       round({expression('freight', aliases)}, 2) AS fret,\n"
        f"       {select_expression('order_count', aliases, output='commandes')}\n"
        "FROM olist.orders o\n"
        "JOIN olist.order_items i USING (order_id)\n"
        "WHERE " + _period_clause("o") + "\n"
        "  " + _status_clause("o", status) + "\n"
        "GROUP BY 1\n"
        "ORDER BY 1"
    )

    return execute(
        OLIST,
        sql,
        params,
        tool="get_monthly_revenue",
        payload={"start_date": start, "end_date": end, "status_filter": status},
        warnings=warnings,
        dsn=dsn,
        max_rows=max_rows,
    )


def get_revenue_by_category(
    category_name: str,
    start_date: Any,
    end_date: Any,
    *,
    dsn: str | None = None,
    max_rows: int | None = None,
) -> ToolResult:
    """Revenu d'une catégorie produit, acceptée en portugais ou en anglais."""
    require_implemented("revenue")
    start, end, warnings = _validate_period(start_date, end_date)
    source_name, _english = _resolve_category(category_name, dsn)

    aliases = {"orders": "o", "order_items": "i"}
    sql = (
        "SELECT pc.category_name      AS category,\n"
        "       pc.category_name_en   AS category_en,\n"
        f"       round({expression('revenue', aliases)}, 2) AS revenu_produits,\n"
        f"       round({expression('freight', aliases)}, 2) AS fret,\n"
        f"       {select_expression('order_count', aliases, output='commandes')},\n"
        "       count(DISTINCT i.product_id)   AS nb_produits\n"
        "FROM olist.order_items i\n"
        "JOIN olist.orders o USING (order_id)\n"
        "JOIN olist.products p ON p.product_id = i.product_id\n"
        "JOIN olist.product_category pc ON pc.category_name = p.category_name\n"
        "WHERE " + _period_clause("o") + "\n"
        "  " + _status_clause("o", None) + "\n"
        "  AND pc.category_name = %(category)s\n"
        "GROUP BY 1, 2"
    )

    result = execute(
        OLIST,
        sql,
        {"start": start, "end": end, "category": source_name},
        tool="get_revenue_by_category",
        payload={
            "category_name": category_name,
            "resolved_category": source_name,
            "start_date": start,
            "end_date": end,
        },
        warnings=warnings,
        dsn=dsn,
        max_rows=max_rows,
    )

    if not result.rows:
        return ToolResult(
            tool=result.tool,
            rows=result.rows,
            trace=result.trace,
            warnings=result.warnings
            + (
                f"La catégorie {source_name!r} existe mais n'a aucune vente sur cette période.",
            ),
        )
    return result


def get_state_distribution(
    start_date: Any,
    end_date: Any,
    state: Any = None,
    *,
    dsn: str | None = None,
    max_rows: int | None = None,
) -> ToolResult:
    """Répartition par État du client, agrégée au grain commande."""
    require_implemented("revenue")
    start, end, warnings = _validate_period(start_date, end_date)
    code = _validate_state(state)

    params: dict[str, Any] = {"start": start, "end": end}
    state_clause = ""
    if code is not None:
        params["state"] = code
        state_clause = "  AND c.state = %(state)s\n"

    aliases = {"orders": "o", "order_items": "i"}
    sql = (
        "SELECT c.state                          AS state,\n"
        f"       {select_expression('order_count', aliases, output='commandes')},\n"
        f"       round({expression('revenue', aliases)}, 2) AS revenu_produits,\n"
        f"       round({expression('freight', aliases)}, 2) AS fret\n"
        "FROM olist.orders o\n"
        "JOIN olist.customers c ON c.customer_id = o.customer_id\n"
        "JOIN olist.order_items i ON i.order_id = o.order_id\n"
        "WHERE " + _period_clause("o") + "\n"
        "  " + _status_clause("o", None) + "\n"
        + state_clause
        + "GROUP BY 1\n"
        "ORDER BY revenu_produits DESC, state"
    )

    return execute(
        OLIST,
        sql,
        params,
        tool="get_state_distribution",
        payload={"start_date": start, "end_date": end, "state": code},
        warnings=warnings,
        dsn=dsn,
        max_rows=max_rows,
    )


def get_order_count(
    start_date: Any,
    end_date: Any,
    status_filter: Any = None,
    *,
    dsn: str | None = None,
    max_rows: int | None = None,
) -> ToolResult:
    """Nombre de commandes sur une période, avec le même filtre par défaut."""
    require_implemented("order_count")
    start, end, warnings = _validate_period(start_date, end_date)
    status = _validate_status(status_filter)

    params: dict[str, Any] = {"start": start, "end": end}
    if status is not None:
        params["status"] = status

    # La définition compte les commandes ayant au moins une ligne d'article :
    # le décompte reste ainsi réconciliable avec les totaux mensuels de revenu.
    sql = (
        f"SELECT {select_expression('order_count', {'orders': 'o', 'order_items': 'i'}, output='commandes')}\n"
        "FROM olist.orders o\n"
        "JOIN olist.order_items i USING (order_id)\n"
        "WHERE " + _period_clause("o") + "\n"
        "  " + _status_clause("o", status)
    )

    return execute(
        OLIST,
        sql,
        params,
        tool="get_order_count",
        payload={"start_date": start, "end_date": end, "status_filter": status},
        warnings=warnings,
        dsn=dsn,
        max_rows=max_rows,
    )


# ---------------------------------------------------------------------------
# Enregistrement dans le registre du cœur
# ---------------------------------------------------------------------------

for _spec in (
    ToolSpec(
        name="get_monthly_revenue",
        source_id=OLIST.id,
        description="Revenu mensuel (prix produit, fret séparé) par mois d'achat.",
        measures=("revenue", "freight", "order_count"),
        inputs=("start_date", "end_date", "status_filter?"),
        func=get_monthly_revenue,
    ),
    ToolSpec(
        name="get_revenue_by_category",
        source_id=OLIST.id,
        description="Revenu d'une catégorie produit sur une période.",
        measures=("revenue", "freight", "order_count"),
        inputs=("category_name", "start_date", "end_date"),
        func=get_revenue_by_category,
    ),
    ToolSpec(
        name="get_state_distribution",
        source_id=OLIST.id,
        description="Répartition du revenu par État du client.",
        measures=("revenue", "freight", "order_count"),
        inputs=("start_date", "end_date", "state?"),
        func=get_state_distribution,
    ),
    ToolSpec(
        name="get_order_count",
        source_id=OLIST.id,
        description="Nombre de commandes sur une période.",
        measures=("order_count",),
        inputs=("start_date", "end_date", "status_filter?"),
        func=get_order_count,
    ),
):
    register_tool(_spec)
