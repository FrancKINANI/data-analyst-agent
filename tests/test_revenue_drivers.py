"""Décomposition US2 : fusion, tri, réconciliation au centime, pas de causalité."""

from __future__ import annotations

from datetime import date

import pytest

from agent.core.types import ToolResult
from agent.packs.olist.analysis.revenue_drivers import build_decomposition
from agent.packs.olist.workflows import revenue_drivers as workflow
from agent.packs.olist.workflows.revenue_drivers import _comparable_window


def row(segment: str, revenue: float) -> dict:
    return {"segment": segment, "revenu_produits": revenue}


def decomposition(base_rows, current_rows, base_total=None, current_total=None, top=12):
    base_total = sum(item["revenu_produits"] for item in base_rows) if base_total is None else base_total
    current_total = (
        sum(item["revenu_produits"] for item in current_rows)
        if current_total is None
        else current_total
    )
    return build_decomposition(
        dimension="category",
        dimension_version=1,
        base_rows=base_rows,
        current_rows=current_rows,
        base_total=base_total,
        current_total=current_total,
        unknown_bucket="catégorie inconnue",
        top=top,
    )


def test_segments_are_merged_across_periods() -> None:
    result = decomposition(
        [row("A", 100.0), row("B", 50.0)],
        [row("A", 250.0), row("C", 100.0)],
    )

    by_label = {segment.label: segment for segment in result.segments}
    assert by_label["A"].base == 100.0
    assert by_label["A"].current == 250.0
    assert by_label["A"].change == 150.0
    assert by_label["B"].current == 0.0
    assert by_label["C"].base == 0.0
    assert result.reconciled is True


def test_segments_are_sorted_by_absolute_contribution() -> None:
    result = decomposition(
        [row("petit", 10.0), row("gros", 100.0)],
        [row("petit", 20.0), row("gros", 10.0)],
    )

    assert [segment.label for segment in result.segments] == ["gros", "petit"]


def test_top_n_aggregates_the_rest_without_losing_the_total() -> None:
    base = [row(f"S{index}", 100.0) for index in range(5)]
    current = [row(f"S{index}", 100.0 + index * 10) for index in range(5)]

    result = decomposition(base, current, top=2)

    assert len(result.segments) == 2
    assert result.others is not None
    assert result.others.aggregated is True
    assert result.others.base == 300.0
    assert result.reconciled is True


def test_unknown_bucket_is_kept_even_outside_the_top_n() -> None:
    base = [row("A", 100.0), row("B", 200.0), row("catégorie inconnue", 10.0)]
    current = [row("A", 200.0), row("B", 400.0), row("catégorie inconnue", 20.0)]

    result = decomposition(base, current, top=1)

    assert any(segment.unknown for segment in result.segments)
    assert result.reconciled is True


def test_unknown_bucket_is_kept_and_flagged() -> None:
    result = decomposition(
        [row("catégorie inconnue", 40.0), row("A", 60.0)],
        [row("catégorie inconnue", 80.0), row("A", 60.0)],
    )

    unknown = [segment for segment in result.segments if segment.unknown]
    assert unknown and unknown[0].label == "catégorie inconnue"
    assert any("conservé" in warning for warning in result.warnings)


def test_unreconciled_total_is_reported_not_repaired() -> None:
    result = decomposition(
        [row("A", 100.0)],
        [row("A", 150.0)],
        base_total=100.0,
        current_total=200.0,
    )

    assert result.reconciled is False
    assert any("non réconciliée" in warning for warning in result.warnings)
    assert any("écart -50.00 BRL" in warning for warning in result.warnings)


def test_zero_change_has_no_contribution_share() -> None:
    result = decomposition([row("A", 100.0)], [row("A", 100.0)])

    assert result.change == 0.0
    assert result.segments[0].change_share is None


# ---------------------------------------------------------------------------
# Fenêtre comparable
# ---------------------------------------------------------------------------


def test_complete_months_are_kept_as_is() -> None:
    assert _comparable_window(date(2017, 1, 1), date(2017, 3, 31)) == (
        date(2017, 1, 1),
        date(2017, 3, 31),
    )


def test_partial_start_moves_to_the_next_month() -> None:
    assert _comparable_window(date(2017, 1, 15), date(2017, 3, 31)) == (
        date(2017, 2, 1),
        date(2017, 3, 31),
    )


def test_partial_end_moves_to_the_previous_month_end() -> None:
    assert _comparable_window(date(2017, 1, 1), date(2017, 3, 15)) == (
        date(2017, 1, 1),
        date(2017, 2, 28),
    )


def test_period_without_a_complete_month_is_refused() -> None:
    with pytest.raises(Exception, match="aucun mois complet"):
        _comparable_window(date(2017, 1, 15), date(2017, 1, 20))


# ---------------------------------------------------------------------------
# Parcours complet, sans base
# ---------------------------------------------------------------------------


def _full_dataset(dsn: str) -> bool:
    import psycopg

    with psycopg.connect(dsn) as connection:
        rows = connection.execute("SELECT count(*) FROM olist.orders").fetchone()
    return int(rows[0]) >= 50_000


@pytest.mark.db
def test_real_category_decomposition_reconciles_and_shows_unknown(olist_dsn: str) -> None:
    from agent.packs.olist.tools import get_monthly_revenue

    result = workflow.compare_revenue_drivers(
        "2017-01-01",
        "2017-03-31",
        "2018-01-01",
        "2018-03-31",
        dimension="category",
        top=50,
        dsn=olist_dsn,
    )
    decomposition = result.decomposition

    # La référence est le KPI mensuel, pas la décomposition elle-même.
    base = get_monthly_revenue("2017-01-01", "2017-03-31", dsn=olist_dsn)
    current = get_monthly_revenue("2018-01-01", "2018-03-31", dsn=olist_dsn)
    assert decomposition.reconciled is True
    assert decomposition.base_total == pytest.approx(
        sum(row["revenu_produits"] for row in base.rows), abs=0.01
    )
    assert decomposition.current_total == pytest.approx(
        sum(row["revenu_produits"] for row in current.rows), abs=0.01
    )

    # Le seau inconnu n'existe que sur le jeu Olist complet : la CI utilise six
    # commandes toutes catégorisées.
    if _full_dataset(olist_dsn):
        assert any(segment.unknown for segment in decomposition.segments)

    total = sum(segment.current for segment in decomposition.segments) + (
        decomposition.others.current if decomposition.others else 0.0
    )
    assert abs(total - decomposition.current_total) <= 0.01
    assert "aucune causalité" in result.answer


@pytest.mark.db
def test_real_state_decomposition_reconciles(olist_dsn: str) -> None:
    result = workflow.compare_revenue_drivers(
        "2017-01-01",
        "2017-03-31",
        "2018-01-01",
        "2018-03-31",
        dimension="customer_state",
        dsn=olist_dsn,
    )

    assert result.decomposition.reconciled is True
    assert any(segment.label == "SP" for segment in result.decomposition.segments)


@pytest.mark.db
def test_api_honours_the_requested_top(api, monkeypatch, olist_dsn: str) -> None:
    """`top` du corps HTTP doit atteindre la décomposition, pas rester à 12.

    `top=1` est le cas qui distingue la correction quel que soit le jeu : la CI
    charge une base réduite où toutes les valeurs donnent une seule catégorie.
    """
    monkeypatch.setenv("DATABASE_URL", olist_dsn)
    body = {
        "base_start": "2017-01-01",
        "base_end": "2017-03-31",
        "current_start": "2018-01-01",
        "current_end": "2018-03-31",
        "dimension": "category",
    }

    small = api.post("/api/revenue/drivers", json={**body, "top": 1})
    large = api.post("/api/revenue/drivers", json={**body, "top": 50})

    assert small.status_code == 200, small.text
    assert large.status_code == 200, large.text
    assert len(small.json()["segments"]) == 1
    assert 1 <= len(large.json()["segments"]) <= 50
    assert small.json()["reconciled"] is True


def test_workflow_reconciles_and_states_no_causality(monkeypatch) -> None:
    from agent.packs.olist.analysis.period_comparison import summarise

    def month(key: str, revenue: float) -> dict:
        return {
            "mois": key,
            "revenu_produits": revenue,
            "fret": 0.0,
            "commandes": 1,
        }

    from types import SimpleNamespace

    from agent.packs.olist.analysis.period_comparison import compare
    from agent.packs.olist.analysis.variation_qualification import qualify_variation

    def fake_compare(*args, **kwargs):
        base = summarise(
            "base",
            date(2017, 1, 1),
            date(2017, 3, 31),
            [month("2017-01-01", 100.0), month("2017-02-01", 100.0), month("2017-03-01", 100.0)],
        )
        current = summarise(
            "current",
            date(2018, 1, 1),
            date(2018, 3, 31),
            [month("2018-01-01", 150.0), month("2018-02-01", 150.0), month("2018-03-01", 150.0)],
        )
        comparison = compare(base, current)
        return SimpleNamespace(
            base=base,
            current=current,
            comparison=comparison,
            qualification=qualify_variation(
                metric="revenue",
                base_value=base.comparable_revenue,
                current_value=current.comparable_revenue,
                relative_percent=comparison.relative_change,
            ),
            warnings=(),
            traces=({}, {}),
        )

    def fake_distribution(dimension, start, end, status_filter=None, **kwargs):
        rows = (
            [row("A", 300.0), row("B", 0.0)]
            if start.year == 2017
            else [row("A", 400.0), row("B", 50.0)]
        )
        return ToolResult(tool="get_dimension_distribution", rows=rows, trace={})

    monkeypatch.setattr(workflow, "compare_revenue_periods", fake_compare)
    monkeypatch.setattr(workflow, "get_dimension_distribution", fake_distribution)

    result = workflow.compare_revenue_drivers(
        "2017-01-01", "2017-03-31", "2018-01-01", "2018-03-31"
    )

    assert result.decomposition.reconciled is True
    assert "aucune causalité" in result.answer
    assert "Réconciliation" in result.answer
    assert result.to_dict()["dimension_version"] == 1


@pytest.mark.parametrize(
    ("data", "expected_top"),
    [
        ({"visualization_objective": "composition"}, 7),
        ({"visualization_objective": "composition", "top": 12}, 7),
        ({"visualization_objective": "composition", "top": 5}, 5),
        ({"visualization_objective": "segment_comparison", "top": 12}, 12),
        ({}, 12),
    ],
)
def test_workflow_bounds_top_for_composition(
    monkeypatch, data: dict, expected_top: int
) -> None:
    from types import SimpleNamespace

    from agent.core.orchestration.state import RunState
    from agent.packs.olist.workflows.revenue_drivers import RevenueDriversStep

    seen: list[int] = []

    def fake_compare(*args, **kwargs):
        seen.append(kwargs["top"])
        decomposition = SimpleNamespace(
            dimension="category",
            dimension_version=1,
            reconciled=True,
            segments=[object()],
        )
        return SimpleNamespace(
            decomposition=decomposition,
            answer="décomposition factice",
            to_dict=lambda: {"dimension": "category"},
        )

    monkeypatch.setattr(workflow, "compare_revenue_drivers", fake_compare)
    state = RunState(
        question="composition par catégorie",
        data={
            "periods": {
                "base": ["2017-01-01", "2017-03-31"],
                "current": ["2018-01-01", "2018-03-31"],
                "status_filter": None,
            },
            "dimension": "category",
            **data,
        },
    )

    outcome = RevenueDriversStep().run(state)

    assert outcome.message is None
    assert state.data["answer"] == "décomposition factice"
    assert seen == [expected_top]
