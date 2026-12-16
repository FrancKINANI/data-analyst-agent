"""Politique déterministe de sélection des visualisations (ADR-019, incrément 2).

Les tests sont indépendants du modèle et du réseau : une même intention et un
même résultat analytique produisent toujours la même décision. Les refus sont
explicites et ne modifient jamais le résultat analytique.
"""

from __future__ import annotations

import copy

import pytest

from agent.core import capabilities
from agent.core.chart_selection import (
    CHART_CATALOG,
    CHART_PRODUCERS,
    OBJECTIVE_CHART_TYPES,
    ChartIntent,
    ChartTypeState,
    STATUS_NOT_APPLICABLE,
    STATUS_REJECTED,
    STATUS_SELECTED,
    build_public_chart,
    select_chart,
)
from agent.core.visualizations import (
    comparison_chart_v1,
    contribution_chart_v1,
    to_public_chart,
)


def comparison_result(**overrides) -> dict:
    result = {
        "currency": "BRL",
        "base": {
            "start": "2017-01-01",
            "end": "2017-03-31",
            "comparable_revenue": 100.0,
        },
        "current": {
            "start": "2018-01-01",
            "end": "2018-03-31",
            "comparable_revenue": 150.0,
        },
        "change": {
            "absolute": 50.0,
            "relative_percent": 50.0,
            "direction": "hausse",
            "comparable": True,
        },
    }
    result.update(overrides)
    return result


def decomposition_result() -> dict:
    return {
        "dimension": "category",
        "dimension_label": "catégorie",
        "dimension_version": 1,
        "currency": "BRL",
        "segments": [
            {"label": "A", "change": 50.0, "unknown": False},
            {"label": "catégorie inconnue", "change": 5.0, "unknown": True},
            {"label": "B", "change": -2.0, "unknown": False},
            {"label": "C", "change": 0.0, "unknown": False},
        ],
        "others": {"label": "autres", "change": 12.0},
        "reconciled": True,
    }


def comparison_intent(**overrides) -> ChartIntent:
    values = {"objective": "comparison", "capability": "revenue_comparison"}
    values.update(overrides)
    return ChartIntent(**values)


def decomposition_intent(**overrides) -> ChartIntent:
    values = {"objective": "decomposition", "capability": "revenue_drivers"}
    values.update(overrides)
    return ChartIntent(**values)


# ---------------------------------------------------------------------------
# Catalogue : schéma, catalogue activé, rendu public
# ---------------------------------------------------------------------------


def test_catalog_distinguishes_schema_catalog_and_public_renderer() -> None:
    bar = CHART_CATALOG["bar"]
    assert (bar.schema_known, bar.catalog_enabled, bar.public_renderer) == (
        True,
        True,
        True,
    )
    line = CHART_CATALOG["line"]
    assert (line.schema_known, line.catalog_enabled, line.public_renderer) == (
        True,
        True,
        False,
    )
    for name in ("histogram", "grouped_bar", "stacked_bar", "scatter", "boxplot", "heatmap"):
        state = CHART_CATALOG[name]
        assert state.schema_known is False
        assert state.catalog_enabled is False
        assert state.public_renderer is False


# ---------------------------------------------------------------------------
# Sélection positive
# ---------------------------------------------------------------------------


def test_valid_comparison_selects_bar_and_preserves_public_contract() -> None:
    decision = select_chart(comparison_intent(), comparison_result())

    assert decision.status == STATUS_SELECTED
    assert decision.chart_type == "bar"
    assert decision.reason == "selected"
    assert decision.capability == "revenue_comparison"

    chart, built = build_public_chart(
        "revenue_comparison",
        comparison_result(),
        executed_capability="revenue_comparison",
    )
    assert built.status == STATUS_SELECTED
    assert chart == to_public_chart(comparison_chart_v1(comparison_result()))


def test_valid_decomposition_selects_bar_and_preserves_public_contract() -> None:
    decision = select_chart(decomposition_intent(), decomposition_result())
    assert decision.status == STATUS_SELECTED
    assert decision.chart_type == "bar"

    chart, built = build_public_chart(
        "revenue_drivers",
        decomposition_result(),
        executed_capability="revenue_drivers",
    )
    assert built.status == STATUS_SELECTED
    assert chart == to_public_chart(contribution_chart_v1(decomposition_result()))


def test_matching_or_absent_recommendation_is_accepted() -> None:
    absent = select_chart(comparison_intent(), comparison_result())
    matching = select_chart(
        comparison_intent(recommended_type="bar", justification="deux périodes"),
        comparison_result(),
    )
    assert absent.status == matching.status == STATUS_SELECTED
    assert matching.reason == "selected"


def test_empty_justification_is_tolerated_and_oversized_is_refused() -> None:
    empty = select_chart(
        comparison_intent(justification="   "),
        comparison_result(),
    )
    assert empty.status == STATUS_SELECTED

    at_limit = select_chart(
        comparison_intent(justification="x" * 500),
        comparison_result(),
    )
    assert at_limit.status == STATUS_SELECTED

    oversized = select_chart(
        comparison_intent(justification="x" * 501),
        comparison_result(),
    )
    assert oversized.status == STATUS_REJECTED
    assert oversized.reason == "intent_invalid"


def test_intent_from_mapping_normalises_justification() -> None:
    intent = ChartIntent.from_mapping(
        {
            "objective": " comparison ",
            "capability": " revenue_comparison ",
            "recommended_type": None,
            "justification": "  ",
        }
    )
    assert intent == ChartIntent(
        objective="comparison",
        capability="revenue_comparison",
        recommended_type=None,
        justification=None,
    )


# ---------------------------------------------------------------------------
# Refus : objectif, capacité, exécution
# ---------------------------------------------------------------------------


def test_unknown_objective_is_rejected() -> None:
    decision = select_chart(comparison_intent(objective="profitability"), comparison_result())
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "objective_unknown"


def test_unknown_capability_is_rejected() -> None:
    decision = select_chart(
        ChartIntent(objective="comparison", capability="write_everything"),
        comparison_result(),
    )
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "capability_unknown"


def test_capability_without_executable_workflow_is_rejected(monkeypatch) -> None:
    fake = capabilities.Capability(
        name="fake_analysis",
        kind="analysis",
        description="Capacité fictive sans parcours exécutable.",
    )
    monkeypatch.setitem(capabilities._CAPABILITIES, fake.name, fake)

    decision = select_chart(
        ChartIntent(objective="comparison", capability="fake_analysis"),
        comparison_result(),
    )
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "capability_not_executable"


def test_non_analytical_and_non_chartable_capabilities_are_not_applicable() -> None:
    inspection = select_chart(
        ChartIntent(objective="comparison", capability="describe_schema"),
        comparison_result(),
    )
    assert inspection.status == STATUS_NOT_APPLICABLE
    assert inspection.reason == "capability_not_analytical"

    order_count = select_chart(
        ChartIntent(objective="single_value", capability="order_count"),
        {"value": 10},
    )
    assert order_count.status == STATUS_NOT_APPLICABLE
    assert order_count.reason == "capability_not_chartable"

    conversation = select_chart(
        ChartIntent(objective="conversation", capability="converse"),
        {"reply": "bonjour"},
    )
    assert conversation.status == STATUS_NOT_APPLICABLE
    assert conversation.reason == "capability_not_analytical"


def test_executed_capability_mismatch_is_rejected() -> None:
    decision = select_chart(
        comparison_intent(),
        comparison_result(),
        executed_capability="revenue_drivers",
    )
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "capability_mismatch"


def test_objective_capability_mismatch_is_rejected() -> None:
    decision = select_chart(
        ChartIntent(objective="decomposition", capability="revenue_comparison"),
        comparison_result(),
    )
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "objective_capability_mismatch"


# ---------------------------------------------------------------------------
# Refus : types
# ---------------------------------------------------------------------------


def test_line_recommendation_is_rejected_as_not_publicly_rendered() -> None:
    decision = select_chart(
        comparison_intent(recommended_type="line"),
        comparison_result(),
    )
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "type_not_publicly_rendered"
    assert decision.chart_type is None


def test_unsupported_type_recommendation_is_rejected() -> None:
    decision = select_chart(
        comparison_intent(recommended_type="histogram"),
        comparison_result(),
    )
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "type_not_supported"


def test_schema_known_but_catalog_disabled_type_is_rejected(monkeypatch) -> None:
    monkeypatch.setitem(
        CHART_CATALOG,
        "future",
        ChartTypeState("future", True, False, False),
    )
    decision = select_chart(
        comparison_intent(recommended_type="future"),
        comparison_result(),
    )
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "type_not_catalog_enabled"


def test_recommendation_conflicting_with_backend_candidate_is_rejected(monkeypatch) -> None:
    # Type public fictif pour isoler le contrôle de conflit : le backend
    # détermine `grouped_bar`, le modèle recommande `bar`.
    monkeypatch.setitem(
        CHART_CATALOG,
        "grouped_bar",
        ChartTypeState("grouped_bar", True, True, True),
    )
    monkeypatch.setitem(OBJECTIVE_CHART_TYPES, "comparison", "grouped_bar")

    decision = select_chart(
        comparison_intent(recommended_type="bar"),
        comparison_result(),
    )
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "recommendation_conflict"


def test_recommendation_cannot_bypass_incomplete_data() -> None:
    incomplete = comparison_result()
    incomplete["change"] = {"comparable": False}
    decision = select_chart(
        comparison_intent(recommended_type="bar", justification="les barres sont parfaites"),
        incomplete,
    )
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incomplete"


# ---------------------------------------------------------------------------
# Refus : résultat vide, tronqué, incomplet, incompatible
# ---------------------------------------------------------------------------


def test_missing_or_empty_result_is_rejected() -> None:
    decision = select_chart(comparison_intent(), None)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "result_missing"

    empty = select_chart(comparison_intent(), {})
    assert empty.status == STATUS_REJECTED
    assert empty.reason == "result_missing"


def test_empty_comparison_or_decomposition_is_rejected() -> None:
    comparison = select_chart(
        comparison_intent(),
        {"base": None, "current": None},
    )
    assert comparison.status == STATUS_REJECTED
    assert comparison.reason == "data_empty"

    decomposition = decomposition_result()
    decomposition["segments"] = []
    decomposition["others"] = None
    decision = select_chart(decomposition_intent(), decomposition)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_empty"


def test_incomplete_comparison_or_unreconciled_decomposition_is_rejected() -> None:
    partial = comparison_result()
    partial["change"]["comparable"] = False
    decision = select_chart(comparison_intent(), partial)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incomplete"

    unreconciled = decomposition_result()
    unreconciled["reconciled"] = False
    decision = select_chart(decomposition_intent(), unreconciled)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incomplete"


def test_incompatible_values_or_labels_are_rejected() -> None:
    nan_value = comparison_result()
    nan_value["base"]["comparable_revenue"] = float("nan")
    assert select_chart(comparison_intent(), nan_value).reason == "data_incompatible"

    boolean_value = comparison_result()
    boolean_value["base"]["comparable_revenue"] = True
    assert select_chart(comparison_intent(), boolean_value).reason == "data_incompatible"

    missing_label = decomposition_result()
    missing_label["segments"][0]["label"] = "   "
    assert select_chart(decomposition_intent(), missing_label).reason == "data_incompatible"

    missing_change = decomposition_result()
    missing_change["segments"][0]["change"] = None
    assert select_chart(decomposition_intent(), missing_change).reason == "data_incompatible"


def test_truncated_result_is_rejected_before_or_after_production() -> None:
    too_many = decomposition_result()
    too_many["segments"] = [
        {"label": f"S{index}", "change": 1.0, "unknown": False} for index in range(51)
    ]
    too_many["others"] = None
    decision = select_chart(decomposition_intent(), too_many)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_truncated"

    # 13 segments tiennent dans le contrat, mais le producteur actuel en
    # tronquerait silencieusement 1 (limite par défaut 12) : refus explicite.
    near_limit = decomposition_result()
    near_limit["segments"] = [
        {"label": f"S{index}", "change": 1.0, "unknown": False} for index in range(13)
    ]
    near_limit["others"] = None
    chart, built = build_public_chart(
        "revenue_drivers", near_limit, executed_capability="revenue_drivers"
    )
    assert chart is None
    assert built.status == STATUS_REJECTED
    assert built.reason == "data_truncated"


def test_invalid_final_spec_or_missing_producer_output_is_rejected(monkeypatch) -> None:
    monkeypatch.setitem(
        CHART_PRODUCERS,
        "revenue_comparison",
        lambda result: {"schema_version": "chart/v1", "type": "bar"},
    )
    chart, decision = build_public_chart(
        "revenue_comparison",
        comparison_result(),
        executed_capability="revenue_comparison",
    )
    assert chart is None
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "spec_invalid"

    monkeypatch.setitem(CHART_PRODUCERS, "revenue_comparison", lambda result: None)
    chart, decision = build_public_chart(
        "revenue_comparison",
        comparison_result(),
        executed_capability="revenue_comparison",
    )
    assert chart is None
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "spec_unavailable"


# ---------------------------------------------------------------------------
# Robustesse, déterminisme, non-mutation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        "not a mapping",
        {"objective": "comparison"},
        {"objective": "", "capability": "revenue_comparison"},
        {"objective": 123, "capability": "revenue_comparison"},
        {"objective": "comparison", "capability": "revenue_comparison", "extra": True},
        {
            "objective": "comparison",
            "capability": "revenue_comparison",
            "recommended_type": 42,
        },
        {
            "objective": "comparison",
            "capability": "revenue_comparison",
            "justification": ["pas", "un", "texte"],
        },
    ],
)
def test_malformed_intent_is_rejected(payload) -> None:
    decision = select_chart(payload, comparison_result())
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "intent_invalid"


def test_selection_is_deterministic_and_does_not_mutate_result() -> None:
    result = decomposition_result()
    original = copy.deepcopy(result)

    first = select_chart(decomposition_intent(), result)
    second = select_chart(decomposition_intent(), result)
    assert first == second

    first_chart, first_decision = build_public_chart(
        "revenue_drivers", result, executed_capability="revenue_drivers"
    )
    second_chart, second_decision = build_public_chart(
        "revenue_drivers", result, executed_capability="revenue_drivers"
    )
    assert first_chart == second_chart
    assert first_decision == second_decision
    assert result == original


def test_rejected_chart_is_none_without_altering_result() -> None:
    result = decomposition_result()
    result["reconciled"] = False
    original = copy.deepcopy(result)

    chart, decision = build_public_chart(
        "revenue_drivers", result, executed_capability="revenue_drivers"
    )
    assert chart is None
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incomplete"
    assert result == original
