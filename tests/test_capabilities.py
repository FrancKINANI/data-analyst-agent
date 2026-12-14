"""Catalogue de capacités : fermé, borné, validé avant exécution.

Le modèle ne doit pouvoir choisir que ce qui est déclaré, avec des arguments
déclarés. Une capacité d'introspection reste bornée aux tables autorisées, même
quand elle est sélectionnée dynamiquement.
"""

from __future__ import annotations

import pytest

from agent.core import capabilities
from agent.core.capabilities import Capability
from agent.core.types import ToolInputError, ToolResult


def test_catalogue_exposes_introspection_and_analysis() -> None:
    names = {capability.name for capability in capabilities.all_capabilities()}

    assert {"describe_schema", "revenue_comparison"} <= names
    assert capabilities.get_capability("describe_schema").kind == "inspection"
    assert capabilities.get_capability("revenue_comparison").kind == "analysis"


def test_catalogue_payload_never_exposes_handlers() -> None:
    payload = capabilities.catalogue_payload()

    for entry in payload:
        assert set(entry) == {
            "name",
            "kind",
            "description",
            "inputs",
            "source_id",
            "measures",
            "executable",
        }
        assert "handler" not in entry
    assert any(entry["inputs"] for entry in payload)


def test_prompt_lists_every_capability_with_its_arguments() -> None:
    prompt = capabilities.capability_prompt()

    assert "describe_schema" in prompt
    assert "source_id" in prompt
    assert "revenue_comparison" in prompt
    assert "catalogue fermé" in prompt


def test_unknown_capability_is_refused_with_the_open_choices() -> None:
    with pytest.raises(ToolInputError, match="describe_schema"):
        capabilities.get_capability("write_everything")


def test_duplicate_capability_is_refused() -> None:
    with pytest.raises(ValueError, match="déjà enregistrée"):
        capabilities.register_capability(
            Capability(
                name="describe_schema",
                kind="inspection",
                description="doublon",
            )
        )


def test_conversation_is_a_documented_fourth_kind() -> None:
    """ADR-018 : `converse` est une capacité de dialogue, pas d'exécution."""
    assert capabilities.KINDS == (
        "analysis",
        "inspection",
        "discovery",
        "conversation",
    )
    converse = capabilities.get_capability("converse")
    assert converse.kind == "conversation"
    assert converse.handler is None
    assert converse.measures == ()
    assert capabilities.catalogue_payload()
    entry = next(
        item for item in capabilities.catalogue_payload() if item["name"] == "converse"
    )
    assert entry["executable"] is False


def test_unknown_kind_is_refused() -> None:
    with pytest.raises(ValueError, match="type inconnu"):
        capabilities.register_capability(
            Capability(name="x", kind="admin", description="non")
        )


# ---------------------------------------------------------------------------
# Validation des arguments
# ---------------------------------------------------------------------------


def test_inspection_requires_a_registered_source() -> None:
    with pytest.raises(ToolInputError, match="source_id"):
        capabilities.validate_selection("describe_schema")


def test_unknown_source_is_refused_as_a_selection_error() -> None:
    with pytest.raises(ToolInputError, match="Source inconnue"):
        capabilities.validate_selection("describe_schema", source_id="inconnue")


def test_table_outside_the_allowlist_is_refused_before_execution() -> None:
    with pytest.raises(ToolInputError, match="hors du périmètre"):
        capabilities.validate_selection(
            "describe_schema", source_id="olist_postgres", table="public.pg_user"
        )


def test_valid_selection_returns_only_declared_arguments() -> None:
    arguments = capabilities.validate_selection(
        "describe_schema", source_id="olist_postgres", table="olist.orders"
    )

    assert arguments == {"source_id": "olist_postgres", "table": "olist.orders"}


def test_analysis_capability_is_not_validated_here() -> None:
    with pytest.raises(ToolInputError, match="parcours dédié"):
        capabilities.validate_selection("revenue_comparison", source_id="olist_postgres")


def test_conversation_capability_is_not_executed_here() -> None:
    with pytest.raises(ToolInputError, match="parcours dédié"):
        capabilities.validate_selection("converse")


def test_extra_arguments_are_not_accepted() -> None:
    capability = capabilities.get_capability("describe_schema")

    assert capability.accepts({"dsn": "postgresql://secret"}) is False
    assert capability.accepts({"source_id": "olist_postgres"}) is True


# ---------------------------------------------------------------------------
# Exécution
# ---------------------------------------------------------------------------


def test_execute_refuses_an_analysis_capability() -> None:
    with pytest.raises(ToolInputError, match="pas exécutable"):
        capabilities.execute_capability({"name": "revenue_comparison"})


def test_execute_runs_introspection_with_bounded_arguments(monkeypatch) -> None:
    captured: dict = {}

    def fake_describe_schema(source_id, *, table=None, **kwargs):
        captured.update(source_id=source_id, table=table, kwargs=kwargs)
        return ToolResult(
            tool="describe_schema",
            rows=[{"table": "olist.orders", "columns": [], "constraints": []}],
            trace={"tool": "describe_schema"},
        )

    monkeypatch.setattr(capabilities, "describe_schema", fake_describe_schema)

    result = capabilities.execute_capability(
        {"name": "describe_schema", "source_id": "olist_postgres", "table": "olist.orders"}
    )

    assert captured == {
        "source_id": "olist_postgres",
        "table": "olist.orders",
        "kwargs": {},
    }
    assert result.rows[0]["table"] == "olist.orders"


def test_execute_refuses_an_undeclared_argument_before_running(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("l'outil ne doit pas être appelé")

    monkeypatch.setattr(capabilities, "describe_schema", forbidden)

    with pytest.raises(ToolInputError, match="non autorisés"):
        capabilities.execute_capability(
            {
                "name": "describe_schema",
                "source_id": "olist_postgres",
                "dsn": "postgresql://secret",
            }
        )
