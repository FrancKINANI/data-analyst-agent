"""Parcours d'évolution mensuelle du revenu (ADR-019, incrément 4).

La série vient exclusivement de `get_monthly_revenue` : aucune nouvelle formule,
aucun mois fabriqué. Les tests remplacent l'outil par des lignes contrôlées.
"""

from __future__ import annotations

from datetime import date

import pytest

from agent.core.types import ToolInputError, ToolResult
from agent.packs.olist.workflows import revenue_evolution as workflow
from agent.packs.olist.workflows.revenue_evolution import (
    RevenueEvolutionStep,
    monthly_revenue_evolution,
)


def month_row(
    month: str,
    revenue: float,
    *,
    orders: int = 1,
    freight: float = 0.0,
) -> dict:
    return {
        "mois": month,
        "revenu_produits": revenue,
        "fret": freight,
        "commandes": orders,
    }


def fake_monthly(rows, *, trace_overrides=None, warnings=()):
    trace = {
        "tool": "get_monthly_revenue",
        "row_count": len(rows),
        "execution_time_ms": 12,
        "truncated": False,
        "sql_generated": "SELECT 1",
    }
    if trace_overrides:
        trace.update(trace_overrides)
    return ToolResult(
        tool="get_monthly_revenue",
        rows=list(rows),
        trace=trace,
        warnings=tuple(warnings),
    )


def test_monthly_evolution_uses_existing_series_in_chronological_order(monkeypatch) -> None:
    captured = {}

    def monthly(start_date, end_date, status_filter=None, **kwargs):
        captured["args"] = (start_date, end_date, status_filter, kwargs)
        return fake_monthly(
            [
                month_row("2017-03-01", 140.0, orders=3, freight=7.0),
                month_row(date(2017, 1, 1), 100.0, orders=1, freight=5.0),
                month_row("2017-02-01", 120.0, orders=2, freight=6.0),
            ]
        )

    monkeypatch.setattr(workflow, "get_monthly_revenue", monthly)

    result = monthly_revenue_evolution(
        "2017-01-01", "2017-03-31", status_filter="delivered", dsn="dsn"
    )

    assert captured["args"][:3] == (date(2017, 1, 1), date(2017, 3, 31), "delivered")
    assert captured["args"][3] == {"dsn": "dsn"}
    assert [point["month"] for point in result.points] == [
        "2017-01",
        "2017-02",
        "2017-03",
    ]
    assert [point["label"] for point in result.points] == [
        "janv. 2017",
        "févr. 2017",
        "mars 2017",
    ]
    assert [point["revenue"] for point in result.points] == [100.0, 120.0, 140.0]
    assert [point["freight"] for point in result.points] == [5.0, 6.0, 7.0]
    assert [point["orders"] for point in result.points] == [1, 2, 3]
    assert result.partial_months == ()
    assert result.missing_months == ()
    assert result.completeness() == {
        "complete": True,
        "partial_periods": [],
        "missing_periods": [],
        "truncated": False,
    }

    payload = result.to_dict()
    assert payload["metric"] == "revenue"
    assert payload["metric_version"] >= 1
    assert payload["definition"]
    assert payload["period"] == {"start": "2017-01-01", "end": "2017-03-31"}
    assert payload["completeness"]["complete"] is True
    assert payload["traces"] == [
        {
            "tool": "get_monthly_revenue",
            "row_count": 3,
            "execution_time_ms": 12,
            "truncated": False,
            "sql_generated": "SELECT 1",
        }
    ]
    assert "Revenu mensuel du 2017-01-01 au 2017-03-31" in result.answer
    assert "3 mois présents" in result.answer
    assert "- janv. 2017 : 100,00 BRL (1 commande)" in result.answer
    assert "Définition de référence" in result.answer
    assert "seul le statut 'delivered' est retenu" in result.answer
    assert "Limites :" in result.answer


def test_missing_month_is_reported_and_never_fabricated(monkeypatch) -> None:
    monkeypatch.setattr(
        workflow,
        "get_monthly_revenue",
        lambda *args, **kwargs: fake_monthly(
            [
                month_row("2017-01-01", 100.0),
                month_row("2017-03-01", 120.0),
                month_row("2017-04-01", 140.0),
            ]
        ),
    )

    result = monthly_revenue_evolution("2017-01-01", "2017-04-30")

    assert [point["month"] for point in result.points] == [
        "2017-01",
        "2017-03",
        "2017-04",
    ]
    assert result.missing_months == ("2017-02",)
    assert result.partial_months == ()
    assert result.completeness() == {
        "complete": False,
        "partial_periods": [],
        "missing_periods": ["2017-02"],
        "truncated": False,
    }
    assert any("Mois sans aucune ligne" in warning for warning in result.warnings)
    assert "2017-02" in result.answer
    assert "ni fabriqués ni complétés à zéro" in result.answer


def test_partial_boundary_months_are_declared_and_visible(monkeypatch) -> None:
    monkeypatch.setattr(
        workflow,
        "get_monthly_revenue",
        lambda *args, **kwargs: fake_monthly(
            [
                month_row("2017-01-01", 100.0),
                month_row("2017-02-01", 120.0),
                month_row("2017-03-01", 140.0),
            ],
            warnings=(
                "La période commence ou se termine en cours de mois : les mois "
                "partiels ne sont pas comparables à des mois complets.",
            ),
        ),
    )

    result = monthly_revenue_evolution("2017-01-15", "2017-03-15")

    assert [point["month"] for point in result.points] == [
        "2017-01",
        "2017-02",
        "2017-03",
    ]
    assert result.partial_months == ("2017-01", "2017-03")
    assert result.missing_months == ()
    assert result.completeness() == {
        "complete": False,
        "partial_periods": ["2017-01", "2017-03"],
        "missing_periods": [],
        "truncated": False,
    }
    assert any("Mois partiels aux bornes" in warning for warning in result.warnings)
    assert "Mois partiels (bornes de période en cours de mois)" in result.answer
    assert "2017-03" in result.answer


def test_truncated_tool_trace_marks_completeness_as_truncated(monkeypatch) -> None:
    monkeypatch.setattr(
        workflow,
        "get_monthly_revenue",
        lambda *args, **kwargs: fake_monthly(
            [month_row("2017-01-01", 100.0), month_row("2017-02-01", 120.0)],
            trace_overrides={"truncated": True},
            warnings=("Résultat tronqué à 2 lignes.",),
        ),
    )

    result = monthly_revenue_evolution("2017-01-01", "2017-02-28")

    assert result.truncated is True
    assert result.completeness() == {
        "complete": False,
        "partial_periods": [],
        "missing_periods": [],
        "truncated": True,
    }
    assert "Résultat tronqué à 2 lignes." in result.warnings


def test_empty_series_reports_missing_months_without_inventing_points(monkeypatch) -> None:
    monkeypatch.setattr(
        workflow,
        "get_monthly_revenue",
        lambda *args, **kwargs: fake_monthly([]),
    )

    result = monthly_revenue_evolution("2017-01-01", "2017-03-31")

    assert result.points == ()
    assert result.missing_months == ("2017-01", "2017-02", "2017-03")
    assert result.completeness()["complete"] is False
    assert "Aucune ligne mensuelle sur la période." in result.answer


def test_duplicate_or_invalid_month_from_the_tool_is_refused(monkeypatch) -> None:
    monkeypatch.setattr(
        workflow,
        "get_monthly_revenue",
        lambda *args, **kwargs: fake_monthly(
            [month_row("2017-01-01", 100.0), month_row("2017-01-01", 120.0)]
        ),
    )
    with pytest.raises(ToolInputError, match="dupliqué"):
        monthly_revenue_evolution("2017-01-01", "2017-02-28")

    monkeypatch.setattr(
        workflow,
        "get_monthly_revenue",
        lambda *args, **kwargs: fake_monthly([month_row("pas-une-date", 100.0)]),
    )
    with pytest.raises(ToolInputError, match="Mois invalide"):
        monthly_revenue_evolution("2017-01-01", "2017-02-28")


def test_step_stores_the_evolution_and_fails_explicitly(monkeypatch) -> None:
    monkeypatch.setattr(
        workflow,
        "get_monthly_revenue",
        lambda *args, **kwargs: fake_monthly(
            [month_row("2017-01-01", 100.0), month_row("2017-02-01", 120.0)]
        ),
    )
    from agent.core.orchestration.state import RunState

    state = RunState(
        question="évolution du revenu",
        data={
            "evolution_request": {
                "start": "2017-01-01",
                "end": "2017-02-28",
                "status_filter": None,
            }
        },
    )
    outcome = RevenueEvolutionStep().run(state)

    assert outcome.outcome.value == "continue"
    assert state.data["evolution"]["completeness"]["complete"] is True
    assert state.data["answer"] == state.data["evolution"]["answer"]
    assert state.data["next"] is None
    assert outcome.attributes["points"] == 2
    assert outcome.attributes["complete"] is True

    missing_request = RevenueEvolutionStep().run(RunState(question="sans période"))
    assert missing_request.outcome.value == "failed"
    assert "evolution_request" in (missing_request.message or "")

    def failing(*args, **kwargs):
        raise ToolInputError("Période hors couverture.")

    monkeypatch.setattr(workflow, "get_monthly_revenue", failing)
    failed = RevenueEvolutionStep().run(
        RunState(
            question="évolution",
            data={
                "evolution_request": {
                    "start": "2019-01-01",
                    "end": "2019-02-28",
                    "status_filter": None,
                }
            },
        )
    )
    assert failed.outcome.value == "failed"
    assert "hors couverture" in (failed.message or "")
