"""Stabilité des suivis relatifs (D1) avec le vrai fournisseur.

Trois formulations de la **même intention** — reculer les deux périodes du tour
précédent d'un trimestre — sont rejouées trois fois chacune. Aucune n'est
reconnue par l'étape déterministe `resolve_temporal_followup` (« trimestre
précédent », « d'avant », « last quarter ») : ce test mesure donc la réécriture
par le modèle, pas le raccourci déterministe.

Ce test ne tourne que sur demande (`-m llm`) avec une clé de modèle. La CI, qui
n'en a pas, l'ignore : aucun appel réseau payant n'est déclenché par un push.

Il ne vérifie pas la qualité du texte réécrit, seulement les périodes obtenues,
parce qu'une réécriture fluide mais fausse n'est pas un suivi réussi.
"""

from __future__ import annotations

import pytest

from agent.core.llm import OpenAICompatibleLLM
from agent.core.llm.base import LLMNotConfigured
from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome
from agent.packs.olist.workflows.interpret_question import QuestionInterpreterStep
from agent.packs.olist.workflows.resolve_followup import FollowupResolutionStep

pytestmark = pytest.mark.llm

HISTORY = [
    {
        "index": 1,
        "question": "compare le revenu du T1 2017 et du T1 2018",
        "rewritten_question": None,
        "periods": {
            "base": ["2017-01-01", "2017-03-31"],
            "current": ["2018-01-01", "2018-03-31"],
            "status_filter": None,
        },
        "result": {"change": {"relative_percent": 276.93}},
        "run_id": "run-d1",
    }
]

FORMULATIONS = [
    "et un trimestre plus tôt ?",
    "et en reculant d'un trimestre ?",
    "et la même comparaison un trimestre avant ?",
]

REPETITIONS = 3
EXPECTED = ("2016-10-01", "2016-12-31", "2017-10-01", "2017-12-31")


@pytest.fixture(scope="module")
def real_llm():
    try:
        return OpenAICompatibleLLM.from_env()
    except LLMNotConfigured as error:
        pytest.skip(str(error))


def _run_followup(question: str, llm) -> dict:
    """Un tour de suivi : réécriture par le modèle, puis interprétation validée."""
    state = RunState(question=question, data={"history": HISTORY})
    resolution = FollowupResolutionStep(llm=llm).run(state)
    state = resolution.state

    if "rewritten_question" not in state.data:
        return {
            "formulation": question,
            "verdict": "declined",
            "rewritten": None,
            "periods": None,
        }

    interpreted = QuestionInterpreterStep(llm=llm).run(state)
    if interpreted.outcome is Outcome.NEEDS_INPUT:
        return {
            "formulation": question,
            "verdict": "clarification",
            "rewritten": state.data["rewritten_question"],
            "periods": None,
        }
    if interpreted.outcome is not Outcome.CONTINUE:
        return {
            "formulation": question,
            "verdict": "interpreter_failed",
            "rewritten": state.data["rewritten_question"],
            "periods": None,
        }

    periods = interpreted.state.data.get("periods") or {}
    if not periods:
        return {
            "formulation": question,
            "verdict": "no_periods",
            "rewritten": state.data["rewritten_question"],
            "periods": None,
        }
    base = periods.get("base") or ["", ""]
    current = periods.get("current") or ["", ""]
    observed = (str(base[0]), str(base[1]), str(current[0]), str(current[1]))
    return {
        "formulation": question,
        "verdict": "correct" if observed == EXPECTED else "wrong_periods",
        "rewritten": state.data["rewritten_question"],
        "periods": observed,
    }


def test_relative_followup_is_stable_across_three_formulations(real_llm) -> None:
    results = []
    for formulation in FORMULATIONS:
        for _ in range(REPETITIONS):
            results.append(_run_followup(formulation, real_llm))

    failures = [result for result in results if result["verdict"] != "correct"]
    summary = "\n".join(
        f"{result['verdict']:<14} {result['formulation']} → {result['rewritten']} {result['periods']}"
        for result in results
    )
    print("\n" + summary)

    assert not failures, (
        f"{len(failures)}/{len(results)} suivis relatifs incorrects :\n{summary}"
    )
