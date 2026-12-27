"""Réécriture des questions de suivi (ADR-013, brique 2).

Le modèle ne produit qu'un texte ; les paramètres restent extraits et validés
ensuite. Si la réécriture échoue ou reste vide, l'étape décline : aucune
clarification n'est inventée, et surtout aucune période n'est devinée.
"""

from __future__ import annotations

import pytest

from agent.core.llm.base import LLMError
from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome
from agent.packs.olist.workflows.interpret_question import QuestionInterpreterStep
from agent.packs.olist.workflows.resolve_followup import (
    SYSTEM_PROMPT,
    FollowupResolutionStep,
    build_prompt,
)

HISTORY = [
    {
        "index": 1,
        "question": "compare le revenu du T1 2017 avec le T1 2018",
        "rewritten_question": None,
        "periods": {
            "base": ["2017-01-01", "2017-03-31"],
            "current": ["2018-01-01", "2018-03-31"],
            "status_filter": None,
        },
        "result": {"change": {"relative_percent": 276.93}},
        "run_id": "run-1",
    }
]

VALID_PERIODS = {
    "clarification_required": False,
    "base_start": "2017-01-01",
    "base_end": "2017-03-31",
    "current_start": "2017-04-01",
    "current_end": "2017-06-30",
    "status_filter": None,
    "reasoning": "deux trimestres",
}


def state(question: str, history=None) -> RunState:
    return RunState(question=question, data={"history": history if history is not None else HISTORY})


def test_prompt_carries_recent_periods_and_summary() -> None:
    prompt = build_prompt(state("et le trimestre précédent ?"), summary="L'utilisateur compare des revenus.")

    assert "2018-01-01" in prompt
    assert "2018-03-31" in prompt
    assert "trimestre précédent" in prompt
    assert "L'utilisateur compare des revenus." in prompt


def test_valid_rewrite_is_written_for_the_interpreter(make_llm) -> None:
    llm = make_llm(payload={"standalone_question": "compare le revenu du T4 2017 avec le T1 2018"})
    outcome = FollowupResolutionStep(llm=llm).run(state("et le trimestre précédent ?"))

    assert outcome.outcome is Outcome.CONTINUE
    assert outcome.state.data["rewritten_question"] == (
        "compare le revenu du T4 2017 avec le T1 2018"
    )
    assert outcome.state.data["next"] == "interpret_question"
    assert outcome.state.question == "et le trimestre précédent ?"


def test_empty_history_skips_the_model_entirely(make_llm) -> None:
    llm = make_llm(payload={"standalone_question": "ne devrait pas être appelé"})
    outcome = FollowupResolutionStep(llm=llm).run(state("compare T1 et T2", history=[]))

    assert outcome.outcome is Outcome.CONTINUE
    assert outcome.state.data["next"] == "interpret_question"
    assert "rewritten_question" not in outcome.state.data
    assert llm.calls == []


def test_null_rewrite_declines_instead_of_guessing(make_llm) -> None:
    llm = make_llm(payload={"standalone_question": None})
    outcome = FollowupResolutionStep(llm=llm).run(state("et pour SP ?"))

    assert outcome.outcome is Outcome.CONTINUE
    assert outcome.state.data["followup_declined"] is True
    assert "rewritten_question" not in outcome.state.data


def test_blank_rewrite_is_declined(make_llm) -> None:
    llm = make_llm(payload={"standalone_question": "   "})
    outcome = FollowupResolutionStep(llm=llm).run(state("et alors ?"))

    assert outcome.state.data["followup_declined"] is True


def test_transport_error_declines_and_keeps_the_run_alive(make_llm) -> None:
    llm = make_llm(error=LLMError("timeout"))
    outcome = FollowupResolutionStep(llm=llm).run(state("et le trimestre précédent ?"))

    assert outcome.outcome is Outcome.CONTINUE
    assert outcome.state.data["followup_declined"] is True
    assert outcome.state.status.value == "running"


def test_without_model_the_step_declines(make_llm) -> None:
    outcome = FollowupResolutionStep().run(state("et le trimestre précédent ?"))

    assert outcome.outcome is Outcome.CONTINUE
    assert outcome.state.data["followup_declined"] is True


def test_history_sent_to_the_model_is_bounded(make_llm) -> None:
    history = [dict(HISTORY[0], index=index, question=f"question {index}") for index in range(1, 6)]
    llm = make_llm(payload={"standalone_question": "question autoportante"})

    FollowupResolutionStep(llm=llm, history_limit=2).run(state("et ensuite ?", history=history))

    _system_prompt, user_prompt = llm.calls[0]
    assert "question 5" in user_prompt
    assert "question 1" not in user_prompt


def test_interpreter_uses_the_rewritten_question(make_llm) -> None:
    llm = make_llm(payload=VALID_PERIODS)
    run_state = RunState(question="et le trimestre précédent ?")
    run_state.data["rewritten_question"] = "compare le revenu du T4 2017 avec le T1 2018"

    outcome = QuestionInterpreterStep(llm=llm).run(run_state)

    assert outcome.outcome is Outcome.CONTINUE
    assert llm.calls[0][1] == "compare le revenu du T4 2017 avec le T1 2018"
    assert outcome.state.question == "et le trimestre précédent ?"


def test_interpreter_falls_back_to_the_original_question(make_llm) -> None:
    llm = make_llm(payload=VALID_PERIODS)
    QuestionInterpreterStep(llm=llm).run(RunState(question="compare le revenu T1 et T2 2017"))

    assert llm.calls[0][1] == "compare le revenu T1 et T2 2017"


def test_prompt_preserves_a_previous_decomposition_axis() -> None:
    history = [
        {
            **HISTORY[0],
            "result": {
                "change": {"relative_percent": 276.93},
                "dimension": "category",
            },
        }
    ]
    prompt = build_prompt(state("et par État ?", history=history))

    assert "décomposition par category" in prompt
    assert "nouvel axe" in SYSTEM_PROMPT


def test_system_prompt_defines_relative_offsets() -> None:
    """D1 : un décalage relatif ne doit pas produire un refus.

    Le modèle reste maître du calcul ; le prompt doit au moins porter la règle
    et un exemple, sinon trois formulations identiques donnent trois résultats.
    """
    assert "décalage relatif" in SYSTEM_PROMPT
    assert "T4 2016" in SYSTEM_PROMPT and "T4 2017" in SYSTEM_PROMPT


def test_system_prompt_requires_clarification_without_an_explicit_unit() -> None:
    """« et celle d'avant ? » : pas d'unité, donc null plutôt qu'un trimestre deviné."""
    assert "sans unité explicite" in SYSTEM_PROMPT
    assert "et celle d'avant ?" in SYSTEM_PROMPT
    assert "la période précédente" in SYSTEM_PROMPT
    assert "`standalone_question: null`" in SYSTEM_PROMPT
