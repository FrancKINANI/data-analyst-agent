"""SQL dérivé des définitions : une seule source pour le calcul et le filtre.

Ces tests empêchent la dérive silencieuse entre `measures.json` et les requêtes
des outils. Ils vérifient la dérivation (la formule produit le SQL) et la
réconciliation entre deux outils de la même mesure.
"""

from __future__ import annotations

import pytest

from agent.core.semantic import all_measures
from agent.core.types import ToolInputError, ToolResult
from agent.packs.olist import schema, sql, tools


def _capture(monkeypatch, tool_name: str, call) -> str:
    captured: dict[str, str] = {}

    def fake_execute(source, sql_text, params, **kwargs):
        captured[kwargs["tool"]] = sql_text
        return ToolResult(tool=kwargs["tool"], rows=[], trace={})

    monkeypatch.setattr(tools, "execute", fake_execute)
    call()
    return captured[tool_name]


# ---------------------------------------------------------------------------
# Formules
# ---------------------------------------------------------------------------


def test_every_implemented_formula_is_parsable() -> None:
    for definition in all_measures(status="implemented"):
        function, distinct, table, column = sql.parse_formula(definition.formula)
        assert function in {"SUM", "COUNT", "AVG", "MIN", "MAX"}
        assert table and column
        assert f"{table}.{column}" in definition.required_columns
        assert isinstance(distinct, bool)


@pytest.mark.parametrize(
    "formula",
    [
        "SUM(price)",
        "SUM(order_items.price) + 1",
        "SUM(order_items.price) / COUNT(*)",
        "",
    ],
)
def test_unsupported_formulas_are_refused(formula: str) -> None:
    with pytest.raises(ToolInputError, match="Formule non supportée"):
        sql.parse_formula(formula)


def test_expression_requires_a_mapped_table() -> None:
    with pytest.raises(ToolInputError, match="absente de la requête"):
        sql.expression("revenue", {"orders": "o"})


def test_expression_is_built_from_the_definition(monkeypatch) -> None:
    from dataclasses import replace

    original = sql.get_measure("revenue")
    monkeypatch.setattr(
        sql,
        "get_measure",
        lambda measure_id: replace(original, formula="SUM(order_items.freight_value)"),
    )

    assert sql.expression("revenue", {"order_items": "i"}) == "SUM(i.freight_value)"


def test_validate_formulas_rejects_a_column_outside_required_columns(monkeypatch) -> None:
    from dataclasses import replace

    broken = replace(
        sql.get_measure("revenue"),
        formula="SUM(order_items.freight_value)",
        required_columns=("order_items.price", "orders.purchase_ts"),
    )
    monkeypatch.setattr(sql, "all_measures", lambda **kwargs: (broken,))

    with pytest.raises(ValueError, match="absent de required_columns"):
        sql.validate_formulas()


# ---------------------------------------------------------------------------
# Requêtes des outils
# ---------------------------------------------------------------------------


def test_monthly_sql_uses_the_register_expressions(monkeypatch) -> None:
    sql_text = _capture(
        monkeypatch,
        "get_monthly_revenue",
        lambda: tools.get_monthly_revenue("2017-01-01", "2017-03-31"),
    )

    assert "round(SUM(i.price), 2) AS revenu_produits" in sql_text
    assert "round(SUM(i.freight_value), 2) AS fret" in sql_text
    assert "COUNT(DISTINCT i.order_id) AS commandes" in sql_text


def test_status_filter_comes_from_the_revenue_definition() -> None:
    definition = sql.get_measure("revenue")
    excluded = definition.default_filters["exclude_status"]

    clause = sql.status_clause("revenue", "o", None)

    for status in excluded:
        assert f"'{status}'" in clause
    assert "NOT IN" in clause


def test_explicit_status_replaces_the_default_filter() -> None:
    clause = sql.status_clause("revenue", "o", "delivered")

    assert clause == "AND o.status = %(status)s"


def test_excluded_statuses_in_schema_are_derived_from_the_register() -> None:
    assert schema.EXCLUDED_STATUSES == tuple(
        sql.get_measure("revenue").default_filters["exclude_status"]
    )


def test_order_count_does_not_select_columns_it_does_not_use(monkeypatch) -> None:
    sql_text = _capture(
        monkeypatch,
        "get_order_count",
        lambda: tools.get_order_count("2017-01-01", "2017-03-31"),
    )

    assert "COUNT(DISTINCT i.order_id)" in sql_text
    assert "price" not in sql_text
    assert "JOIN olist.order_items i" in sql_text


@pytest.mark.db
def test_order_count_reconciles_with_monthly_order_counts(olist_dsn: str) -> None:
    monthly = tools.get_monthly_revenue("2017-01-01", "2017-12-31", dsn=olist_dsn)
    total = tools.get_order_count("2017-01-01", "2017-12-31", dsn=olist_dsn)

    assert total.first is not None
    assert total.first["commandes"] == sum(row["commandes"] for row in monthly.rows)
