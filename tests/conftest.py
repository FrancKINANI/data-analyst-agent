"""Configuration commune : packs chargés une fois, faux modèle, saut des tests DB.

Les tests unitaires ne demandent ni base, ni clé d'API. Les tests marqués `db`
sont ignorés tant que `OLIST_TEST_DSN` n'est pas défini : la suite reste verte
sur une machine sans PostgreSQL.
"""

from __future__ import annotations

import importlib
import os

import pytest

import agent
from agent.core.llm.base import LLMError

# Les packs déclarent leurs sources et outils au chargement. Sans cela, aucun
# test de découverte, de registre ou d'outil n'aurait de contenu.
agent.load_packs()


@pytest.fixture()
def api_module(tmp_path, monkeypatch):
    """Application isolée : runs, spans et conversations dans un dossier temporaire."""
    monkeypatch.setenv("RUNS_DB", str(tmp_path / "runs.sqlite3"))
    monkeypatch.setenv("SPANS_FILE", str(tmp_path / "spans.jsonl"))
    monkeypatch.setenv("CONVERSATIONS_DB", str(tmp_path / "conversations.sqlite3"))
    monkeypatch.setenv("BUDGET_DB", str(tmp_path / "budget.sqlite3"))
    monkeypatch.setenv("API_ACCESS_TOKEN", "test-only-token")
    monkeypatch.setenv("API_USER_ID", "local-dev")
    monkeypatch.setenv("API_TENANT_ID", "local")
    monkeypatch.setenv("API_ROLES", "admin,analyst")

    import api.main as module

    module = importlib.reload(module)
    yield module
    module.run_store.close()
    module.conversation_store.close()


@pytest.fixture()
def api(api_module):
    """Client HTTP branché sur une application isolée."""
    from fastapi.testclient import TestClient

    with TestClient(
        api_module.app,
        headers={"Authorization": "Bearer test-only-token"},
    ) as client:
        yield client


class FakeLLM:
    """Client déterministe : renvoie une charge utile fixe ou lève une erreur."""

    def __init__(self, payload: dict | None = None, error: Exception | None = None) -> None:
        self.payload = payload
        self.error = error
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str) -> dict:
        self.calls.append((system, user))
        if self.error is not None:
            raise self.error
        assert self.payload is not None
        return dict(self.payload)


@pytest.fixture()
def make_llm():
    """Fabrique un faux modèle : `make_llm(payload=...)` ou `make_llm(error=...)`."""

    def factory(payload: dict | None = None, error: Exception | None = None) -> FakeLLM:
        if payload is None and error is None:
            error = LLMError("réponse factice")
        return FakeLLM(payload=payload, error=error)

    return factory


@pytest.fixture(scope="session")
def olist_dsn() -> str:
    """DSN de la base de test, fourni explicitement par l'opérateur ou la CI."""
    dsn = os.environ.get("OLIST_TEST_DSN", "").strip()
    if not dsn:
        pytest.skip("OLIST_TEST_DSN non défini : tests d'intégration ignorés.")
    return dsn


def pytest_collection_modifyitems(config, items: list[pytest.Item]) -> None:
    """Saute `db` sans DSN et les essais réels `llm` sans sélection explicite.

    `-m llm` est le seul opt-in : une clé présente dans l'environnement ne doit
    pas faire appeler le fournisseur par une suite ordinaire (`-m "not db"` ou
    sans filtre).
    """
    markexpr = (config.option.markexpr or "").strip()
    llm_opt_in = "llm" in markexpr and "not llm" not in markexpr
    skip_db = pytest.mark.skip(
        reason="OLIST_TEST_DSN non défini : test d'intégration ignoré."
    )
    skip_llm = pytest.mark.skip(
        reason="Essai réel : sélectionner explicitement avec -m llm."
    )
    has_dsn = bool(os.environ.get("OLIST_TEST_DSN", "").strip())
    for item in items:
        if not has_dsn and "db" in item.keywords:
            item.add_marker(skip_db)
        if "llm" in item.keywords and not llm_opt_in:
            item.add_marker(skip_llm)
