"""Comparaison de périodes : calcul pur, sans SQL ni LLM (T010).

La règle métier testée ici est celle qui protège l'analyse : un mois incomplet
n'entre jamais dans le total comparable.
"""

from __future__ import annotations

from datetime import date

from agent.packs.olist.analysis.period_comparison import (
    PeriodSummary,
    compare,
    summarise,
)


def month(key: str, revenue: float, freight: float = 0.0, orders: int = 1) -> dict:
    return {
        "mois": key,
        "revenu_produits": revenue,
        "fret": freight,
        "commandes": orders,
    }


FULL_QUARTER = [
    month("2017-01-01", 100.0, 10.0, 2),
    month("2017-02-01", 200.0, 20.0, 3),
    month("2017-03-01", 300.0, 30.0, 4),
]


def test_complete_period_sums_everything() -> None:
    summary = summarise("T1", date(2017, 1, 1), date(2017, 3, 31), FULL_QUARTER)
    assert summary.months == 3
    assert summary.revenue == 600.0
    assert summary.freight == 60.0
    assert summary.orders == 9
    assert summary.comparable_revenue == 600.0
    assert summary.comparable_orders == 9
    assert summary.partial_months == ()
    assert summary.complete is True


def test_partial_first_month_is_excluded_from_comparable_total() -> None:
    summary = summarise("T1 tronqué", date(2017, 1, 15), date(2017, 3, 31), FULL_QUARTER)
    assert summary.revenue == 600.0  # affiché tel quel
    assert summary.comparable_revenue == 500.0  # janvier exclu
    assert summary.partial_months == ("2017-01-01",)
    assert summary.complete is False


def test_partial_last_month_is_excluded_from_comparable_total() -> None:
    summary = summarise("T1 tronqué", date(2017, 1, 1), date(2017, 3, 15), FULL_QUARTER)
    assert summary.comparable_revenue == 300.0
    assert summary.partial_months == ("2017-03-01",)


def test_february_is_complete_when_it_ends_on_the_28th() -> None:
    rows = [month("2018-02-01", 50.0)]
    summary = summarise("février 2018", date(2018, 2, 1), date(2018, 2, 28), rows)
    assert summary.complete is True


def test_february_29_is_complete_on_a_leap_year() -> None:
    rows = [month("2016-02-01", 50.0)]
    summary = summarise("février 2016", date(2016, 2, 1), date(2016, 2, 29), rows)
    assert summary.complete is True


def test_compare_computes_absolute_and_relative_change() -> None:
    base = summarise("base", date(2017, 1, 1), date(2017, 3, 31), FULL_QUARTER)
    current = summarise(
        "courante",
        date(2017, 4, 1),
        date(2017, 6, 30),
        [month("2017-04-01", 900.0)],
    )
    result = compare(base, current)
    assert result.absolute_change == 300.0
    assert result.relative_change == 50.0
    assert result.direction == "hausse"
    assert result.comparable is True
    assert result.warnings == ()


def test_compare_never_invents_a_percentage_without_a_base() -> None:
    empty = PeriodSummary(
        label="vide",
        start=date(2017, 1, 1),
        end=date(2017, 1, 31),
        months=0,
        revenue=0.0,
        freight=0.0,
        orders=0,
        comparable_revenue=0.0,
        comparable_orders=0,
    )
    current = summarise("courante", date(2017, 2, 1), date(2017, 2, 28), [month("2017-02-01", 10.0)])
    result = compare(empty, current)
    assert result.relative_change is None
    assert any("zéro" in warning for warning in result.warnings)
    assert result.direction == "hausse"


def test_compare_marks_periods_as_non_comparable_when_a_month_is_partial() -> None:
    base = summarise("base", date(2017, 1, 1), date(2017, 3, 31), FULL_QUARTER)
    current = summarise(
        "courante", date(2017, 4, 15), date(2017, 6, 30), [month("2017-04-01", 900.0)]
    )
    result = compare(base, current)
    assert result.comparable is False
    assert any("incomplets" in warning for warning in result.warnings)
