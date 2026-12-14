"""Dialogue ancré dans les données : sélection, validation, contrat HTTP."""

from __future__ import annotations

import pytest

from agent.core.llm.base import LLMError, LLMUnavailable
from agent.core.orchestration.state import RunState
from agent.packs.olist import schema
from agent.packs.olist.workflows.converse import (
    MAX_REPLY_CHARS,
    DialogueStep,
    build_system_prompt,
    data_context,
    parse_dialogue,
)
from agent.packs.olist.workflows.interpret_question import (
    ConversationRequest,
    parse_interpretation,
)


# ---------------------------------------------------------------------------
# Contexte : le modèle ne reçoit que le registre
# ---------------------------------------------------------------------------


def test_context_states_coverage_tables_and_limits() -> None:
    context = data_context()

    assert schema.COVERAGE_START.isoformat() in context
    assert schema.COVERAGE_END.isoformat() in context
    for table in schema.TABLES:
        assert table in context
    assert "Limites connues" in context
    assert "Marge brute" in context
    assert "gross_margin" not in context


def test_prompt_lists_actions_without_technical_ids() -> None:
    prompt = build_system_prompt()

    assert "Compare le montant produit" in prompt
    assert "Décompose la variation" in prompt
    assert "revenue_comparison" not in prompt
    assert "order_count" not in prompt
    assert "Aucun historique" in prompt


# ---------------------------------------------------------------------------
# Sortie du modèle
# ---------------------------------------------------------------------------


def test_parse_keeps_bit_and_bounds_suggestions() -> None:
    dialogue = parse_dialogue(
        {
            "reply": "  Je peux comparer le revenu par trimestre.  ",
            "suggestions": [
                "compare le revenu du T1 2017 et du T1 2018",
                "compare le revenu du T1 2017 et du T1 2018",
                "",
                "x" * 200,
                "quelles catégories expliquent la variation ?",
            ],
        }
    )

    assert dialogue.reply == "Je peux comparer le revenu par trimestre."
    assert dialogue.suggestions == (
        "compare le revenu du T1 2017 et du T1 2018",
        "quelles catégories expliquent la variation ?",
    )


def test_empty_reply_is_a_failure_not_a_fallback() -> None:
    with pytest.raises(LLMError):
        parse_dialogue({"reply": "   "})
    with pytest.raises(LLMError):
        parse_dialogue({"suggestions": ["a"]})


def test_reply_is_truncated_to_its_ceiling() -> None:
    dialogue = parse_dialogue({"reply": "a" * (MAX_REPLY_CHARS + 100)})
    assert len(dialogue.reply) == MAX_REPLY_CHARS + 1
    assert dialogue.reply.endswith("…")


def test_parse_interpretation_routes_converse() -> None:
    result = parse_interpretation({"capability": "converse", "reasoning": "méta"})
    assert isinstance(result, ConversationRequest)


# ---------------------------------------------------------------------------
# N2 : suggestions ancrées dans le registre, mesure combinée non disponible
# ---------------------------------------------------------------------------


def test_suggestion_combining_two_measures_is_dropped() -> None:
    dialogue = parse_dialogue(
        {
            "reply": "Le fret est une mesure séparée.",
            "suggestions": [
                "Compare le revenu total incluant le fret par trimestre",
                "Compare le revenu du T1 2017 et du T1 2018",
            ],
        }
    )

    assert dialogue.suggestions == ("Compare le revenu du T1 2017 et du T1 2018",)
    assert dialogue.dropped_suggestions == (
        "Compare le revenu total incluant le fret par trimestre",
    )


def test_suggestion_naming_an_unavailable_measure_is_dropped() -> None:
    dialogue = parse_dialogue(
        {
            "reply": "La marge n'est pas calculable.",
            "suggestions": [
                "Calcule la marge brute du T1 2017",
                "Compte les commandes du T1 2017",
            ],
        }
    )

    assert dialogue.suggestions == ("Compte les commandes du T1 2017",)
    assert "Calcule la marge brute du T1 2017" in dialogue.dropped_suggestions


def test_freight_question_gets_a_deterministic_availability_note(make_llm) -> None:
    """Régression N2 : le modèle ne peut pas promettre une mesure inexistante."""
    llm = make_llm(
        payload={
            "reply": "Le revenu et le fret sont deux mesures distinctes.",
            "suggestions": ["Compare le revenu total incluant le fret"],
        }
    )

    dialogue = DialogueStep(llm=llm).run(
        RunState(question="Include freight in revenue.", data={})
    )
    stored = dialogue.state.data["dialogue"]

    assert "n'est définie" in stored["reply"]
    assert stored["suggestions"] == []
    assert stored["suggestions_dropped"] == ["Compare le revenu total incluant le fret"]
    assert stored["grounding_notes"]
    # La note est ajoutée une seule fois, même si le modèle la reprend.
    assert stored["reply"].count("aucune mesure combinée") == 1


def test_question_without_a_combination_gets_no_extra_note(make_llm) -> None:
    llm = make_llm(
        payload={
            "reply": "Je compare le revenu entre deux périodes.",
            "suggestions": [],
        }
    )

    outcome = DialogueStep(llm=llm).run(
        RunState(question="compare le revenu du T1 2017 et du T1 2018", data={})
    )
    assert outcome.state.data["dialogue"]["grounding_notes"] == []
    assert outcome.state.data["dialogue"]["reply"] == (
        "Je compare le revenu entre deux périodes."
    )


# ---------------------------------------------------------------------------
# Étape d'orchestration
# ---------------------------------------------------------------------------


def test_step_stores_dialogue_and_closes_the_run(make_llm) -> None:
    llm = make_llm(
        payload={
            "reply": "Les données couvrent 2016 à 2018, au grain commande.",
            "suggestions": ["compare le revenu du T1 2017 et du T1 2018"],
        }
    )
    state = RunState(question="que sais-tu faire ?", data={})

    outcome = DialogueStep(llm=llm).run(state)

    assert outcome.outcome.name == "CONTINUE"
    assert state.data["dialogue"]["reply"].startswith("Les données")
    assert state.data["dialogue"]["suggestions"] == [
        "compare le revenu du T1 2017 et du T1 2018"
    ]
    assert state.data["capability"]["name"] == "converse"
    assert state.data["next"] is None


def test_step_retries_on_model_error(make_llm) -> None:
    state = RunState(question="bonjour", data={})
    outcome = DialogueStep(llm=make_llm(error=LLMUnavailable("panne"))).run(state)
    assert outcome.outcome.name == "RETRY"


def test_step_fails_without_a_model() -> None:
    outcome = DialogueStep().run(RunState(question="bonjour", data={}))
    assert outcome.outcome.name == "FAILED"


# ---------------------------------------------------------------------------
# Contrat HTTP
# ---------------------------------------------------------------------------


def test_ask_answers_a_meta_question(api, monkeypatch, make_llm) -> None:
    fake = make_llm(
        payload={
            "capability": "converse",
            "clarification_required": False,
            "reasoning": "question sur l'agent",
            "reply": (
                "Je travaille sur les commandes Olist 2016-2018. Je peux comparer "
                "le revenu entre deux périodes et décomposer la variation."
            ),
            "suggestions": ["compare le revenu du T1 2017 et du T1 2018"],
        }
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post("/api/ask", json={"question": "que peux-tu faire ?"})

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "done"
    assert payload["capability"]["name"] == "converse"
    assert "Olist" in payload["response"]
    assert payload["suggestions"] == ["compare le revenu du T1 2017 et du T1 2018"]
    assert payload["charts"] == []
    assert payload["evidence"]["sql_query"] is None
    assert payload["trace"]["tools"] == []
