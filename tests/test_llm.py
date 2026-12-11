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

from agent.core.llm.base import LLMConfig, LLMError, LLMNotConfigured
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
