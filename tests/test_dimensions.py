"""Dimensions versionnées : une colonne déclarée, un fragment SQL cohérent.

Une dimension n'est pas un calcul : c'est un axe de regroupement. Le registre dit
laquelle, le code fournit le fragment, et une dimension non déclarée est refusée
avant toute requête.
"""

from __future__ import annotations

import pytest

from agent.core import semantic
from agent.core.types import ToolInputError, ToolResult
from agent.packs.olist import dimensions

CATEGORY_SQL = "coalesce(pc.category_name, %(unknown_bucket)s)"
STATE_SQL = "coalesce(c.state, %(unknown_bucket)s)"


def test_registry_exposes_category_and_state() -> None:
    ids = {definition.id for definition in semantic.all_dimensions(domain="olist")}

    assert ids == {"category", "customer_state"}
    for definition in semantic.all_dimensions():
        assert definition.usable
        assert definition.version >= 1
        assert definition.owner
        assert "." in definition.column
        assert definition.unknown_bucket


def test_dimension_alias_resolves() -> None:
    assert semantic.get_dimension("catégorie").id == "category"
    assert semantic.get_dimension("etat").id == "customer_state"


def test_unknown_dimension_is_refused_with_the_known_ones() -> None:
    with pytest.raises(semantic.UnknownDimensionError, match="category"):
        semantic.get_dimension("seller")


def test_duplicate_dimension_is_refused() -> None:
    existing = semantic.get_dimension("category")

    with pytest.raises(ValueError, match="déjà enregistrée"):
        semantic.register_dimension(existing)


def test_api_exposes_versioned_dimensions(api) -> None:
    payload = api.get("/api/metrics").json()["dimensions"]

    assert payload["category"]["version"] == 1
    assert payload["category"]["column"] == "products.category_name"
    assert payload["customer_state"]["unknown_bucket"] == "État inconnu"


# ---------------------------------------------------------------------------
# Fragments SQL
# ---------------------------------------------------------------------------


def _capture(monkeypatch, dimension: str) -> tuple[str, dict]:
    captured: dict = {}

    def fake_execute(source, sql, params, **kwargs):
        captured.update(sql=sql, params=params, payload=kwargs.get("payload"))
        return ToolResult(tool=kwargs["tool"], rows=[], trace={})

    monkeypatch.setattr("agent.core.postgres.execute", fake_execute)
    dimensions.get_dimension_distribution(dimension, "2017-01-01", "2017-12-31")
    return captured["sql"], captured["params"]


def test_category_fragment_keeps_unknown_products(monkeypatch) -> None:
    sql, params = _capture(monkeypatch, "category")

    assert CATEGORY_SQL in sql
    assert "LEFT JOIN olist.products p" in sql
    assert "LEFT JOIN olist.product_category pc" in sql
    assert params["unknown_bucket"] == "catégorie inconnue"
    assert "SUM(i.price)" in sql


def test_state_fragment_uses_the_one_to_one_join(monkeypatch) -> None:
    sql, params = _capture(monkeypatch, "customer_state")

    assert STATE_SQL in sql
    assert "JOIN olist.customers c ON c.customer_id = o.customer_id" in sql
    assert params["unknown_bucket"] == "État inconnu"
    assert "COUNT(DISTINCT i.order_id)" in sql


def test_undeclared_dimension_is_refused_before_any_query(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("aucune connexion ne doit être ouverte")

    monkeypatch.setattr("agent.core.postgres.execute", forbidden)

    with pytest.raises(semantic.UnknownDimensionError):
        dimensions.get_dimension_distribution("seller", "2017-01-01", "2017-12-31")
