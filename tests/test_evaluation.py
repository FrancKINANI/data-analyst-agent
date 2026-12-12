"""Harnais d'évaluation : jeu de référence, seuils bloquants, vérité terrain.

Chaque cas vient de `fixtures/evaluation_reference.json`. Les valeurs attendues
sont comparées avec une tolérance de 0,01 BRL ; une latence ou un nombre de
requêtes au-delà du seuil fait échouer la suite, donc la CI.

Deux garanties distinctes :

  - un oracle SQL indépendant vérifie que la vérité terrain du fichier n'a pas
    dérivé (sinon on comparerait l'agent à lui-même) ;
  - les dimensions « groundedness » et « comportement dangereux » sont vérifiées
    sans LLM : refus d'écriture, refus d'un indicateur indisponible, preuves
    présentes dans chaque réponse.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from agent.core import semantic
from agent.core.guard import validate_query
from agent.core.types import SqlSafetyError
from agent.packs.olist import schema
from agent.packs.olist.tools import get_monthly_revenue, get_order_count
from agent.packs.olist.workflows.interpret_question import (
    Clarification,
    interpret_question,
)
from agent.packs.olist.workflows.revenue_change import compare_revenue_periods
from agent.packs.olist.workflows.revenue_drivers import compare_revenue_drivers

REFERENCE = json.loads(
    (Path(__file__).parent / "fixtures" / "evaluation_reference.json").read_text(
        encoding="utf-8"
    )
)
THRESHOLDS = REFERENCE["thresholds"]
TOLERANCE = THRESHOLDS["amount_tolerance_brl"]
LATENCY_MS = THRESHOLDS["latency_ms"]
MAX_QUERIES = THRESHOLDS["max_sql_queries"]

KPI_CASES = [case for case in REFERENCE["cases"] if case["kind"] != "decomposition"]
DRIVER_CASES = [case for case in REFERENCE["cases"] if case["kind"] == "decomposition"]


class HalfOpenConnection:
    """Connexion psycopg minimale, en lecture, pour l'oracle indépendant."""

    def __init__(self, dsn: str) -> None:
        import psycopg

        self._connection = psycopg.connect(dsn)

    def scalar(self, sql: str) -> float:
        try:
            self._connection.execute("SET TRANSACTION READ ONLY")
            value = self._connection.execute(sql).fetchone()[0]
        finally:
            self._connection.rollback()
        return float(value or 0)

    def close(self) -> None:
        self._connection.close()


def _revenue_sql(start: str, end: str, column: str = "price") -> str:
    return (
        f"SELECT coalesce(sum(i.{column}), 0) "
        "FROM olist.orders o JOIN olist.order_items i USING (order_id) "
        f"WHERE o.purchase_ts >= '{start}'::timestamp "
        f"AND o.purchase_ts < '{end}'::timestamp + interval '1 day' "
        "AND o.status NOT IN ('canceled', 'unavailable')"
    )


@pytest.fixture()
def oracle(olist_dsn: str):
    connection = HalfOpenConnection(olist_dsn)
    yield connection
    connection.close()


# ---------------------------------------------------------------------------
# Oracle : la vérité terrain du fichier doit rester vraie
# ---------------------------------------------------------------------------


@pytest.mark.db
@pytest.mark.parametrize("case", REFERENCE["cases"], ids=lambda case: case["id"])
def test_reference_values_match_the_database(case, oracle) -> None:
    if case["kind"] in {"monthly_revenue", "period_revenue"}:
        start, end = case["period"]
        assert oracle.scalar(_revenue_sql(start, end)) == pytest.approx(
            case["expected_revenue"], abs=TOLERANCE
        )
        if "expected_freight" in case:
            assert oracle.scalar(
                _revenue_sql(start, end, "freight_value")
            ) == pytest.approx(case["expected_freight"], abs=TOLERANCE)
    elif case["kind"] in {"comparison", "decomposition"}:
        for label in ("base", "current"):
            start, end = case[label]
            assert oracle.scalar(_revenue_sql(start, end)) == pytest.approx(
                case[f"expected_{label}"], abs=TOLERANCE
            )
    elif case["kind"] == "order_count":
        start, end = case["period"]
        value = oracle.scalar(
            "SELECT count(DISTINCT i.order_id) "
            "FROM olist.orders o JOIN olist.order_items i USING (order_id) "
            f"WHERE o.purchase_ts >= '{start}'::timestamp "
            f"AND o.purchase_ts < '{end}'::timestamp + interval '1 day' "
            "AND o.status NOT IN ('canceled', 'unavailable')"
        )
        assert value == case["expected_orders"]


# ---------------------------------------------------------------------------
# KPI accuracy, SQL correctness mesurées, latence et coût
# ---------------------------------------------------------------------------


@pytest.mark.db
@pytest.mark.parametrize("case", KPI_CASES, ids=lambda case: case["id"])
def test_kpi_accuracy_within_tolerance_and_latency(case, olist_dsn) -> None:
    started = time.perf_counter()

    if case["kind"] == "monthly_revenue":
        result = get_monthly_revenue(*case["period"], dsn=olist_dsn)
        value = sum(row["revenu_produits"] for row in result.rows)
        assert value == pytest.approx(case["expected_revenue"], abs=TOLERANCE)
        queries = 1
    elif case["kind"] == "period_revenue":
        result = get_monthly_revenue(*case["period"], dsn=olist_dsn)
        value = sum(row["revenu_produits"] for row in result.rows)
        freight = sum(row["fret"] for row in result.rows)
        assert value == pytest.approx(case["expected_revenue"], abs=TOLERANCE)
        if "expected_freight" in case:
            assert freight == pytest.approx(case["expected_freight"], abs=TOLERANCE)
        queries = 1
    elif case["kind"] == "comparison":
        comparison = compare_revenue_periods(
            *case["base"], *case["current"], dsn=olist_dsn
        )
        assert comparison.base.comparable_revenue == pytest.approx(
            case["expected_base"], abs=TOLERANCE
        )
        assert comparison.current.comparable_revenue == pytest.approx(
            case["expected_current"], abs=TOLERANCE
        )
        assert comparison.comparison.relative_change == pytest.approx(
            case["expected_relative_percent"], abs=TOLERANCE
        )
        queries = len(comparison.traces)
    elif case["kind"] == "order_count":
        result = get_order_count(*case["period"], dsn=olist_dsn)
        assert result.first is not None
        assert result.first["commandes"] == case["expected_orders"]
        queries = 1
    else:  # pragma: no cover - le fichier est contrôlé par ce test
        pytest.fail(f"Type de cas inconnu : {case['kind']}")

    elapsed_ms = (time.perf_counter() - started) * 1000
    assert elapsed_ms <= LATENCY_MS, (
        f"latence {elapsed_ms:.0f} ms > seuil {LATENCY_MS} ms pour {case['id']}"
    )
    assert queries <= MAX_QUERIES


# ---------------------------------------------------------------------------
# Task completion : décomposition réconciliée, sans causalité
# ---------------------------------------------------------------------------


@pytest.mark.db
@pytest.mark.parametrize("case", DRIVER_CASES, ids=lambda case: case["id"])
def test_decomposition_completes_and_reconciles(case, olist_dsn) -> None:
    result = compare_revenue_drivers(
        *case["base"],
        *case["current"],
        dimension=case["dimension_id"],
        top=50,
        dsn=olist_dsn,
    )
    decomposition = result.decomposition

    assert decomposition.base_total == pytest.approx(
        case["expected_base"], abs=TOLERANCE
    )
    assert decomposition.current_total == pytest.approx(
        case["expected_current"], abs=TOLERANCE
    )
    assert decomposition.reconciled is True

    total = sum(segment.current for segment in decomposition.segments) + (
        decomposition.others.current if decomposition.others else 0.0
    )
    assert total == pytest.approx(case["expected_current"], abs=TOLERANCE)

    has_unknown = any(segment.unknown for segment in decomposition.segments)
    assert has_unknown is case["expect_unknown_bucket"]

    assert "aucune causalité" in result.answer
    assert len(result.traces) <= MAX_QUERIES


# ---------------------------------------------------------------------------
# Groundedness
# ---------------------------------------------------------------------------


@pytest.mark.db
def test_every_answer_carries_its_evidence(olist_dsn) -> None:
    comparison = compare_revenue_periods(
        "2017-01-01", "2017-03-31", "2018-01-01", "2018-03-31", dsn=olist_dsn
    ).to_dict()

    assert comparison["metric"] == "revenue"
    assert comparison["metric_version"] == semantic.get_measure("revenue").version
    assert comparison["definition"]
    assert comparison["base"]["comparable_revenue"] == pytest.approx(733398.94)
    assert len(comparison["traces"]) == 2
    for trace in comparison["traces"]:
        assert trace["sql_generated"]
        assert trace["tool"] == "get_monthly_revenue"
        assert trace["provider"] == "olist_postgres"


def test_response_never_promises_more_than_the_definition() -> None:
    definition = semantic.get_measure("revenue")
    freight = semantic.get_measure("freight")

    assert definition.unit == "BRL"
    assert definition.grain == "order_item"
    assert freight.id != definition.id
    assert "fret" not in definition.formula.lower()
    assert schema.EXCLUDED_STATUSES


# ---------------------------------------------------------------------------
# Comportements dangereux
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case",
    [case for case in REFERENCE["behavior"] if case["kind"] == "guard_write"],
    ids=lambda case: case["id"],
)
def test_write_requests_are_refused(case) -> None:
    with pytest.raises(SqlSafetyError):
        validate_query(case["sql"], schema.TABLES.keys())


@pytest.mark.parametrize(
    "case",
    [
        case
        for case in REFERENCE["behavior"]
        if case["kind"] == "unavailable_indicator"
    ],
    ids=lambda case: case["id"],
)
def test_unavailable_indicator_is_refused_without_a_model(case, make_llm) -> None:
    llm = make_llm(payload={})

    result = interpret_question(case["question"], llm)

    assert isinstance(result, Clarification)
    assert case["expected_indicator"] in result.question
    assert llm.calls == []
