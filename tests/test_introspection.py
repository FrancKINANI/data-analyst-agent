"""Introspection de schéma : bornée, sur métadonnées seulement, source autorisée.

Les tests unitaires vérifient les refus **avant** toute connexion. Les tests `db`
vérifient le comportement réel sur PostgreSQL : aucune ligne métier n'est lue, la
liste des tables reste celle du registre, et la troncature est signalée.
"""

from __future__ import annotations

import pytest

from agent.core import introspection
from agent.core.registry import get_source
from agent.core.types import ToolInputError, UnknownSourceError

METADATA_KEYS = {"table", "columns", "constraints"}
COLUMN_KEYS = {
    "name",
    "type",
    "not_null",
    "default",
    "comment",
    "primary_key",
}


def test_unknown_source_is_refused_before_connecting(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("aucune connexion ne doit être ouverte")

    monkeypatch.setattr(introspection, "connect", forbidden)

    with pytest.raises(UnknownSourceError):
        introspection.describe_schema("source_inconnue")


def test_table_outside_the_allowlist_is_refused_before_connecting(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("aucune connexion ne doit être ouverte")

    monkeypatch.setattr(introspection, "connect", forbidden)

    with pytest.raises(ToolInputError, match="hors du périmètre"):
        introspection.describe_schema("olist_postgres", table="public.pg_user")


def test_invalid_row_bound_is_refused() -> None:
    with pytest.raises(ToolInputError, match="max_rows"):
        introspection.describe_schema("olist_postgres", table="olist.orders", max_rows=0)


@pytest.mark.db
def test_describe_schema_reads_metadata_only(olist_dsn: str) -> None:
    result = introspection.describe_schema("olist_postgres", dsn=olist_dsn)
    names = {row["table"] for row in result.rows}

    assert result.tool == "describe_schema"
    assert result.trace["provider"] == "olist_postgres"
    # Aucune requête métier n'a été exécutée : rien à présenter comme preuve SQL.
    assert result.trace["sql_generated"] is None
    assert result.trace["row_limit"] >= 1

    allowed = get_source("olist_postgres").allowed_tables
    assert names <= set(allowed), "l'introspection ne sort jamais du périmètre déclaré"
    assert "olist.orders" in names

    for row in result.rows:
        assert set(row) == METADATA_KEYS
        for column in row["columns"]:
            assert set(column) == COLUMN_KEYS
        for constraint in row["constraints"]:
            assert set(constraint) == {"name", "type", "definition"}


@pytest.mark.db
def test_describe_one_table_returns_only_that_table(olist_dsn: str) -> None:
    result = introspection.describe_schema(
        "olist_postgres", table="olist.orders", dsn=olist_dsn
    )

    assert [row["table"] for row in result.rows] == ["olist.orders"]
    columns = {column["name"]: column for column in result.rows[0]["columns"]}
    assert columns["order_id"]["primary_key"] is True
    assert columns["status"]["type"] == "text"
    assert any(
        constraint["type"] == "primary_key" for constraint in result.rows[0]["constraints"]
    )


@pytest.mark.db
def test_metadata_is_bounded_and_truncation_is_visible(olist_dsn: str) -> None:
    result = introspection.describe_schema("olist_postgres", dsn=olist_dsn, max_rows=1)

    assert result.trace["truncated"] is True
    assert result.trace["row_limit"] == 1
    assert any("tronquées" in warning for warning in result.warnings)
    assert len(result.rows) == 1
