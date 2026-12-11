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

Réponds UNIQUEMENT avec un objet JSON de cette forme :

{{
  "clarification_required": false,
  "clarification_question": null,
  "base_start": "AAAA-MM-JJ",
  "base_end": "AAAA-MM-JJ",
  "current_start": "AAAA-MM-JJ",
  "current_end": "AAAA-MM-JJ",
  "status_filter": null,
  "reasoning": "une phrase courte"
}}

Règles :
- Deux périodes sont nécessaires : la période de référence (`base`) et la
  période comparée (`current`).
- Les bornes sont incluses. Utilise le premier et le dernier jour du mois pour
  une comparaison mensuelle complète.
- Toute date doit tomber entre {coverage_start} et {coverage_end}.
- `status_filter` vaut null pour garder tous les statuts, ou un statut unique
  parmi : {statuses}.
- Si la question ne permet pas de déterminer les deux périodes, mets
  `clarification_required` à true et pose une question précise, sans deviner.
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

    def to_periods(self) -> dict[str, Any]:
        return {
            "base": [self.base_start.isoformat(), self.base_end.isoformat()],
            "current": [self.current_start.isoformat(), self.current_end.isoformat()],
            "status_filter": self.status_filter,
        }


@dataclass(frozen=True)
class Clarification:
    """Le modèle ne peut pas déterminer la demande : on pose la question."""

    question: str


def build_system_prompt() -> str:
    """Contexte du domaine injecté dans le prompt système."""
    return SYSTEM_PROMPT.format(
        coverage_start=schema.COVERAGE_START.isoformat(),
        coverage_end=schema.COVERAGE_END.isoformat(),
        statuses=", ".join(schema.ORDER_STATUSES),
    )


def interpret_question(question: str, llm: LLM) -> PeriodsRequest | Clarification:
    """Transforme une question en paramètres validés.

    Raises:
        LLMError: appel impossible ou réponse inexploitable.
        ToolInputError: paramètres hors domaine (période, statut).
    """
    if not isinstance(question, str) or not question.strip():
        raise ToolInputError("La question est vide.")

    payload = llm.complete_json(build_system_prompt(), question.strip())
    return parse_interpretation(payload)


def parse_interpretation(payload: Mapping[str, Any]) -> PeriodsRequest | Clarification:
    """Valide la sortie du modèle contre le domaine.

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
        reasoning=str(payload.get("reasoning") or "").strip(),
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

        state.data["periods"] = result.to_periods()
        state.data["interpretation"] = {
            "reasoning": result.reasoning,
            "status_filter": result.status_filter,
        }
        state.data["next"] = self._next_step

        return StepOutcome(
            state,
            attributes={
                "base": f"{result.base_start}→{result.base_end}",
                "current": f"{result.current_start}→{result.current_end}",
                "status_filter": result.status_filter,
            },
        )
