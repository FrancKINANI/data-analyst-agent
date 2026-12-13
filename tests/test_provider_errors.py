"""FR-02 / FR-06 : erreurs fournisseur normalisées et usage honnête."""

from __future__ import annotations

import pytest

from agent.core.llm.base import (
    LLMAuthError,
    LLMInvalidResponse,
    LLMTimeout,
    LLMUnavailable,
)
from api.budget import DailyUsageBudget


@pytest.mark.parametrize(
    ("error", "status", "calls"),
    [
        (LLMUnavailable("fournisseur en 500"), 503, 3),
        (LLMTimeout("pas de réponse"), 504, 3),
        (LLMInvalidResponse("pas de JSON"), 502, 1),
        (LLMAuthError("clé refusée"), 502, 1),
    ],
)
def test_provider_failures_get_their_own_status(
    api, monkeypatch, make_llm, error, status, calls
) -> None:
    fake = make_llm(error=error)
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post(
        "/api/ask", json={"question": "compare le revenu du T1 2017 et du T1 2018"}
    )

    assert response.status_code == status, response.text
    assert len(fake.calls) == calls, "seule une panne transitoire est rejouée"
    body = response.json()
    assert str(error) in body["detail"]
    assert "sk-" not in response.text and "Bearer" not in response.text
    assert response.headers.get("X-Request-ID")


def test_validation_failure_stays_422(api) -> None:
    response = api.post("/api/ask", json={"question": "a"})
    assert response.status_code == 422


def test_usage_endpoint_exposes_limits_without_estimating(tmp_path) -> None:
    budget = DailyUsageBudget(
        tmp_path / "budget.sqlite3",
        daily_call_limit=10,
        daily_token_limit=1000,
        worst_case_tokens=100,
    )
    budget.reserve_call("alice")
    budget.record_tokens("alice", 100, 40, usage_estimated=True)
    budget.record_tokens("alice", 20, 10, usage_estimated=False)

    snapshot = budget.snapshot("alice")

    assert snapshot["calls"] == 1
    assert snapshot["tokens_total"] == 170
    assert snapshot["tokens_estimated"] == 140
    assert snapshot["tokens_reported"] == 30
    assert snapshot["limits"] == {"calls": 10, "tokens": 1000}
    assert snapshot["remaining"] == {"calls": 9, "tokens": 830}


def test_usage_endpoint_is_served(api) -> None:
    payload = api.get("/api/usage").json()

    assert payload["calls"] >= 0
    assert payload["tokens_reported"] >= 0
    assert payload["tokens_estimated"] >= 0
    assert payload["limits"]["tokens"] > 0
