"""Span dédiée à l'appel LLM (ADR-014, zone encore aveugle).

L'appel au modèle est indistinguishable du SQL dans la span d'étape. Ces tests
fixent le contrat : une span par appel réseau, avec modèle, statut et durée,
et aucune fuite de secret.
"""

from __future__ import annotations

import json

import pytest

from agent.core.llm.base import LLMError, LLMUnavailable
from agent.core.llm.tracing import SPAN_NAME, TracedLLM
from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome
from agent.core.telemetry.span import SpanRecorder
from agent.packs.olist.workflows.interpret_question import QuestionInterpreterStep

VALID = {
    "clarification_required": False,
    "base_start": "2017-01-01",
    "base_end": "2017-03-31",
    "current_start": "2018-01-01",
    "current_end": "2018-03-31",
    "status_filter": None,
    "reasoning": "deux T1",
}


def read_spans(path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_wrapper_records_model_provider_status_and_duration(tmp_path, make_llm) -> None:
    path = tmp_path / "spans.jsonl"
    recorder = SpanRecorder(path)
    llm = make_llm(payload=VALID)

    result = TracedLLM(llm, recorder, run_id="run-1").complete_json("système", "question")

    assert result == VALID
    [span] = read_spans(path)
    assert span["name"] == SPAN_NAME
    assert span["run_id"] == "run-1"
    assert span["status"] == "ok"
    assert span["duration_ms"] is not None and span["duration_ms"] >= 0
    assert span["attributes"]["provider"] == "FakeLLM"


def test_wrapper_records_the_model_when_the_client_exposes_one(tmp_path, make_llm) -> None:
    path = tmp_path / "spans.jsonl"
    recorder = SpanRecorder(path)

    class NamedFake:
        model = "modele-test"

        def complete_json(self, system: str, user: str) -> dict:
            return VALID

    TracedLLM(NamedFake(), recorder).complete_json("système", "question")

    [span] = read_spans(path)
    assert span["attributes"]["model"] == "modele-test"


def test_wrapper_records_the_fallback_model_when_the_client_switches(tmp_path) -> None:
    path = tmp_path / "spans.jsonl"
    recorder = SpanRecorder(path)

    class FallbackFake:
        model = "modele-principal"
        last_model = "modele-repli"
        last_fallback_used = True
        last_attempt_errors = [
            {"model": "modele-principal", "error": "HTTP 503"}
        ]

        def complete_json(self, system: str, user: str) -> dict:
            return VALID

    TracedLLM(FallbackFake(), recorder).complete_json("système", "question")

    [span] = read_spans(path)
    assert span["attributes"]["model"] == "modele-repli"
    assert span["attributes"]["fallback_used"] is True
    assert span["attributes"]["model_attempt_errors"] == [
        {"model": "modele-principal", "error": "HTTP 503"}
    ]


def test_wrapper_records_actual_token_usage(tmp_path) -> None:
    path = tmp_path / "spans.jsonl"
    recorder = SpanRecorder(path)

    class UsageFake:
        last_usage = {"prompt_tokens": 12, "completion_tokens": 8}

        def complete_json(self, system: str, user: str) -> dict:
            return VALID

    TracedLLM(UsageFake(), recorder).complete_json("système", "question")

    [span] = read_spans(path)
    assert span["attributes"]["prompt_tokens"] == 12
    assert span["attributes"]["completion_tokens"] == 8
    assert span["attributes"]["total_tokens"] == 20
    assert span["attributes"]["usage_estimated"] is False


def test_wrapper_traces_a_failure_and_re_raises(tmp_path, make_llm) -> None:
    path = tmp_path / "spans.jsonl"
    recorder = SpanRecorder(path)
    llm = make_llm(error=LLMError("fournisseur injoignable"))

    with pytest.raises(LLMError):
        TracedLLM(llm, recorder).complete_json("système", "question")

    [span] = read_spans(path)
    assert span["status"] == "error"
    assert "LLMError" in span["attributes"]["error"]


def test_wrapper_never_writes_prompt_or_secret(tmp_path, make_llm) -> None:
    path = tmp_path / "spans.jsonl"
    recorder = SpanRecorder(path)
    llm = make_llm(payload=VALID)

    TracedLLM(llm, recorder).complete_json("système confidentiel", "question secrète")

    content = path.read_text()
    assert "question secrète" not in content
    assert "système confidentiel" not in content


def test_interpreter_step_traces_the_model_call(tmp_path, make_llm) -> None:
    path = tmp_path / "spans.jsonl"
    recorder = SpanRecorder(path)
    step = QuestionInterpreterStep(llm=make_llm(payload=VALID), telemetry=recorder)

    outcome = step.run(RunState(question="compare T1 2017 et T1 2018"))

    assert outcome.outcome is Outcome.CONTINUE
    [span] = read_spans(path)
    assert span["name"] == SPAN_NAME
    assert span["status"] == "ok"
    assert span["run_id"] == outcome.state.run_id


def test_interpreter_step_works_without_telemetry(make_llm) -> None:
    outcome = QuestionInterpreterStep(llm=make_llm(payload=VALID)).run(
        RunState(question="compare T1 2017 et T1 2018")
    )
    assert outcome.outcome is Outcome.CONTINUE


def test_interpreter_step_traces_a_refused_model_call(tmp_path, make_llm) -> None:
    path = tmp_path / "spans.jsonl"
    recorder = SpanRecorder(path)
    step = QuestionInterpreterStep(
        llm=make_llm(error=LLMUnavailable("timeout")), telemetry=recorder
    )

    outcome = step.run(RunState(question="compare"))

    assert outcome.outcome is Outcome.RETRY
    [span] = read_spans(path)
    assert span["status"] == "error"
