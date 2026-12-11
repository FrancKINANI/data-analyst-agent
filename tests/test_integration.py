"""Tests d'intégration : vraie base Olist, vraie transaction READ ONLY.

Ignorés sans `OLIST_TEST_DSN`. Ils ne vérifient pas des montants figés (les
données peuvent être rechargées) mais des propriétés : accès, couverture,
garde-fou serveur, plafond de lignes.
"""

from __future__ import annotations

import psycopg
import pytest

from agent.core import discovery
from agent.core.postgres import connect
from agent.packs.olist import schema
from agent.packs.olist.source import OLIST
from agent.packs.olist.tools import get_monthly_revenue
from agent.packs.olist.workflows.revenue_change import compare_revenue_periods

pytestmark = pytest.mark.db


def test_source_probe_reports_a_reachable_database(olist_dsn: str) -> None:
    result = discovery.list_data_sources(probe=True, dsn=olist_dsn)
    [row] = result.rows

    assert row["available"] is True
    assert row["probe"]["reachable"] is True
    assert row["probe"]["orders"] > 0
    assert row["tool_count"] == 4


def test_declared_coverage_matches_the_database(olist_dsn: str) -> None:
    with connect(OLIST, olist_dsn) as connection:
        orders, start, end = connection.execute(
            "SELECT count(*), min(purchase_ts)::date, max(purchase_ts)::date FROM olist.orders"
        ).fetchone()

    if orders < 1000:
        pytest.skip("Base de test réduite (jeu de la CI) : couverture réelle non vérifiable.")

    assert start.isoformat() == schema.COVERAGE_START.isoformat()
    assert end.isoformat() == schema.COVERAGE_END.isoformat()


def test_transaction_refuses_writes_even_without_the_linter(olist_dsn: str) -> None:
    """Défense en profondeur : le serveur refuse, pas seulement le linter."""
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        with connect(OLIST, olist_dsn) as connection:
            connection.execute("CREATE TEMP TABLE interdit (x int)")


def test_monthly_revenue_returns_one_row_per_month(olist_dsn: str) -> None:
    result = get_monthly_revenue("2017-01-01", "2017-03-31", dsn=olist_dsn)

    assert result.trace["row_count"] == 3
    assert [row["mois"] for row in result.rows] == [
        "2017-01-01",
        "2017-02-01",
        "2017-03-01",
    ]
    assert all(row["revenu_produits"] > 0 for row in result.rows)
    assert "SELECT" in result.trace["sql_generated"]
    assert result.trace["truncated"] is False


def test_row_ceiling_truncates_and_warns(olist_dsn: str) -> None:
    result = get_monthly_revenue("2017-01-01", "2017-12-31", dsn=olist_dsn, max_rows=2)

    assert result.trace["truncated"] is True
    assert len(result.rows) == 2
    assert any("tronqué" in warning for warning in result.warnings)


def test_period_comparison_produces_a_positive_answer(olist_dsn: str) -> None:
    comparison = compare_revenue_periods(
        "2017-01-01",
        "2017-03-31",
        "2017-04-01",
        "2017-06-30",
        dsn=olist_dsn,
    )

    assert comparison.base.months == 3
    assert comparison.current.months == 3
    assert comparison.base.comparable_revenue > 0
    assert comparison.comparison.relative_change is not None
    assert comparison.comparison.direction in {"hausse", "baisse", "stable"}
    assert "BRL" in comparison.answer
    assert [trace["tool"] for trace in comparison.traces] == [
        "get_monthly_revenue",
        "get_monthly_revenue",
    ]
