"""T008 : interpréter une question en périodes et filtres.

Le modèle ne produit **que** des paramètres : ni SQL, ni montant. Tout ce qu'il
renvoie est ensuite validé contre le domaine — dates parsables, période dans la
couverture, statut appartenant au vocabulaire. Une sortie invalide est refusée,
pas corrigée en silence.

Le client LLM est injecté : les tests utilisent un faux client et restent
déterministes, sans clé d'API (voir `agent/core/llm/base.py`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping

from agent.core import capabilities, semantic
from agent.core.llm.base import LLM, LLMError
from agent.core.llm.tracing import TracedLLM, UsageBudget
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
  "start_date": null,
  "end_date": null,
  "status_filter": null,
  "dimension": null,
  "top": null,
  "objective": null,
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
  précise aucun axe, auquel cas `category` s'applique. `top` peut fixer le
  nombre de segments détaillés (entier de 1 à 50), sinon null.
- Pour `revenue_drivers`, `objective` précise la vue attendue :
  `decomposition` (où la variation apparaît, défaut), `composition`
  (« répartition », « composition », « part de chaque segment », barres empilées)
  ou `segment_comparison` (« comparaison par segment », montants de
  chaque segment côte à côte entre les deux périodes, barres groupées).
  Choisis-le d'après la formulation de la question ; sinon null. Pour une
  `composition`, `top` doit rester au plus à 7 (ou null) : chaque segment est
  une série et le total est plafonné à 8 séries avec « autres ».
- Pour les autres capacités, `objective` vaut null.
- `order_count` : une seule période suffit ; renseigne `start_date` et
  `end_date` (incluses), et laisse les quatre autres dates à null. Réponds au
  nombre de commandes distinctes, pas au revenu.
- `revenue_evolution` : une seule période suffit pour l'évolution mensuelle du
  revenu produits ("évolution", "par mois", "tendance mensuelle") ; renseigne
  `start_date` et `end_date` (incluses) et laisse les quatre autres dates à
  null. Ne choisis jamais une période de ton propre chef : si elle manque,
  demande une clarification.
- Si la question demande le total historique ("depuis le début", "au total",
  "sur toutes les données"), renseigne la couverture complète :
  {coverage_start} → {coverage_end}.
- `order_count` sans période : laisse `start_date` et `end_date` à null. Le
  système comptabilise alors **toute la couverture disponible** et l'indique
  explicitement dans la réponse. Ne choisis jamais une sous-période de ton
  propre chef. Une période explicite ou un contexte temporel de suivi reste
  prioritaire sur ce défaut.
- Pour les autres analyses (`revenue_comparison`, `revenue_drivers`), ne
  choisis jamais une période de ton propre chef : laisse les dates à null et
  une clarification sera posée.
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
- `converse` : aucune période, aucun argument. Choisis-la quand la question porte
  sur toi (« que sais-tu faire ? »), sur les données elles-mêmes (« décris ce
  que tu as », « quelles tables ? » au sens large), sur ce qu'on peut analyser,
  sur la méthode, un objectif ou une décision à éclairer. Choisis-la aussi pour
  une salutation ou une demande hors catalogue plutôt que de demander une
  clarification : une réponse utile vaut mieux qu'une question de plus.
- Si la question est une analyse de revenu, de commandes ou une décomposition
  mais qu'il manque les périodes nécessaires, mets `clarification_required` à
  true et pose une question précise. Ne bascule pas sur `converse` pour une
  analyse incomplète.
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
    top: int | None = None
    objective: str | None = None

    def to_periods(self) -> dict[str, Any]:
        periods: dict[str, Any] = {
            "base": [self.base_start.isoformat(), self.base_end.isoformat()],
            "current": [self.current_start.isoformat(), self.current_end.isoformat()],
            "status_filter": self.status_filter,
        }
        if self.dimension is not None:
            periods["dimension"] = self.dimension
        if self.top is not None:
            periods["top"] = self.top
        return periods


@dataclass(frozen=True)
class OrderCountRequest:
    """Période unique validée pour un décompte de commandes."""

    start: date
    end: date
    status_filter: str | None
    reasoning: str = ""
    capability: str = "order_count"
    # D3 : vrai quand aucune période n'a été fournie et que le décompte porte
    # sur toute la couverture. La réponse doit alors l'exposer explicitement.
    default_period: bool = False

    def to_request(self) -> dict[str, Any]:
        return {
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "status_filter": self.status_filter,
            "default_period": self.default_period,
        }


@dataclass(frozen=True)
class EvolutionRequest:
    """Période unique validée pour l'évolution mensuelle du revenu."""

    start: date
    end: date
    status_filter: str | None
    reasoning: str = ""
    capability: str = "revenue_evolution"

    def to_request(self) -> dict[str, Any]:
        return {
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "status_filter": self.status_filter,
        }


@dataclass(frozen=True)
class Clarification:
    """Le modèle ne peut pas déterminer la demande : on pose la question."""

    question: str


@dataclass(frozen=True)
class ConversationRequest:
    """Question ouverte : le dialogue est produit par l'étape `converse`."""

    reasoning: str = ""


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
) -> (
    PeriodsRequest
    | OrderCountRequest
    | EvolutionRequest
    | CapabilityRequest
    | ConversationRequest
    | Clarification
):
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

    system = build_system_prompt()
    payload = llm.complete_json(system, question.strip())
    try:
        return parse_interpretation(payload)
    except ToolInputError as error:
        # Un paramètre invalide est rendu au modèle **une seule fois**, avec le
        # message de validation. Même schéma, mêmes règles : le modèle corrige
        # un paramètre, il n'élargit pas son périmètre.
        repair_prompt = (
            "Question : "
            + question.strip()
            + "\nRéponse précédente (JSON) : "
            + json.dumps(payload, ensure_ascii=False, default=str)
            + "\nErreur de validation : "
            + str(error)
            + "\nCorrige uniquement les paramètres fautifs et renvoie le même "
            "objet JSON, sans commentaire ni SQL."
        )
        repaired = llm.complete_json(system, repair_prompt)
        try:
            return parse_interpretation(repaired)
        except ToolInputError:
            raise error from None


def parse_interpretation(
    payload: Mapping[str, Any],
) -> (
    PeriodsRequest
    | OrderCountRequest
    | EvolutionRequest
    | CapabilityRequest
    | ConversationRequest
    | Clarification
):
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

    if capability.kind == "conversation":
        return ConversationRequest(reasoning=reasoning or "question ouverte")

    if capability.kind != "analysis":
        arguments = capabilities.validate_selection(
            capability.name,
            source_id=payload.get("source_id"),
            table=payload.get("table"),
        )
        return CapabilityRequest(
            name=capability.name, arguments=arguments, reasoning=reasoning
        )

    status = _parse_status(payload)

    if capability.name == "order_count":
        missing = [
            key
            for key in ("start_date", "end_date")
            if not isinstance(payload.get(key), str)
            or not str(payload.get(key)).strip()
        ]
        if missing:
            # D3 : un décompte sans période ni contexte temporel porte sur toute
            # la couverture disponible. Ce n'est pas une période devinée : les
            # bornes sont celles du domaine, et la réponse les expose.
            return OrderCountRequest(
                start=schema.COVERAGE_START,
                end=schema.COVERAGE_END,
                status_filter=status,
                reasoning=reasoning,
                capability=capability.name,
                default_period=True,
            )
        start = _parse_date(payload["start_date"], "start_date")
        end = _parse_date(payload["end_date"], "end_date")
        _validate_window("période du décompte", start, end)
        return OrderCountRequest(
            start=start,
            end=end,
            status_filter=status,
            reasoning=reasoning,
            capability=capability.name,
        )

    if capability.name == "revenue_evolution":
        missing = [
            key
            for key in ("start_date", "end_date")
            if not isinstance(payload.get(key), str)
            or not str(payload.get(key)).strip()
        ]
        if missing:
            return Clarification(
                "Précisez la période de l'évolution mensuelle : il manque "
                + ", ".join(missing)
                + "."
            )
        start = _parse_date(payload["start_date"], "start_date")
        end = _parse_date(payload["end_date"], "end_date")
        _validate_window("période de l'évolution", start, end)
        return EvolutionRequest(
            start=start,
            end=end,
            status_filter=status,
            reasoning=reasoning,
            capability=capability.name,
        )

    missing = [
        key
        for key in ("base_start", "base_end", "current_start", "current_end")
        if not isinstance(payload.get(key), str) or not str(payload.get(key)).strip()
    ]
    if missing:
        return Clarification(
            "Précisez la comparaison : il manque " + ", ".join(missing) + "."
        )

    base_start = _parse_date(payload["base_start"], "base_start")
    base_end = _parse_date(payload["base_end"], "base_end")
    current_start = _parse_date(payload["current_start"], "current_start")
    current_end = _parse_date(payload["current_end"], "current_end")

    for label, start, end in (
        ("période de référence", base_start, base_end),
        ("période comparée", current_start, current_end),
    ):
        _validate_window(label, start, end)

    dimension: str | None = None
    objective: str | None = None
    if capability.name == "revenue_drivers":
        raw_objective = payload.get("objective")
        if raw_objective is not None and str(raw_objective).strip() != "":
            if not isinstance(raw_objective, str):
                raise ToolInputError(
                    "objective doit être une chaîne ou null."
                )
            normalized_objective = raw_objective.strip()
            if normalized_objective not in {
                "decomposition",
                "composition",
                "segment_comparison",
            }:
                raise ToolInputError(
                    f"Objectif de graphique inconnu : {raw_objective!r}. "
                    "Valeurs possibles : decomposition, composition, "
                    "segment_comparison."
                )
            objective = normalized_objective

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

    top: int | None = None
    if capability.name == "revenue_drivers" and payload.get("top") is not None:
        raw_top = payload["top"]
        if (
            isinstance(raw_top, bool)
            or not isinstance(raw_top, int)
            or not 1 <= raw_top <= 50
        ):
            raise ToolInputError(
                f"top doit être un entier de 1 à 50, reçu {raw_top!r}."
            )
        top = raw_top

    return PeriodsRequest(
        base_start=base_start,
        base_end=base_end,
        current_start=current_start,
        current_end=current_end,
        status_filter=status,
        reasoning=reasoning,
        capability=capability.name,
        dimension=dimension,
        top=top,
        objective=objective,
    )


def _parse_status(payload: Mapping[str, Any]) -> str | None:
    status = payload.get("status_filter")
    if status is None:
        return None
    if not isinstance(status, str) or status.strip().lower() not in schema.ORDER_STATUSES:
        raise ToolInputError(
            f"Statut inconnu proposé par le modèle : {status!r}. "
            "Statuts possibles : " + ", ".join(schema.ORDER_STATUSES) + "."
        )
    return status.strip().lower()


def _validate_window(label: str, start: date, end: date) -> None:
    if start > end:
        raise ToolInputError(f"{label} : début {start} postérieur à la fin {end}.")
    if end < schema.COVERAGE_START or start > schema.COVERAGE_END:
        raise ToolInputError(
            f"{label} hors couverture ({schema.COVERAGE_START} → "
            f"{schema.COVERAGE_END}) : {start} → {end}."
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
        usage_budget: UsageBudget | None = None,
        principal_id: str | None = None,
    ) -> None:
        self._llm = llm
        self._next_step = next_step
        self._telemetry = telemetry
        self._usage_budget = usage_budget
        self._principal_id = principal_id

    def run(self, state: RunState) -> StepOutcome:
        if self._llm is None:
            return StepOutcome(
                state,
                Outcome.FAILED,
                message="Aucun modèle configuré pour interpréter la question.",
            )

        llm = self._llm
        if self._telemetry is not None:
            llm = TracedLLM(
                llm,
                self._telemetry,
                run_id=state.run_id,
                budget=self._usage_budget,
                principal_id=self._principal_id,
                request_id=state.data.get("request_id"),
                attempt=state.attempts.get(self.name, 0) + 1,
            )

        # Une question de suivi a été réécrite en amont (ADR-013) ; la question
        # d'origine reste dans `state.question` pour la trace et l'interface.
        question = str(state.data.get("rewritten_question") or state.question)

        try:
            result = interpret_question(question, llm)
        except LLMError as error:
            # Seule une panne transitoire justifie un nouvel appel (ADR-007) ;
            # une réponse inexploitable ou une clé refusée ne s'améliore pas en
            # réessayant. La cause est conservée pour la traduction HTTP.
            state.data["failure"] = {
                "kind": error.kind,
                "step": self.name,
                "retryable": error.retryable,
                "message": str(error),
            }
            return StepOutcome(
                state,
                Outcome.RETRY if error.retryable else Outcome.FAILED,
                message=str(error),
            )
        except ToolInputError as error:
            # Validation : réessayer à l'identique ne servirait à rien.
            return StepOutcome(state, Outcome.FAILED, message=str(error))

        if isinstance(result, Clarification):
            return StepOutcome(state, Outcome.NEEDS_INPUT, message=result.question)

        if isinstance(result, ConversationRequest):
            # Question ouverte : le routeur enverra vers l'étape de dialogue.
            state.data["capability"] = {"name": "converse", "dimension": None}
            state.data["interpretation"] = {
                "capability": "converse",
                "reasoning": result.reasoning,
            }
            state.data["next"] = "converse"
            return StepOutcome(
                state,
                attributes={"capability": "converse"},
            )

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

        if isinstance(result, EvolutionRequest):
            state.data["evolution_request"] = result.to_request()
            state.data["capability"] = {"name": result.capability, "dimension": None}
            state.data["interpretation"] = {
                "reasoning": result.reasoning,
                "status_filter": result.status_filter,
                "capability": result.capability,
            }
            state.data["next"] = "revenue_evolution"
            return StepOutcome(
                state,
                attributes={
                    "capability": result.capability,
                    "start": str(result.start),
                    "end": str(result.end),
                    "status_filter": result.status_filter,
                },
            )

        if isinstance(result, OrderCountRequest):
            state.data["order_count_request"] = result.to_request()
            state.data["capability"] = {"name": result.capability, "dimension": None}
            state.data["interpretation"] = {
                "reasoning": result.reasoning,
                "status_filter": result.status_filter,
                "capability": result.capability,
                "default_period": result.default_period,
            }
            state.data["next"] = "order_count"
            return StepOutcome(
                state,
                attributes={
                    "capability": result.capability,
                    "start": str(result.start),
                    "end": str(result.end),
                    "status_filter": result.status_filter,
                    "default_period": result.default_period,
                },
            )

        state.data["periods"] = result.to_periods()
        # Trace de la sélection : la supervision affiche la capacité choisie.
        state.data["capability"] = {"name": result.capability, "dimension": result.dimension}
        state.data["interpretation"] = {
            "reasoning": result.reasoning,
            "status_filter": result.status_filter,
            "capability": result.capability,
        }
        if result.capability == "revenue_drivers":
            state.data["dimension"] = result.dimension
            state.data["interpretation"]["dimension"] = result.dimension
            if result.top is not None:
                state.data["top"] = result.top
                state.data["interpretation"]["top"] = result.top
            # L'objectif explicite du client reste prioritaire ; sinon la vue
            # choisie dans la formulation de la question est retenue.
            effective_objective = (
                state.data.get("visualization_objective") or result.objective
            )
            if effective_objective is not None:
                state.data["visualization_objective"] = effective_objective
                state.data["interpretation"]["objective"] = effective_objective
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
