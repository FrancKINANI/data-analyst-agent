"""Contrat interne `chart/v1`, validateur récursif et adaptateur public (ADR-019).

Les tests couvrent la validation adverse, les combinaisons invalides, le
multi-séries explicite et la compatibilité stricte de l'adaptateur avec le
contrat public `bar` existant.
"""

from __future__ import annotations

import copy

import pytest

from agent.core.visualizations import (
    ChartSpecError,
    comparison_chart_v1,
    contribution_chart_v1,
    evolution_chart_v1,
    segment_comparison_chart_v1,
    segment_composition_chart_v1,
    to_public_chart,
    validate_chart_v1,
)


def line_spec() -> dict:
    return {
        "schema_version": "chart/v1",
        "type": "line",
        "title": "Revenu mensuel",
        "data": {
            "x": [
                {"key": "2018-01", "label": "janv. 2018"},
                {"key": "2018-02", "label": "févr. 2018"},
            ],
            "series": [
                {"id": "reference", "label": "Référence", "values": [1.0, 2.0]},
                {"id": "courante", "label": "Comparée", "values": [3.0, 4.0]},
            ],
        },
        "axes": {
            "x": {
                "label": "Mois",
                "kind": "temporal",
                "scale": "time",
                "unit": None,
                "order": "asc",
            },
            "y": {
                "label": "Revenu produits",
                "kind": "quantitative",
                "scale": "linear",
                "unit": "BRL",
                "zero": False,
            },
        },
        "format": {"values": "currency_BRL_fr", "x": "month_fr", "decimals": 2},
        "presentation": {
            "legend": {"show": True, "position": "bottom"},
            "tooltip": {"show": True, "fields": ["label", "value", "unit"]},
            "missing": "reject",
            "sort": {"by": "input", "top_n": None, "others_label": None},
            "stacking": None,
            "emphasis_legend": False,
        },
        "provenance": {"source": "olist_postgres", "warnings": [], "limitations": []},
        "accessibility": {
            "summary": "Résumé contrôlé à partir des données.",
            "table": {"show": True, "caption": "Données du graphique"},
        },
        "export": {"filename": "revenu-mensuel", "formats": ["svg", "csv"], "title": "Revenu"},
    }


def comparison_input() -> dict:
    return {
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
    }


def decomposition_input() -> dict:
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
    }


def segment_decomposition_input() -> dict:
    return {
        "dimension": "category",
        "dimension_label": "catégorie",
        "dimension_version": 1,
        "currency": "BRL",
        "base": {"start": "2017-01-01", "end": "2017-03-31"},
        "current": {"start": "2018-01-01", "end": "2018-03-31"},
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
        ],
        "others": {
            "label": "autres",
            "base": 30.0,
            "current": 42.0,
            "change": 12.0,
        },
        "warnings": [],
        "metric": "revenue",
        "metric_version": 1,
    }


def evolution_input() -> dict:
    return {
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
    }


def test_valid_line_spec_is_normalised_with_all_series() -> None:
    spec = validate_chart_v1(line_spec())

    assert spec["schema_version"] == "chart/v1"
    assert spec["type"] == "line"
    assert [item["id"] for item in spec["data"]["series"]] == [
        "reference",
        "courante",
    ]
    assert [item["values"] for item in spec["data"]["series"]] == [
        [1.0, 2.0],
        [3.0, 4.0],
    ]
    assert spec["accessibility"]["table"]["caption"] == "Données du graphique"


def test_comparison_internal_spec_and_public_adapter_preserve_values_and_fields() -> None:
    internal = comparison_chart_v1(comparison_input())
    assert internal is not None
    assert internal["schema_version"] == "chart/v1"
    assert internal["data"]["series"][0]["values"] == [100.0, 150.0]
    assert internal["accessibility"]["summary"] == (
        "Revenu comparable par période : référence = 100,00 BRL ; comparée = 150,00 BRL."
    )

    assert to_public_chart(internal) == {
        "type": "bar",
        "title": "Revenu comparable par période",
        "x": {"label": "période", "type": "category"},
        "y": {"label": "revenu produits", "unit": "BRL"},
        "series": [
            {
                "name": "revenu comparable",
                "points": [
                    {"label": "référence", "value": 100.0, "emphasis": "neutral"},
                    {"label": "comparée", "value": 150.0, "emphasis": "neutral"},
                ],
            }
        ],
        "source": "olist_postgres",
        "subtitle": "2017-01-01 → 2017-03-31 vs 2018-01-01 → 2018-03-31",
    }


def test_contribution_internal_spec_and_public_adapter_preserve_emphasis() -> None:
    internal = contribution_chart_v1(decomposition_input())
    assert internal is not None
    assert internal["data"]["series"][0]["emphasis"] == [
        "increase",
        "unknown",
        "decrease",
        "neutral",
        "increase",
    ]
    assert "seau inconnu inclus" in internal["accessibility"]["summary"]

    assert to_public_chart(internal) == {
        "type": "bar",
        "title": "Contribution à la variation de revenu",
        "x": {"label": "segment", "type": "category"},
        "y": {"label": "variation", "unit": "BRL"},
        "series": [
            {
                "name": "contribution",
                "points": [
                    {"label": "A", "value": 50.0, "emphasis": "increase"},
                    {
                        "label": "catégorie inconnue",
                        "value": 5.0,
                        "emphasis": "unknown",
                    },
                    {"label": "B", "value": -2.0, "emphasis": "decrease"},
                    {"label": "C", "value": 0.0, "emphasis": "neutral"},
                    {"label": "autres", "value": 12.0, "emphasis": "increase"},
                ],
            }
        ],
        "source": "olist_postgres",
        "subtitle": "par catégorie (v1) — décrit où, pas pourquoi",
    }


def test_grouped_and_stacked_producers_preserve_values_and_unknown_bucket() -> None:
    decomposition = segment_decomposition_input()
    grouped = segment_comparison_chart_v1(decomposition)
    assert grouped is not None
    assert grouped["type"] == "grouped_bar"
    assert [item["label"] for item in grouped["data"]["x"]] == [
        "A",
        "catégorie inconnue",
        "B",
        "autres",
    ]
    assert grouped["data"]["series"] == [
        {
            "id": "reference",
            "label": "Référence",
            "values": [100.0, 10.0, 40.0, 30.0],
        },
        {
            "id": "courante",
            "label": "Comparée",
            "values": [150.0, 15.0, 38.0, 42.0],
        },
    ]
    assert grouped["presentation"]["stacking"] == "grouped"
    assert "seau inconnu inclus" in grouped["accessibility"]["summary"]
    assert "2017-01-01 → 2017-03-31" in grouped["subtitle"]

    stacked = segment_composition_chart_v1(decomposition)
    assert stacked is not None
    assert stacked["type"] == "stacked_bar"
    assert stacked["data"]["x"] == [
        {"key": "base", "label": "référence"},
        {"key": "current", "label": "comparée"},
    ]
    assert [item["label"] for item in stacked["data"]["series"]] == [
        "A",
        "catégorie inconnue",
        "B",
        "autres",
    ]
    assert [item["values"] for item in stacked["data"]["series"]] == [
        [100.0, 150.0],
        [10.0, 15.0],
        [40.0, 38.0],
        [30.0, 42.0],
    ]
    assert stacked["presentation"]["stacking"] == "stacked"
    assert "2 périodes" in stacked["accessibility"]["summary"]

    assert to_public_chart(grouped) == {
        "type": "grouped_bar",
        "title": "Revenu par segment et par période",
        "subtitle": (
            "par catégorie (v1) — 2017-01-01 → 2017-03-31 vs "
            "2018-01-01 → 2018-03-31 ; décrit où, pas pourquoi"
        ),
        "x": {"label": "catégorie", "type": "category"},
        "y": {"label": "revenu produits", "unit": "BRL"},
        "series": [
            {
                "name": "Référence",
                "points": [
                    {"label": "A", "value": 100.0},
                    {"label": "catégorie inconnue", "value": 10.0},
                    {"label": "B", "value": 40.0},
                    {"label": "autres", "value": 30.0},
                ],
            },
            {
                "name": "Comparée",
                "points": [
                    {"label": "A", "value": 150.0},
                    {"label": "catégorie inconnue", "value": 15.0},
                    {"label": "B", "value": 38.0},
                    {"label": "autres", "value": 42.0},
                ],
            },
        ],
        "source": "olist_postgres",
    }
    public_stacked = to_public_chart(stacked)
    assert public_stacked["type"] == "stacked_bar"
    assert len(public_stacked["series"]) == 4
    assert all(
        all("emphasis" not in point for point in serie["points"])
        for serie in public_stacked["series"]
    )


def test_grouped_and_stacked_validation_rejects_invalid_combinations() -> None:
    grouped = segment_comparison_chart_v1(segment_decomposition_input())
    assert grouped is not None

    bad_stacking = copy.deepcopy(grouped)
    bad_stacking["presentation"]["stacking"] = "stacked"
    with pytest.raises(ChartSpecError, match="stacking"):
        validate_chart_v1(bad_stacking)

    one_series = copy.deepcopy(grouped)
    one_series["data"]["series"] = one_series["data"]["series"][:1]
    with pytest.raises(ChartSpecError, match="au moins 2 séries"):
        validate_chart_v1(one_series)

    emphasis = copy.deepcopy(grouped)
    emphasis["data"]["series"][0]["emphasis"] = ["neutral"] * len(
        emphasis["data"]["x"]
    )
    with pytest.raises(ChartSpecError, match="que par le type bar"):
        validate_chart_v1(emphasis)

    stacked = segment_composition_chart_v1(segment_decomposition_input())
    assert stacked is not None
    negative = copy.deepcopy(stacked)
    negative["data"]["series"][0]["values"][0] = -1.0
    with pytest.raises(ChartSpecError, match="négative"):
        validate_chart_v1(negative)

    bad_x = copy.deepcopy(grouped)
    bad_x["axes"]["x"].update({"kind": "temporal", "scale": "time", "order": "asc"})
    with pytest.raises(ChartSpecError, match="Type grouped_bar"):
        validate_chart_v1(bad_x)

    bad_product = segment_decomposition_input()
    bad_product["segments"][0]["current"] = -5.0
    assert segment_composition_chart_v1(bad_product) is None
    empty = segment_decomposition_input()
    empty["segments"] = []
    empty["others"] = None
    assert segment_comparison_chart_v1(empty) is None


def test_producers_keep_missing_value_and_empty_behaviour() -> None:
    comparison = comparison_input()
    del comparison["current"]["comparable_revenue"]
    assert comparison_chart_v1(comparison) is None

    decomposition = decomposition_input()
    decomposition["segments"] = []
    decomposition["others"] = None
    assert contribution_chart_v1(decomposition) is None


@pytest.mark.parametrize(
    "path",
    [
        ("extra",),
        ("data", "extra"),
        ("data", "x", 0, "extra"),
        ("data", "series", 0, "extra"),
        ("axes", "extra"),
        ("axes", "x", "extra"),
        ("axes", "y", "extra"),
        ("format", "extra"),
        ("presentation", "extra"),
        ("presentation", "legend", "extra"),
        ("presentation", "tooltip", "extra"),
        ("presentation", "sort", "extra"),
        ("provenance", "extra"),
        ("accessibility", "extra"),
        ("accessibility", "table", "extra"),
        ("export", "extra"),
        ("onclick",),
    ],
)
def test_unknown_fields_are_rejected_at_every_level(path) -> None:
    spec = line_spec()
    parent = spec
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = "alert(1)"

    with pytest.raises(ChartSpecError, match="Champs non autorisés"):
        validate_chart_v1(spec)


@pytest.mark.parametrize(
    "mutate,match",
    [
        (lambda s: s["data"]["series"][0]["values"].__setitem__(0, "10"), "nombre"),
        (lambda s: s["data"]["series"][0]["values"].__setitem__(0, float("nan")), "fini"),
        (lambda s: s["data"]["series"][0]["values"].__setitem__(0, float("inf")), "fini"),
        (lambda s: s["data"]["series"][0]["values"].__setitem__(0, float("-inf")), "fini"),
        (lambda s: s["data"]["series"][0]["values"].__setitem__(0, True), "nombre"),
        (
            lambda s: s["data"]["series"][0]["values"].__setitem__(0, None),
            "ne peut pas être null",
        ),
        (lambda s: s.__setitem__("title", 123), "texte"),
        (lambda s: s["axes"]["y"].__setitem__("zero", "true"), "booléen"),
        (lambda s: s["format"].__setitem__("decimals", True), "entier"),
        (lambda s: s["data"]["series"][0].__setitem__("id", 1), "texte"),
    ],
)
def test_non_finite_or_wrong_typed_values_are_rejected(mutate, match) -> None:
    spec = line_spec()
    mutate(spec)

    with pytest.raises(ChartSpecError, match=match):
        validate_chart_v1(spec)


def test_duplicate_series_and_invalid_alignment_are_rejected() -> None:
    duplicate = line_spec()
    duplicate["data"]["series"][1]["id"] = "reference"
    with pytest.raises(ChartSpecError, match="dupliqué"):
        validate_chart_v1(duplicate)

    short = line_spec()
    short["data"]["series"][1]["values"] = [3.0]
    with pytest.raises(ChartSpecError, match="même longueur"):
        validate_chart_v1(short)

    emphasis = line_spec()
    emphasis["data"]["series"][0]["emphasis"] = ["increase"]
    with pytest.raises(ChartSpecError, match="emphasis"):
        validate_chart_v1(emphasis)

    duplicate_key = line_spec()
    duplicate_key["data"]["x"][1]["key"] = "2018-01"
    with pytest.raises(ChartSpecError, match="dupliqué"):
        validate_chart_v1(duplicate_key)


def test_oversized_inputs_are_rejected() -> None:
    too_many_points = line_spec()
    too_many_points["data"]["x"] = [
        {"key": f"2018-{index:02d}", "label": f"M{index}"} for index in range(1, 52)
    ]
    too_many_points["data"]["series"] = [
        {"id": "s", "label": "S", "values": [1.0] * 51}
    ]
    with pytest.raises(ChartSpecError, match="top N"):
        validate_chart_v1(too_many_points)

    too_many_series = line_spec()
    too_many_series["data"]["series"] = [
        {"id": f"s{index}", "label": f"S{index}", "values": [1.0, 2.0]}
        for index in range(9)
    ]
    with pytest.raises(ChartSpecError, match="8 séries"):
        validate_chart_v1(too_many_series)

    long_title = line_spec()
    long_title["title"] = "x" * 201
    with pytest.raises(ChartSpecError, match="200 caractères"):
        validate_chart_v1(long_title)

    long_summary = line_spec()
    long_summary["accessibility"]["summary"] = "x" * 2001
    with pytest.raises(ChartSpecError, match="2000 caractères"):
        validate_chart_v1(long_summary)

    too_many_warnings = line_spec()
    too_many_warnings["provenance"]["warnings"] = ["avertissement"] * 21
    with pytest.raises(ChartSpecError, match="20 éléments"):
        validate_chart_v1(too_many_warnings)


def test_invalid_type_or_schema_version_is_rejected() -> None:
    wrong_version = line_spec()
    wrong_version["schema_version"] = "chart/v2"
    with pytest.raises(ChartSpecError, match="schema_version"):
        validate_chart_v1(wrong_version)

    unknown_type = line_spec()
    unknown_type["type"] = "radar"
    with pytest.raises(ChartSpecError, match="Type de graphique inconnu"):
        validate_chart_v1(unknown_type)


def test_invalid_encodings_and_combinations_are_rejected() -> None:
    bar_with_time = comparison_chart_v1(comparison_input())
    assert bar_with_time is not None
    bar_with_time["axes"]["x"].update({"kind": "temporal", "scale": "time", "order": "asc"})
    bar_with_time["data"]["x"][0]["key"] = "2018-01"
    bar_with_time["data"]["x"][1]["key"] = "2018-02"
    with pytest.raises(ChartSpecError, match="Type bar"):
        validate_chart_v1(bar_with_time)

    line_with_category = line_spec()
    line_with_category["axes"]["x"].update({"kind": "category", "scale": "band"})
    with pytest.raises(ChartSpecError, match="Type line"):
        validate_chart_v1(line_with_category)

    nonzero_bar = comparison_chart_v1(comparison_input())
    assert nonzero_bar is not None
    nonzero_bar["axes"]["y"]["zero"] = False
    with pytest.raises(ChartSpecError, match="zero"):
        validate_chart_v1(nonzero_bar)

    bad_order = line_spec()
    bad_order["axes"]["x"]["order"] = "desc"
    with pytest.raises(ChartSpecError, match="order asc"):
        validate_chart_v1(bad_order)

    stacking = line_spec()
    stacking["presentation"]["stacking"] = "normal"
    with pytest.raises(ChartSpecError, match="stacking"):
        validate_chart_v1(stacking)

    top_n_line = line_spec()
    top_n_line["presentation"]["sort"] = {
        "by": "value_desc",
        "top_n": 5,
        "others_label": "autres",
    }
    with pytest.raises(ChartSpecError, match="réservé au type bar"):
        validate_chart_v1(top_n_line)

    top_n_input = comparison_chart_v1(comparison_input())
    assert top_n_input is not None
    top_n_input["presentation"]["sort"] = {
        "by": "input",
        "top_n": 2,
        "others_label": "autres",
    }
    with pytest.raises(ChartSpecError, match="tri par valeur"):
        validate_chart_v1(top_n_input)

    others_without_top_n = comparison_chart_v1(comparison_input())
    assert others_without_top_n is not None
    others_without_top_n["presentation"]["sort"]["others_label"] = "autres"
    with pytest.raises(ChartSpecError, match="qu'avec top_n"):
        validate_chart_v1(others_without_top_n)

    emphasis_without_series = comparison_chart_v1(comparison_input())
    assert emphasis_without_series is not None
    emphasis_without_series["presentation"]["emphasis_legend"] = True
    with pytest.raises(ChartSpecError, match="emphasis_legend"):
        validate_chart_v1(emphasis_without_series)

    bad_color = line_spec()
    bad_color["presentation"]["colors"] = {"inconnue": "accent"}
    with pytest.raises(ChartSpecError, match="séries inconnues"):
        validate_chart_v1(bad_color)

    month_format = comparison_chart_v1(comparison_input())
    assert month_format is not None
    month_format["format"]["x"] = "month_fr"
    with pytest.raises(ChartSpecError, match="month_fr"):
        validate_chart_v1(month_format)

    metric_without_version = line_spec()
    metric_without_version["provenance"]["metric"] = "revenue"
    with pytest.raises(ChartSpecError, match="metric_version"):
        validate_chart_v1(metric_without_version)

    version_without_metric = line_spec()
    version_without_metric["provenance"]["metric_version"] = 1
    with pytest.raises(ChartSpecError, match="exige provenance.metric"):
        validate_chart_v1(version_without_metric)

    bad_export = line_spec()
    bad_export["export"]["filename"] = "../secret"
    with pytest.raises(ChartSpecError, match="filename"):
        validate_chart_v1(bad_export)

    duplicate_tooltip = line_spec()
    duplicate_tooltip["presentation"]["tooltip"]["fields"] = ["value", "value"]
    with pytest.raises(ChartSpecError, match="doublon"):
        validate_chart_v1(duplicate_tooltip)

    line_emphasis = line_spec()
    line_emphasis["data"]["series"][0]["emphasis"] = ["increase", "decrease"]
    with pytest.raises(ChartSpecError, match="que par le type bar"):
        validate_chart_v1(line_emphasis)

    bad_color_token = line_spec()
    bad_color_token["presentation"]["colors"] = {"reference": "red"}
    with pytest.raises(ChartSpecError, match="invalide"):
        validate_chart_v1(bad_color_token)

    duplicate_export = line_spec()
    duplicate_export["export"]["formats"] = ["svg", "svg"]
    with pytest.raises(ChartSpecError, match="doublon"):
        validate_chart_v1(duplicate_export)

    long_message = line_spec()
    long_message["provenance"]["limitations"] = ["x" * 501]
    with pytest.raises(ChartSpecError, match="500 caractères"):
        validate_chart_v1(long_message)


def test_temporal_keys_format_order_and_missing_values() -> None:
    bad_format = line_spec()
    bad_format["data"]["x"][0]["key"] = "janvier 2018"
    with pytest.raises(ChartSpecError, match="ISO 8601"):
        validate_chart_v1(bad_format)

    bad_date = line_spec()
    bad_date["data"]["x"] = [
        {"key": "2018-02-30", "label": "févr."},
        {"key": "2018-03-01", "label": "mars"},
    ]
    with pytest.raises(ChartSpecError, match="date valide"):
        validate_chart_v1(bad_date)

    mixed = line_spec()
    mixed["data"]["x"] = [
        {"key": "2018-01", "label": "janv."},
        {"key": "2018-02-01", "label": "févr."},
    ]
    with pytest.raises(ChartSpecError, match="mélanger"):
        validate_chart_v1(mixed)

    unordered = line_spec()
    unordered["data"]["x"] = [
        {"key": "2018-03", "label": "mars"},
        {"key": "2018-01", "label": "janv."},
    ]
    with pytest.raises(ChartSpecError, match="strictement croissant"):
        validate_chart_v1(unordered)

    gap = line_spec()
    gap["presentation"]["missing"] = "gap"
    gap["data"]["series"][0]["values"] = [1.0, None]
    validated = validate_chart_v1(gap)
    assert validated["data"]["series"][0]["values"] == [1.0, None]

    # Les périodes absentes ne sont jamais fabriquées : les clés fournies restent seules.
    absent_period = line_spec()
    absent_period["data"]["x"] = [
        {"key": "2018-01", "label": "janv. 2018"},
        {"key": "2018-03", "label": "mars 2018"},
    ]
    validated_absent = validate_chart_v1(absent_period)
    assert [item["key"] for item in validated_absent["data"]["x"]] == [
        "2018-01",
        "2018-03",
    ]


def test_multi_series_is_accepted_internally_but_rejected_by_public_adapter() -> None:
    validated = validate_chart_v1(line_spec())
    assert len(validated["data"]["series"]) == 2

    multi_bar = comparison_chart_v1(comparison_input())
    assert multi_bar is not None
    multi_bar["data"]["series"].append(
        {"id": "autre", "label": "Autre", "values": [10.0, 20.0]}
    )
    validated_bar = validate_chart_v1(multi_bar)
    assert len(validated_bar["data"]["series"]) == 2

    with pytest.raises(ChartSpecError, match="multi-séries"):
        to_public_chart(multi_bar)
    # `line` suit la même règle explicite : jamais la première série en silence.
    with pytest.raises(ChartSpecError, match="multi-séries"):
        to_public_chart(line_spec())


def test_adapter_accepts_single_series_line_without_emphasis() -> None:
    spec = line_spec()
    spec["data"]["series"] = [spec["data"]["series"][0]]
    assert to_public_chart(spec) == {
        "type": "line",
        "title": "Revenu mensuel",
        "x": {"label": "Mois", "type": "temporal"},
        "y": {"label": "Revenu produits", "unit": "BRL"},
        "series": [
            {
                "name": "Référence",
                "points": [
                    {"label": "janv. 2018", "value": 1.0},
                    {"label": "févr. 2018", "value": 2.0},
                ],
            }
        ],
        "source": "olist_postgres",
    }


def test_adapter_rejects_missing_values_explicitly_for_bar_and_line() -> None:
    gap_bar = comparison_chart_v1(comparison_input())
    assert gap_bar is not None
    gap_bar["presentation"]["missing"] = "gap"
    gap_bar["data"]["series"][0]["values"][0] = None
    with pytest.raises(ChartSpecError, match="valeurs manquantes"):
        to_public_chart(gap_bar)

    line = line_spec()
    line["data"]["series"] = [line["data"]["series"][0]]
    line["presentation"]["missing"] = "gap"
    line["data"]["series"][0]["values"][1] = None
    with pytest.raises(ChartSpecError, match="valeurs manquantes"):
        to_public_chart(line)


def test_evolution_builder_preserves_input_order_and_declared_partials() -> None:
    evolution = evolution_input()
    evolution["partial_months"] = ["2017-03"]
    evolution["warnings"] = ["Mois partiels aux bornes de la période : 2017-03."]

    spec = evolution_chart_v1(evolution)
    assert spec is not None
    assert spec["schema_version"] == "chart/v1"
    assert spec["type"] == "line"
    assert spec["title"] == "Revenu mensuel"
    assert spec["subtitle"] == "2017-01-01 → 2017-03-31 ; mois partiels : 2017-03"
    assert [item["key"] for item in spec["data"]["x"]] == [
        "2017-01",
        "2017-02",
        "2017-03",
    ]
    assert [item["label"] for item in spec["data"]["x"]] == [
        "janv. 2017",
        "févr. 2017",
        "mars 2017",
    ]
    assert spec["data"]["series"] == [
        {
            "id": "revenue",
            "label": "revenu mensuel",
            "values": [100.0, 120.0, 140.0],
        }
    ]
    assert spec["axes"]["x"] == {
        "label": "Mois",
        "kind": "temporal",
        "scale": "time",
        "unit": None,
        "order": "asc",
    }
    assert spec["axes"]["y"] == {
        "label": "Revenu produits",
        "kind": "quantitative",
        "scale": "linear",
        "unit": "BRL",
        "zero": False,
    }
    assert spec["presentation"]["missing"] == "reject"
    assert spec["presentation"]["sort"]["top_n"] is None
    assert spec["presentation"]["stacking"] is None
    assert "emphasis" not in spec["data"]["series"][0]
    assert spec["provenance"]["capability"] == "revenue_evolution"
    assert spec["provenance"]["metric"] == "revenue"
    assert spec["provenance"]["metric_version"] == 1
    assert spec["provenance"]["warnings"] == [
        "Mois partiels aux bornes de la période : 2017-03."
    ]
    assert "mois partiels : 2017-03" in spec["subtitle"]
    assert "Mois partiels : 2017-03." in spec["accessibility"]["summary"]


def test_evolution_builder_never_fabricates_absent_months() -> None:
    evolution = evolution_input()
    evolution["points"] = [evolution["points"][0], evolution["points"][2]]
    evolution["missing_months"] = ["2017-02"]

    spec = evolution_chart_v1(evolution)
    assert spec is not None
    assert [item["key"] for item in spec["data"]["x"]] == ["2017-01", "2017-03"]
    assert spec["data"]["series"][0]["values"] == [100.0, 140.0]
    assert all(item["key"] != "2017-02" for item in spec["data"]["x"])


def test_evolution_builder_refuses_empty_or_malformed_points() -> None:
    empty = evolution_input()
    empty["points"] = []
    assert evolution_chart_v1(empty) is None

    no_points = evolution_input()
    del no_points["points"]
    assert evolution_chart_v1(no_points) is None

    for mutation in (
        {"month": "2017-01-01"},
        {"label": "   "},
        {"revenue": float("nan")},
        {"revenue": True},
        {"revenue": "100"},
    ):
        evolution = evolution_input()
        evolution["points"][0].update(mutation)
        assert evolution_chart_v1(evolution) is None


def test_adapter_validates_invalid_input() -> None:
    invalid = comparison_chart_v1(comparison_input())
    assert invalid is not None
    invalid["extra"] = True
    with pytest.raises(ChartSpecError, match="Champs non autorisés"):
        to_public_chart(invalid)


def test_accessible_summary_is_deterministic_and_derived_from_data() -> None:
    first = comparison_chart_v1(comparison_input())
    changed_input = comparison_input()
    changed_input["current"]["comparable_revenue"] = 175.5
    second = comparison_chart_v1(changed_input)
    assert first is not None and second is not None
    assert "150,00 BRL" in first["accessibility"]["summary"]
    assert "175,50 BRL" in second["accessibility"]["summary"]

    contribution = contribution_chart_v1(decomposition_input())
    assert contribution is not None
    assert "5 segments affichés" in contribution["accessibility"]["summary"]
    assert "seau inconnu inclus" in contribution["accessibility"]["summary"]


def test_validator_does_not_mutate_input_spec() -> None:
    spec = line_spec()
    original = copy.deepcopy(spec)
    validate_chart_v1(spec)
    assert spec == original
