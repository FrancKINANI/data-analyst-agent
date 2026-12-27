"""Security contracts for API identity, conversation ownership, and budgets."""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from api.security import Principal


def test_api_rejects_requests_without_a_bearer_token(api_module) -> None:
    with TestClient(api_module.app) as client:
        response = client.get("/api/health")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_api_rejects_an_invalid_bearer_token(api) -> None:
    response = api.get("/api/health", headers={"Authorization": "Bearer invalid"})

    assert response.status_code == 401


@pytest.mark.parametrize("path", ["/api/openapi.json", "/api/docs", "/api/redoc"])
def test_api_documentation_requires_a_bearer_token(api_module, path) -> None:
    with TestClient(api_module.app) as client:
        response = client.get(path)

    assert response.status_code == 401


def test_openapi_declares_bearer_authentication(api) -> None:
    response = api.get("/api/openapi.json")

    assert response.status_code == 200
    assert "HTTPBearer" in response.json()["components"]["securitySchemes"]


def test_development_principal_is_loopback_only(monkeypatch) -> None:
    from fastapi import HTTPException

    from api.security import get_principal

    monkeypatch.delenv("API_ACCESS_TOKEN", raising=False)

    def request_from(host: str) -> Request:
        return Request(
            {
                "type": "http",
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "path": "/api/health",
                "raw_path": b"/api/health",
                "query_string": b"",
                "headers": [],
                "server": ("localhost", 8000),
                "client": (host, 12345),
            }
        )

    assert get_principal(request_from("127.0.0.1")).user_id == "local-dev"
    with pytest.raises(HTTPException) as error:
        get_principal(request_from("192.0.2.10"))
    assert error.value.status_code == 401


@pytest.mark.parametrize(
    "path",
    ["/api/runs", "/api/runs/unknown", "/api/spans", "/api/stats"],
)
def test_analyst_cannot_read_monitoring(api, api_module, path) -> None:
    from api.security import Principal

    api_module.app.dependency_overrides[api_module.get_principal] = lambda: Principal(
        user_id="analyst-1",
        tenant_id="tenant-1",
        roles=frozenset({"analyst"}),
    )
    try:
        response = api.get(path)
    finally:
        api_module.app.dependency_overrides.clear()

    assert response.status_code == 403


def test_conversation_is_not_visible_to_another_principal(api, api_module) -> None:
    from api.security import Principal

    api_module.conversation_store.append_turn(
        "thread-1",
        "confidential question",
        user_id="owner-1",
        tenant_id="tenant-1",
    )
    api_module.app.dependency_overrides[api_module.get_principal] = lambda: Principal(
        user_id="owner-2",
        tenant_id="tenant-1",
        roles=frozenset({"analyst"}),
    )
    try:
        response = api.get("/api/conversations/thread-1")
    finally:
        api_module.app.dependency_overrides.clear()

    assert response.status_code in {403, 404}


def test_ask_cannot_resume_another_principals_thread(api, api_module, monkeypatch) -> None:
    api_module.conversation_store.append_turn(
        "thread-1",
        "confidential question",
        user_id="owner-1",
        tenant_id="tenant-1",
    )
    api_module.app.dependency_overrides[api_module.get_principal] = lambda: Principal(
        user_id="owner-2",
        tenant_id="tenant-1",
        roles=frozenset({"analyst"}),
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env",
        classmethod(lambda cls: pytest.fail("cross-owner access reached the LLM")),
    )
    try:
        response = api.post(
            "/api/ask",
            json={"question": "compare le revenu du T1 2017 et du T1 2018", "thread_id": "thread-1"},
        )
    finally:
        api_module.app.dependency_overrides.clear()

    assert response.status_code == 404


def test_other_principal_cannot_summarize_a_conversation(
    api, api_module, monkeypatch, make_llm
) -> None:
    from api.security import Principal

    api_module.conversation_store.append_turn(
        "thread-1", "owner question", user_id="owner-1", tenant_id="tenant-1"
    )
    api_module.app.dependency_overrides[api_module.get_principal] = lambda: Principal(
        user_id="owner-2",
        tenant_id="tenant-1",
        roles=frozenset({"analyst"}),
    )
    fake = make_llm(payload={"summary": "must not run"})
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )
    try:
        response = api.post("/api/conversations/thread-1/summary")
    finally:
        api_module.app.dependency_overrides.clear()

    assert response.status_code == 404
    assert fake.calls == []


def test_ask_rejects_questions_above_the_configured_length(api) -> None:
    response = api.post("/api/ask", json={"question": "x" * 4001})

    assert response.status_code == 422


def test_ask_returns_429_when_daily_call_budget_is_exhausted(
    api, api_module, monkeypatch, make_llm
) -> None:
    api_module.usage_budget.daily_call_limit = 0
    fake = make_llm(payload={"clarification_required": True})
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post(
        "/api/ask",
        json={"question": "compare le revenu du T1 2017 et du T1 2018"},
    )

    assert response.status_code == 429


def test_summary_returns_429_when_daily_call_budget_is_exhausted(
    api, api_module, monkeypatch, make_llm
) -> None:
    api_module.conversation_store.append_turn("thread-1", "question de test")
    api_module.usage_budget.daily_call_limit = 0
    fake = make_llm(payload={"summary": "Résumé"})
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post("/api/conversations/thread-1/summary")

    assert response.status_code == 429
    assert fake.calls == []


def test_missing_usage_is_charged_at_worst_case_and_marked_estimated(
    api, api_module, monkeypatch, make_llm
) -> None:
    api_module.usage_budget.daily_call_limit = 10
    api_module.usage_budget.daily_token_limit = 10
    api_module.usage_budget.worst_case_tokens = 2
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
        json={"question": "compare le revenu du T1 2017 et du T1 2018"},
    )

    assert response.status_code == 200
    [span] = [
        json.loads(line)
        for line in (api_module.span_recorder.path).read_text().splitlines()
        if "llm.complete_json" in line
    ]
    assert span["attributes"]["prompt_tokens"] == 2
    assert span["attributes"]["completion_tokens"] == 0
    assert span["attributes"]["usage_estimated"] is True
    principal_id = Principal(
        user_id="local-dev",
        tenant_id="local",
        roles=frozenset({"admin", "analyst"}),
    ).audit_id
    with sqlite3.connect(api_module.usage_budget.path) as connection:
        calls, tokens, reserved = connection.execute(
            "SELECT calls, tokens, reserved_tokens FROM daily_usage "
            "WHERE principal_id = ?",
            (principal_id,),
        ).fetchone()
    assert (calls, tokens, reserved) == (1, 2, 0)


def test_worst_case_reservation_blocks_before_network_when_token_budget_is_short(
    api, api_module, monkeypatch, make_llm
) -> None:
    """D4 : le pire cas est réservé avant le réseau, pas seulement après."""
    api_module.usage_budget.daily_call_limit = 10
    api_module.usage_budget.daily_token_limit = 1
    api_module.usage_budget.worst_case_tokens = 2
    fake = make_llm(payload={"clarification_required": True})
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env", classmethod(lambda cls: fake)
    )

    response = api.post(
        "/api/ask",
        json={"question": "compare le revenu du T1 2017 et du T1 2018"},
    )

    assert response.status_code == 429
    assert fake.calls == []
    assert not api_module.span_recorder.path.exists() or not any(
        "llm.complete_json" in line
        for line in api_module.span_recorder.path.read_text().splitlines()
    )
    principal_id = Principal(
        user_id="local-dev",
        tenant_id="local",
        roles=frozenset({"admin", "analyst"}),
    ).audit_id
    snapshot = api_module.usage_budget.snapshot(principal_id)
    assert snapshot["calls"] == 0
    assert snapshot["tokens_total"] == 0
    assert snapshot["tokens_reserved"] == 0
    assert snapshot["remaining"] == {"calls": 10, "tokens": 1}


def test_usage_separates_actual_estimated_and_charged_tokens(api, api_module) -> None:
    """D4 : un pire cas de sécurité n'est jamais présenté comme mesuré."""
    principal_id = Principal(
        user_id="local-dev",
        tenant_id="local",
        roles=frozenset({"admin", "analyst"}),
    ).audit_id
    api_module.usage_budget.record_tokens(
        principal_id, 100, 50, usage_estimated=False
    )
    api_module.usage_budget.record_tokens(
        principal_id, 2, 0, usage_estimated=True
    )

    payload = api.get("/api/usage").json()

    assert payload["tokens_reported"] == 150
    assert payload["tokens_estimated"] == 2
    assert payload["tokens_total"] == 152
    accounting = payload["accounting"]
    assert accounting["reported_tokens"] == 150
    assert accounting["estimated_tokens"] == 2
    assert accounting["charged_tokens"] == 152
    assert "pas une consommation mesurée" in accounting["estimated_source"]
    assert payload["remaining"]["tokens"] == (
        payload["limits"]["tokens"] - 152
    )

    stats = api.get("/api/stats").json()
    assert stats["llm_usage"]["tokens_reported"] == 150
    assert stats["llm_usage"]["tokens_estimated"] == 2
    assert stats["llm_usage"]["tokens_reserved"] == 0
    assert stats["llm_usage"]["remaining"]["tokens"] == payload["remaining"]["tokens"]


def test_monitoring_query_limits_are_bounded(api) -> None:
    assert api.get("/api/runs?limit=501").status_code == 422
    assert api.get("/api/spans?limit=501").status_code == 422


def test_conversation_limit_is_bounded(api) -> None:
    assert api.get("/api/conversations/thread-1?limit=101").status_code == 422


def test_default_budget_limits_stay_at_the_low_baseline(tmp_path, monkeypatch) -> None:
    """Garde-fou : relever un plafond par défaut exige une décision explicite.

    Les défauts avaient été multipliés (100 → 600 appels, 250 000 → 3 000 000
    jetons, 8 192 → 16 384) sans décision produite ; ce test les fige.
    """
    for name in (
        "BUDGET_DAILY_CALLS",
        "BUDGET_DAILY_TOKENS",
        "BUDGET_WORST_CASE_TOKENS",
    ):
        monkeypatch.delenv(name, raising=False)

    from api.budget import DailyUsageBudget

    budget = DailyUsageBudget(tmp_path / "budget.sqlite3")

    assert budget.daily_call_limit == 100
    assert budget.daily_token_limit == 250_000
    assert budget.worst_case_tokens == 8_192


def test_usage_and_stats_count_every_provider_attempt_including_fallback(
    api, api_module, monkeypatch
) -> None:
    """D4 : repli réussi = 2 appels, usage rapporté + pire cas de l'échec."""
    import io
    import urllib.error
    import urllib.request

    from agent.core.llm.base import LLMConfig
    from agent.core.llm.openai_compatible import OpenAICompatibleLLM

    class Response:
        def __init__(self, body: bytes) -> None:
            self._body = body

        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *exc_info) -> bool:
            return False

        def read(self) -> bytes:
            return self._body

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        model = json.loads(request.data or b"{}")["model"]
        if model == "principal":
            raise urllib.error.HTTPError(
                request.full_url,
                503,
                "Unavailable",
                {},
                io.BytesIO(b"{}"),
            )
        content = json.dumps(
            {
                "clarification_required": True,
                "clarification_question": "Quelle période comparez-vous ?",
            }
        )
        return Response(
            json.dumps(
                {
                    "choices": [{"message": {"content": content}}],
                    "usage": {"prompt_tokens": 30, "completion_tokens": 12},
                }
            ).encode()
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    client = OpenAICompatibleLLM(
        LLMConfig(api_key="nvapi-test", model="principal", fallback_model="repli")
    )
    monkeypatch.setattr(
        "agent.core.llm.OpenAICompatibleLLM.from_env",
        classmethod(lambda cls: client),
    )

    response = api.post(
        "/api/ask",
        json={"question": "compare le revenu du T1 2017 et du T1 2018"},
    )

    assert response.status_code == 200, response.text
    assert "nvapi-test" not in response.text
    usage = api.get("/api/usage").json()
    assert usage["calls"] == 2
    assert usage["tokens_reported"] == 42
    assert usage["tokens_estimated"] == 8192
    assert usage["tokens_total"] == 8234
    assert usage["remaining"] == {
        "calls": 98,
        "tokens": 250_000 - 8234,
    }
    assert "repli" in usage["accounting"]["calls_source"]

    stats = api.get("/api/stats").json()
    assert stats["llm_usage"]["calls"] == 2
    assert stats["llm_usage"]["tokens_reported"] == 42
    assert stats["llm_usage"]["tokens_estimated"] == 8192

    spans = [
        json.loads(line)
        for line in api_module.span_recorder.path.read_text().splitlines()
        if "llm.complete_json" in line
    ]
    assert len(spans) == 1
    attributes = spans[0]["attributes"]
    assert attributes["fallback_used"] is True
    assert attributes["model"] == "repli"
    assert attributes["prompt_tokens"] == 8192 + 30
    assert attributes["completion_tokens"] == 12
    assert attributes["total_tokens"] == 8234
    assert attributes["usage_estimated"] is True
    assert [attempt["status"] for attempt in attributes["model_attempts"]] == [
        "error",
        "ok",
    ]
    assert "nvapi-test" not in api_module.span_recorder.path.read_text()
