"""Preuve structurée de complétude (ADR-019, §3.2).

La preuve est construite par chaque workflow à partir des mêmes données que sa
réponse. Ces tests vérifient la normalisation du descripteur et son exposition
par les trois workflows graphables.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from agent.core.completeness import (
    PROOF_FIELDS,
    build_completeness,
    traces_truncated,
)
from agent.core.types import ToolResult


def test_build_completeness_preserves_period_precision_and_flags() -> None:
    assert PROOF_FIELDS == (
        "complete",
        "partial_periods",
        "missing_periods",
        "truncated",
    )
    assert build_completeness() == {
        "complete": True,
        "partial_periods": [],
        "missing_periods": [],
        "truncated": False,
    }

    proof = build_completeness(
        partial_periods=["2017-03-01", "2017-01", "2017-03-01"],
        missing_periods=["2017-02-01", "2017-04"],
        truncated=True,
    )
    assert proof == {
        "complete": False,
        "partial_periods": ["2017-01", "2017-03-01"],
        "missing_periods": ["2017-02-01", "2017-04"],
        "truncated": True,
    }


def test_distinct_daily_periods_are_never_merged() -> None:
    proof = build_completeness(
        partial_periods=["2026-01-10", "2026-01-11"],
        missing_periods=["2026-01-12", "2026-01-13"],
    )
    assert proof["partial_periods"] == ["2026-01-10", "2026-01-11"]
    assert proof["missing_periods"] == ["2026-01-12", "2026-01-13"]
    assert proof["complete"] is False


def test_build_completeness_rejects_non_boolean_flags() -> None:
    for bad in ("false", "True", 1, 0, None, []):
        with pytest.raises(TypeError):
            build_completeness(totals_consistent=bad)
        with pytest.raises(TypeError):
            build_completeness(truncated=bad)
    # Une chaîne "false" ne peut plus déclarer un résultat complet.
    assert build_completeness(totals_consistent=True)["complete"] is True


def test_build_completeness_rejects_invalid_periods() -> None:
    invalid = [
        "",
        "2017-13",
        "2017-00",
        "0000-01",
        "2017-02-30",
        "2017-1",
        "2017-01-1",
        "2017-01-01T00:00:00",
        "not-a-date",
        20170101,
        None,
    ]
    for value in invalid:
        with pytest.raises((TypeError, ValueError)):
            build_completeness(partial_periods=[value])
        with pytest.raises((TypeError, ValueError)):
            build_completeness(missing_periods=[value])


def test_build_completeness_rejects_bare_period_string() -> None:
    with pytest.raises(TypeError):
        build_completeness(partial_periods="2017-01")


def test_build_completeness_treats_unreconciled_totals_as_incomplete() -> None:
    proof = build_completeness(totals_consistent=False)
    assert proof["complete"] is False
    assert proof["partial_periods"] == []
    assert proof["missing_periods"] == []
    assert proof["truncated"] is False


def test_traces_truncated_is_true_when_any_trace_is_truncated() -> None:
    assert traces_truncated([]) is False
    assert traces_truncated([{"truncated": False}, {}]) is False
    assert traces_truncated([{"truncated": False}, {"truncated": True}]) is True


def test_traces_truncated_rejects_non_boolean_values() -> None:
    for bad in ("false", "true", 1, 0, None):
        with pytest.raises(TypeError):
            traces_truncated([{"truncated": bad}])
    with pytest.raises(TypeError):
        traces_truncated(["not-a-trace"])


def test_revenue_comparison_workflow_exposes_its_completeness(monkeypatch) -> None:
    from datetime import date

    from agent.packs.olist.workflows import revenue_change as workflow

    def month(month_key: str, revenue: float) -> dict:
        return {
            "mois": month_key,
            "revenu_produits": revenue,
            "fret": 0.0,
            "commandes": 1,
        }

    def fake_monthly(start, end, status_filter=None, **kwargs):
        if isinstance(start, str):
            start = date.fromisoformat(start)
        year = start.year
        rows = [
            month(f"{year}-01-01", 100.0),
            month(f"{year}-02-01", 100.0),
            month(f"{year}-03-01", 100.0),
        ]
        return ToolResult(
            tool="get_monthly_revenue",
            rows=rows,
            trace={"tool": "get_monthly_revenue", "truncated": False},
        )

    monkeypatch.setattr(workflow, "get_monthly_revenue", fake_monthly)

    complete = workflow.compare_revenue_periods(
        "2017-01-01", "2017-03-31", "2018-01-01", "2018-03-31"
    ).to_dict()
    assert complete["completeness"] == {
        "complete": True,
        "partial_periods": [],
        "missing_periods": [],
        "truncated": False,
    }
    assert complete["base"]["missing_months"] == []
    assert complete["current"]["missing_months"] == []

    partial = workflow.compare_revenue_periods(
        "2017-01-15", "2017-03-31", "2018-03-15", "2018-03-31"
    ).to_dict()
    assert partial["completeness"]["complete"] is False
    assert partial["completeness"]["partial_periods"] == ["2017-01", "2018-03"]
    assert partial["completeness"]["missing_periods"] == []
    assert partial["completeness"]["truncated"] is False


def test_revenue_drivers_workflow_completeness_keeps_reconciliation(monkeypatch) -> None:
    from datetime import date

    from agent.packs.olist.analysis.period_comparison import compare, summarise
    from agent.packs.olist.analysis.variation_qualification import qualify_variation
    from agent.packs.olist.workflows import revenue_drivers as workflow

    def month(key: str, revenue: float) -> dict:
        return {
            "mois": key,
            "revenu_produits": revenue,
            "fret": 0.0,
            "commandes": 1,
        }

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
            traces=({"truncated": False}, {"truncated": False}),
        )

    def fake_distribution(dimension, start, end, status_filter=None, **kwargs):
        assert isinstance(start, date)
        rows = (
            [{"segment": "A", "revenu_produits": 300.0}]
            if start.year == 2017
            else [
                {"segment": "A", "revenu_produits": 400.0},
                {"segment": "B", "revenu_produits": 50.0},
            ]
        )
        return ToolResult(
            tool="get_dimension_distribution",
            rows=rows,
            trace={"truncated": False},
        )

    monkeypatch.setattr(workflow, "compare_revenue_periods", fake_compare)
    monkeypatch.setattr(workflow, "get_dimension_distribution", fake_distribution)

    result = workflow.compare_revenue_drivers(
        "2017-01-01", "2017-03-31", "2018-01-01", "2018-03-31"
    ).to_dict()
    assert result["reconciled"] is True
    assert result["completeness"] == {
        "complete": True,
        "partial_periods": [],
        "missing_periods": [],
        "truncated": False,
    }
