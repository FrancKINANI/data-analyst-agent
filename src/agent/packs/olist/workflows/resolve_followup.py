"""Réécriture d'une question de suivi en question autoportante (ADR-013).

L'étape tourne **avant** l'interprétation. Elle ne produit qu'un texte : les
paramètres restent extraits et validés par `parse_interpretation`, donc une
réécriture fautive ne peut pas inventer une période.

Règle de sûreté : si le modèle échoue, si l'historique est vide ou si la
réécriture est vide, l'étape **décline** (`followup_declined`) et la
l'interprétation travaillera sur la question d'origine — quitte à demander une
clarification. On ne devine pas à la place de l'utilisateur.
"""

from __future__ import annotations

from typing import Any, Mapping

from agent.core.llm.base import LLM, LLMError
from agent.core.llm.tracing import TracedLLM, UsageBudget
from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome, StepOutcome
from agent.core.telemetry.span import SpanRecorder

SYSTEM_PROMPT = """\
Tu réécris la dernière question d'une conversation d'analyse en une question
autoportante, compréhensible sans l'historique.

Tu ne calcules rien, tu n'inventes aucun chiffre, tu n'ajoutes aucune période
qui ne découle pas explicitement de l'historique.

Réponds UNIQUEMENT avec un objet JSON :

{
  "standalone_question": "la question complète, avec l'indicateur et les périodes"
}

Règles :
- Conserve l'indicateur (revenu, commandes, etc.) et les périodes du tour
  précédent quand la nouvelle question n'en donne pas.
- Si la nouvelle question exprime un **décalage relatif avec une unité
  explicite** (« le trimestre précédent », « le mois d'avant », « l'année
  précédente »), décale les **deux périodes** du tour précédent du même nombre
  d'unités et conserve leur durée. Exemple : référence T1 2017 et comparée
  T1 2018, plus « le trimestre précédent » → référence T4 2016 et comparée
  T4 2017. Les périodes du tour précédent suffisent : ne renvoie pas `null`
  dans ce cas.
- Si la nouvelle question exprime un décalage relatif **sans unité explicite**
  (« et celle d'avant ? », « la période précédente », « et celui d'avant ? »),
  la période visée est ambiguë : renvoie `standalone_question: null` pour
  demander une clarification. Ne choisis jamais trimestre, mois ou année à sa
  place.
- Conserve aussi le **type d'analyse** : si le tour précédent portait sur une
  décomposition par catégorie ou par État, la question réécrite doit rester une
  demande de décomposition, pas redevenir une simple comparaison.
- Si la nouvelle question nomme un autre axe (« et par État ? »), réécris une
  question de décomposition complète avec ce **nouvel axe** et les périodes du
  tour précédent.
- Conserve aussi l'intention de vue demandée (« composition », « répartition »,
  « part de chaque segment » ou « comparaison par segment ») dans la question
  réécrite : elle guide le graphique sans changer le calcul.
- Si la nouvelle question est déjà autoportante, recopie-la telle quelle.
- Si le contexte ne permet pas de la rendre autoportante, mets
  `standalone_question` à null : une clarification sera demandée.
"""


def _field(turn: Any, name: str) -> Any:
    """Lit un champ sur un `Turn` ou sur un dictionnaire sérialisé."""
    if isinstance(turn, Mapping):
        return turn.get(name)
    return getattr(turn, name, None)


def _periods_text(periods: Any) -> str | None:
    if not isinstance(periods, Mapping):
        return None
    base = periods.get("base")
    current = periods.get("current")
    if not (isinstance(base, (list, tuple)) and len(base) == 2):
        return None
    if not (isinstance(current, (list, tuple)) and len(current) == 2):
        return None
    return (
        f"période de référence {base[0]} → {base[1]}, "
        f"période comparée {current[0]} → {current[1]}"
    )


def build_prompt(state: RunState, summary: str | None = None) -> str:
    """Contexte borné envoyé au modèle : résumé de session + derniers tours."""
    history = state.data.get("history") or []
    lines: list[str] = []

    if summary:
        lines.append(f"Résumé de la conversation : {summary}")
        lines.append("")

    lines.append("Tours récents :")
    for turn in history:
        index = _field(turn, "index")
        lines.append(f"- Tour {index} : {_field(turn, 'question')}")
        rewritten = _field(turn, "rewritten_question")
        if rewritten:
            lines.append(f"  Question réécrite : {rewritten}")
        periods = _periods_text(_field(turn, "periods"))
        if periods:
            lines.append(f"  Périodes : {periods}")
        result = _field(turn, "result")
        if isinstance(result, Mapping):
            change = result.get("change")
            if isinstance(change, Mapping) and change.get("relative_percent") is not None:
                lines.append(f"  Variation : {change['relative_percent']} %")
            dimension = result.get("dimension")
            if isinstance(dimension, str) and dimension.strip():
                lines.append(f"  Analyse : décomposition par {dimension.strip()}")
    lines.append("")
    lines.append(f"Nouvelle question : {state.question}")
    lines.append("")
    lines.append("Réécris cette nouvelle question de façon autoportante.")
    return "\n".join(lines)


class FollowupResolutionStep:
    """Étape d'orchestration : question de suivi → `rewritten_question`."""

    name = "resolve_followup"

    def __init__(
        self,
        llm: LLM | None = None,
        next_step: str = "interpret_question",
        history_limit: int = 5,
        telemetry: SpanRecorder | None = None,
        usage_budget: UsageBudget | None = None,
        principal_id: str | None = None,
    ) -> None:
        self._llm = llm
        self._next_step = next_step
        self._history_limit = max(1, history_limit)
        self._telemetry = telemetry
        self._usage_budget = usage_budget
        self._principal_id = principal_id

    def run(self, state: RunState) -> StepOutcome:
        history = state.data.get("history") or []
        state.data["next"] = self._next_step

        # Premier tour : rien à réécrire, et surtout aucun appel réseau inutile.
        if not history:
            return StepOutcome(state, attributes={"skipped": "empty_history"})

        if self._llm is None:
            state.data["followup_declined"] = True
            return StepOutcome(state, attributes={"declined": "no_model"})

        # L'historique envoyé au modèle est borné : jamais la conversation entière.
        bounded_history = list(history)[-self._history_limit :]
        prompt_state = RunState(
            run_id=state.run_id,
            question=state.question,
            data={"history": bounded_history},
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

        try:
            payload = llm.complete_json(
                SYSTEM_PROMPT,
                build_prompt(prompt_state, summary=state.data.get("conversation_summary")),
            )
        except LLMError:
            # Une réécriture ratée ne casse pas le run : on décline.
            state.data["followup_declined"] = True
            return StepOutcome(state, attributes={"declined": "llm_error"})

        rewritten = payload.get("standalone_question") if isinstance(payload, Mapping) else None
        if not isinstance(rewritten, str) or not rewritten.strip():
            state.data["followup_declined"] = True
            return StepOutcome(state, attributes={"declined": "no_rewrite"})

        state.data["rewritten_question"] = rewritten.strip()
        state.data.pop("followup_declined", None)
        return StepOutcome(
            state,
            attributes={
                "original_question": state.question,
                "rewritten_question": state.data["rewritten_question"],
            },
        )
