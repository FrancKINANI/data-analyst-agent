"""Interprétation d'une question en périodes (T008).

Le modèle ne produit que des paramètres ; tout ce qui sort du domaine est
refusé. Aucun test ici n'appelle le réseau : le client est injecté.
"""

from __future__ import annotations

import pytest

from agent.core.llm.base import (
    LLMError,
    LLMInvalidResponse,
    LLMUnavailable,
)
from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome
from agent.core.types import ToolInputError
from agent.packs.olist import schema
from agent.packs.olist.workflows.interpret_question import (
    CapabilityRequest,
    Clarification,
    EvolutionRequest,
    OrderCountRequest,
    PeriodsRequest,
    QuestionInterpreterStep,
    build_system_prompt,
    interpret_question,
    parse_interpretation,
)

VALID = {
    "clarification_required": False,
    "clarification_question": None,
    "base_start": "2017-01-01",
    "base_end": "2017-03-31",
    "current_start": "2017-04-01",
    "current_end": "2017-06-30",
    "status_filter": None,
    "reasoning": "deux trimestres complets",
}


def payload(**overrides):
    return {**VALID, **overrides}


# ---------------------------------------------------------------------------
# Prompt système
# ---------------------------------------------------------------------------


def test_system_prompt_states_coverage_and_statuses() -> None:
    prompt = build_system_prompt()
    assert schema.COVERAGE_START.isoformat() in prompt
    assert schema.COVERAGE_END.isoformat() in prompt
    assert "canceled" in prompt
    assert "status_filter" in prompt


def test_system_prompt_carries_the_versioned_registry() -> None:
    prompt = build_system_prompt()

    assert "revenue v1" in prompt
    assert "Indicateurs non disponibles" in prompt
    assert "gross_margin" in prompt


def test_unavailable_indicator_is_refused_before_the_model_is_called(make_llm) -> None:
    llm = make_llm(payload=payload())

    result = interpret_question("compare la marge brute du T1 2017 et du T1 2018", llm)

    assert isinstance(result, Clarification)
    assert "n'est pas disponible" in result.question
    assert "gross_margin" in result.question
    assert llm.calls == []


def test_schema_question_becomes_a_validated_capability() -> None:
    result = parse_interpretation(
        {
            "capability": "describe_schema",
            "source_id": "olist_postgres",
            "table": "olist.orders",
            "clarification_required": False,
            "reasoning": "question sur les colonnes",
        }
    )

    assert isinstance(result, CapabilityRequest)
    assert result.name == "describe_schema"
    assert result.arguments == {
        "source_id": "olist_postgres",
        "table": "olist.orders",
    }
    assert result.reasoning == "question sur les colonnes"


def test_unknown_capability_is_refused_with_the_catalogue() -> None:
    with pytest.raises(ToolInputError, match="Capacité inconnue"):
        parse_interpretation(
            {
                "capability": "drop_tables",
                "clarification_required": False,
            }
        )


def test_schema_capability_requires_a_source() -> None:
    with pytest.raises(ToolInputError, match="source_id"):
        parse_interpretation(
            {
                "capability": "describe_schema",
                "clarification_required": False,
            }
        )


def test_step_routes_a_capability_selection_to_the_capability_step(make_llm) -> None:
    llm = make_llm(
        payload={
            "capability": "describe_schema",
            "source_id": "olist_postgres",
            "table": "olist.orders",
            "clarification_required": False,
            "reasoning": "colonnes demandées",
        }
    )
    state = RunState(question="quelles colonnes dans olist.orders ?")

    outcome = QuestionInterpreterStep(llm=llm).run(state)

    assert outcome.outcome is Outcome.CONTINUE
    assert state.data["next"] == "capability"
    assert state.data["capability"] == {
        "name": "describe_schema",
        "source_id": "olist_postgres",
        "table": "olist.orders",
    }
    assert "periods" not in state.data


def test_step_turns_an_unavailable_indicator_into_an_explicit_request(make_llm) -> None:
    llm = make_llm(payload=payload())
    step = QuestionInterpreterStep(llm=llm)

    outcome = step.run(RunState(question="compare le taux de retour du T1 2017"))

    assert outcome.outcome is Outcome.NEEDS_INPUT
    assert outcome.message and "return_rate" in outcome.message
    assert llm.calls == []


# ---------------------------------------------------------------------------
# Validation de la sortie du modèle
# ---------------------------------------------------------------------------


def test_valid_payload_becomes_typed_periods() -> None:
    result = parse_interpretation(payload())
    assert isinstance(result, PeriodsRequest)
    assert result.to_periods() == {
        "base": ["2017-01-01", "2017-03-31"],
        "current": ["2017-04-01", "2017-06-30"],
        "status_filter": None,
    }
    assert result.reasoning == "deux trimestres complets"


def test_status_is_normalised_to_lowercase() -> None:
    result = parse_interpretation(payload(status_filter=" DELIVERED "))
    assert isinstance(result, PeriodsRequest)
    assert result.status_filter == "delivered"


def test_clarification_is_returned_when_model_cannot_decide() -> None:
    result = parse_interpretation(
        payload(
            clarification_required=True,
            clarification_question="Quelle période comparer à avril 2017 ?",
        )
    )
    assert result == Clarification("Quelle période comparer à avril 2017 ?")


def test_clarification_without_question_is_refused() -> None:
    with pytest.raises(LLMError, match="sans formuler de question"):
        parse_interpretation(payload(clarification_required=True, clarification_question=None))


def test_non_object_payload_is_refused() -> None:
    with pytest.raises(LLMError, match="n'est pas un objet"):
        parse_interpretation(["2017-01-01"])  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "field", ["base_start", "base_end", "current_start", "current_end"]
)
def test_missing_period_field_becomes_a_clarification(field: str) -> None:
    incomplete = payload()
    incomplete.pop(field)
    result = parse_interpretation(incomplete)
    assert isinstance(result, Clarification)
    assert field in result.question


@pytest.mark.parametrize("value", ["2017-13-01", "01/02/2017", "demain"])
def test_non_iso_date_is_refused(value: str) -> None:
    with pytest.raises(ToolInputError, match="date ISO"):
        parse_interpretation(payload(base_start=value))


def test_reversed_period_is_refused() -> None:
    with pytest.raises(ToolInputError, match="postérieur"):
        parse_interpretation(payload(base_start="2017-03-31", base_end="2017-01-01"))


def test_period_outside_coverage_is_refused() -> None:
    with pytest.raises(ToolInputError, match="hors couverture"):
        parse_interpretation(
            payload(current_start="2019-01-01", current_end="2019-03-31")
        )


def test_period_end_before_coverage_start_is_refused() -> None:
    with pytest.raises(ToolInputError, match="hors couverture"):
        parse_interpretation(
            payload(base_start="2016-01-01", base_end="2016-02-29")
        )


def test_unknown_status_is_refused_with_the_vocabulary() -> None:
    with pytest.raises(ToolInputError, match="Statut inconnu"):
        parse_interpretation(payload(status_filter="refunded"))


def test_empty_question_is_refused_before_calling_the_model(make_llm) -> None:
    llm = make_llm(payload=payload())
    with pytest.raises(ToolInputError, match="vide"):
        interpret_question("   ", llm)
    assert llm.calls == []


# ---------------------------------------------------------------------------
# Étape d'orchestration
# ---------------------------------------------------------------------------


def test_step_without_model_fails_explicitly() -> None:
    outcome = QuestionInterpreterStep().run(RunState(question="compare 2017"))
    assert outcome.outcome is Outcome.FAILED
    assert "Aucun modèle" in (outcome.message or "")


def test_step_retries_on_transient_transport_error(make_llm) -> None:
    llm = make_llm(error=LLMUnavailable("timeout"))
    outcome = QuestionInterpreterStep(llm=llm).run(RunState(question="compare 2017"))
    assert outcome.outcome is Outcome.RETRY
    assert outcome.state.data["failure"]["kind"] == "provider_unavailable"


def test_step_does_not_retry_an_illformed_response(make_llm) -> None:
    llm = make_llm(error=LLMInvalidResponse("pas de JSON"))
    outcome = QuestionInterpreterStep(llm=llm).run(RunState(question="compare 2017"))
    assert outcome.outcome is Outcome.FAILED
    assert outcome.state.data["failure"]["kind"] == "provider_invalid_response"


def test_step_fails_without_retry_on_invalid_parameters(make_llm) -> None:
    llm = make_llm(payload=payload(status_filter="refunded"))
    outcome = QuestionInterpreterStep(llm=llm).run(RunState(question="compare 2017"))
    assert outcome.outcome is Outcome.FAILED
    assert "Statut inconnu" in (outcome.message or "")


def test_step_asks_for_clarification_instead_of_guessing(make_llm) -> None:
    llm = make_llm(
        payload=payload(
            clarification_required=True,
            clarification_question="Quel trimestre ?",
        )
    )
    outcome = QuestionInterpreterStep(llm=llm).run(RunState(question="et le trimestre ?"))
    assert outcome.outcome is Outcome.NEEDS_INPUT
    assert outcome.message == "Quel trimestre ?"
    assert "periods" not in outcome.state.data


def test_step_writes_validated_periods_for_the_next_step(make_llm) -> None:
    llm = make_llm(payload=payload(status_filter="delivered"))
    state = RunState(question="revenu livré T1 vs T2 2017")
    outcome = QuestionInterpreterStep(llm=llm).run(state)

    assert outcome.outcome is Outcome.CONTINUE
    assert outcome.state.data["periods"]["status_filter"] == "delivered"
    assert outcome.state.data["next"] == "revenue_comparison"
    assert outcome.state.data["interpretation"]["reasoning"] == "deux trimestres complets"
    assert outcome.attributes == {
        "capability": "revenue_comparison",
        "base": "2017-01-01→2017-03-31",
        "current": "2017-04-01→2017-06-30",
        "status_filter": "delivered",
        "dimension": None,
    }


# ---------------------------------------------------------------------------
# Décomposition sélectionnable (US2)
# ---------------------------------------------------------------------------


def test_prompt_lists_usable_dimensions_and_the_drivers_capability() -> None:
    prompt = build_system_prompt()

    assert "revenue_drivers" in prompt
    assert "category v1" in prompt
    assert "customer_state v1" in prompt


def test_drivers_selection_resolves_an_alias_to_the_registry_id() -> None:
    result = parse_interpretation(
        payload(capability="revenue_drivers", dimension="catégorie")
    )

    assert isinstance(result, PeriodsRequest)
    assert result.capability == "revenue_drivers"
    assert result.dimension == "category"
    assert result.to_periods()["dimension"] == "category"


def test_drivers_selection_defaults_to_category_when_no_axis_is_named() -> None:
    result = parse_interpretation(payload(capability="revenue_drivers", dimension=None))
    assert isinstance(result, PeriodsRequest)
    assert result.dimension == "category"


def test_unknown_dimension_is_refused() -> None:
    with pytest.raises(ToolInputError, match="Dimension inconnue"):
        parse_interpretation(payload(capability="revenue_drivers", dimension="ville"))


def test_comparison_selection_never_carries_a_dimension() -> None:
    result = parse_interpretation(payload(dimension="customer_state"))
    assert isinstance(result, PeriodsRequest)
    assert result.dimension is None
    assert "dimension" not in result.to_periods()


def test_step_routes_drivers_to_their_own_step(make_llm) -> None:
    llm = make_llm(
        payload=payload(capability="revenue_drivers", dimension="customer_state")
    )
    outcome = QuestionInterpreterStep(llm=llm).run(
        RunState(question="quels États expliquent la variation du T1 2017 au T1 2018 ?")
    )

    assert outcome.outcome is Outcome.CONTINUE
    assert outcome.state.data["next"] == "revenue_drivers"
    assert outcome.state.data["dimension"] == "customer_state"
    assert outcome.state.data["periods"]["dimension"] == "customer_state"


def test_prompt_documents_driver_chart_objectives() -> None:
    prompt = build_system_prompt()

    assert '"objective": null' in prompt
    for objective in ("decomposition", "composition", "segment_comparison"):
        assert objective in prompt
    assert "barres empilées" in prompt
    assert "barres groupées" in prompt


@pytest.mark.parametrize(
    "objective", ["decomposition", "composition", "segment_comparison"]
)
def test_drivers_objective_is_validated_and_kept(objective: str) -> None:
    result = parse_interpretation(
        payload(capability="revenue_drivers", objective=objective)
    )

    assert isinstance(result, PeriodsRequest)
    assert result.objective == objective


def test_unknown_driver_objective_is_refused() -> None:
    with pytest.raises(ToolInputError, match="Objectif de graphique inconnu"):
        parse_interpretation(
            payload(capability="revenue_drivers", objective="pie_chart")
        )


def test_comparison_selection_never_carries_a_driver_objective() -> None:
    result = parse_interpretation(payload(objective="composition"))

    assert isinstance(result, PeriodsRequest)
    assert result.objective is None


def test_step_writes_the_inferred_driver_objective(make_llm) -> None:
    llm = make_llm(
        payload=payload(
            capability="revenue_drivers",
            dimension="category",
            objective="segment_comparison",
        )
    )
    state = RunState(
        question="compare le revenu de chaque catégorie entre le T1 2017 et le T1 2018"
    )

    outcome = QuestionInterpreterStep(llm=llm).run(state)

    assert outcome.outcome is Outcome.CONTINUE
    assert state.data["visualization_objective"] == "segment_comparison"
    assert state.data["interpretation"]["objective"] == "segment_comparison"


def test_step_keeps_an_explicit_client_objective(make_llm) -> None:
    llm = make_llm(
        payload=payload(
            capability="revenue_drivers",
            dimension="category",
            objective="segment_comparison",
        )
    )
    state = RunState(
        question="compare le revenu de chaque catégorie entre le T1 2017 et le T1 2018",
        data={"visualization_objective": "composition"},
    )

    QuestionInterpreterStep(llm=llm).run(state)

    assert state.data["visualization_objective"] == "composition"
    assert state.data["interpretation"]["objective"] == "composition"


# ---------------------------------------------------------------------------
# Évolution mensuelle (incrément 4)
# ---------------------------------------------------------------------------


def test_prompt_lists_the_revenue_evolution_capability() -> None:
    prompt = build_system_prompt()

    assert "revenue_evolution" in prompt
    assert "évolution mensuelle" in prompt


def test_evolution_reads_a_single_period() -> None:
    result = parse_interpretation(
        payload(
            capability="revenue_evolution",
            start_date="2017-01-01",
            end_date="2017-12-31",
            status_filter="DELIVERED",
        )
    )

    assert isinstance(result, EvolutionRequest)
    assert result.capability == "revenue_evolution"
    assert result.start.isoformat() == "2017-01-01"
    assert result.end.isoformat() == "2017-12-31"
    assert result.status_filter == "delivered"
    assert result.to_request() == {
        "start": "2017-01-01",
        "end": "2017-12-31",
        "status_filter": "delivered",
    }


@pytest.mark.parametrize("field", ["start_date", "end_date"])
def test_evolution_missing_period_field_becomes_a_clarification(field: str) -> None:
    incomplete = payload(capability="revenue_evolution")
    incomplete.pop(field, None)
    result = parse_interpretation(incomplete)

    assert isinstance(result, Clarification)
    assert field in result.question


def test_evolution_refuses_reversed_or_out_of_coverage_periods() -> None:
    with pytest.raises(ToolInputError, match="postérieur"):
        parse_interpretation(
            payload(
                capability="revenue_evolution",
                start_date="2017-06-30",
                end_date="2017-01-01",
            )
        )
    with pytest.raises(ToolInputError, match="hors couverture"):
        parse_interpretation(
            payload(
                capability="revenue_evolution",
                start_date="2019-01-01",
                end_date="2019-03-31",
            )
        )


def test_step_routes_evolution_to_its_own_step(make_llm) -> None:
    llm = make_llm(
        payload=(
            payload(
                capability="revenue_evolution",
                start_date="2017-01-01",
                end_date="2017-06-30",
            )
        )
    )
    state = RunState(question="évolution mensuelle du revenu au T1 et T2 2017")

    outcome = QuestionInterpreterStep(llm=llm).run(state)

    assert outcome.outcome is Outcome.CONTINUE
    assert state.data["next"] == "revenue_evolution"
    assert state.data["capability"] == {"name": "revenue_evolution", "dimension": None}
    assert state.data["evolution_request"] == {
        "start": "2017-01-01",
        "end": "2017-06-30",
        "status_filter": None,
    }
    assert state.data["interpretation"]["capability"] == "revenue_evolution"
    assert "periods" not in state.data
    assert outcome.attributes == {
        "capability": "revenue_evolution",
        "start": "2017-01-01",
        "end": "2017-06-30",
        "status_filter": None,
    }


# ---------------------------------------------------------------------------
# Décompte de commandes, top N et correction guidée
# ---------------------------------------------------------------------------


def test_order_count_reads_a_single_period() -> None:
    result = parse_interpretation(
        payload(
            capability="order_count",
            start_date="2017-01-01",
            end_date="2017-12-31",
        )
    )

    assert isinstance(result, OrderCountRequest)
    assert result.start.isoformat() == "2017-01-01"
    assert result.end.isoformat() == "2017-12-31"
    assert result.to_request()["status_filter"] is None


def test_step_records_the_selected_order_count_capability(make_llm) -> None:
    """N4 : le décompte doit laisser sa capacité dans la trace, comme la comparaison."""
    llm = make_llm(
        payload=payload(
            capability="order_count",
            start_date="2017-01-01",
            end_date="2017-12-31",
        )
    )
    state = RunState(question="combien de commandes en 2017 ?")

    outcome = QuestionInterpreterStep(llm=llm).run(state)

    assert outcome.outcome is Outcome.CONTINUE
    assert state.data["capability"]["name"] == "order_count"


def test_order_count_without_a_period_defaults_to_the_full_coverage() -> None:
    """D3 : pas de période explicite → tout l'historique, et c'est signalé."""
    result = parse_interpretation(payload(capability="order_count"))

    assert isinstance(result, OrderCountRequest)
    assert result.default_period is True
    assert result.start == schema.COVERAGE_START
    assert result.end == schema.COVERAGE_END
    request = result.to_request()
    assert request["default_period"] is True
    assert request["start"] == schema.COVERAGE_START.isoformat()
    assert request["end"] == schema.COVERAGE_END.isoformat()


def test_order_count_with_an_explicit_period_does_not_use_the_default() -> None:
    result = parse_interpretation(
        payload(
            capability="order_count",
            start_date="2017-01-01",
            end_date="2017-12-31",
        )
    )

    assert isinstance(result, OrderCountRequest)
    assert result.default_period is False
    assert result.start.isoformat() == "2017-01-01"


def test_order_count_out_of_coverage_is_refused() -> None:
    with pytest.raises(ToolInputError, match="hors couverture"):
        parse_interpretation(
            payload(
                capability="order_count",
                start_date="2019-01-01",
                end_date="2019-12-31",
            )
        )


def test_temporal_followup_keeps_its_explicit_period(make_llm) -> None:
    """D3 : un suivi réécrit avec une période n'active pas le défaut historique."""
    llm = make_llm(
        payload=payload(
            capability="order_count",
            start_date="2017-10-01",
            end_date="2017-12-31",
        )
    )
    state = RunState(
        question="et le trimestre précédent ?",
        data={"rewritten_question": "combien de commandes au T4 2017 ?"},
    )

    QuestionInterpreterStep(llm=llm).run(state)

    assert state.data["order_count_request"]["default_period"] is False
    assert state.data["order_count_request"]["start"] == "2017-10-01"
    assert llm.calls[0][1] == "combien de commandes au T4 2017 ?"


def test_drivers_top_is_validated_and_kept() -> None:
    result = parse_interpretation(
        payload(capability="revenue_drivers", top=5)
    )

    assert isinstance(result, PeriodsRequest)
    assert result.top == 5
    assert result.to_periods()["top"] == 5


@pytest.mark.parametrize("value", [0, 51, "5", True])
def test_invalid_top_is_refused(value) -> None:
    with pytest.raises(ToolInputError, match="top"):
        parse_interpretation(payload(capability="revenue_drivers", top=value))


def test_interpretation_is_repaired_once_after_a_validation_error() -> None:
    bad = payload(capability="revenue_drivers", dimension="ville")
    good = payload(capability="revenue_drivers", dimension="category")

    class SequencedLLM:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def complete_json(self, system: str, user: str) -> dict:
            self.calls.append(user)
            return bad if len(self.calls) == 1 else good

    llm = SequencedLLM()
    result = interpret_question("décompose par catégorie", llm)

    assert isinstance(result, PeriodsRequest)
    assert result.dimension == "category"
    assert len(llm.calls) == 2
    assert "Erreur de validation" in llm.calls[1]
    assert "Dimension inconnue" in llm.calls[1]
