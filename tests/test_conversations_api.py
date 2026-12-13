"""Contrat HTTP de la mémoire de conversation (ADR-013).

Deux niveaux : l'endpoint de lecture, qui ne dépend ni du modèle ni de la base,
et le parcours multi-tours complet, qui exige PostgreSQL et un faux modèle
scripté (pas de réseau).
"""

from __future__ import annotations

import pytest

T1_2017_T1_2018 = {
    "clarification_required": False,
    "base_start": "2017-01-01",
    "base_end": "2017-03-31",
    "current_start": "2018-01-01",
    "current_end": "2018-03-31",
    "status_filter": None,
    "reasoning": "deux premiers trimestres",
}

T4_2017_T1_2018 = {
    "clarification_required": False,
    "base_start": "2017-10-01",
    "base_end": "2017-12-31",
    "current_start": "2018-01-01",
    "current_end": "2018-03-31",
    "status_filter": None,
    "reasoning": "trimestre précédent",
}


class ScriptedLLM:
    """Rend une charge utile par appel, dans l'ordre ; trace les prompts reçus."""

    def __init__(self, payloads: list[dict]) -> None:
        self.payloads = list(payloads)
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str) -> dict:
        self.calls.append((system, user))
        if not self.payloads:
            raise AssertionError("Le modèle a été appelé plus de fois que prévu.")
        return dict(self.payloads.pop(0))


def test_unknown_conversation_is_an_empty_object(api) -> None:
    payload = api.get("/api/conversations/jamais-vue").json()

    assert payload == {"thread_id": "jamais-vue", "summary": None, "turns": []}


def test_recorded_turn_is_readable_and_indexed(api, api_module) -> None:
    api_module.conversation_store.append_turn(
        "demo",
        "compare le revenu du T1 2017 avec le T1 2018",
        rewritten_question=None,
        periods={
            "base": ["2017-01-01", "2017-03-31"],
            "current": ["2018-01-01", "2018-03-31"],
            "status_filter": None,
        },
        result={"change": {"relative_percent": 276.93}},
        run_id="run-1",
    )

    [turn] = api.get("/api/conversations/demo").json()["turns"]
    assert turn["index"] == 1
    assert turn["periods"]["base"] == ["2017-01-01", "2017-03-31"]
    assert turn["result"]["change"]["relative_percent"] == 276.93
    assert turn["run_id"] == "run-1"


def test_two_threads_never_mix_through_the_api(api, api_module) -> None:
    api_module.conversation_store.append_turn("a", "question A")
    api_module.conversation_store.append_turn("b", "question B")

    assert [t["question"] for t in api.get("/api/conversations/a").json()["turns"]] == [
        "question A"
    ]
    assert [t["question"] for t in api.get("/api/conversations/b").json()["turns"]] == [
        "question B"
    ]


def test_summary_requires_a_model_key(api, monkeypatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_NIM_API_KEY", raising=False)

    response = api.post("/api/conversations/demo/summary")

    assert response.status_code == 503


def test_summary_of_an_empty_thread_is_refused(api, monkeypatch, make_llm) -> None:
    fake = make_llm(payload={"summary": "inutile"})
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post("/api/conversations/jamais-vue/summary")

    assert response.status_code == 422
    assert "Aucun tour" in response.json()["detail"]
    assert fake.calls == []


def test_summary_is_generated_stored_and_readable(api, api_module, monkeypatch, make_llm) -> None:
    api_module.conversation_store.append_turn(
        "resume",
        "compare le revenu du T1 2017 et du T1 2018",
        rewritten_question=None,
        periods={
            "base": ["2017-01-01", "2017-03-31"],
            "current": ["2018-01-01", "2018-03-31"],
        },
        result={"change": {"relative_percent": 276.93}},
        run_id="run-1",
    )
    fake = make_llm(
        payload={"summary": "Comparaison trimestrielle du revenu, sans question ouverte."}
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post("/api/conversations/resume/summary")

    assert response.status_code == 200, response.text
    assert response.json()["turns_covered"] == 1
    assert "Comparaison trimestrielle" in response.json()["summary"]

    # Le résumé est conservé et relu par la mémoire de conversation.
    assert api.get("/api/conversations/resume").json()["summary"] == (
        "Comparaison trimestrielle du revenu, sans question ouverte."
    )
    prompt = fake.calls[0][1]
    assert "compare le revenu du T1 2017" in prompt
    assert "276.93" in prompt


def test_invalid_thread_id_is_rejected(api) -> None:
    response = api.post(
        "/api/ask",
        json={"question": "compare le revenu T1 et T2 2017", "thread_id": "pas d'espace"},
    )

    assert response.status_code == 422


def test_clarification_echoes_the_thread_without_storing_a_turn(
    api, monkeypatch, make_llm
) -> None:
    fake = make_llm(
        payload={
            "clarification_required": True,
            "clarification_question": "Quelles périodes comparer ?",
        }
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post(
        "/api/ask",
        json={"question": "compare le revenu des deux périodes", "thread_id": "clarif"},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "needs_input"
    assert payload["thread_id"] == "clarif"
    assert payload["question"] == "Quelles périodes comparer ?"
    assert api.get("/api/conversations/clarif").json()["turns"] == []


@pytest.mark.db
def test_followup_question_is_rewritten_and_stored(api, monkeypatch, olist_dsn) -> None:
    monkeypatch.setenv("DATABASE_URL", olist_dsn)
    llm = ScriptedLLM(
        [
            T1_2017_T1_2018,
            {"standalone_question": "compare le revenu du T4 2017 avec le T1 2018"},
            T4_2017_T1_2018,
        ]
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: llm)
    )

    first = api.post(
        "/api/ask",
        json={
            "question": "compare le revenu du T1 2017 avec le T1 2018",
            "thread_id": "analyse",
        },
    )
    assert first.status_code == 200, first.text
    assert first.json()["thread_id"] == "analyse"
    assert first.json()["rewritten_question"] is None

    second = api.post(
        "/api/ask",
        json={"question": "et le T4 2017 comparé au T1 2018 ?", "thread_id": "analyse"},
    )
    assert second.status_code == 200, second.text
    payload = second.json()
    assert payload["rewritten_question"] == (
        "compare le revenu du T4 2017 avec le T1 2018"
    )
    assert payload["result"]["valeurs_annexes"]["base"]["start"] == "2017-10-01"
    assert payload["result"]["valeurs_annexes"]["current"]["start"] == "2018-01-01"
    assert payload["run_id"] != first.json()["run_id"]

    # La question de suivi est bien réécrite depuis l'historique du thread.
    rewrite_prompt = llm.calls[1][1]
    assert "2018-01-01" in rewrite_prompt
    assert "et le T4 2017 comparé au T1 2018 ?" in rewrite_prompt

    conversation = api.get("/api/conversations/analyse").json()
    assert [turn["index"] for turn in conversation["turns"]] == [1, 2]
    second_turn = conversation["turns"][1]
    assert second_turn["question"] == "et le T4 2017 comparé au T1 2018 ?"
    assert second_turn["rewritten_question"] == (
        "compare le revenu du T4 2017 avec le T1 2018"
    )
    assert second_turn["periods"]["base"] == ["2017-10-01", "2017-12-31"]
    assert second_turn["run_id"] == payload["run_id"]


@pytest.mark.db
def test_relative_followup_is_deterministic_and_needs_no_model(
    api, monkeypatch, olist_dsn
) -> None:
    """FR-01/FR-04 : « prev quarter » décale les deux périodes, sans LLM."""
    import agent.core.llm as llm_module

    monkeypatch.setenv("DATABASE_URL", olist_dsn)
    first = {
        "clarification_required": False,
        "base_start": "2017-04-01",
        "base_end": "2017-06-30",
        "current_start": "2018-04-01",
        "current_end": "2018-06-30",
        "status_filter": None,
        "reasoning": "deux deuxièmes trimestres",
    }
    fake = ScriptedLLM([first, first])
    monkeypatch.setattr(
        llm_module.OpenAICompatibleLLM, "from_env", classmethod(lambda cls: fake)
    )

    initial = api.post(
        "/api/ask",
        json={
            "question": "compare le revenu du T2 2017 et du T2 2018",
            "thread_id": "rel",
        },
    )
    assert initial.status_code == 200, initial.text
    assert initial.json()["status"] == "done"

    follow = api.post(
        "/api/ask",
        json={"question": "What about the previous quarter?", "thread_id": "rel"},
    )

    assert follow.status_code == 200, follow.text
    body = follow.json()
    assert body["status"] == "done"
    assert body["interpretation"]["deterministic"] is True
    assert body["result"]["valeurs_annexes"]["base"]["start"] == "2017-01-01"
    assert body["result"]["valeurs_annexes"]["base"]["end"] == "2017-03-31"
    assert body["result"]["valeurs_annexes"]["current"]["start"] == "2018-01-01"
    assert body["result"]["valeurs_annexes"]["current"]["end"] == "2018-03-31"
    assert len(fake.calls) == 1, "le décalage relatif ne doit appeler aucun modèle"

    turns = api.get("/api/conversations/rel").json()["turns"]
    assert [turn["result"]["capability"] for turn in turns] == [
        "revenue_comparison",
        "revenue_comparison",
    ]


@pytest.mark.db
def test_relative_followup_preserves_decomposition_axis(
    api, monkeypatch, olist_dsn
) -> None:
    """FR-04 : une question de suivi garde l'axe et les filtres précédents."""
    import agent.core.llm as llm_module

    monkeypatch.setenv("DATABASE_URL", olist_dsn)
    payload = {
        "clarification_required": False,
        "capability": "revenue_drivers",
        "dimension": "category",
        "base_start": "2017-04-01",
        "base_end": "2017-06-30",
        "current_start": "2018-04-01",
        "current_end": "2018-06-30",
        "reasoning": "décomposition par catégorie",
    }
    fake = ScriptedLLM([payload, payload])
    monkeypatch.setattr(
        llm_module.OpenAICompatibleLLM, "from_env", classmethod(lambda cls: fake)
    )

    first = api.post(
        "/api/ask",
        json={
            "question": "quelles catégories expliquent la variation du T2 ?",
            "thread_id": "axis",
        },
    )
    assert first.status_code == 200, first.text

    follow = api.post(
        "/api/ask",
        json={"question": "et le trimestre précédent ?", "thread_id": "axis"},
    )

    assert follow.status_code == 200, follow.text
    body = follow.json()
    assert body["capability"]["name"] == "revenue_drivers"
    assert body["capability"]["dimension"] == "category"
    assert body["result"]["valeurs_annexes"]["base"]["start"] == "2017-01-01"
    assert len(fake.calls) == 1
