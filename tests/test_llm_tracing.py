"""Span dédiée à l'appel LLM (ADR-014, zone encore aveugle).

L'appel au modèle est indistinguishable du SQL dans la span d'étape. Ces tests
fixent le contrat : une span par appel réseau, avec modèle, statut et durée,
et aucune fuite de secret.
"""

from __future__ import annotations

import io
import json
import sqlite3
import urllib.error
import urllib.request

import pytest

from agent.core.llm.base import (
    LLMConfig,
    LLMError,
    LLMInvalidResponse,
    LLMUnavailable,
)
from agent.core.llm.openai_compatible import OpenAICompatibleLLM
from agent.core.llm.tracing import SPAN_NAME, TracedLLM
from api.budget import BudgetExceeded, DailyUsageBudget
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


# ---------------------------------------------------------------------------
# D4 : tentatives réelles (repli compris) dans le budget et les spans
# ---------------------------------------------------------------------------


class _Response:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *exc_info) -> bool:
        return False

    def read(self) -> bytes:
        return self._body


def _envelope(content: dict, usage: dict | None = None) -> bytes:
    payload: dict = {"choices": [{"message": {"content": json.dumps(content)}}]}
    if usage is not None:
        payload["usage"] = usage
    return json.dumps(payload).encode()


def _error_response(
    request: urllib.request.Request, status: int
) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        request.full_url, status, "Unavailable", {}, io.BytesIO(b"{}")
    )


def _client(**kwargs) -> OpenAICompatibleLLM:
    defaults = {
        "api_key": "nvapi-test",
        "model": "principal",
        "fallback_model": "repli",
    }
    defaults.update(kwargs)
    return OpenAICompatibleLLM(LLMConfig(**defaults))


def test_fallback_success_charges_each_attempt_and_summarises_the_span(
    tmp_path, monkeypatch
) -> None:
    def fake_urlopen(request: urllib.request.Request, timeout=None):
        model = json.loads(request.data or b"{}")["model"]
        if model == "principal":
            raise _error_response(request, 503)
        return _Response(
            _envelope({"ok": True}, {"prompt_tokens": 30, "completion_tokens": 12})
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    budget = DailyUsageBudget(
        tmp_path / "budget.sqlite3",
        daily_call_limit=10,
        daily_token_limit=100_000,
        worst_case_tokens=1000,
    )
    recorder = SpanRecorder(tmp_path / "spans.jsonl")
    llm = _client(
        price_input_per_m=1.0,
        price_output_per_m=2.0,
        fallback_price_input_per_m=3.0,
        fallback_price_output_per_m=4.0,
    )

    result = TracedLLM(
        llm, recorder, budget=budget, principal_id="alice"
    ).complete_json("système", "question")

    assert result == {"ok": True}
    snapshot = budget.snapshot("alice")
    assert snapshot["calls"] == 2
    assert snapshot["tokens_total"] == 1042
    assert snapshot["tokens_estimated"] == 1000
    assert snapshot["tokens_reported"] == 42
    assert snapshot["remaining"] == {
        "calls": 8,
        "tokens": 100_000 - 1042,
    }

    [span] = read_spans(tmp_path / "spans.jsonl")
    attributes = span["attributes"]
    assert span["status"] == "ok"
    assert attributes["model"] == "repli"
    assert attributes["fallback_used"] is True
    assert attributes["prompt_tokens"] == 1030
    assert attributes["completion_tokens"] == 12
    assert attributes["total_tokens"] == 1042
    assert attributes["usage_estimated"] is True
    assert attributes["cost_estimated"] is True
    assert attributes["cost_usd"] == pytest.approx(0.001138)
    attempts = attributes["model_attempts"]
    assert [attempt["model"] for attempt in attempts] == ["principal", "repli"]
    assert [attempt["status"] for attempt in attempts] == ["error", "ok"]
    assert attempts[0]["prompt_tokens"] == 1000
    assert attempts[0]["completion_tokens"] == 0
    assert attempts[0]["usage_estimated"] is True
    assert attempts[0]["cost_usd"] == pytest.approx(0.001)
    assert attempts[1]["prompt_tokens"] == 30
    assert attempts[1]["completion_tokens"] == 12
    assert attempts[1]["usage_estimated"] is False
    assert attempts[1]["cost_usd"] == pytest.approx(0.000138)
    assert attributes["model_attempt_errors"] == [
        {
            "model": "principal",
            "error": "Le fournisseur a refusé la requête (HTTP 503).",
        }
    ]
    assert "nvapi-test" not in (tmp_path / "spans.jsonl").read_text()


def test_both_failed_attempts_are_charged_at_worst_case(
    tmp_path, monkeypatch
) -> None:
    def fake_urlopen(request: urllib.request.Request, timeout=None):
        model = json.loads(request.data or b"{}")["model"]
        if model == "principal":
            raise _error_response(request, 503)
        raise TimeoutError("slow")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    budget = DailyUsageBudget(
        tmp_path / "budget.sqlite3",
        daily_call_limit=10,
        daily_token_limit=100_000,
        worst_case_tokens=1000,
    )
    recorder = SpanRecorder(tmp_path / "spans.jsonl")

    with pytest.raises(LLMError) as raised:
        TracedLLM(
            _client(), recorder, budget=budget, principal_id="alice"
        ).complete_json("système", "question")
    assert raised.value.kind == "provider_timeout"

    snapshot = budget.snapshot("alice")
    assert snapshot["calls"] == 2
    assert snapshot["tokens_total"] == 2000
    assert snapshot["tokens_estimated"] == 2000
    assert snapshot["tokens_reported"] == 0

    [span] = read_spans(tmp_path / "spans.jsonl")
    attributes = span["attributes"]
    assert span["status"] == "error"
    assert attributes["prompt_tokens"] == 2000
    assert attributes["completion_tokens"] == 0
    assert attributes["usage_estimated"] is True
    assert attributes["fallback_used"] is True
    assert [attempt["status"] for attempt in attributes["model_attempts"]] == [
        "error",
        "error",
    ]
    assert [
        attempt["error_kind"] for attempt in attributes["model_attempts"]
    ] == ["provider_unavailable", "provider_timeout"]


def test_fallback_is_blocked_before_network_when_call_budget_is_exhausted(
    tmp_path, monkeypatch
) -> None:
    seen_models: list[str] = []

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        model = json.loads(request.data or b"{}")["model"]
        seen_models.append(model)
        if model == "principal":
            raise _error_response(request, 503)
        return _Response(_envelope({"ok": True}))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    budget = DailyUsageBudget(
        tmp_path / "budget.sqlite3",
        daily_call_limit=1,
        daily_token_limit=100_000,
        worst_case_tokens=1000,
    )
    recorder = SpanRecorder(tmp_path / "spans.jsonl")

    with pytest.raises(BudgetExceeded):
        TracedLLM(
            _client(), recorder, budget=budget, principal_id="alice"
        ).complete_json("système", "question")

    assert seen_models == ["principal"]
    snapshot = budget.snapshot("alice")
    assert snapshot["calls"] == 1
    assert snapshot["tokens_total"] == 1000
    assert snapshot["tokens_estimated"] == 1000
    assert snapshot["remaining"]["calls"] == 0

    [span] = read_spans(tmp_path / "spans.jsonl")
    assert span["status"] == "error"
    attributes = span["attributes"]
    assert attributes["fallback_used"] is False
    assert len(attributes["model_attempts"]) == 1
    assert attributes["model_attempts"][0]["model"] == "principal"


def test_reported_usage_is_charged_even_when_content_is_invalid(
    tmp_path, monkeypatch
) -> None:
    body = json.dumps(
        {
            "choices": [{"message": {"content": "pas du json"}}],
            "usage": {"prompt_tokens": 30, "completion_tokens": 12},
        }
    ).encode()
    monkeypatch.setattr(
        urllib.request, "urlopen", lambda request, timeout=None: _Response(body)
    )
    budget = DailyUsageBudget(
        tmp_path / "budget.sqlite3",
        daily_call_limit=10,
        daily_token_limit=100_000,
        worst_case_tokens=1000,
    )
    recorder = SpanRecorder(tmp_path / "spans.jsonl")

    with pytest.raises(LLMInvalidResponse):
        TracedLLM(
            _client(fallback_model=None),
            recorder,
            budget=budget,
            principal_id="alice",
        ).complete_json("système", "question")

    snapshot = budget.snapshot("alice")
    assert snapshot["calls"] == 1
    assert snapshot["tokens_total"] == 42
    assert snapshot["tokens_estimated"] == 0
    assert snapshot["tokens_reported"] == 42

    [span] = read_spans(tmp_path / "spans.jsonl")
    assert span["status"] == "error"
    attributes = span["attributes"]
    assert attributes["prompt_tokens"] == 30
    assert attributes["completion_tokens"] == 12
    assert attributes["usage_estimated"] is False


def test_unknown_fallback_tariff_leaves_total_cost_null(tmp_path, monkeypatch) -> None:
    def fake_urlopen(request: urllib.request.Request, timeout=None):
        model = json.loads(request.data or b"{}")["model"]
        if model == "principal":
            raise _error_response(request, 503)
        return _Response(
            _envelope({"ok": True}, {"prompt_tokens": 30, "completion_tokens": 12})
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    recorder = SpanRecorder(tmp_path / "spans.jsonl")
    budget = DailyUsageBudget(
        tmp_path / "budget.sqlite3", worst_case_tokens=1000
    )
    llm = _client(
        price_input_per_m=1.0,
        price_output_per_m=2.0,
    )

    TracedLLM(
        llm, recorder, budget=budget, principal_id="alice"
    ).complete_json("système", "question")

    [span] = read_spans(tmp_path / "spans.jsonl")
    attributes = span["attributes"]
    assert attributes["cost_usd"] is None
    assert attributes["cost_estimated"] is False
    assert attributes["model_attempts"][0]["cost_usd"] == pytest.approx(0.001)
    assert attributes["model_attempts"][1]["cost_usd"] is None


def test_token_overage_above_reservation_still_charges_all_attempts(
    tmp_path, monkeypatch
) -> None:
    """Un usage rapporté supérieur au pire cas réservé dépasse puis est signalé."""

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        model = json.loads(request.data or b"{}")["model"]
        if model == "principal":
            raise _error_response(request, 503)
        return _Response(
            _envelope({"ok": True}, {"prompt_tokens": 30, "completion_tokens": 12})
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    budget = DailyUsageBudget(
        tmp_path / "budget.sqlite3",
        daily_call_limit=10,
        daily_token_limit=20,
        worst_case_tokens=10,
    )
    recorder = SpanRecorder(tmp_path / "spans.jsonl")

    with pytest.raises(BudgetExceeded):
        TracedLLM(
            _client(), recorder, budget=budget, principal_id="alice"
        ).complete_json("système", "question")

    snapshot = budget.snapshot("alice")
    assert snapshot["calls"] == 2
    assert snapshot["tokens_total"] == 52
    assert snapshot["tokens_estimated"] == 10
    assert snapshot["tokens_reported"] == 42
    assert snapshot["tokens_reserved"] == 0
    [span] = read_spans(tmp_path / "spans.jsonl")
    assert span["status"] == "error"
    assert len(span["attributes"]["model_attempts"]) == 2


def test_each_attempt_is_charged_to_the_day_its_reservation_was_made(
    tmp_path, monkeypatch
) -> None:
    """Chaque tentative régularise le compteur de sa propre réservation."""
    current = ["2026-12-26"]
    monkeypatch.setattr(
        DailyUsageBudget, "_today", staticmethod(lambda: current[0])
    )

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        model = json.loads(request.data or b"{}")["model"]
        if model == "principal":
            # La réponse du principal arrive après minuit : le repli est alors
            # réservé sur le nouveau jour.
            current[0] = "2026-12-27"
            raise _error_response(request, 503)
        return _Response(
            _envelope({"ok": True}, {"prompt_tokens": 30, "completion_tokens": 12})
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    budget = DailyUsageBudget(
        tmp_path / "budget.sqlite3",
        daily_call_limit=10,
        daily_token_limit=100_000,
        worst_case_tokens=1000,
    )
    recorder = SpanRecorder(tmp_path / "spans.jsonl")

    TracedLLM(
        _client(), recorder, budget=budget, principal_id="alice"
    ).complete_json("système", "question")

    with sqlite3.connect(budget.path) as connection:
        rows = connection.execute(
            """
            SELECT usage_date, calls, tokens, estimated_tokens, reserved_tokens
            FROM daily_usage
            WHERE principal_id = ?
            ORDER BY usage_date
            """,
            ("alice",),
        ).fetchall()
    assert rows == [
        ("2026-12-26", 1, 1000, 1000, 0),
        ("2026-12-27", 1, 42, 0, 0),
    ]
