"""N1 : qualification des variations relatives sur base faible.

Le calcul ne change pas ; ce qui change est ce que la réponse dit du pourcentage.
Chaque test fixe une situation analytique précise (base faible, base normale,
base nulle, trou de couverture, mois partiel) et vérifie le drapeau produit.
"""

from __future__ import annotations

from datetime import date

import pytest

from agent.core.types import ToolResult
from agent.packs.olist.analysis.period_comparison import summarise
from agent.packs.olist.analysis.variation_qualification import (
    DEFAULT_MIN_BASE_VALUES,
    THRESHOLD_ENV_VARS,
    qualify_variation,
)

# Montants Olist réels : T4 2016 (base faible, novembre vide) et T4 2017.
T4_2016 = 44_518.20
T4_2017 = 2_406_225.55
NORMAL_BASE = 733_398.94
NORMAL_CURRENT = 2_764_402.78


def test_large_percentage_on_a_small_base_is_flagged_not_hidden() -> None:
    relative = round((T4_2017 - T4_2016) / T4_2016 * 100, 2)

    result = qualify_variation(
        metric="revenue",
        base_value=T4_2016,
        current_value=T4_2017,
        relative_percent=relative,
    )

    # Le pourcentage reste exact : c'est un fait arithmétique.
    assert result.mathematically_correct is True
    assert result.relative_percent == relative
    assert relative > 5_000
    # ... mais il n'est pas une tendance.
    assert result.interpretation_reliable is False
    assert "low_base" in result.flags
    assert result.base_value == T4_2016
    assert result.current_value == T4_2017
    assert any("Base faible" in note for note in result.notes)
    assert any("seuil" in note for note in result.notes)


def test_large_percentage_on_a_normal_base_is_significant() -> None:
    relative = round((NORMAL_CURRENT - NORMAL_BASE) / NORMAL_BASE * 100, 2)

    result = qualify_variation(
        metric="revenue",
        base_value=NORMAL_BASE,
        current_value=NORMAL_CURRENT,
        relative_percent=relative,
    )

    assert result.mathematically_correct is True
    assert result.interpretation_reliable is True
    assert result.flags == ()
    assert result.notes == ()


def test_zero_base_has_no_relative_variation() -> None:
    result = qualify_variation(
        metric="revenue",
        base_value=0.0,
        current_value=12_345.0,
        relative_percent=None,
    )

    assert result.mathematically_correct is False
    assert result.interpretation_reliable is False
    assert "zero_base" in result.flags
    assert result.absolute_change == 12_345.0
    assert any("vaut zéro" in note for note in result.notes)


def test_negative_base_cannot_be_read_as_a_percentage() -> None:
    result = qualify_variation(
        metric="revenue",
        base_value=-500.0,
        current_value=1_000.0,
        relative_percent=-300.0,
    )

    assert "negative_base" in result.flags
    assert result.interpretation_reliable is False
    assert any("négative" in note for note in result.notes)


def test_sign_change_is_flagged() -> None:
    result = qualify_variation(
        metric="revenue",
        base_value=1_000.0,
        current_value=-200.0,
        relative_percent=-120.0,
    )

    assert "sign_change" in result.flags
    assert result.interpretation_reliable is False


def test_missing_months_are_named() -> None:
    result = qualify_variation(
        metric="revenue",
        base_value=T4_2016,
        current_value=T4_2017,
        relative_percent=5_305.04,
        base_missing_months=("2016-11",),
    )

    assert "missing_months" in result.flags
    assert any("2016-11" in note for note in result.notes)
    assert result.details["base_missing_months"] == ["2016-11"]


def test_partial_coverage_is_flagged() -> None:
    result = qualify_variation(
        metric="revenue",
        base_value=500.0,
        current_value=900.0,
        relative_percent=80.0,
        current_partial_months=("2018-10",),
    )

    assert "partial_coverage" in result.flags
    assert result.interpretation_reliable is False
    assert any("partiellement couverte" in note for note in result.notes)


def test_normal_variation_stays_significant() -> None:
    result = qualify_variation(
        metric="revenue",
        base_value=200_000.0,
        current_value=216_000.0,
        relative_percent=8.0,
        base_partial_months=(),
        current_partial_months=(),
    )

    assert result.flags == ()
    assert result.interpretation_reliable is True
    assert result.absolute_change == 16_000.0


def test_thresholds_are_metric_aware_and_configurable(monkeypatch) -> None:
    # Un indicateur sans seuil déclaré n'est jamais qualifié « base faible ».
    assert "order_count" not in DEFAULT_MIN_BASE_VALUES
    count = qualify_variation(
        metric="order_count",
        base_value=5.0,
        current_value=500.0,
        relative_percent=9_900.0,
    )
    assert count.threshold is None
    assert "low_base" not in count.flags

    # Le seuil du revenu est surchargeable par l'environnement, sans code.
    env_name = THRESHOLD_ENV_VARS["revenue"]
    monkeypatch.setenv(env_name, "3000000")
    result = qualify_variation(
        metric="revenue",
        base_value=733_398.94,
        current_value=2_764_402.78,
        relative_percent=276.93,
    )
    assert result.threshold == 3_000_000.0
    assert "low_base" in result.flags


def test_summarise_detects_a_month_without_any_row() -> None:
    rows = [
        {"mois": "2016-10-01", "revenu_produits": 44_507.30, "fret": 0.0, "commandes": 1},
        {"mois": "2016-12-01", "revenu_produits": 10.90, "fret": 0.0, "commandes": 1},
    ]

    summary = summarise("T4 2016", date(2016, 10, 1), date(2016, 12, 31), rows)

    assert summary.missing_months == ("2016-11",)


def test_comparison_qualifies_but_does_not_change_the_percentage(monkeypatch) -> None:
    from agent.packs.olist.workflows import revenue_change as workflow

    def month(key: str, revenue: float) -> dict:
        return {
            "mois": key,
            "revenu_produits": revenue,
            "fret": 0.0,
            "commandes": 1,
        }

    def fake_monthly(start, end, status_filter=None, **kwargs):
        rows = (
            [
                month("2016-10-01", 44_507.30),
                # 2016-11 absent : aucune commande ce mois-là.
                month("2016-12-01", 10.90),
            ]
            if str(start).startswith("2016")
            else [
                month("2017-10-01", 1_000_000.0),
                month("2017-11-01", 1_000_000.0),
                month("2017-12-01", 406_225.55),
            ]
        )
        return ToolResult(tool="get_monthly_revenue", rows=rows, trace={})

    monkeypatch.setattr(workflow, "get_monthly_revenue", fake_monthly)

    result = workflow.compare_revenue_periods(
        "2016-10-01", "2016-12-31", "2017-10-01", "2017-12-31"
    )

    assert result.comparison.relative_change == pytest.approx(5305.04, abs=0.01)
    assert result.qualification.mathematically_correct is True
    assert result.qualification.interpretation_reliable is False
    assert "low_base" in result.qualification.flags
    assert "missing_months" in result.qualification.flags
    assert "Lecture de la variation" in result.answer
    assert "44 518,20 BRL" in result.answer
    assert "5305,04 %" in result.answer
    payload = result.to_dict()
    assert payload["change"]["relative_percent"] == result.comparison.relative_change
    assert payload["change"]["qualification"]["interpretation_reliable"] is False
    assert payload["change"]["qualification"]["analytically_significant"] is False
    assert payload["change"]["qualification"]["base_value"] == 44_518.2


def test_reliability_flag_is_not_statistical_significance() -> None:
    """Sémantique : fiabilité d'interprétation, pas test statistique.

    `interpretation_reliable` est le champ canonique ; `analytically_significant`
    reste un alias de compatibilité qui porte la même valeur.
    """
    result = qualify_variation(
        metric="revenue",
        base_value=NORMAL_BASE,
        current_value=NORMAL_CURRENT,
        relative_percent=276.93,
    )

    assert result.interpretation_reliable is True
    assert result.analytically_significant is True
    payload = result.to_dict()
    assert payload["interpretation_reliable"] is True
    assert payload["analytically_significant"] is True
    assert "p-value" not in payload
    assert "confidence_interval" not in payload
