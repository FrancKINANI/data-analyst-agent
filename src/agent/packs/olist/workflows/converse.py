"""Dialogue ancré : répondre en langage naturel sur les données et l'analyse.

Les parcours analytiques calculent ; cette étape **explique et conseille**. Elle
sert aux questions qui ne demandent aucun chiffre : « que peux-tu faire ? »,
« décris les données », « sur quoi commencer ? », « quel est mon objectif ? ».

Garde-fous :

- le contexte est construit à partir du registre (source, tables, mesures,
  capacités, limites) — jamais d'une connaissance supposée du modèle ;
- le modèle ne calcule rien et ne cite aucun chiffre absent du contexte ;
- une réponse vide ou mal formée est un échec, pas un texte de remplacement.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping

from agent.core import capabilities, semantic
from agent.core.llm.base import LLM, LLMError, LLMInvalidResponse
from agent.core.llm.tracing import TracedLLM, UsageBudget
from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome, StepOutcome
from agent.core.telemetry.span import SpanRecorder
from agent.packs.olist import schema
from agent.packs.olist.source import OLIST

MAX_REPLY_CHARS = 4_000
MAX_SUGGESTIONS = 3
MAX_SUGGESTION_CHARS = 120

SYSTEM_PROMPT = """\
Tu es l'assistant données d'une équipe e-commerce brésilienne (Olist). Tu parles
français, de façon directe et concrète, sans emphase commerciale. Tu connais
uniquement le contexte ci-dessous : tu ne supposes aucune autre donnée.

Tu ne calcules rien et tu n'inventes aucun chiffre : un montant, un nombre de
commandes ou une variation ne peuvent être cités que s'ils figurent déjà dans le
contexte ou dans l'historique fourni. Si l'utilisateur demande un chiffre, dis
quelle analyse le produira et propose-la.

{context}

{capabilities}

{history}

Réponds UNIQUEMENT avec un objet JSON :

{{
  "reply": "ta réponse en français, 2 à 6 phrases, sans aucun identifiant technique",
  "suggestions": ["question courte à proposer", "autre question"]
}}

Règles :
- Parle en français métier : décris chaque action avec des mots ordinaires
  (« compter les commandes éligibles », « comparer le montant produit »,
  « décomposer la variation par catégorie ou par État »). N'écris aucun
  identifiant technique, ni entre parenthèses ni ailleurs.
- Décris les données avec ce que tu as : périmètre temporel, grain, tables,
  indicateurs réellement calculables, indicateurs indisponibles et pourquoi.
- Quand on te demande ce que tu sais faire, réponds par des actions concrètes
  et utiles pour décider, pas par une liste de fonctionnalités.
- Ne mentionne aucun indicateur qui ne figure pas dans le contexte : pas de
  « taux de retour » ni de « marge » s'ils n'y sont pas.
- Pour un conseil d'analyse, propose deux ou trois angles possibles et dis ce
  qu'ils permettraient de décider ; ne prétends jamais connaître la causalité.
- Si l'objectif de l'utilisateur n'est pas connu, termine par une question
  précise sur sa décision à éclairer.
- `suggestions` : 2 ou 3 questions que l'utilisateur pourrait poser ensuite,
  autoportantes, avec périodes quand c'est une analyse.
- Pas de tableau, pas de titre, pas de HTML. Des phrases et, au plus, une
  courte liste à puces avec « - ».
"""


@dataclass(frozen=True)
class Dialogue:
    """Réponse conversationnelle validée."""

    reply: str
    suggestions: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"reply": self.reply, "suggestions": list(self.suggestions)}


def data_context() -> str:
    """Contexte factuel : couverture, tables, grain, limites, mesures."""
    lines: list[str] = [
        f"Source : {OLIST.label}. {OLIST.description}",
        f"Grain : {OLIST.grain}.",
        f"Couverture réelle : {schema.COVERAGE_START} → {schema.COVERAGE_END}.",
        f"Devise : {schema.CURRENCY}. Statuts exclus du revenu : "
        + ", ".join(schema.EXCLUDED_STATUSES)
        + ".",
        "",
        "Tables disponibles (schéma olist) :",
    ]
    lines.extend(
        f"  - {table.name} : {table.grain}. {table.description}"
        for table in schema.TABLES.values()
    )

    measures = list(semantic.all_measures(domain="olist"))
    available = [m for m in measures if m.status in {"implemented", "validated"}]
    unavailable = [m for m in measures if m.status not in {"implemented", "validated"}]

    lines.append("")
    lines.append("Indicateurs réellement calculables :")
    lines.extend(
        f"  - {measure.label} (v{measure.version}) : {measure.definition}"
        for measure in available
    )

    if unavailable:
        lines.append("")
        lines.append("Indicateurs demandés mais non calculables :")
        lines.extend(
            f"  - {measure.label} : {measure.notes or measure.status}"
            for measure in unavailable
        )

    lines.append("")
    lines.append("Limites connues, à ne jamais masquer :")
    lines.extend(f"  - {limit}" for limit in schema.KNOWN_LIMITATIONS)
    return "\n".join(lines)


def history_block(summary: str | None, history: list[Any]) -> str:
    """Historique borné : résumé de session puis derniers tours."""
    lines: list[str] = []
    if summary:
        lines.append(f"Résumé de la conversation : {summary}")
    if history:
        lines.append("Derniers échanges :")
        for turn in history[-5:]:
            question = (
                turn.get("question")
                if isinstance(turn, Mapping)
                else getattr(turn, "question", None)
            )
            result = (
                turn.get("result")
                if isinstance(turn, Mapping)
                else getattr(turn, "result", None)
            )
            if question:
                lines.append(f"  - utilisateur : {question}")
            capability = (
                result.get("capability") if isinstance(result, Mapping) else None
            )
            if capability:
                lines.append(f"    assistant : réponse de type {capability}")
    return "\n".join(lines) if lines else "Aucun historique : premier échange."


def capability_block() -> str:
    """Actions exécutables, décrites en français métier.

    Le catalogue brut cite des identifiants (`revenue_comparison`…) que le
    modèle recopiait dans ses réponses. Ici seules les descriptions sont
    données : l'utilisateur lit une action, pas un nom de fonction.
    """
    lines = ["Actions réellement exécutables (décrites sans nom technique) :"]
    for capability in capabilities.all_capabilities():
        if capability.name == "converse":
            continue
        description = re.sub(r"\s*\([^)]*\)", "", capability.description).strip()
        lines.append(f"  - {description}")
    return "\n".join(lines)


def build_system_prompt(summary: str | None = None, history: list[Any] | None = None) -> str:
    return SYSTEM_PROMPT.format(
        context=data_context(),
        capabilities=capability_block(),
        history=history_block(summary, list(history or ())),
    )


def converse(question: str, llm: LLM, *, summary: str | None = None, history: list[Any] | None = None) -> Dialogue:
    """Produit un dialogue validé. Lève `LLMError` si la sortie est inutilisable."""
    if not isinstance(question, str) or not question.strip():
        raise LLMError("La question est vide.")
    payload = llm.complete_json(
        build_system_prompt(summary, history), question.strip()
    )
    return parse_dialogue(payload)


def parse_dialogue(payload: Mapping[str, Any]) -> Dialogue:
    """Valide la sortie du modèle : texte non vide, suggestions bornées."""
    if not isinstance(payload, Mapping):
        raise LLMInvalidResponse("La sortie du modèle n'est pas un objet JSON.")

    reply = payload.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        raise LLMInvalidResponse("Le modèle n'a produit aucune réponse.")
    reply = reply.strip()
    if len(reply) > MAX_REPLY_CHARS:
        reply = reply[:MAX_REPLY_CHARS].rstrip() + "…"

    raw_suggestions = payload.get("suggestions")
    suggestions: list[str] = []
    if isinstance(raw_suggestions, list):
        for item in raw_suggestions:
            if not isinstance(item, str):
                continue
            text = item.strip()
            if not text or len(text) > MAX_SUGGESTION_CHARS:
                continue
            if text not in suggestions:
                suggestions.append(text)
            if len(suggestions) >= MAX_SUGGESTIONS:
                break

    return Dialogue(reply=reply, suggestions=tuple(suggestions))


class DialogueStep:
    """Étape d'orchestration : question ouverte → réponse en langage naturel."""

    name = "converse"

    def __init__(
        self,
        llm: LLM | None = None,
        next_step: str | None = None,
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
                message="Aucun modèle configuré pour dialoguer.",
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

        question = str(state.data.get("rewritten_question") or state.question)
        try:
            dialogue = converse(
                question,
                llm,
                summary=state.data.get("conversation_summary"),
                history=state.data.get("history") or [],
            )
        except LLMError as error:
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

        state.data["dialogue"] = dialogue.to_dict()
        state.data["capability"] = {"name": "converse", "dimension": None}
        state.data["interpretation"] = state.data.get("interpretation") or {
            "capability": "converse"
        }
        state.data["next"] = self._next_step
        return StepOutcome(
            state,
            attributes={
                "capability": "converse",
                "reply_chars": len(dialogue.reply),
                "suggestions": len(dialogue.suggestions),
            },
        )
