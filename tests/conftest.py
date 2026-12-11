"""Configuration commune : packs chargés une fois, faux modèle, saut des tests DB.

Les tests unitaires ne demandent ni base, ni clé d'API. Les tests marqués `db`
sont ignorés tant que `OLIST_TEST_DSN` n'est pas défini : la suite reste verte
sur une machine sans PostgreSQL.
"""

from __future__ import annotations

import os

import pytest

import agent
from agent.core.llm.base import LLMError

# Les packs déclarent leurs sources et outils au chargement. Sans cela, aucun
# test de découverte, de registre ou d'outil n'aurait de contenu.
agent.load_packs()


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


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Saute les tests `db` d'emblée quand aucun DSN n'est fourni."""
    if os.environ.get("OLIST_TEST_DSN", "").strip():
        return
    skip = pytest.mark.skip(reason="OLIST_TEST_DSN non défini : test d'intégration ignoré.")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)
