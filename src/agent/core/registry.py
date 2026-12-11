"""Registre déclaratif des sources de données et des outils.

Un pack (ex. `agent.packs.olist`) s'enregistre au chargement. Le cœur ne
découvre rien par lui-même : il lit ce registre. Ajouter une base, un schéma ou
un format revient donc à ajouter un pack, sans toucher au cœur.

Une source déclare elle-même :
  - ses entités interrogeables (`entities`) et, parmi elles, celles que le
    linter SQL autorise (`allowed_tables`) ;
  - ses mesures et leur définition (`measures`) ;
  - ses vocabulaires fermés (`vocabularies`, ex. statuts, États) ;
  - ses métadonnées (`metadata`, ex. couverture temporelle) ;
  - une sonde de disponibilité optionnelle (`probe`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from agent.core.types import UnknownSourceError


@dataclass(frozen=True)
class DataSource:
    """Description déclarative d'une source de données."""

    id: str
    kind: str
    label: str
    description: str
    measures: dict[str, str] = field(default_factory=dict)
    entities: tuple[str, ...] = ()
    allowed_tables: frozenset[str] = frozenset()
    vocabularies: dict[str, tuple[str, ...]] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    grain: str = ""
    limitations: tuple[str, ...] = ()
    # Accès : aucun secret en dur, seulement un nom de variable d'environnement.
    dsn_env: str = "DATABASE_URL"
    default_dsn: str = "postgresql:///postgres"
    max_rows: int = 500
    statement_timeout_ms: int = 10_000
    probe: Callable[..., dict[str, Any]] | None = None

    def __post_init__(self) -> None:
        if not self.allowed_tables and self.entities:
            object.__setattr__(self, "allowed_tables", frozenset(self.entities))

    def to_dict(self, *, available: bool | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "description": self.description,
            "measures": sorted(self.measures),
            "entities": list(self.entities),
            "vocabularies": {key: list(values) for key, values in self.vocabularies.items()},
            "metadata": self.metadata,
            "grain": self.grain,
            "limitations": list(self.limitations),
        }
        if available is not None:
            payload["available"] = available
        return payload


@dataclass(frozen=True)
class ToolSpec:
    """Un outil exposé à l'agent, rattaché à une source."""

    name: str
    source_id: str
    description: str
    measures: tuple[str, ...]
    inputs: tuple[str, ...]
    func: Callable[..., Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "source_id": self.source_id,
            "description": self.description,
            "measures": list(self.measures),
            "inputs": list(self.inputs),
        }


_SOURCES: dict[str, DataSource] = {}
_TOOLS: dict[str, ToolSpec] = {}


def register_source(source: DataSource) -> DataSource:
    """Enregistre une source. Un identifiant déjà pris est refusé."""
    if source.id in _SOURCES:
        raise ValueError(f"Source déjà enregistrée : {source.id!r}.")
    _SOURCES[source.id] = source
    return source


def register_tool(spec: ToolSpec) -> ToolSpec:
    """Enregistre un outil. La source citée doit exister."""
    if spec.name in _TOOLS:
        raise ValueError(f"Outil déjà enregistré : {spec.name!r}.")
    if spec.source_id not in _SOURCES:
        raise ValueError(
            f"Outil {spec.name!r} rattaché à une source inconnue : {spec.source_id!r}."
        )
    _TOOLS[spec.name] = spec
    return spec


def all_sources() -> tuple[DataSource, ...]:
    return tuple(_SOURCES[key] for key in sorted(_SOURCES))


def get_source(source_id: str) -> DataSource:
    try:
        return _SOURCES[source_id]
    except KeyError as error:
        known = ", ".join(sorted(_SOURCES)) or "aucune"
        raise UnknownSourceError(
            f"Source inconnue : {source_id!r}. Sources enregistrées : {known}."
        ) from error


def all_tools() -> tuple[ToolSpec, ...]:
    return tuple(_TOOLS[key] for key in sorted(_TOOLS))


def get_tool(name: str) -> ToolSpec:
    try:
        return _TOOLS[name]
    except KeyError as error:
        known = ", ".join(sorted(_TOOLS)) or "aucun"
        raise UnknownSourceError(
            f"Outil inconnu : {name!r}. Outils enregistrés : {known}."
        ) from error


def tools_for_source(source_id: str) -> tuple[ToolSpec, ...]:
    return tuple(spec for spec in all_tools() if spec.source_id == source_id)
