"""T008 : interpréter une question en périodes et filtres.

Le modèle ne produit **que** des paramètres : ni SQL, ni montant. Tout ce qu'il
renvoie est ensuite validé contre le domaine — dates parsables, période dans la
couverture, statut appartenant au vocabulaire. Une sortie invalide est refusée,
pas corrigée en silence.

Le client LLM est injecté : les tests utilisent un faux client et restent
déterministes, sans clé d'API (voir `agent/core/llm/base.py`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping

from agent.core import capabilities, semantic
from agent.core.llm.base import LLM, LLMError
from agent.core.llm.tracing import TracedLLM
from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome, StepOutcome
from agent.core.telemetry.span import SpanRecorder
from agent.core.types import ToolInputError
from agent.packs.olist import schema

SYSTEM_PROMPT = """\
Tu extrais des paramètres d'analyse à partir d'une question métier. Tu ne
calculs rien, tu n'écris aucun SQL, tu n'inventes aucune donnée.

Domaine : commandes e-commerce brésiliennes (Olist).
Couverture disponible : du {coverage_start} au {coverage_end} inclus.
Statuts possibles : {statuses}.
Statuts exclus par défaut : canceled, unavailable.

{measures}

Réponds UNIQUEMENT avec un objet JSON de cette forme :

{{
  "capability": "revenue_comparison",
  "source_id": null,
  "table": null,
  "clarification_required": false,
  "clarification_question": null,
  "base_start": "AAAA-MM-JJ",
  "base_end": "AAAA-MM-JJ",
  "current_start": "AAAA-MM-JJ",
  "current_end": "AAAA-MM-JJ",
  "status_filter": null,
  "dimension": null,
  "reasoning": "une phrase courte"
}}

{dimensions}

{capabilities}

Règles :
- Choisis `capability` uniquement parmi les noms du catalogue ci-dessus. Ne
  fabrique jamais un nom de capacité.
- `revenue_comparison` : deux périodes sont nécessaires, la période de référence
  (`base`) et la période comparée (`current`). `dimension` vaut null.
- `revenue_drivers` : même périodes, puis décomposition de la variation selon
  `dimension`. Choisis l'identifiant exact d'une dimension disponible dans la
  liste ci-dessus (jamais un libellé) ; omets-la seulement si la question ne
  précise aucun axe, auquel cas `category` s'applique.
- Les bornes sont incluses. Utilise le premier et le dernier jour du mois pour
  une comparaison mensuelle complète.
- Toute date doit tomber entre {coverage_start} et {coverage_end}.
- `status_filter` vaut null pour garder tous les statuts, ou un statut unique
  parmi : {statuses}.
- `describe_schema` : renseigne `source_id` et, si la question vise une table
  précise, `table` avec son nom complet (ex. `olist.orders`). Les périodes valent
  null. Ne devine jamais un nom de table.
- `describe_data_source` : renseigne `source_id`. Les périodes valent null.
- `list_data_sources` et `list_capabilities` : aucun argument, périodes null.
- Si la question ne correspond à aucune capacité du catalogue, mets
  `clarification_required` à true et pose une question précise, sans deviner.
- Si la question ne permet pas de déterminer les deux périodes d'une comparaison,
  mets `clarification_required` à true et pose une question précise.
"""


@dataclass(frozen=True)
class PeriodsRequest:
    """Paramètres validés, prêts pour le parcours de comparaison."""

    base_start: date
    base_end: date
    current_start: date
    current_end: date
    status_filter: str | None
    reasoning: str = ""
    capability: str = "revenue_comparison"
    dimension: str | None = None

    def to_periods(self) -> dict[str, Any]:
        periods: dict[str, Any] = {
            "base": [self.base_start.isoformat(), self.base_end.isoformat()],
            "current": [self.current_start.isoformat(), self.current_end.isoformat()],
            "status_filter": self.status_filter,
        }
        if self.dimension is not None:
            periods["dimension"] = self.dimension
        return periods


@dataclass(frozen=True)
class Clarification:
    """Le modèle ne peut pas déterminer la demande : on pose la question."""

    question: str


@dataclass(frozen=True)
class CapabilityRequest:
    """Capacité non analytique choisie par le modèle, arguments validés."""

    name: str
    arguments: dict[str, Any]
    reasoning: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, **self.arguments}


def build_system_prompt() -> str:
    """Contexte du domaine injecté dans le prompt système.

    Les indicateurs viennent du registre sémantique, avec leur statut et leur
    version : le prompt ne recopie aucune définition et ne propose pas un
    indicateur indisponible comme s'il existait.
    """
    return SYSTEM_PROMPT.format(
        coverage_start=schema.COVERAGE_START.isoformat(),
        coverage_end=schema.COVERAGE_END.isoformat(),
        statuses=", ".join(schema.ORDER_STATUSES),
        measures=semantic.prompt_block("olist_postgres"),
        dimensions=dimension_prompt_block(),
        capabilities=capabilities.capability_prompt(),
    )


def dimension_prompt_block(domain: str = "olist") -> str:
    """Dimensions utilisables, avec identifiant et alias : le modèle choisit l'id."""
    dimensions = semantic.all_dimensions(domain=domain, status="implemented")
    if not dimensions:
        return "Dimensions disponibles : aucune."
    lines = ["Dimensions disponibles (identifiant à utiliser dans `dimension`) :"]
    lines.extend(
        f"  - {definition.id} v{definition.version} : {definition.label} "
        f"(grain {definition.grain})"
        for definition in dimensions
    )
    return "\n".join(lines)


def refusal_for_unavailable(question: str) -> Clarification | None:
    """Refus explicite si la question nomme un indicateur non calculable.

    Décision déterministe, avant tout appel au modèle : aucun chiffre ne peut
    être improvisé pour un indicateur dont la donnée manque.
    """
    mentions = semantic.unavailable_mentions(question)
    if not mentions:
        return None

    definition = mentions[0]
    reason = definition.notes or "aucune donnée ne permet de le calculer"
    available = ", ".join(
        sorted(item.id for item in semantic.all_measures(status="implemented"))
    )
    return Clarification(
        f"L'indicateur « {definition.label} » ({definition.cite()}) n'est pas "
        f"disponible : {reason} Je peux travailler sur un indicateur disponible : "
        f"{available}."
    )


def interpret_question(
    question: str, llm: LLM
) -> PeriodsRequest | CapabilityRequest | Clarification:
    """Transforme une question en paramètres validés.

    Raises:
        LLMError: appel impossible ou réponse inexploitable.
        ToolInputError: paramètres hors domaine (période, statut).
    """
    if not isinstance(question, str) or not question.strip():
        raise ToolInputError("La question est vide.")

    refusal = refusal_for_unavailable(question)
    if refusal is not None:
        return refusal

    payload = llm.complete_json(build_system_prompt(), question.strip())
    return parse_interpretation(payload)


def parse_interpretation(
    payload: Mapping[str, Any],
) -> PeriodsRequest | CapabilityRequest | Clarification:
    """Valide la sortie du modèle contre le domaine et le catalogue de capacités.

    Séparé de l'appel réseau pour être testable sans modèle.
    """
    if not isinstance(payload, Mapping):
        raise LLMError("La sortie du modèle n'est pas un objet JSON.")

    if bool(payload.get("clarification_required")):
        question = str(payload.get("clarification_question") or "").strip()
        if not question:
            raise LLMError(
                "Le modèle a demandé une clarification sans formuler de question."
            )
        return Clarification(question)

    reasoning = str(payload.get("reasoning") or "").strip()
    capability_name = payload.get("capability") or "revenue_comparison"
    if not isinstance(capability_name, str):
        raise ToolInputError("Le champ capability doit être une chaîne.")
    capability = capabilities.get_capability(capability_name.strip())

    if capability.kind != "analysis":
        arguments = capabilities.validate_selection(
            capability.name,
            source_id=payload.get("source_id"),
            table=payload.get("table"),
        )
        return CapabilityRequest(
            name=capability.name, arguments=arguments, reasoning=reasoning
        )

    missing = [
        key
        for key in ("base_start", "base_end", "current_start", "current_end")
        if not isinstance(payload.get(key), str) or not str(payload.get(key)).strip()
    ]
    if missing:
        raise ToolInputError(
            "Périodes incomplètes dans la sortie du modèle : " + ", ".join(missing) + "."
        )

    base_start = _parse_date(payload["base_start"], "base_start")
    base_end = _parse_date(payload["base_end"], "base_end")
    current_start = _parse_date(payload["current_start"], "current_start")
    current_end = _parse_date(payload["current_end"], "current_end")

    for label, start, end in (
        ("période de référence", base_start, base_end),
        ("période comparée", current_start, current_end),
    ):
        if start > end:
            raise ToolInputError(
                f"{label} : début {start} postérieur à la fin {end}."
            )
        if end < schema.COVERAGE_START or start > schema.COVERAGE_END:
            raise ToolInputError(
                f"{label} hors couverture ({schema.COVERAGE_START} → "
                f"{schema.COVERAGE_END}) : {start} → {end}."
            )

    dimension: str | None = None
    if capability.name == "revenue_drivers":
        raw_dimension = payload.get("dimension")
        if raw_dimension is None or str(raw_dimension).strip() == "":
            raw_dimension = "category"
        try:
            resolved = semantic.get_dimension(str(raw_dimension))
        except semantic.UnknownDimensionError as error:
            raise ToolInputError(str(error)) from error
        if not resolved.usable:
            raise ToolInputError(
                f"Dimension {resolved.id!r} non disponible ({resolved.status}). "
                f"{resolved.notes}"
            )
        dimension = resolved.id

    status = payload.get("status_filter")
    if status is not None:
        if not isinstance(status, str) or status.strip().lower() not in schema.ORDER_STATUSES:
            raise ToolInputError(
                f"Statut inconnu proposé par le modèle : {status!r}. "
                "Statuts possibles : " + ", ".join(schema.ORDER_STATUSES) + "."
            )
        status = status.strip().lower()

    return PeriodsRequest(
        base_start=base_start,
        base_end=base_end,
        current_start=current_start,
        current_end=current_end,
        status_filter=status,
        reasoning=reasoning,
        capability=capability.name,
        dimension=dimension,
    )


def _parse_date(value: Any, label: str) -> date:
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError as error:
        raise ToolInputError(
            f"{label} n'est pas une date ISO valide : {value!r}."
        ) from error


class QuestionInterpreterStep:
    """Étape d'orchestration : question → `state.data["periods"]`."""

    name = "interpret_question"

    def __init__(
        self,
        llm: LLM | None = None,
        next_step: str = "revenue_comparison",
        telemetry: SpanRecorder | None = None,
    ) -> None:
        self._llm = llm
        self._next_step = next_step
        self._telemetry = telemetry

    def run(self, state: RunState) -> StepOutcome:
        if self._llm is None:
            return StepOutcome(
                state,
                Outcome.FAILED,
                message="Aucun modèle configuré pour interpréter la question.",
            )

        llm = self._llm
        if self._telemetry is not None:
            llm = TracedLLM(llm, self._telemetry, run_id=state.run_id)

        # Une question de suivi a été réécrite en amont (ADR-013) ; la question
        # d'origine reste dans `state.question` pour la trace et l'interface.
        question = str(state.data.get("rewritten_question") or state.question)

        try:
            result = interpret_question(question, llm)
        except LLMError as error:
            # Génération ou transport : réessayer a du sens (ADR-007).
            return StepOutcome(state, Outcome.RETRY, message=str(error))
        except ToolInputError as error:
            # Validation : réessayer à l'identique ne servirait à rien.
            return StepOutcome(state, Outcome.FAILED, message=str(error))

        if isinstance(result, Clarification):
            return StepOutcome(state, Outcome.NEEDS_INPUT, message=result.question)

        if isinstance(result, CapabilityRequest):
            # Capacité non analytique : le routeur enverra vers l'étape qui
            # l'exécute, au lieu du parcours de comparaison.
            state.data["capability"] = result.to_dict()
            state.data["interpretation"] = {"reasoning": result.reasoning}
            state.data["next"] = "capability"
            return StepOutcome(
                state,
                attributes={
                    "capability": result.name,
                    "arguments": sorted(result.arguments),
                },
            )

        state.data["periods"] = result.to_periods()
        state.data["interpretation"] = {
            "reasoning": result.reasoning,
            "status_filter": result.status_filter,
            "capability": result.capability,
        }
        if result.capability == "revenue_drivers":
            state.data["dimension"] = result.dimension
            state.data["interpretation"]["dimension"] = result.dimension
            state.data["next"] = "revenue_drivers"
        else:
            state.data["next"] = self._next_step

        return StepOutcome(
            state,
            attributes={
                "capability": result.capability,
                "base": f"{result.base_start}→{result.base_end}",
                "current": f"{result.current_start}→{result.current_end}",
                "status_filter": result.status_filter,
                "dimension": result.dimension,
            },
        )
