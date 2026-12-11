"""Linter SQL : la porte avant la base (ADR-005).

Ces tests fixent le contrat : une requête refusée ici ne doit jamais atteindre
PostgreSQL. La garantie d'absence d'écriture reste la transaction READ ONLY ;
le linter est une première barrière, pas un pare-feu.
"""

from __future__ import annotations

import pytest

from agent.core.guard import referenced_tables, validate_query
from agent.core.types import SqlSafetyError

ALLOWED = frozenset({"olist.orders", "olist.order_items"})


def test_accepts_simple_select() -> None:
    sql = "SELECT count(*) FROM olist.orders"
    assert validate_query(sql, ALLOWED) == sql


def test_accepts_select_on_allowed_table_without_schema_prefix() -> None:
    """Un nom non qualifié est accepté s'il correspond à un schéma autorisé."""
    assert validate_query("SELECT * FROM orders", ALLOWED)


def test_accepts_cte_without_alias_reference() -> None:
    sql = "WITH bornes AS (SELECT 1 AS x) SELECT * FROM olist.orders"
    assert validate_query(sql, ALLOWED)


def test_strips_trailing_semicolon() -> None:
    assert validate_query("SELECT * FROM olist.orders ;  ", ALLOWED) == (
        "SELECT * FROM olist.orders"
    )


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO olist.orders (order_id) VALUES ('x')",
        "UPDATE olist.orders SET status = 'canceled'",
        "DELETE FROM olist.orders",
        "DROP TABLE olist.orders",
        "TRUNCATE olist.orders",
        "ALTER TABLE olist.orders ADD COLUMN x int",
        "GRANT SELECT ON olist.orders TO public",
        "COPY olist.orders FROM '/tmp/x.csv'",
        "SELECT * INTO copie FROM olist.orders",
    ],
)
def test_rejects_write_and_admin_statements(sql: str) -> None:
    with pytest.raises(SqlSafetyError):
        validate_query(sql, ALLOWED)


def test_rejects_multiple_statements() -> None:
    with pytest.raises(SqlSafetyError, match="Une seule instruction"):
        validate_query(
            "SELECT * FROM olist.orders; SELECT * FROM olist.order_items", ALLOWED
        )


def test_rejects_statement_that_does_not_start_with_select_or_with() -> None:
    for sql in ("EXPLAIN SELECT * FROM olist.orders", "VALUES (1)", "TABLE olist.orders"):
        with pytest.raises(SqlSafetyError):
            validate_query(sql, ALLOWED)


def test_rejects_table_outside_allowlist() -> None:
    with pytest.raises(SqlSafetyError, match="hors périmètre"):
        validate_query("SELECT * FROM pg_catalog.pg_class", ALLOWED)


def test_rejects_select_without_any_referenced_table() -> None:
    with pytest.raises(SqlSafetyError, match="Aucune table"):
        validate_query("SELECT 1", ALLOWED)


def test_rejects_empty_query() -> None:
    for sql in ("", "   \n"):
        with pytest.raises(SqlSafetyError, match="vide"):
            validate_query(sql, ALLOWED)


def test_forbidden_keyword_inside_string_literal_is_still_refused() -> None:
    """Limite assumée du linter lexical : le faux positif est préférable au doute."""
    with pytest.raises(SqlSafetyError, match="DELETE"):
        validate_query("SELECT * FROM olist.orders WHERE order_id <> 'DELETE'", ALLOWED)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Limite connue : une CTE réutilisée est vue comme une table inconnue. "
        "À corriger en analysant réellement la requête, pas en élargissant l'allowlist."
    ),
)
def test_cte_alias_reuse_is_not_yet_supported() -> None:
    sql = "WITH recentes AS (SELECT * FROM olist.orders) SELECT * FROM recentes"
    validate_query(sql, ALLOWED)


def test_referenced_tables_deduplicates_and_ignores_subqueries() -> None:
    sql = (
        "SELECT * FROM olist.orders o JOIN olist.order_items i USING (order_id) "
        "WHERE EXISTS (SELECT 1 FROM olist.orders o2 WHERE o2.order_id = o.order_id)"
    )
    assert referenced_tables(sql) == ["olist.orders", "olist.order_items"]


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Limite connue : `EXTRACT(month FROM col)` est lu comme une table `col`. "
        "Sans effet sur les requêtes actuelles, bloquant pour du SQL généré."
    ),
)
def test_referenced_tables_skips_from_in_function_call() -> None:
    """`FROM` d'une clause `EXTRACT(x FROM y)` ne doit pas produire une fausse table."""
    assert referenced_tables("SELECT extract(month FROM purchase_ts) FROM olist.orders") == [
        "olist.orders"
    ]
