"""Client LLM compatible OpenAI / NVIDIA NIM, sans réseau.

Ce qui est vérifié ici : la configuration vient de l'environnement, la clé ne
fuit nulle part, et le contenu JSON est extrait même encadré de texte.
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request

import pytest

from agent.core.llm.base import (
    LLMAuthError,
    LLMConfig,
    LLMError,
    LLMInvalidResponse,
    LLMNotConfigured,
    LLMUnavailable,
)
from agent.core.llm.openai_compatible import OpenAICompatibleLLM, _parse_json_content


class _Response:
    """Réponse HTTP minimale, utilisable comme context manager."""

    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *exc_info) -> bool:
        return False

    def read(self) -> bytes:
        return self._body


def _envelope(content: str | dict) -> bytes:
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


def test_config_without_any_key_is_explicitly_not_configured(monkeypatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_NIM_API_KEY", raising=False)
    with pytest.raises(LLMNotConfigured, match="Aucune clé"):
        LLMConfig.from_env()


def test_config_prefers_llm_api_key_and_reads_environment(monkeypatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "llm-key")
    monkeypatch.setenv("NVIDIA_NIM_API_KEY", "nim-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test/v1/")
    monkeypatch.setenv("LLM_MODEL", "modele-test")
    monkeypatch.setenv("LLM_TIMEOUT_S", "5")

    config = LLMConfig.from_env()
    assert config.api_key == "llm-key"
    assert config.base_url == "https://example.test/v1"  # barre finale retirée
    assert config.model == "modele-test"
    assert config.timeout_s == 5
    # Le repli garde son propre délai par défaut (120 s), distinct du principal.
    assert config.fallback_timeout_s == 120.0



def test_config_reads_a_separate_fallback_timeout(monkeypatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_TIMEOUT_S", "30")
    monkeypatch.setenv("LLM_FALLBACK_TIMEOUT_S", "120")

    config = LLMConfig.from_env()

    assert config.timeout_s == 30.0
    assert config.fallback_timeout_s == 120.0


def test_config_has_a_fallback_model_and_can_disable_it_with_env(monkeypatch) -> None:
    monkeypatch.setenv("NVIDIA_NIM_API_KEY", "nim-key")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_FALLBACK_MODEL", raising=False)
    config = LLMConfig.from_env()
    assert config.model == "nvidia/nemotron-3.5-super-vl-120b-a12b"
    assert config.fallback_model == "nvidia/nemotron-3.5-lightning-30b-a3b"

    monkeypatch.setenv("LLM_FALLBACK_MODEL", " modele-repli ")
    assert LLMConfig.from_env().fallback_model == "modele-repli"

    monkeypatch.setenv("LLM_FALLBACK_MODEL", "")
    assert LLMConfig.from_env().fallback_model is None


def test_config_repr_never_contains_the_api_key() -> None:
    config = LLMConfig(api_key="nvapi-secret-de-repr")

    assert "nvapi-secret-de-repr" not in repr(config)
    assert "api_key" not in repr(config)


def test_config_falls_back_to_nvidia_nim_api_key(monkeypatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("NVIDIA_NIM_API_KEY", "nim-key")
    assert LLMConfig.from_env().api_key == "nim-key"


# ---------------------------------------------------------------------------
# Extraction JSON
# ---------------------------------------------------------------------------


def test_parses_plain_json_object() -> None:
    assert _parse_json_content('{"a": 1}') == {"a": 1}


def test_parses_fenced_json_block() -> None:
    assert _parse_json_content('```json\n{"a": 1}\n```') == {"a": 1}


def test_parses_json_embedded_in_prose() -> None:
    assert _parse_json_content('Voici la réponse : {"a": 1} — fin.') == {"a": 1}


def test_accepts_already_decoded_dict() -> None:
    assert _parse_json_content({"a": 1}) == {"a": 1}


@pytest.mark.parametrize("content", ["pas de json", "[1, 2]", "3", "null", ""])
def test_rejects_content_that_is_not_a_json_object(content: str) -> None:
    with pytest.raises(LLMError):
        _parse_json_content(content)


# ---------------------------------------------------------------------------
# Appel HTTP
# ---------------------------------------------------------------------------


def test_request_carries_bearer_key_and_json_response_format(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        captured["url"] = request.full_url
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data or b"{}")
        return _Response(_envelope('{"base_start": "2017-01-01"}'))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(LLMConfig(api_key="nvapi-secret"))

    result = llm.complete_json("système", "question")

    assert result == {"base_start": "2017-01-01"}
    assert captured["url"] == "https://integrate.api.nvidia.com/v1/chat/completions"
    headers = {key.lower(): value for key, value in captured["headers"].items()}
    assert headers["authorization"] == "Bearer nvapi-secret"
    body = captured["body"]
    assert body["response_format"] == {"type": "json_object"}
    assert body["messages"][0] == {"role": "system", "content": "système"}
    assert body["messages"][1] == {"role": "user", "content": "question"}


def test_provider_http_error_never_leaks_the_key(monkeypatch) -> None:
    secret = "nvapi-TRES-SECRET"

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url,
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"error": "invalid key nvapi-TRES-SECRET"}'),
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(LLMConfig(api_key=secret))

    with pytest.raises(LLMError) as raised:
        llm.complete_json("système", "question")

    assert "401" in str(raised.value)
    assert secret not in str(raised.value)
    assert secret not in repr(raised.value.__cause__)


def test_unreachable_provider_is_reported_without_body(monkeypatch) -> None:
    def fake_urlopen(request: urllib.request.Request, timeout=None):
        raise urllib.error.URLError("connexion refusée")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(LLMConfig(api_key="k"))

    with pytest.raises(LLMError, match="injoignable"):
        llm.complete_json("système", "question")


def test_unexpected_envelope_is_an_llm_error(monkeypatch) -> None:
    monkeypatch.setattr(
        urllib.request, "urlopen", lambda request, timeout=None: _Response(b'{"nope": 1}')
    )
    llm = OpenAICompatibleLLM(LLMConfig(api_key="k"))

    with pytest.raises(LLMError, match="illisible"):
        llm.complete_json("système", "question")


# ---------------------------------------------------------------------------
# Repli quand le modèle principal est indisponible
# ---------------------------------------------------------------------------


def _error_response(request: urllib.request.Request, status: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        request.full_url, status, "Unavailable", {}, io.BytesIO(b'{"detail": "down"}')
    )


def test_primary_unavailable_falls_back_to_secondary_model(monkeypatch) -> None:
    seen_models: list[str] = []

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        model = json.loads(request.data or b"{}")["model"]
        seen_models.append(model)
        if model == "modele-principal":
            raise _error_response(request, 503)
        return _Response(
            json.dumps(
                {
                    "choices": [{"message": {"content": '{"ok": true}'}}],
                    "usage": {"prompt_tokens": 30, "completion_tokens": 12},
                }
            ).encode()
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    config = LLMConfig(
        api_key="nvapi-secret",
        model="modele-principal",
        fallback_model="modele-repli",
    )
    llm = OpenAICompatibleLLM(config)

    result = llm.complete_json("système", "question")

    assert result == {"ok": True}
    assert seen_models == ["modele-principal", "modele-repli"]
    assert llm.last_model == "modele-repli"
    assert llm.last_fallback_used is True
    assert llm.last_attempt_errors == [
        {
            "model": "modele-principal",
            "error": "Le fournisseur a refusé la requête (HTTP 503).",
        }
    ]
    assert llm.last_usage == {"prompt_tokens": 30, "completion_tokens": 12}
    assert "nvapi-secret" not in repr(llm.last_attempt_errors)


def test_auth_error_does_not_trigger_the_fallback(monkeypatch) -> None:
    seen_models: list[str] = []

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        seen_models.append(json.loads(request.data or b"{}")["model"])
        raise _error_response(request, 401)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(
        LLMConfig(api_key="k", model="principal", fallback_model="repli")
    )

    with pytest.raises(LLMAuthError):
        llm.complete_json("système", "question")

    assert seen_models == ["principal"]
    assert llm.last_fallback_used is False
    assert llm.last_model == "principal"
    assert llm.last_attempt_errors == []


def test_when_both_models_are_unavailable_the_last_error_is_raised(monkeypatch) -> None:
    seen_models: list[str] = []

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        seen_models.append(json.loads(request.data or b"{}")["model"])
        raise _error_response(request, 503)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(
        LLMConfig(api_key="k", model="principal", fallback_model="repli")
    )

    with pytest.raises(LLMUnavailable, match="HTTP 503"):
        llm.complete_json("système", "question")

    assert seen_models == ["principal", "repli"]
    assert llm.last_model == "repli"
    assert llm.last_fallback_used is True
    assert [item["model"] for item in llm.last_attempt_errors] == ["principal", "repli"]


def test_fallback_can_be_disabled(monkeypatch) -> None:
    seen_models: list[str] = []

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        seen_models.append(json.loads(request.data or b"{}")["model"])
        raise _error_response(request, 503)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(
        LLMConfig(api_key="k", model="principal", fallback_model=None)
    )

    with pytest.raises(LLMUnavailable):
        llm.complete_json("système", "question")

    assert seen_models == ["principal"]
    assert llm.last_fallback_used is False


def test_same_primary_and_fallback_model_is_called_once(monkeypatch) -> None:
    seen_models: list[str] = []

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        seen_models.append(json.loads(request.data or b"{}")["model"])
        raise _error_response(request, 503)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(
        LLMConfig(api_key="k", model="unique", fallback_model="unique")
    )

    with pytest.raises(LLMUnavailable):
        llm.complete_json("système", "question")

    assert seen_models == ["unique"]
    assert llm.last_fallback_used is False


def test_timeout_triggers_the_fallback(monkeypatch) -> None:
    seen_models: list[str] = []

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        model = json.loads(request.data or b"{}")["model"]
        seen_models.append(model)
        if model == "principal":
            raise TimeoutError("slow")
        return _Response(_envelope('{"ok": true}'))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(
        LLMConfig(api_key="k", model="principal", fallback_model="repli")
    )

    assert llm.complete_json("système", "question") == {"ok": True}
    assert seen_models == ["principal", "repli"]
    assert llm.last_fallback_used is True
    assert "n'a pas répondu" in llm.last_attempt_errors[0]["error"]


def test_primary_and_fallback_use_their_own_timeouts(monkeypatch) -> None:
    """Le principal reste à 30 s, le repli utilise 120 s ; D4 compte les deux."""
    seen_timeouts: list[tuple[str, float]] = []

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        model = json.loads(request.data or b"{}")["model"]
        seen_timeouts.append((model, timeout))
        if model == "principal":
            raise TimeoutError("slow")
        return _Response(_envelope('{"ok": true}'))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(
        LLMConfig(api_key="k", model="principal", fallback_model="repli")
    )

    assert llm.complete_json("système", "question") == {"ok": True}
    assert seen_timeouts == [("principal", 30.0), ("repli", 120.0)]
    assert [item["model"] for item in llm.last_attempts] == ["principal", "repli"]
    assert llm.last_attempts[0]["status"] == "error"
    assert llm.last_attempts[0]["error_kind"] == "provider_timeout"
    assert "30 s" in llm.last_attempts[0]["error"]
    assert llm.last_attempts[1]["status"] == "ok"
    assert llm.last_fallback_used is True


def test_fallback_timeout_is_configurable_and_used_in_the_error(monkeypatch) -> None:
    seen_timeouts: list[float] = []

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        seen_timeouts.append(timeout)
        raise TimeoutError("slow")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(
        LLMConfig(
            api_key="k",
            model="principal",
            fallback_model="repli",
            timeout_s=30.0,
            fallback_timeout_s=90.0,
        )
    )

    with pytest.raises(LLMError, match="90 s"):
        llm.complete_json("système", "question")

    assert seen_timeouts == [30.0, 90.0]
    assert len(llm.last_attempts) == 2


def test_invalid_response_does_not_trigger_the_fallback(monkeypatch) -> None:
    seen_models: list[str] = []

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        seen_models.append(json.loads(request.data or b"{}")["model"])
        return _Response(_envelope("pas du json"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(
        LLMConfig(api_key="k", model="principal", fallback_model="repli")
    )

    with pytest.raises(LLMInvalidResponse):
        llm.complete_json("système", "question")

    assert seen_models == ["principal"]
    assert llm.last_fallback_used is False


# ---------------------------------------------------------------------------
# D4 : chaque tentative fournisseur réelle est connue du client
# ---------------------------------------------------------------------------


def test_config_reads_documented_price_variables_and_fallback_prices(
    monkeypatch,
) -> None:
    monkeypatch.setenv("LLM_API_KEY", "k")
    for name in (
        "LLM_PRICE_INPUT_PER_M",
        "LLM_PRICE_OUTPUT_PER_M",
        "LLM_FALLBACK_PRICE_INPUT_PER_M",
        "LLM_FALLBACK_PRICE_OUTPUT_PER_M",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM_PRICE_INPUT_PER_1M", "1.5")
    monkeypatch.setenv("LLM_PRICE_OUTPUT_PER_1M", "3")
    monkeypatch.setenv("LLM_FALLBACK_PRICE_INPUT_PER_1M", "0.5")
    monkeypatch.setenv("LLM_FALLBACK_PRICE_OUTPUT_PER_1M", "1")

    config = LLMConfig.from_env()

    assert config.price_input_per_m == 1.5
    assert config.price_output_per_m == 3.0
    assert config.fallback_price_input_per_m == 0.5
    assert config.fallback_price_output_per_m == 1.0


def test_config_keeps_legacy_price_variable_alias(monkeypatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.delenv("LLM_PRICE_INPUT_PER_1M", raising=False)
    monkeypatch.delenv("LLM_PRICE_OUTPUT_PER_1M", raising=False)
    monkeypatch.setenv("LLM_PRICE_INPUT_PER_M", "2")
    monkeypatch.setenv("LLM_PRICE_OUTPUT_PER_M", "4")

    config = LLMConfig.from_env()

    assert config.price_input_per_m == 2.0
    assert config.price_output_per_m == 4.0


def test_each_failed_attempt_is_recorded_without_usage(monkeypatch) -> None:
    def fake_urlopen(request: urllib.request.Request, timeout=None):
        model = json.loads(request.data or b"{}")["model"]
        if model == "principal":
            raise _error_response(request, 503)
        return _Response(_envelope('{"ok": true}'))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(
        LLMConfig(api_key="k", model="principal", fallback_model="repli")
    )

    assert llm.complete_json("système", "question") == {"ok": True}

    assert [(item["model"], item["status"]) for item in llm.last_attempts] == [
        ("principal", "error"),
        ("repli", "ok"),
    ]
    assert llm.last_attempts[0]["usage"] is None
    assert llm.last_attempts[0]["error_kind"] == "provider_unavailable"
    assert llm.last_attempts[1]["usage"] is None


def test_attempt_guard_runs_before_each_network_request(monkeypatch) -> None:
    seen_models: list[str] = []
    guard_calls: list[str] = []

    def fake_urlopen(request: urllib.request.Request, timeout=None):
        seen_models.append(json.loads(request.data or b"{}")["model"])
        raise _error_response(request, 503)

    class GuardStop(RuntimeError):
        pass

    def guard(model: str) -> None:
        guard_calls.append(model)
        if model == "repli":
            raise GuardStop("budget épuisé")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    llm = OpenAICompatibleLLM(
        LLMConfig(api_key="k", model="principal", fallback_model="repli")
    )
    llm.set_attempt_guard(guard)

    with pytest.raises(GuardStop):
        llm.complete_json("système", "question")

    assert seen_models == ["principal"]
    assert guard_calls == ["principal", "repli"]
    assert len(llm.last_attempts) == 1
    assert llm.last_attempts[0]["model"] == "principal"
    assert llm.last_fallback_used is False


def test_invalid_content_after_usage_keeps_the_attempt_usage(monkeypatch) -> None:
    body = json.dumps(
        {
            "choices": [{"message": {"content": "pas du json"}}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 3},
        }
    ).encode()

    monkeypatch.setattr(
        urllib.request, "urlopen", lambda request, timeout=None: _Response(body)
    )
    llm = OpenAICompatibleLLM(
        LLMConfig(api_key="k", model="principal", fallback_model="repli")
    )

    with pytest.raises(LLMInvalidResponse):
        llm.complete_json("système", "question")

    assert len(llm.last_attempts) == 1
    attempt = llm.last_attempts[0]
    assert attempt["status"] == "error"
    assert attempt["error_kind"] == "provider_invalid_response"
    assert attempt["usage"] == {"prompt_tokens": 7, "completion_tokens": 3}
    assert llm.last_fallback_used is False
