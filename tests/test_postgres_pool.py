"""N5 : un pool saturé ou une base arrêtée est une erreur de dépendance.

La campagne du 2026-12-13 a produit trois runs `failed` en `PoolTimeout` (30 s)
après un redémarrage de PostgreSQL, puis un `422` avec le texte brut du pilote
lorsque la base était arrêtée. Ces tests fixent le comportement attendu :
tentative de connexion bornée, erreur typée côté noyau, `503` côté HTTP.

La reconstruction automatique du pool n'est pas ajoutée : la cause exacte n'a
pas été reproduite (voir le rapport E2E, N5).
"""

from __future__ import annotations

import psycopg
import psycopg_pool
import pytest

from agent.core import postgres
from agent.core.types import SourceUnavailable
from agent.packs.olist.source import OLIST


def test_pool_bounds_the_connection_attempt(monkeypatch) -> None:
    captured: dict = {}

    class FakePool:
        def __init__(self, conninfo, **kwargs) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(psycopg_pool, "ConnectionPool", FakePool)
    saved = dict(postgres._POOLS)
    postgres._POOLS.clear()
    try:
        postgres.get_pool(OLIST)
    finally:
        postgres._POOLS.clear()
        postgres._POOLS.update(saved)

    assert captured["kwargs"]["connect_timeout"] == 5
    assert captured["timeout"] == 30.0


@pytest.mark.parametrize(
    "error",
    [
        psycopg_pool.PoolTimeout("couldn't get a connection after 30.00 sec"),
        psycopg.OperationalError("server closed the connection unexpectedly"),
    ],
)
def test_driver_failure_becomes_a_source_error(monkeypatch, error) -> None:
    class BrokenPool:
        def connection(self):
            raise error

    monkeypatch.setattr(postgres, "get_pool", lambda source, dsn=None: BrokenPool())

    with pytest.raises(SourceUnavailable) as caught:
        with postgres.connect(OLIST):
            pass

    assert "server closed" not in str(caught.value)
    assert "30.00 sec" not in str(caught.value)


def test_source_unavailable_returns_503(api, api_module, monkeypatch) -> None:
    def unavailable(_run_id: str):
        raise SourceUnavailable("La source de données n'a pas répondu.")

    monkeypatch.setattr(api_module.run_store, "load", unavailable)

    response = api.get("/api/runs/inconnu")

    assert response.status_code == 503, response.text
    assert "postgresql://" not in response.text
