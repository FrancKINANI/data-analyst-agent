"""Politique déterministe de sélection des visualisations (ADR-019).

Les tests sont indépendants du modèle et du réseau : une même intention et un
même résultat analytique produisent toujours la même décision. Les refus sont
explicites et ne modifient jamais le résultat analytique.

Depuis l'incrément 4, la complétude est lue dans la preuve structurée générique
`result["completeness"]`, et la recommandation de type du modèle est purement
indicative : elle est tracée dans `recommendation_status` sans jamais servir de
veto.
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
    evolution_chart_v1,
    to_public_chart,
)


def proof(
    *,
    complete: bool | None = None,
    partial: tuple[str, ...] = (),
    missing: tuple[str, ...] = (),
    truncated: bool = False,
) -> dict:
    """Preuve structurée de complétude au format du contrat §3.2."""
    if complete is None:
        complete = not partial and not missing and not truncated
    return {
        "complete": complete,
        "partial_periods": list(partial),
        "missing_periods": list(missing),
        "truncated": truncated,
    }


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
        "completeness": proof(),
    }
    result.update(overrides)
    return result


def decomposition_result(**overrides) -> dict:
    result = {
        "dimension": "category",
        "dimension_label": "catégorie",
        "dimension_version": 1,
        "currency": "BRL",
        "segments": [
            {
                "label": "A",
                "base": 100.0,
                "current": 150.0,
                "change": 50.0,
                "unknown": False,
            },
            {
                "label": "catégorie inconnue",
                "base": 10.0,
                "current": 15.0,
                "change": 5.0,
                "unknown": True,
            },
            {
                "label": "B",
                "base": 40.0,
                "current": 38.0,
                "change": -2.0,
                "unknown": False,
            },
            {
                "label": "C",
                "base": 20.0,
                "current": 20.0,
                "change": 0.0,
                "unknown": False,
            },
        ],
        "others": {
            "label": "autres",
            "base": 30.0,
            "current": 42.0,
            "change": 12.0,
        },
        "reconciled": True,
        "completeness": proof(),
    }
    result.update(overrides)
    return result


def evolution_result(**overrides) -> dict:
    result = {
        "metric": "revenue",
        "metric_version": 1,
        "currency": "BRL",
        "period": {"start": "2017-01-01", "end": "2017-03-31"},
        "points": [
            {
                "month": "2017-01",
                "label": "janv. 2017",
                "revenue": 100.0,
                "freight": 5.0,
                "orders": 2,
            },
            {
                "month": "2017-02",
                "label": "févr. 2017",
                "revenue": 120.0,
                "freight": 6.0,
                "orders": 2,
            },
            {
                "month": "2017-03",
                "label": "mars 2017",
                "revenue": 140.0,
                "freight": 7.0,
                "orders": 3,
            },
        ],
        "partial_months": [],
        "missing_months": [],
        "warnings": [],
        "completeness": proof(),
    }
    result.update(overrides)
    return result


def comparison_intent(**overrides) -> ChartIntent:
    values = {"objective": "comparison", "capability": "revenue_comparison"}
    values.update(overrides)
    return ChartIntent(**values)


def decomposition_intent(**overrides) -> ChartIntent:
    values = {"objective": "decomposition", "capability": "revenue_drivers"}
    values.update(overrides)
    return ChartIntent(**values)


def evolution_intent(**overrides) -> ChartIntent:
    values = {"objective": "trend", "capability": "revenue_evolution"}
    values.update(overrides)
    return ChartIntent(**values)


# ---------------------------------------------------------------------------
# Catalogue : schéma, catalogue activé, rendu public
# ---------------------------------------------------------------------------


def test_catalog_distinguishes_schema_catalog_and_public_renderer() -> None:
    for name in ("bar", "line", "grouped_bar", "stacked_bar"):
        state = CHART_CATALOG[name]
        assert (state.schema_known, state.catalog_enabled, state.public_renderer) == (
            True,
            True,
            True,
        )
    for name in ("histogram", "scatter", "boxplot", "heatmap"):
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
    assert decision.recommendation_status == "none"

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


def test_composition_and_segment_comparison_select_grouped_and_stacked() -> None:
    stacked = select_chart(
        ChartIntent(objective="composition", capability="revenue_drivers"),
        decomposition_result(),
    )
    assert stacked.status == STATUS_SELECTED
    assert stacked.chart_type == "stacked_bar"

    grouped = select_chart(
        ChartIntent(objective="segment_comparison", capability="revenue_drivers"),
        decomposition_result(),
    )
    assert grouped.status == STATUS_SELECTED
    assert grouped.chart_type == "grouped_bar"

    stacked_chart, stacked_decision = build_public_chart(
        "revenue_drivers",
        decomposition_result(),
        executed_capability="revenue_drivers",
        objective="composition",
    )
    assert stacked_decision.status == STATUS_SELECTED
    assert stacked_chart is not None
    assert stacked_chart["type"] == "stacked_bar"
    assert len(stacked_chart["series"]) == 5
    assert all(len(serie["points"]) == 2 for serie in stacked_chart["series"])

    grouped_chart, grouped_decision = build_public_chart(
        "revenue_drivers",
        decomposition_result(),
        executed_capability="revenue_drivers",
        objective="segment_comparison",
    )
    assert grouped_decision.status == STATUS_SELECTED
    assert grouped_chart is not None
    assert grouped_chart["type"] == "grouped_bar"
    assert [serie["name"] for serie in grouped_chart["series"]] == [
        "Référence",
        "Comparée",
    ]
    assert [point["value"] for point in grouped_chart["series"][0]["points"]] == [
        100.0,
        10.0,
        40.0,
        20.0,
        30.0,
    ]
    assert [point["value"] for point in grouped_chart["series"][1]["points"]] == [
        150.0,
        15.0,
        38.0,
        20.0,
        42.0,
    ]


def test_grouped_and_stacked_require_complete_proof_and_finite_values() -> None:
    incomplete = decomposition_result(
        completeness=proof(complete=False, partial=("2017-03",)),
    )
    for objective in ("composition", "segment_comparison"):
        decision = select_chart(
            ChartIntent(objective=objective, capability="revenue_drivers"),
            incomplete,
        )
        assert decision.status == STATUS_REJECTED
        assert decision.reason == "data_incomplete"

    missing_value = decomposition_result()
    del missing_value["segments"][0]["base"]
    decision = select_chart(
        ChartIntent(objective="segment_comparison", capability="revenue_drivers"),
        missing_value,
    )
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incompatible"

    negative = decomposition_result()
    negative["segments"][0]["current"] = -1.0
    decision = select_chart(
        ChartIntent(objective="composition", capability="revenue_drivers"),
        negative,
    )
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incompatible"
    assert "négatif" in decision.detail


def test_trend_selects_line_and_preserves_public_contract() -> None:
    decision = select_chart(evolution_intent(), evolution_result())
    assert decision.status == STATUS_SELECTED
    assert decision.chart_type == "line"
    assert decision.reason == "selected"
    assert decision.recommendation_status == "none"

    matching = select_chart(
        evolution_intent(recommended_type="line", justification="tendance mensuelle"),
        evolution_result(),
    )
    assert matching.status == STATUS_SELECTED
    assert matching.chart_type == "line"
    assert matching.recommendation_status == "accepted"

    chart, built = build_public_chart(
        "revenue_evolution",
        evolution_result(),
        executed_capability="revenue_evolution",
        recommended_type="line",
    )
    assert built.status == STATUS_SELECTED
    assert built.recommendation_status == "accepted"
    assert chart == {
        "type": "line",
        "title": "Revenu mensuel",
        "subtitle": "2017-01-01 → 2017-03-31",
        "x": {"label": "Mois", "type": "temporal"},
        "y": {"label": "Revenu produits", "unit": "BRL"},
        "series": [
            {
                "name": "revenu mensuel",
                "points": [
                    {"label": "janv. 2017", "value": 100.0},
                    {"label": "févr. 2017", "value": 120.0},
                    {"label": "mars 2017", "value": 140.0},
                ],
            }
        ],
        "source": "olist_postgres",
    }
    assert chart == to_public_chart(evolution_chart_v1(evolution_result()))
    assert all("emphasis" not in point for point in chart["series"][0]["points"])


def test_line_accepts_declared_partial_periods_but_keeps_them_visible() -> None:
    result = evolution_result(
        partial_months=["2017-03"],
        completeness=proof(complete=False, partial=("2017-03",)),
    )
    decision = select_chart(evolution_intent(), result)
    assert decision.status == STATUS_SELECTED
    assert decision.chart_type == "line"

    chart, built = build_public_chart(
        "revenue_evolution",
        result,
        executed_capability="revenue_evolution",
    )
    assert built.status == STATUS_SELECTED
    assert chart is not None
    assert "mois partiels : 2017-03" in chart["subtitle"]
    # Aucun mois n'est ajouté ni complété : seuls les points fournis sont rendus.
    assert [point["label"] for point in chart["series"][0]["points"]] == [
        "janv. 2017",
        "févr. 2017",
        "mars 2017",
    ]


# ---------------------------------------------------------------------------
# Recommandation purement indicative (§3.1)
# ---------------------------------------------------------------------------


def test_matching_or_absent_recommendation_is_traced() -> None:
    absent = select_chart(comparison_intent(), comparison_result())
    matching = select_chart(
        comparison_intent(recommended_type="bar", justification="deux périodes"),
        comparison_result(),
    )
    assert absent.status == matching.status == STATUS_SELECTED
    assert absent.recommendation_status == "none"
    assert matching.recommendation_status == "accepted"
    assert matching.reason == "selected"


def test_line_recommendation_is_divergent_and_ignored_for_bar() -> None:
    """`line` est disponible, mais le candidat backend reste `bar`."""
    decision = select_chart(
        comparison_intent(recommended_type="line"),
        comparison_result(),
    )
    assert decision.status == STATUS_SELECTED
    assert decision.chart_type == "bar"
    assert decision.reason == "selected"
    assert decision.recommendation_status == "ignored_divergent"


def test_unavailable_recommendations_are_ignored_and_traced(monkeypatch) -> None:
    histogram = select_chart(
        comparison_intent(recommended_type="histogram"),
        comparison_result(),
    )
    assert histogram.status == STATUS_SELECTED
    assert histogram.chart_type == "bar"
    assert histogram.recommendation_status == "ignored_unavailable"

    monkeypatch.setitem(
        CHART_CATALOG,
        "future",
        ChartTypeState("future", True, False, False),
    )
    future = select_chart(
        comparison_intent(recommended_type="future"),
        comparison_result(),
    )
    assert future.status == STATUS_SELECTED
    assert future.chart_type == "bar"
    assert future.recommendation_status == "ignored_unavailable"


def test_conflicting_recommendation_does_not_veto_backend_candidate(monkeypatch) -> None:
    # Type public fictif pour isoler la divergence : le backend détermine
    # `grouped_bar`, le modèle recommande `bar` ; le candidat backend gagne.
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
    assert decision.status == STATUS_SELECTED
    assert decision.chart_type == "grouped_bar"
    assert decision.reason == "selected"
    assert decision.recommendation_status == "ignored_divergent"


def test_recommendation_does_not_bypass_incomplete_data() -> None:
    incomplete = comparison_result(
        completeness=proof(complete=False, partial=("2017-03",)),
    )
    decision = select_chart(
        comparison_intent(recommended_type="bar", justification="les barres sont parfaites"),
        incomplete,
    )
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incomplete"
    assert decision.recommendation_status == "accepted"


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
    assert oversized.recommendation_status == "none"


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
# Complétude générique (§3.2)
# ---------------------------------------------------------------------------


def test_policy_reads_completeness_proof_not_legacy_booleans() -> None:
    """La politique ne consulte plus `change.comparable` ni `reconciled`."""
    comparison = comparison_result()
    comparison["change"]["comparable"] = False
    assert select_chart(comparison_intent(), comparison).status == STATUS_SELECTED

    decomposition = decomposition_result(reconciled=False)
    chart, built = build_public_chart(
        "revenue_drivers",
        decomposition,
        executed_capability="revenue_drivers",
    )
    assert built.status == STATUS_SELECTED
    assert chart is not None


def test_missing_or_malformed_completeness_is_rejected() -> None:
    missing = comparison_result()
    missing.pop("completeness")
    assert select_chart(comparison_intent(), missing).reason == "completeness_invalid"

    valid = proof()
    malformed = [
        {},
        {**valid, "complete": "yes"},
        {**valid, "truncated": 0},
        {**valid, "partial_periods": "2017-01"},
        {**valid, "missing_periods": [1]},
        {**valid, "partial_periods": ["2017-13"]},
        {**valid, "missing_periods": ["2017-02-30"]},
        {**valid, "partial_periods": ["2017-01-01T00:00:00"]},
        {**valid, "extra": []},
        {**valid, "complete": True, "partial_periods": ["2017-01"]},
        {**valid, "complete": True, "truncated": True},
    ]
    for completeness in malformed:
        result = comparison_result(completeness=completeness)
        decision = select_chart(comparison_intent(), result)
        assert decision.status == STATUS_REJECTED
        assert decision.reason == "completeness_invalid"


def test_incomplete_proof_rejects_bar() -> None:
    partial = comparison_result(
        completeness=proof(complete=False, partial=("2017-03",)),
    )
    decision = select_chart(comparison_intent(), partial)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incomplete"

    negative = decomposition_result(completeness=proof(complete=False))
    decision = select_chart(decomposition_intent(), negative)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incomplete"


def test_truncated_proof_rejects_before_type_rules() -> None:
    truncated = comparison_result(
        completeness=proof(complete=False, truncated=True),
    )
    decision = select_chart(comparison_intent(), truncated)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_truncated"

    line_truncated = evolution_result(
        completeness=proof(complete=False, truncated=True),
    )
    line = select_chart(evolution_intent(), line_truncated)
    assert line.status == STATUS_REJECTED
    assert line.reason == "data_truncated"


def test_line_refuses_missing_periods_and_negative_proof_without_partials() -> None:
    missing = evolution_result(
        missing_months=["2017-02"],
        completeness=proof(complete=False, missing=("2017-02",)),
    )
    decision = select_chart(evolution_intent(), missing)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incomplete"
    assert "Périodes manquantes" in decision.detail

    # Une preuve négative sans période partielle déclarée ne passe pas pour line.
    negative = evolution_result(completeness=proof(complete=False))
    decision = select_chart(evolution_intent(), negative)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incomplete"
    assert "sans période partielle" in decision.detail

    mixed = evolution_result(
        partial_months=["2017-01"],
        missing_months=["2017-02"],
        completeness=proof(
            complete=False,
            partial=("2017-01",),
            missing=("2017-02",),
        ),
    )
    decision = select_chart(evolution_intent(), mixed)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incomplete"


# ---------------------------------------------------------------------------
# Refus : résultat vide, tronqué, incompatible
# ---------------------------------------------------------------------------


def test_missing_or_empty_result_is_rejected() -> None:
    decision = select_chart(comparison_intent(), None)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "result_missing"

    empty = select_chart(comparison_intent(), {})
    assert empty.status == STATUS_REJECTED
    assert empty.reason == "result_missing"


def test_empty_comparison_decomposition_or_evolution_is_rejected() -> None:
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

    evolution = evolution_result(points=[], completeness=proof(complete=False))
    decision = select_chart(evolution_intent(), evolution)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_empty"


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


def test_line_shape_requires_chronological_month_keys_and_finite_values() -> None:
    base = evolution_result()
    points = base["points"]

    reversed_result = evolution_result(points=list(reversed(points)))
    decision = select_chart(evolution_intent(), reversed_result)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incompatible"
    assert "strictement croissants" in decision.detail

    duplicate = evolution_result(points=[points[0], dict(points[0]), points[2]])
    assert select_chart(evolution_intent(), duplicate).reason == "data_incompatible"

    bad_month = evolution_result(points=[{**points[0], "month": "2017-13"}, points[1]])
    assert select_chart(evolution_intent(), bad_month).reason == "data_incompatible"

    non_month = evolution_result(points=[{**points[0], "month": "2017-01-01"}, points[1]])
    assert select_chart(evolution_intent(), non_month).reason == "data_incompatible"

    bad_value = evolution_result(points=[{**points[0], "revenue": float("inf")}, points[1]])
    assert select_chart(evolution_intent(), bad_value).reason == "data_incompatible"

    bad_label = evolution_result(points=[{**points[0], "label": "  "}, points[1]])
    assert select_chart(evolution_intent(), bad_label).reason == "data_incompatible"


def test_line_requires_two_points_and_respects_the_point_ceiling() -> None:
    single = evolution_result(points=evolution_result()["points"][:1])
    decision = select_chart(evolution_intent(), single)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incomplete"

    points = [
        {
            "month": f"{2017 + index // 12}-{index % 12 + 1:02d}",
            "label": f"m{index}",
            "revenue": float(index + 1),
        }
        for index in range(51)
    ]
    too_many = evolution_result(points=points)
    decision = select_chart(evolution_intent(), too_many)
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_truncated"


def test_truncated_decomposition_is_rejected_before_or_after_production() -> None:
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


def test_line_producer_point_loss_is_rejected(monkeypatch) -> None:
    def truncated_producer(result):
        return evolution_chart_v1(
            {**result, "points": list(result["points"])[:-1]}
        )

    monkeypatch.setitem(CHART_PRODUCERS, "revenue_evolution", truncated_producer)
    chart, decision = build_public_chart(
        "revenue_evolution",
        evolution_result(),
        executed_capability="revenue_evolution",
    )
    assert chart is None
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_truncated"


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
            "recommended_type": "x" * 41,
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
    result = decomposition_result(completeness=proof(complete=False))
    original = copy.deepcopy(result)

    chart, decision = build_public_chart(
        "revenue_drivers", result, executed_capability="revenue_drivers"
    )
    assert chart is None
    assert decision.status == STATUS_REJECTED
    assert decision.reason == "data_incomplete"
    assert result == original
