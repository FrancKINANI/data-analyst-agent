"""FR-01 : décalage temporel déterministe, sans modèle.

Les cas couvrent le trimestre précédent, l'année, le mois, « même période l'an
dernier », l'ambiguïté et la couverture. Aucun test n'appelle le réseau.
"""

from __future__ import annotations

from datetime import date

import pytest

from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome
from agent.packs.olist import schema
from agent.packs.olist.workflows.temporal import (
    TemporalFollowupStep,
    detect_shift,
    resolve_shift,
    shift_date,
)


# ---------------------------------------------------------------------------
# Reconnaissance de l'expression
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("question", "months"),
    [
        ("What about the previous quarter?", -3),
        ("Et le trimestre précédent ?", -3),
        ("et le trimestre suivant", 3),
        ("le mois dernier ?", -1),
        ("next month", 1),
        ("l'année précédente", -12),
        ("same period last year", -12),
        ("même période l'an dernier", -12),
        ("year over year", -12),
    ],
)
def test_relative_expressions_are_recognised(question: str, months: int) -> None:
    detected = detect_shift(question)
    assert detected is not None
    assert detected[0] == months


def test_plain_question_is_not_relative() -> None:
    assert detect_shift("compare le revenu du T1 2017 et du T1 2018") is None


def test_bare_period_reference_is_ambiguous() -> None:
    detected = detect_shift("et la période précédente ?")
    assert detected is not None
    assert detected[0] == 0


# ---------------------------------------------------------------------------
# Arithmétique
# ---------------------------------------------------------------------------


def test_month_end_is_clamped() -> None:
    assert shift_date(date(2017, 3, 31), -1) == date(2017, 2, 28)
    assert shift_date(date(2016, 3, 31), -1) == date(2016, 2, 29)
    assert shift_date(date(2017, 12, 31), 3) == date(2018, 3, 31)


def test_previous_quarter_shifts_both_periods() -> None:
    resolution = resolve_shift(
        "What about the previous quarter?",
        ["2017-04-01", "2017-06-30"],
        ["2018-04-01", "2018-06-30"],
    )

    assert resolution is not None and resolution.resolved
    assert resolution.base == ("2017-01-01", "2017-03-31")
    assert resolution.current == ("2018-01-01", "2018-03-31")


def test_previous_year_preserves_duration_and_both_sides() -> None:
    resolution = resolve_shift(
        "et l'année précédente ?",
        ["2017-10-01", "2017-12-31"],
        ["2018-01-01", "2018-03-31"],
    )

    assert resolution is not None and resolution.resolved
    assert resolution.base == ("2016-10-01", "2016-12-31")
    assert resolution.current == ("2017-01-01", "2017-03-31")


def test_out_of_coverage_is_refused_not_clamped() -> None:
    resolution = resolve_shift(
        "le trimestre précédent",
        ["2016-10-01", "2016-12-31"],
        ["2017-10-01", "2017-12-31"],
    )

    assert resolution is not None
    assert resolution.status == "out_of_coverage"
    assert schema.COVERAGE_START.isoformat() in resolution.message


def test_missing_previous_periods_is_ambiguous() -> None:
    resolution = resolve_shift("et le mois précédent ?", None, None)

    assert resolution is not None
    assert resolution.status == "ambiguous"


# ---------------------------------------------------------------------------
# Étape d'orchestration
# ---------------------------------------------------------------------------

HISTORY_COMPARISON = [
    {
        "index": 1,
        "question": "compare le revenu du T2 2017 et du T2 2018",
        "periods": {
            "base": ["2017-04-01", "2017-06-30"],
            "current": ["2018-04-01", "2018-06-30"],
            "status_filter": None,
        },
        "result": {"capability": "revenue_comparison"},
    }
]

HISTORY_DRIVERS = [
    {
        "index": 1,
        "question": "décompose la variation par catégorie",
        "periods": {
            "base": ["2017-04-01", "2017-06-30"],
            "current": ["2018-04-01", "2018-06-30"],
            "status_filter": "delivered",
            "dimension": "category",
            "top": 8,
        },
        "result": {"capability": "revenue_drivers", "dimension": "category"},
    }
]


def test_step_resolves_a_comparison_without_a_model() -> None:
    state = RunState(
        question="What about the previous quarter?", data={"history": HISTORY_COMPARISON}
    )

    outcome = TemporalFollowupStep().run(state)

    assert outcome.outcome is Outcome.CONTINUE
    assert state.data["periods"]["base"] == ["2017-01-01", "2017-03-31"]
    assert state.data["periods"]["current"] == ["2018-01-01", "2018-03-31"]
    assert state.data["next"] == "revenue_comparison"
    assert state.data["interpretation"]["deterministic"] is True
    # N4 : un suivi déterministe doit aussi laisser sa capacité dans la trace.
    assert state.data["capability"]["name"] == "revenue_comparison"


def test_step_preserves_dimension_filters_and_top() -> None:
    state = RunState(
        question="et le trimestre précédent ?", data={"history": HISTORY_DRIVERS}
    )

    outcome = TemporalFollowupStep().run(state)

    assert outcome.outcome is Outcome.CONTINUE
    assert state.data["periods"]["dimension"] == "category"
    assert state.data["periods"]["status_filter"] == "delivered"
    assert state.data["top"] == 8
    assert state.data["next"] == "revenue_drivers"


def test_step_shifts_a_single_period_order_count() -> None:
    history = [
        {
            "index": 1,
            "question": "combien de commandes en T2 2017 ?",
            "periods": {"order_count": {"start": "2017-04-01", "end": "2017-06-30"}},
            "result": {"capability": "order_count"},
        }
    ]
    state = RunState(question="et le trimestre précédent ?", data={"history": history})

    outcome = TemporalFollowupStep().run(state)

    assert outcome.outcome is Outcome.CONTINUE
    assert state.data["order_count_request"]["start"] == "2017-01-01"
    assert state.data["order_count_request"]["end"] == "2017-03-31"
    assert state.data["next"] == "order_count"


def test_step_falls_back_to_llm_rewrite_for_a_non_relative_question() -> None:
    state = RunState(
        question="et par État ?", data={"history": HISTORY_COMPARISON}
    )

    outcome = TemporalFollowupStep().run(state)

    assert outcome.outcome is Outcome.CONTINUE
    assert state.data["next"] == "resolve_followup"
    assert "periods" not in state.data


def test_step_asks_when_the_reference_is_ambiguous() -> None:
    state = RunState(
        question="et la période précédente ?", data={"history": HISTORY_COMPARISON}
    )

    outcome = TemporalFollowupStep().run(state)

    assert outcome.outcome is Outcome.NEEDS_INPUT
    assert "mois, le trimestre ou l'année" in (outcome.message or "")


def test_step_asks_when_the_shift_leaves_coverage() -> None:
    history = [
        {
            "index": 1,
            "question": "comparaison",
            "periods": {
                "base": ["2016-10-01", "2016-12-31"],
                "current": ["2017-10-01", "2017-12-31"],
            },
            "result": {"capability": "revenue_comparison"},
        }
    ]
    state = RunState(question="l'année précédente", data={"history": history})

    outcome = TemporalFollowupStep().run(state)

    assert outcome.outcome is Outcome.NEEDS_INPUT
    assert "hors de la couverture" in (outcome.message or "")
