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

# N2 : deux mesures séparées ne forment pas une mesure calculable. Le texte est
# déterministe : il ne dépend ni du modèle ni d'une formulation heureuse.
COMBINED_MEASURE_NOTE = (
    "Le montant produit et le fret restent deux mesures distinctes : aucune "
    "mesure combinée (montant produit + fret) n'est définie, approuvée ni "
    "implémentée. Elle ne peut donc pas être calculée en l'état ; il faudrait "
    "d'abord la définir (périmètre, grain, doublons) et l'approuver."
)

_COMBINATION_WORDS = (
    "inclus",
    "inclure",
    "include",
    "ajout",
    "add",
    "combin",
    "ensemble",
    "plus le",
    "avec le",
    "total",
    "somme",
)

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
- Ne présente jamais comme disponible une opération qu'aucune action listée ne
  peut exécuter. En particulier, ne propose pas d'additionner deux indicateurs
  (par exemple le fret au montant produit) : dis qu'une telle mesure n'existe
  pas, et présente-la au plus comme une proposition à définir et approuver.
- Dans `suggestions`, ne propose que des questions qu'une action listée peut
  réellement traiter. Une piste exploratoire se formule comme une proposition
  à définir, jamais comme une action disponible.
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
    # Suggestions écartées parce qu'aucune capacité ne peut les exécuter (N2).
    dropped_suggestions: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "reply": self.reply,
            "suggestions": list(self.suggestions),
            "suggestions_dropped": list(self.dropped_suggestions),
            "grounding_notes": list(self.notes),
        }


def _normalise(text: str) -> str:
    import unicodedata

    lowered = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in lowered if not unicodedata.combining(char))


def _mentions(text: str, term: str) -> bool:
    return bool(re.search(rf"(?<![\w]){re.escape(_normalise(term))}(?![\w])", _normalise(text)))


def registered_measures() -> list[Any]:
    """Mesures du registre, avec leur statut : la seule base des suggestions."""
    return list(semantic.all_measures(domain="olist"))


def executable_measures() -> set[str]:
    """Mesures qu'au moins une capacité du catalogue peut réellement calculer."""
    return {
        measure
        for capability in capabilities.all_capabilities()
        for measure in capability.measures
    }


def measure_mentions(text: str) -> set[str]:
    """Identifiants de mesures cités par un texte (id, libellé, alias)."""
    mentions: set[str] = set()
    for measure in registered_measures():
        terms = (measure.id, measure.label, *measure.aliases)
        if any(_mentions(text, term) for term in terms if term):
            mentions.add(measure.id)
    return mentions


def unexecutable_measure_mentions(text: str) -> set[str]:
    """Mesures citées qu'aucune capacité ne peut exécuter.

    Une mesure « defined » ou « validated » existe dans le registre mais n'est
    pas calculable ; une combinaison de deux mesures n'est jamais une capacité.
    """
    mentions = measure_mentions(text)
    executable = executable_measures()
    unavailable = {
        measure.id
        for measure in registered_measures()
        if measure.status not in {"implemented", "validated"}
    }
    found = {measure for measure in mentions if measure not in executable}
    found |= mentions & unavailable
    if len(mentions) > 1:
        # Deux mesures citées ensemble suggèrent une combinaison : aucun outil
        # ne la calcule, même si chaque mesure prise seule est disponible.
        found |= mentions
    return found


def measure_combination_note(question: str) -> str | None:
    """Note déterministe quand la question demande une mesure combinée."""
    text = _normalise(question)
    mentions = measure_mentions(question)
    if not {"revenue", "freight"} <= mentions:
        return None
    if not any(word in text for word in _COMBINATION_WORDS):
        return None
    return COMBINED_MEASURE_NOTE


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
    dialogue = parse_dialogue(payload, question=question)

    note = measure_combination_note(question)
    if note is None:
        return dialogue
    reply = dialogue.reply
    if note not in reply:
        reply = f"{reply}\n\n{note}"
    return Dialogue(
        reply=reply,
        suggestions=dialogue.suggestions,
        dropped_suggestions=dialogue.dropped_suggestions,
        notes=(*dialogue.notes, note),
    )


def parse_dialogue(payload: Mapping[str, Any], *, question: str | None = None) -> Dialogue:
    """Valide la sortie du modèle : texte non vide, suggestions bornées et
    ancrées dans le registre (N2).

    Une suggestion qui nomme une mesure non exécutable, ou qui combine deux
    mesures, est écartée : l'assistant ne doit pas proposer une opération qui
    n'existe pas.
    """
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
    dropped: list[str] = []
    if isinstance(raw_suggestions, list):
        for item in raw_suggestions:
            if not isinstance(item, str):
                continue
            text = item.strip()
            if not text or len(text) > MAX_SUGGESTION_CHARS:
                continue
            if unexecutable_measure_mentions(text):
                dropped.append(text)
                continue
            if text not in suggestions:
                suggestions.append(text)
            if len(suggestions) >= MAX_SUGGESTIONS:
                break

    return Dialogue(
        reply=reply,
        suggestions=tuple(suggestions),
        dropped_suggestions=tuple(dropped),
    )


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
