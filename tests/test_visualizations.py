"""Specs de graphiques (ADR-012) : déclaratifs, bornés, validés.

Aucun rendu ici : on vérifie que le spec ne peut transporter ni code ni valeur
non finie, et que les deux graphiques du parcours viennent des résultats.
"""

from __future__ import annotations

import pytest

from agent.core.visualizations import (
    ChartSpecError,
    build_bar_chart,
    comparison_chart,
    contribution_chart,
    validate_chart,
)


def series(**overrides):
    point = {"label": "A", "value": 10.0, "emphasis": "increase"}
    return [{"name": "contribution", "points": [{**point, **overrides}]}]


def test_valid_spec_is_normalised() -> None:
    spec = build_bar_chart(
        title="Contribution",
        x_label="segment",
        y_label="variation",
        unit="BRL",
        series=series(),
    )

    assert spec["type"] == "bar"
    assert spec["y"] == {"label": "variation", "unit": "BRL"}
    assert spec["series"][0]["points"][0] == {
        "label": "A",
        "value": 10.0,
        "emphasis": "increase",
    }


def test_unknown_chart_type_is_refused() -> None:
    with pytest.raises(ChartSpecError, match="Type de graphique inconnu"):
        validate_chart({"type": "radar", "title": "x", "series": series()})


@pytest.mark.parametrize("value", ["10", None, float("nan"), True])
def test_non_finite_or_non_numeric_values_are_refused(value) -> None:
    with pytest.raises(ChartSpecError, match="nombre"):
        build_bar_chart(
            title="x", x_label="x", y_label="y", series=series(value=value)
        )


def test_unknown_emphasis_is_refused() -> None:
    with pytest.raises(ChartSpecError, match="emphasis"):
        build_bar_chart(
            title="x", x_label="x", y_label="y", series=series(emphasis="hot")
        )


def test_point_cap_forces_an_explicit_top_n() -> None:
    points = [{"label": f"S{index}", "value": index} for index in range(51)]
    with pytest.raises(ChartSpecError, match="top N"):
        build_bar_chart(
            title="x",
            x_label="x",
            y_label="y",
            series=[{"name": "s", "points": points}],
        )


def test_extra_fields_cannot_smuggle_code_into_the_spec() -> None:
    spec = {
        "type": "bar",
        "title": "x",
        "x": {"label": "x"},
        "y": {"label": "y"},
        "series": series(),
        "onclick": "alert(1)",
    }
    with pytest.raises(ChartSpecError, match="Champs non autorisés"):
        validate_chart(spec)


def test_comparison_chart_uses_the_computed_totals() -> None:
    chart = comparison_chart(
        {
            "currency": "BRL",
            "base": {"start": "2017-01-01", "end": "2017-03-31", "comparable_revenue": 100.0},
            "current": {"start": "2018-01-01", "end": "2018-03-31", "comparable_revenue": 150.0},
        }
    )

    assert chart is not None
    points = chart["series"][0]["points"]
    assert [point["value"] for point in points] == [100.0, 150.0]


def test_contribution_chart_keeps_the_unknown_bucket_visible() -> None:
    chart = contribution_chart(
        {
            "dimension": "category",
            "dimension_label": "catégorie",
            "dimension_version": 1,
            "currency": "BRL",
            "segments": [
                {"label": "A", "change": 50.0, "unknown": False},
                {"label": "catégorie inconnue", "change": 5.0, "unknown": True},
            ],
            "others": None,
        }
    )

    assert chart is not None
    emphases = {
        point["label"]: point["emphasis"]
        for point in chart["series"][0]["points"]
    }
    assert emphases["catégorie inconnue"] == "unknown"
    assert emphases["A"] == "increase"
