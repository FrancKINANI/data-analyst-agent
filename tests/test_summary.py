"""Résumé de session : borné, structuré, et silencieux en cas d'échec.

Le résumé ne doit jamais contenir la réponse complète ni un secret, ne doit pas
envoyer toute la conversation au modèle, et un échec ne doit pas écraser un
résumé existant.
"""

from __future__ import annotations

from agent.core.conversation import ConversationStore
from agent.core.conversation.summary import (
    MAX_CHARS,
    MAX_TURNS,
    build_prompt,
    generate_summary,
)
from agent.core.llm.base import LLMError


class FakeLLM:
    def __init__(self, payload=None, error: Exception | None = None) -> None:
        self.payload = payload
        self.error = error
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str) -> dict:
        self.calls.append((system, user))
        if self.error is not None:
            raise self.error
        return dict(self.payload or {})


def _turn(index: int) -> dict:
    return {
        "index": index,
        "question": f"question {index}",
        "rewritten_question": f"question réécrite {index}",
        "periods": {
            "base": ["2017-01-01", "2017-03-31"],
            "current": ["2018-01-01", "2018-03-31"],
        },
        "result": {"change": {"relative_percent": 276.93}},
        "run_id": f"run-{index}",
    }


def test_prompt_is_bounded_to_the_last_turns() -> None:
    prompt = build_prompt([_turn(index) for index in range(20)])

    assert "question 12" in prompt
    assert "question 19" in prompt
    assert "question 0" not in prompt
    assert prompt.count("Tour ") == MAX_TURNS


def test_prompt_uses_structured_fields_only() -> None:
    turn = _turn(1)
    prompt = build_prompt([{**turn, "answer": "texte complet de la réponse"}])

    assert "question 1" in prompt
    assert "question réécrite 1" in prompt
    assert "276.93" in prompt
    # Le résumé ne reçoit pas la réponse complète : elle n'est pas conservée.
    assert "texte complet de la réponse" not in prompt


def test_previous_summary_is_given_as_context() -> None:
    prompt = build_prompt([_turn(1)], previous_summary="L'utilisateur compare des trimestres.")

    assert "Résumé existant" in prompt
    assert "L'utilisateur compare des trimestres." in prompt


def test_summary_is_trimmed_and_capped() -> None:
    llm = FakeLLM(payload={"summary": "  " + "a" * (MAX_CHARS + 50) + "  "})

    summary = generate_summary(llm, [_turn(1)])

    assert summary is not None
    assert len(summary) == MAX_CHARS
    assert summary.startswith("a")


def test_no_turns_means_no_model_call() -> None:
    llm = FakeLLM(payload={"summary": "inutile"})

    assert generate_summary(llm, []) is None
    assert llm.calls == []


def test_model_failure_declines_instead_of_inventing() -> None:
    assert generate_summary(FakeLLM(error=LLMError("panne")), [_turn(1)]) is None


def test_empty_or_missing_summary_declines() -> None:
    assert generate_summary(FakeLLM(payload={}), [_turn(1)]) is None
    assert generate_summary(FakeLLM(payload={"summary": "   "}), [_turn(1)]) is None


def test_summary_is_persisted_and_reused(tmp_path) -> None:
    store = ConversationStore(tmp_path / "conversations.sqlite3")
    store.append_turn("t1", "compare le revenu du T1 2017 et du T1 2018")

    llm = FakeLLM(payload={"summary": "Comparaison de trimestres de revenu."})
    summary = generate_summary(llm, store.get_conversation("t1").turns, None)
    assert summary is not None
    store.set_summary("t1", summary)

    assert store.get_conversation("t1").summary == "Comparaison de trimestres de revenu."
    store.close()
