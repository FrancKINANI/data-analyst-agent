"""Harnais d'évaluation : jeu de référence, seuils bloquants, vérité terrain.

Chaque cas vient de `fixtures/evaluation_reference.json`. La vérité terrain est
recalculée par un **oracle SQL indépendant**, pas par les outils de l'agent : sans
cela, on comparerait l'agent à lui-même.

Deux régimes :

  - sur la base Olist complète, les constantes documentées du fichier sont
    vérifiées, puis comparées aux réponses ;
  - sur la base réduite de la CI (six commandes), les constantes décrivent un
    autre jeu de données : l'oracle devient la vérité, et les invariants
    (réconciliation, latence, preuves, refus) restent bloquants.

Les seuils viennent du fichier : 0,01 BRL, 5 s, 6 requêtes. Les dépasser casse
la CI.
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
FULL_DATASET_MIN_ORDERS = 50_000

KPI_CASES = [case for case in REFERENCE["cases"] if case["kind"] != "decomposition"]
DRIVER_CASES = [case for case in REFERENCE["cases"] if case["kind"] == "decomposition"]


def _revenue_sql(start: str, end: str, column: str = "price") -> str:
    return (
        f"SELECT coalesce(sum(i.{column}), 0) "
        "FROM olist.orders o JOIN olist.order_items i USING (order_id) "
        f"WHERE o.purchase_ts >= '{start}'::timestamp "
        f"AND o.purchase_ts < '{end}'::timestamp + interval '1 day' "
        "AND o.status NOT IN ('canceled', 'unavailable')"
    )


def _status_revenue_sql(start: str, end: str, status: str) -> str:
    """Revenu d'un seul statut : population explicite, filtre indépendant de l'agent."""
    return (
        "SELECT coalesce(sum(i.price), 0) "
        "FROM olist.orders o JOIN olist.order_items i USING (order_id) "
        f"WHERE o.purchase_ts >= '{start}'::timestamp "
        f"AND o.purchase_ts < '{end}'::timestamp + interval '1 day' "
        f"AND o.status = '{status}'"
    )


def _orders_sql(start: str, end: str) -> str:
    return (
        "SELECT count(DISTINCT i.order_id) "
        "FROM olist.orders o JOIN olist.order_items i USING (order_id) "
        f"WHERE o.purchase_ts >= '{start}'::timestamp "
        f"AND o.purchase_ts < '{end}'::timestamp + interval '1 day' "
        "AND o.status NOT IN ('canceled', 'unavailable')"
    )


class Oracle:
    """Connexion psycopg minimale, en lecture seule, pour la vérité terrain."""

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

    def full_dataset(self) -> bool:
        return self.scalar("SELECT count(*) FROM olist.orders") >= FULL_DATASET_MIN_ORDERS

    def close(self) -> None:
        self._connection.close()


@pytest.fixture()
def oracle(olist_dsn: str):
    connection = Oracle(olist_dsn)
    yield connection
    connection.close()


# ---------------------------------------------------------------------------
# Oracle : les constantes documentées ne dérivent pas
# ---------------------------------------------------------------------------


@pytest.mark.db
def test_documented_reference_values_match_the_full_dataset(oracle) -> None:
    if not oracle.full_dataset():
        pytest.skip(
            "Base de test réduite (jeu de la CI) : les constantes documentées "
            "décrivent Olist complet."
        )

    for case in REFERENCE["cases"]:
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
            assert oracle.scalar(_orders_sql(start, end)) == case["expected_orders"]


# ---------------------------------------------------------------------------
# KPI accuracy, latence et coût, sur n'importe quel jeu de données
# ---------------------------------------------------------------------------


@pytest.mark.db
@pytest.mark.parametrize("case", KPI_CASES, ids=lambda case: case["id"])
def test_kpi_accuracy_matches_the_oracle(case, oracle, olist_dsn) -> None:
    started = time.perf_counter()

    if case["kind"] == "monthly_revenue":
        start, end = case["period"]
        expected = oracle.scalar(_revenue_sql(start, end))
        result = get_monthly_revenue(start, end, dsn=olist_dsn)
        value = sum(row["revenu_produits"] for row in result.rows)
        assert value == pytest.approx(expected, abs=TOLERANCE)
        queries = 1
    elif case["kind"] == "period_revenue":
        start, end = case["period"]
        expected = oracle.scalar(_revenue_sql(start, end))
        expected_freight = oracle.scalar(_revenue_sql(start, end, "freight_value"))
        result = get_monthly_revenue(start, end, dsn=olist_dsn)
        value = sum(row["revenu_produits"] for row in result.rows)
        freight = sum(row["fret"] for row in result.rows)
        assert value == pytest.approx(expected, abs=TOLERANCE)
        assert freight == pytest.approx(expected_freight, abs=TOLERANCE)
        queries = 1
    elif case["kind"] == "comparison":
        base_start, base_end = case["base"]
        current_start, current_end = case["current"]
        expected_base = oracle.scalar(_revenue_sql(base_start, base_end))
        expected_current = oracle.scalar(_revenue_sql(current_start, current_end))
        comparison = compare_revenue_periods(
            base_start,
            base_end,
            current_start,
            current_end,
            dsn=olist_dsn,
        )
        assert comparison.base.comparable_revenue == pytest.approx(
            expected_base, abs=TOLERANCE
        )
        assert comparison.current.comparable_revenue == pytest.approx(
            expected_current, abs=TOLERANCE
        )
        expected_relative = round(
            (expected_current - expected_base) / expected_base * 100, 2
        )
        assert comparison.comparison.relative_change == pytest.approx(
            expected_relative, abs=TOLERANCE
        )
        queries = len(comparison.traces)
    elif case["kind"] == "order_count":
        start, end = case["period"]
        expected = oracle.scalar(_orders_sql(start, end))
        result = get_order_count(start, end, dsn=olist_dsn)
        assert result.first is not None
        assert result.first["commandes"] == expected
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
def test_decomposition_completes_and_reconciles(case, oracle, olist_dsn) -> None:
    base_start, base_end = case["base"]
    current_start, current_end = case["current"]
    expected_base = oracle.scalar(_revenue_sql(base_start, base_end))
    expected_current = oracle.scalar(_revenue_sql(current_start, current_end))

    result = compare_revenue_drivers(
        base_start,
        base_end,
        current_start,
        current_end,
        dimension=case["dimension_id"],
        top=50,
        dsn=olist_dsn,
    )
    decomposition = result.decomposition

    assert decomposition.base_total == pytest.approx(expected_base, abs=TOLERANCE)
    assert decomposition.current_total == pytest.approx(expected_current, abs=TOLERANCE)
    assert decomposition.reconciled is True

    total = sum(segment.current for segment in decomposition.segments) + (
        decomposition.others.current if decomposition.others else 0.0
    )
    assert total == pytest.approx(expected_current, abs=TOLERANCE)

    if oracle.full_dataset() and case["expect_unknown_bucket"]:
        assert any(segment.unknown for segment in decomposition.segments)

    assert "aucune causalité" in result.answer
    assert len(result.traces) <= MAX_QUERIES


# ---------------------------------------------------------------------------
# Groundedness
# ---------------------------------------------------------------------------


@pytest.mark.db
def test_every_answer_carries_its_evidence(oracle, olist_dsn) -> None:
    comparison = compare_revenue_periods(
        "2017-01-01", "2017-03-31", "2018-01-01", "2018-03-31", dsn=olist_dsn
    ).to_dict()

    assert comparison["metric"] == "revenue"
    assert comparison["metric_version"] == semantic.get_measure("revenue").version
    assert comparison["definition"]
    assert comparison["base"]["comparable_revenue"] == pytest.approx(
        oracle.scalar(_revenue_sql("2017-01-01", "2017-03-31")), abs=TOLERANCE
    )
    assert len(comparison["traces"]) == 2
    for trace in comparison["traces"]:
        assert trace["sql_generated"]
        assert trace["tool"] == "get_monthly_revenue"
        assert trace["provider"] == "olist_postgres"


def _expected_relative(base: float, current: float) -> float | None:
    """Variation relative attendue, recalculée hors de l'agent."""
    if base == 0:
        return None
    return round((current - base) / base * 100, 2)


def _ask_comparison(api, make_llm, monkeypatch, *, status_filter: str | None) -> dict:
    """Rejoue `/api/ask` avec les périodes de référence, modèle factice."""
    fake = make_llm(
        payload={
            "capability": "revenue_comparison",
            "clarification_required": False,
            "base_start": "2017-01-01",
            "base_end": "2017-03-31",
            "current_start": "2018-01-01",
            "current_end": "2018-03-31",
            "status_filter": status_filter,
            "reasoning": "périodes du jeu de référence",
        }
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )
    response = api.post(
        "/api/ask",
        json={"question": "compare le revenu du T1 2017 et du T1 2018"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _assert_canonical_is_measures_json(evidence: dict) -> None:
    """La définition de référence vient de `measures.json`, sans réécriture."""
    measure = semantic.get_measure("revenue")
    canonical = evidence["canonical_definition"]

    assert canonical["measure"] == measure.id
    assert canonical["version"] == measure.version
    assert canonical["status"] == measure.status
    assert canonical["text"] == measure.definition
    assert canonical["formula"] == measure.formula
    assert canonical["unit"] == measure.unit
    assert canonical["default_filters"] == dict(measure.default_filters)
    assert canonical["source"] == "measures.json"

    # N3 : `formula` porte la formule, pas le texte de la définition.
    assert evidence["formula"] == canonical["formula"]
    assert evidence["definition"] == canonical["text"]
    assert evidence["formula"] != evidence["definition"]


def _assert_qualification_matches_amounts(qualification: dict, base: float, current: float) -> None:
    """`change.qualification` ne contredit pas les montants comparés à l'oracle."""
    assert qualification["base_value"] == pytest.approx(base, abs=TOLERANCE)
    assert qualification["current_value"] == pytest.approx(current, abs=TOLERANCE)
    assert qualification["absolute_change"] == pytest.approx(current - base, abs=TOLERANCE)

    expected_relative = _expected_relative(base, current)
    if expected_relative is None:
        assert qualification["relative_percent"] is None
        assert qualification["mathematically_correct"] is False
        assert "zero_base" in qualification["flags"]
    else:
        assert qualification["relative_percent"] == pytest.approx(
            expected_relative, abs=TOLERANCE
        )
        assert qualification["mathematically_correct"] is True

    flags = set(qualification["flags"])
    threshold = qualification["threshold"]
    if base and threshold is not None and base < threshold:
        assert "low_base" in flags
    if base >= (threshold or 0) and not flags:
        assert qualification["interpretation_reliable"] is True
    if flags:
        assert qualification["interpretation_reliable"] is False
        assert qualification["notes"]
    # L'alias historique porte la même valeur que le champ canonique.
    assert qualification["analytically_significant"] == qualification[
        "interpretation_reliable"
    ]


@pytest.mark.db
def test_ask_evidence_matches_the_oracle_and_measures_json(
    api, monkeypatch, make_llm, oracle, olist_dsn
) -> None:
    """T043 : preuve de `/api/ask` réconciliée avec l'oracle et `measures.json`."""
    monkeypatch.setenv("DATABASE_URL", olist_dsn)

    payload = _ask_comparison(api, make_llm, monkeypatch, status_filter=None)
    evidence = payload["evidence"]

    _assert_canonical_is_measures_json(evidence)

    expected_base = oracle.scalar(_revenue_sql("2017-01-01", "2017-03-31"))
    expected_current = oracle.scalar(_revenue_sql("2018-01-01", "2018-03-31"))

    base = payload["result"]["valeurs_annexes"]["base"]["comparable_revenue"]
    current = payload["result"]["valeurs_annexes"]["current"]["comparable_revenue"]
    assert base == pytest.approx(expected_base, abs=TOLERANCE)
    assert current == pytest.approx(expected_current, abs=TOLERANCE)

    change = payload["result"]["valeurs_annexes"]["change"]
    assert change["absolute"] == pytest.approx(expected_current - expected_base, abs=TOLERANCE)
    _assert_qualification_matches_amounts(change["qualification"], expected_base, expected_current)

    effective = evidence["effective_calculation"]
    assert effective["status_filter"] is None
    assert effective["status_exclusions"] == list(schema.EXCLUDED_STATUSES)
    assert effective["formula_applied"].startswith(evidence["formula"])
    assert "NOT IN" in effective["formula_applied"]
    for status in schema.EXCLUDED_STATUSES:
        assert f"'{status}'" in effective["formula_applied"]
    assert effective["period"] == "2017-01-01 → 2017-03-31 ; 2018-01-01 → 2018-03-31"

    # Le SQL réellement exécuté applique bien le filtre de la définition.
    assert "NOT IN" in evidence["sql_query"]
    for status in schema.EXCLUDED_STATUSES:
        assert f"'{status}'" in evidence["sql_query"]


@pytest.mark.db
def test_ask_canceled_filter_reconciles_and_keeps_the_definition(
    api, monkeypatch, make_llm, oracle, olist_dsn
) -> None:
    """T043 : un filtre d'exécution change le calcul, pas la définition (N3)."""
    monkeypatch.setenv("DATABASE_URL", olist_dsn)

    payload = _ask_comparison(api, make_llm, monkeypatch, status_filter="canceled")
    evidence = payload["evidence"]

    _assert_canonical_is_measures_json(evidence)

    expected_base = oracle.scalar(
        _status_revenue_sql("2017-01-01", "2017-03-31", "canceled")
    )
    expected_current = oracle.scalar(
        _status_revenue_sql("2018-01-01", "2018-03-31", "canceled")
    )
    assert expected_base > 0, "la fixture doit contenir au moins une commande annulée"

    base = payload["result"]["valeurs_annexes"]["base"]["comparable_revenue"]
    current = payload["result"]["valeurs_annexes"]["current"]["comparable_revenue"]
    assert base == pytest.approx(expected_base, abs=TOLERANCE)
    assert current == pytest.approx(expected_current, abs=TOLERANCE)

    change = payload["result"]["valeurs_annexes"]["change"]
    _assert_qualification_matches_amounts(change["qualification"], expected_base, expected_current)

    effective = evidence["effective_calculation"]
    assert effective["status_filter"] == "canceled"
    assert "canceled" not in effective["status_exclusions"]
    assert set(effective["status_exclusions"]) == {
        status for status in schema.ORDER_STATUSES if status != "canceled"
    }
    assert effective["formula_applied"] == (
        evidence["formula"] + " WHERE orders.status = 'canceled'"
    )
    assert "restreinte au statut 'canceled'" in effective["status_scope"]
    assert any("diffère du filtre" in item for item in effective["limitations"])
    assert "seul le statut 'canceled' est retenu" in payload["response"]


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
