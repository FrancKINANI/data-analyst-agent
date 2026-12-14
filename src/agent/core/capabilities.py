"""Sélection de capacité : ce que le modèle a le droit de choisir, et rien d'autre.

Le catalogue est **fermé et borné**. Chaque capacité déclare son nom, son type,
ses arguments autorisés et, quand elle est exécutable directement, un gestionnaire.

Quatre types (`KINDS`, contrat public — ADR-018) :

  - `analysis` : parcours analytique existant (ex. `revenue_comparison`) ; les
    paramètres métier restent validés par l'interprétation, pas par ce module ;
  - `inspection` : introspection de schéma bornée (`describe_schema`) ;
  - `discovery` : ce que le registre contient déjà (sources, outils, capacités) ;
  - `conversation` : réponse en langage naturel ancrée dans le registre, sans
    calcul ni exécution SQL (`converse`). Le type décrit **ce que le parcours
    fait aujourd'hui** : une explication ancrée et sans chiffre. Il n'implique
    aucune mémoire longue, aucun outil supplémentaire et aucun espace de
    travail conversationnel : la vision produit reste à construire.

Le modèle choisit un **nom** et quelques arguments ; il ne peut pas inventer une
capacité, passer un argument non déclaré (par exemple un DSN) ni contourner les
bornes de l'outil appelé. Une sélection hors catalogue est refusée avec la liste
des choix possibles.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping

from agent.core import discovery
from agent.core.introspection import describe_schema
from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome, StepOutcome
from agent.core.registry import get_source
from agent.core.types import ToolInputError, ToolResult, UnknownSourceError

__all__ = [
    "Capability",
    "register_capability",
    "get_capability",
    "all_capabilities",
    "catalogue_payload",
    "capability_prompt",
    "validate_selection",
    "execute_capability",
    "CapabilityStep",
]

KINDS = ("analysis", "inspection", "discovery", "conversation")


@dataclass(frozen=True)
class Capability:
    """Une capacité sélectionnable, avec ses arguments autorisés."""

    name: str
    kind: str
    description: str
    inputs: tuple[str, ...] = ()
    source_id: str | None = None
    measures: tuple[str, ...] = ()
    handler: Callable[..., ToolResult] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "description": self.description,
            "inputs": list(self.inputs),
            "source_id": self.source_id,
            "measures": list(self.measures),
            "executable": self.handler is not None,
        }

    def accepts(self, arguments: Mapping[str, Any]) -> bool:
        """Vrai si tous les arguments fournis sont déclarés."""
        return set(arguments) <= {name.rstrip("?") for name in self.inputs}


_CAPABILITIES: dict[str, Capability] = {}


def register_capability(capability: Capability) -> Capability:
    """Enregistre une capacité. Un nom déjà pris est refusé."""
    if capability.kind not in KINDS:
        raise ValueError(
            f"Capacité {capability.name!r} : type inconnu {capability.kind!r}. "
            "Types possibles : " + ", ".join(KINDS) + "."
        )
    if not capability.name.strip() or not capability.description.strip():
        raise ValueError("Une capacité doit avoir un nom et une description.")
    if capability.name in _CAPABILITIES:
        raise ValueError(f"Capacité déjà enregistrée : {capability.name!r}.")
    _CAPABILITIES[capability.name] = capability
    return capability


def all_capabilities() -> tuple[Capability, ...]:
    return tuple(_CAPABILITIES[name] for name in sorted(_CAPABILITIES))


def get_capability(name: str) -> Capability:
    try:
        return _CAPABILITIES[name]
    except KeyError as error:
        known = ", ".join(sorted(_CAPABILITIES)) or "aucune"
        raise ToolInputError(
            f"Capacité inconnue : {name!r}. Capacités disponibles : {known}."
        ) from error


def catalogue_payload() -> list[dict[str, Any]]:
    """Vue API : les capacités sélectionnables, sans leurs gestionnaires."""
    return [capability.to_dict() for capability in all_capabilities()]


def capability_prompt() -> str:
    """Contexte borné pour le modèle : une ligne par capacité."""
    lines = ["Capacités sélectionnables (catalogue fermé) :"]
    for capability in all_capabilities():
        inputs = ", ".join(capability.inputs) or "aucun"
        lines.append(
            f"  - {capability.name} [{capability.kind}] : {capability.description} "
            f"(arguments : {inputs})"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Capacités du cœur : elles ne dépendent d'aucun pack
# ---------------------------------------------------------------------------


def _run_describe_schema(arguments: Mapping[str, Any]) -> ToolResult:
    return describe_schema(
        str(arguments["source_id"]), table=arguments.get("table")
    )


def _run_list_sources(arguments: Mapping[str, Any]) -> ToolResult:
    return discovery.list_data_sources()


def _run_describe_source(arguments: Mapping[str, Any]) -> ToolResult:
    return discovery.describe_data_source(str(arguments["source_id"]))


def _run_list_capabilities(arguments: Mapping[str, Any]) -> ToolResult:
    return discovery.list_capabilities()


for _capability in (
    Capability(
        name="describe_schema",
        kind="inspection",
        description=(
            "Décrit les tables d'une source autorisée : colonnes, types, clés, "
            "commentaires. Aucune ligne métier n'est lue."
        ),
        inputs=("source_id", "table?"),
        handler=_run_describe_schema,
    ),
    Capability(
        name="list_data_sources",
        kind="discovery",
        description="Liste les sources de données déclarées et vérifie leur accès.",
        inputs=(),
        handler=_run_list_sources,
    ),
    Capability(
        name="describe_data_source",
        kind="discovery",
        description="Décrit une source : contenu, grain, mesures, outils, limites.",
        inputs=("source_id",),
        handler=_run_describe_source,
    ),
    Capability(
        name="list_capabilities",
        kind="discovery",
        description="Indique quelle mesure peut être calculée depuis quelle source.",
        inputs=(),
        handler=_run_list_capabilities,
    ),
    Capability(
        name="revenue_drivers",
        kind="analysis",
        description=(
            "Décompose la variation de revenu entre deux périodes par catégorie ou "
            "par État ; les segments réconcilient le total, sans causalité."
        ),
        inputs=(
            "base_start",
            "base_end",
            "current_start",
            "current_end",
            "status_filter?",
            "dimension?",
            "top?",
        ),
        measures=("revenue",),
    ),
):
    register_capability(_capability)


# ---------------------------------------------------------------------------
# Validation d'une sélection
# ---------------------------------------------------------------------------


def validate_selection(
    name: str,
    *,
    source_id: Any = None,
    table: Any = None,
) -> dict[str, Any]:
    """Valide les arguments d'une capacité non analytique.

    Raises:
        ToolInputError: capacité inconnue, argument non déclaré, source ou table
            hors du périmètre autorisé.
    """
    capability = get_capability(name)
    if capability.kind in {"analysis", "conversation"}:
        raise ToolInputError(
            f"La capacité {name!r} passe par un parcours dédié, pas par la sélection."
        )

    arguments: dict[str, Any] = {}
    if "source_id" in capability.inputs or "source_id?" in capability.inputs:
        if source_id is None:
            raise ToolInputError(
                f"La capacité {name!r} exige un source_id parmi celles du registre."
            )
        if not isinstance(source_id, str) or not source_id.strip():
            raise ToolInputError("source_id doit être une chaîne non vide.")
        try:
            get_source(source_id)
        except UnknownSourceError as error:
            # Refus lisible pour une sélection : la source n'existe pas au registre.
            raise ToolInputError(str(error).strip("'\"")) from error
        arguments["source_id"] = source_id

    if "table" in capability.inputs or "table?" in capability.inputs:
        if table is not None:
            if not isinstance(table, str) or not table.strip():
                raise ToolInputError("table doit être un nom complet, ou absente.")
            allowed = get_source(str(arguments["source_id"])).allowed_tables
            if table not in allowed:
                raise ToolInputError(
                    f"Table {table!r} hors du périmètre autorisé. Tables déclarées : "
                    + ", ".join(sorted(allowed))
                    + "."
                )
            arguments["table"] = table

    return arguments


def execute_capability(selection: Mapping[str, Any]) -> ToolResult:
    """Exécute une capacité validée. Une capacité analytique n'est pas exécutable ici."""
    name = str(selection.get("name") or "")
    capability = get_capability(name)
    if capability.handler is None:
        raise ToolInputError(
            f"La capacité {name!r} n'est pas exécutable directement : elle passe par "
            "un parcours dédié."
        )

    allowed = {item.rstrip("?") for item in capability.inputs}
    unexpected = set(selection) - allowed - {"name"}
    if unexpected:
        raise ToolInputError(
            f"Arguments non autorisés pour {name!r} : "
            + ", ".join(sorted(unexpected))
            + ". Arguments acceptés : "
            + (", ".join(sorted(allowed)) or "aucun")
            + "."
        )

    provided = {
        key: value
        for key, value in selection.items()
        if key in {"source_id", "table"} and value is not None
    }

    arguments = validate_selection(
        name, source_id=provided.get("source_id"), table=provided.get("table")
    )
    return capability.handler(arguments)


class CapabilityStep:
    """Étape d'orchestration : exécute la capacité choisie par le modèle."""

    name = "capability"

    def run(self, state: RunState) -> StepOutcome:
        selection = state.data.get("capability")
        if not isinstance(selection, Mapping):
            return StepOutcome(
                state,
                Outcome.FAILED,
                message="Aucune capacité sélectionnée à exécuter.",
            )

        try:
            result = execute_capability(selection)
        except ToolInputError as error:
            # Sélection invalide : réessayer à l'identique ne servirait à rien.
            return StepOutcome(state, Outcome.FAILED, message=str(error))

        state.data["capability_result"] = result.to_dict()
        state.data["next"] = None
        return StepOutcome(
            state,
            attributes={
                "capability": selection.get("name"),
                "rows": len(result.rows),
                "truncated": result.trace.get("truncated"),
            },
        )


def capability_names() -> Iterable[str]:
    """Noms sélectionnables, pour les messages de refus."""
    return (capability.name for capability in all_capabilities())
