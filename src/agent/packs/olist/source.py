"""Déclaration de la source Olist (PostgreSQL).

Rien n'est codé en dur ailleurs : c'est ici que le domaine dit au cœur quelles
tables sont interrogeables, quelles mesures existent, quels vocabulaires sont
fermés et quelle est la couverture des données.
"""

from __future__ import annotations

from typing import Any

from agent.core.postgres import connect
from agent.core.registry import DataSource, register_source
from agent.packs.olist import schema


def probe(dsn: str | None = None) -> dict[str, Any]:
    """Vérifie l'accès réel et retourne un résumé reproductible."""
    sql = (
        "SELECT (SELECT count(*) FROM olist.orders)      AS orders,\n"
        "       (SELECT count(*) FROM olist.order_items)  AS order_items,\n"
        "       (SELECT count(*) FROM olist.products)     AS products,\n"
        "       (SELECT min(purchase_ts)::date FROM olist.orders) AS coverage_start,\n"
        "       (SELECT max(purchase_ts)::date FROM olist.orders) AS coverage_end"
    )
    try:
        with connect(OLIST, dsn) as connection:
            row = connection.execute(sql).fetchone()
    except Exception as error:  # noqa: BLE001 - une sonde ne lève jamais
        return {"reachable": False, "error": str(error).strip().splitlines()[0]}

    keys = ("orders", "order_items", "products", "coverage_start", "coverage_end")
    payload: dict[str, Any] = {"reachable": True}
    payload.update(
        {
            key: (str(value) if key.startswith("coverage") else value)
            for key, value in zip(keys, row)
        }
    )
    return payload


OLIST = register_source(
    DataSource(
        id="olist_postgres",
        kind="postgresql",
        label="Olist e-commerce (PostgreSQL, schéma olist)",
        description=(
            "Entrepôt relationnel Olist : commandes, lignes d'article, produits, "
            "vendeurs, clients, paiements et avis brésiliens (2016-2018)."
        ),
        measures=dict(schema.MEASURES),
        entities=tuple(sorted(schema.TABLES)),
        allowed_tables=frozenset(schema.TABLES),
        vocabularies={
            "order_status": schema.ORDER_STATUSES,
            "brazilian_state": schema.BRAZILIAN_STATES,
        },
        metadata={
            "schema": "olist",
            "currency": schema.CURRENCY,
            "coverage_start": schema.COVERAGE_START.isoformat(),
            "coverage_end": schema.COVERAGE_END.isoformat(),
            "excluded_statuses": list(schema.EXCLUDED_STATUSES),
        },
        grain=(
            "commandes au grain order_id, montants au grain ligne d'article "
            "(order_id, order_item_id)"
        ),
        limitations=schema.KNOWN_LIMITATIONS,
        default_dsn="postgresql:///olist",
        max_rows=500,
        statement_timeout_ms=10_000,
        probe=probe,
    )
)
