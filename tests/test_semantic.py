"""Registre sémantique : une seule définition par indicateur, versionnée et statuée.

Ces tests portent sur le contrat, pas sur un indicateur en particulier : le
registre doit refuser une définition incomplète, un doublon d'alias, et ne jamais
présenter comme utilisable un indicateur sans outil.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import pytest

from agent.core import semantic
from agent.core.semantic import MeasureDefinition
from agent.core.types import ToolInputError
from agent.packs.olist import schema


def _definition(**overrides) -> MeasureDefinition:
    payload = {
        "id": "test_measure",
        "domain": "test",
        "label": "Mesure de test",
        "status": "implemented",
        "version": 1,
        "owner": "test",
        "formula": "SUM(x)",
        "grain": "order",
        "unit": "count",
        "required_columns": ("orders.x",),
        "source": "source_test",
    }
    payload.update(overrides)
    return MeasureDefinition(**payload)


# ---------------------------------------------------------------------------
# Source unique
# ---------------------------------------------------------------------------


def test_schema_measures_derive_from_the_registry() -> None:
    assert schema.MEASURES == semantic.implemented_definitions(domain="olist")
    assert set(schema.MEASURES) == {
        "revenue",
        "freight",
        "order_count",
    }


def test_registry_is_consistent_with_sources_and_tools() -> None:
    assert semantic.consistency_problems() == ()


def test_revenue_is_versioned_and_implemented() -> None:
    revenue = semantic.get_measure("revenue")

    assert revenue.usable
    assert revenue.version >= 1
    assert revenue.owner
    assert revenue.valid_from
    assert revenue.formula == "SUM(order_items.price)"
    assert revenue.unit == "BRL"
    assert revenue.grain == "order_item"
    assert revenue.required_columns


def test_deprecated_alias_resolves_to_the_canonical_measure() -> None:
    assert semantic.get_measure("total_orders").id == "order_count"
    assert semantic.get_measure("CA").id == "revenue"
    assert semantic.get_measure("chiffre d'affaires").id == "revenue"


def test_unknown_measure_names_the_known_ones() -> None:
    with pytest.raises(semantic.UnknownMeasureError, match="revenue"):
        semantic.get_measure("ebitda")


# ---------------------------------------------------------------------------
# Refus des définitions ambiguës
# ---------------------------------------------------------------------------


def test_duplicate_identifier_is_refused() -> None:
    with pytest.raises(ValueError, match="déjà enregistré"):
        semantic.register_measure(_definition(id="revenue"))


def test_duplicate_alias_is_refused() -> None:
    with pytest.raises(ValueError, match="déjà utilisé"):
        semantic.register_measure(
            _definition(id="another_revenue", aliases=("chiffre d'affaires",))
        )


def test_unknown_status_is_refused() -> None:
    with pytest.raises(ValueError, match="statut inconnu"):
        semantic.register_measure(_definition(id="x1", status="published"))


def test_implemented_measure_requires_a_source_and_columns() -> None:
    with pytest.raises(ValueError, match="required_columns"):
        semantic.register_measure(_definition(id="x2", required_columns=()))


def test_non_implemented_measure_may_omit_the_formula_detail() -> None:
    definition = _definition(
        id="x3",
        status="unavailable",
        required_columns=(),
        source=None,
        notes="donnée absente",
    )
    # L'absence de données est un état légitime, pas une définition incomplète.
    assert definition.usable is False


def test_loader_refuses_an_unknown_field(tmp_path) -> None:
    path = tmp_path / "measures.json"
    path.write_text(
        json.dumps({"measures": [{**_definition().__dict__, "unexpected": 1}]}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="inconnu"):
        semantic.load_measures(path)


# ---------------------------------------------------------------------------
# Utilisation : refus explicite, prompt borné
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("measure_id", ["gross_margin", "average_ticket"])
def test_non_implemented_measure_is_refused_at_execution(measure_id: str) -> None:
    with pytest.raises(ToolInputError, match="non disponible"):
        semantic.require_implemented(measure_id)


def test_unavailable_indicator_is_detected_in_a_question() -> None:
    mentions = semantic.unavailable_mentions("Compare la MARGE BRUTE du T1 et du T2")

    assert [definition.id for definition in mentions] == ["gross_margin"]


def test_available_indicator_is_not_flagged() -> None:
    assert semantic.unavailable_mentions("compare le revenu du T1 et du T2") == ()


def test_prompt_block_is_versioned_and_names_what_is_missing() -> None:
    block = semantic.prompt_block("olist_postgres")

    assert "revenue v1" in block
    assert "SUM(order_items.price)" in block
    assert "gross_margin" in block
    assert "Indicateurs non disponibles" in block
    # Un indicateur d'un autre domaine n'est pas proposé au modèle Olist.
    assert "project_completion_rate" not in block


# ---------------------------------------------------------------------------
# Cohérence : un outil et une définition doivent se correspondre
# ---------------------------------------------------------------------------


@dataclass
class _FakeTool:
    name: str
    measures: tuple[str, ...]


@dataclass
class _FakeSource:
    id: str


def test_consistency_flags_implemented_measure_without_tool() -> None:
    problems = semantic.consistency_problems(
        measures=[_definition(id="m1")],
        tools=[],
        sources=[_FakeSource(id="source_test")],
    )

    assert any("aucun outil" in problem for problem in problems)


def test_consistency_flags_tool_producing_an_undeclared_measure() -> None:
    problems = semantic.consistency_problems(
        measures=[],
        tools=[_FakeTool(name="ghost_tool", measures=("ghost",))],
        sources=[],
    )

    assert any("non défini" in problem and "ghost" in problem for problem in problems)


def test_consistency_flags_a_tool_producing_a_non_implemented_measure() -> None:
    problems = semantic.consistency_problems(
        measures=[
            _definition(
                id="m2",
                status="unavailable",
                required_columns=(),
                source=None,
            )
        ],
        tools=[_FakeTool(name="tool_m2", measures=("m2",))],
        sources=[],
    )

    assert any("un outil le produit" in problem for problem in problems)
