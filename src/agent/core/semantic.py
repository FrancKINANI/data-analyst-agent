"""Semantic layer : le registre unique des définitions d'indicateurs.

Une définition vit dans un fichier de données (JSON) du pack, pas dans le code de
l'API ni dans le prompt. Tout le reste en dérive : `packs/*/schema.py`,
`GET /api/metrics`, le contexte envoyé au modèle et la validation à l'exécution.

Le cœur ne connaît aucun indicateur : il fournit le modèle, la validation et le
chargement. Un pack enregistre ses définitions au chargement, comme ses sources
et ses outils.

Règles (docs/knowledge/semantic-layer.md) :

  - une seule définition par identifiant, un alias ne peut pas masquer un autre
    indicateur ;
  - `implemented` exige une source, une formule, un grain, une unité et un outil ;
  - un indicateur non `implemented` est refusé explicitement, jamais approximé ;
  - une définition est versionnée : la réponse peut citer la version utilisée.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from agent.core.types import ToolInputError

__all__ = [
    "STATUSES",
    "MEASURE_STATUSES",
    "MeasureDefinition",
    "DimensionDefinition",
    "UnknownMeasureError",
    "UnknownDimensionError",
    "register_measure",
    "register_dimension",
    "load_dimensions",
    "all_dimensions",
    "get_dimension",
    "load_measures",
    "all_measures",
    "get_measure",
    "require_implemented",
    "implemented_definitions",
    "unavailable_mentions",
    "prompt_block",
    "consistency_problems",
]

# Cycle de vie d'un indicateur (docs/knowledge/semantic-layer.md §4).
STATUSES = ("defined", "validated", "implemented", "unavailable", "deprecated")
MEASURE_STATUSES = STATUSES

_REQUIRED_FIELDS = (
    "id",
    "domain",
    "label",
    "status",
    "version",
    "owner",
    "formula",
    "grain",
    "unit",
)


class UnknownMeasureError(KeyError):
    """Indicateur absent du registre."""


class UnknownDimensionError(KeyError):
    """Dimension absente du registre."""


@dataclass(frozen=True)
class MeasureDefinition:
    """Définition exécutable d'un indicateur, unique et versionnée."""

    id: str
    domain: str
    label: str
    status: str
    version: int
    owner: str
    formula: str
    grain: str
    unit: str
    valid_from: str | None = None
    definition: str = ""
    grain_description: str = ""
    required_columns: tuple[str, ...] = ()
    default_filters: Mapping[str, Any] = field(default_factory=dict)
    source: str | None = None
    notes: str = ""
    aliases: tuple[str, ...] = ()
    replaced_by: str | None = None
    tools: tuple[str, ...] = ()

    @property
    def usable(self) -> bool:
        """Vrai seulement si l'indicateur peut apparaître dans une réponse."""
        return self.status == "implemented"

    def to_dict(self) -> dict[str, Any]:
        """Vue publique : tout ce dont l'API et l'interface ont besoin."""
        return {
            "id": self.id,
            "domain": self.domain,
            "label": self.label,
            "status": self.status,
            "version": self.version,
            "owner": self.owner,
            "valid_from": self.valid_from,
            "formula": self.formula,
            "definition": self.definition,
            "grain": self.grain,
            "grain_description": self.grain_description,
            "required_columns": list(self.required_columns),
            "default_filters": dict(self.default_filters),
            "unit": self.unit,
            "source": self.source,
            "notes": self.notes,
            "aliases": list(self.aliases),
            "replaced_by": self.replaced_by,
            "tools": list(self.tools),
        }

    def cite(self) -> str:
        """Référence courte, citable dans une réponse."""
        return f"{self.id} v{self.version}"


@dataclass(frozen=True)
class DimensionDefinition:
    """Axe d'analyse versionné : une colonne de regroupement, pas un calcul."""

    id: str
    domain: str
    label: str
    status: str
    version: int
    owner: str
    column: str
    grain: str
    valid_from: str | None = None
    description: str = ""
    unknown_bucket: str | None = None
    values_source: str | None = None
    aliases: tuple[str, ...] = ()
    notes: str = ""

    @property
    def usable(self) -> bool:
        return self.status == "implemented"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "domain": self.domain,
            "label": self.label,
            "status": self.status,
            "version": self.version,
            "owner": self.owner,
            "valid_from": self.valid_from,
            "column": self.column,
            "grain": self.grain,
            "description": self.description,
            "unknown_bucket": self.unknown_bucket,
            "values_source": self.values_source,
            "aliases": list(self.aliases),
            "notes": self.notes,
        }

    def cite(self) -> str:
        return f"{self.id} v{self.version}"


_DEFINITIONS: dict[str, MeasureDefinition] = {}
_ALIASES: dict[str, str] = {}
_DIMENSIONS: dict[str, DimensionDefinition] = {}
_DIMENSION_ALIASES: dict[str, str] = {}


def _normalise(text: str) -> str:
    """Minuscule, sans accents : la recherche d'alias ne dépend pas du clavier."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def _validate(definition: MeasureDefinition) -> None:
    missing = [
        name
        for name in _REQUIRED_FIELDS
        if not str(getattr(definition, name) or "").strip()
    ]
    if missing:
        raise ValueError(
            f"Indicateur {definition.id!r} incomplet : " + ", ".join(missing) + "."
        )
    if definition.status not in STATUSES:
        raise ValueError(
            f"Indicateur {definition.id!r} : statut inconnu {definition.status!r}. "
            "Statuts possibles : " + ", ".join(STATUSES) + "."
        )
    if not isinstance(definition.version, int) or definition.version < 1:
        raise ValueError(
            f"Indicateur {definition.id!r} : version invalide {definition.version!r}."
        )
    if definition.valid_from:
        try:
            date.fromisoformat(definition.valid_from)
        except ValueError as error:
            raise ValueError(
                f"Indicateur {definition.id!r} : valid_from doit être une date ISO."
            ) from error
    if definition.usable:
        missing_impl = [
            name
            for name, value in (
                ("source", definition.source),
                ("grain", definition.grain),
                ("unit", definition.unit),
            )
            if not str(value or "").strip()
        ]
        if missing_impl:
            raise ValueError(
                f"Indicateur {definition.id!r} implémenté sans " + ", ".join(missing_impl) + "."
            )
        if not definition.required_columns:
            raise ValueError(
                f"Indicateur {definition.id!r} implémenté sans required_columns."
            )


def register_measure(definition: MeasureDefinition) -> MeasureDefinition:
    """Enregistre une définition. Un identifiant ou un alias déjà pris est refusé."""
    _validate(definition)
    if definition.id in _DEFINITIONS or definition.id in _ALIASES:
        raise ValueError(f"Indicateur déjà enregistré : {definition.id!r}.")

    for alias in definition.aliases:
        key = _normalise(alias).strip()
        if not key:
            raise ValueError(f"Indicateur {definition.id!r} : alias vide.")
        if key in _ALIASES or key in _DEFINITIONS:
            raise ValueError(
                f"Alias {alias!r} de {definition.id!r} déjà utilisé : "
                "deux noms pour la même mesure créent une ambiguïté."
            )

    _DEFINITIONS[definition.id] = definition
    for alias in definition.aliases:
        _ALIASES[_normalise(alias).strip()] = definition.id
    return definition


def _validate_dimension(definition: DimensionDefinition) -> None:
    missing = [
        name
        for name in ("id", "domain", "label", "status", "owner", "column", "grain")
        if not str(getattr(definition, name) or "").strip()
    ]
    if missing:
        raise ValueError(
            f"Dimension {definition.id!r} incomplète : " + ", ".join(missing) + "."
        )
    if definition.status not in STATUSES:
        raise ValueError(
            f"Dimension {definition.id!r} : statut inconnu {definition.status!r}."
        )
    if not isinstance(definition.version, int) or definition.version < 1:
        raise ValueError(f"Dimension {definition.id!r} : version invalide.")
    if definition.valid_from:
        try:
            date.fromisoformat(definition.valid_from)
        except ValueError as error:
            raise ValueError(
                f"Dimension {definition.id!r} : valid_from doit être une date ISO."
            ) from error
    if definition.usable and "." not in definition.column:
        raise ValueError(
            f"Dimension {definition.id!r} : la colonne doit être qualifiée (table.colonne)."
        )


def register_dimension(definition: DimensionDefinition) -> DimensionDefinition:
    """Enregistre une dimension. Identifiant et alias uniques."""
    _validate_dimension(definition)
    if definition.id in _DIMENSIONS or definition.id in _DIMENSION_ALIASES:
        raise ValueError(f"Dimension déjà enregistrée : {definition.id!r}.")
    for alias in definition.aliases:
        key = _normalise(alias).strip()
        if not key:
            raise ValueError(f"Dimension {definition.id!r} : alias vide.")
        if key in _DIMENSION_ALIASES or key in _DIMENSIONS:
            raise ValueError(
                f"Alias {alias!r} de {definition.id!r} déjà utilisé : "
                "deux noms pour la même dimension créent une ambiguïté."
            )
    _DIMENSIONS[definition.id] = definition
    for alias in definition.aliases:
        _DIMENSION_ALIASES[_normalise(alias).strip()] = definition.id
    return definition


def load_dimensions(path: str | Path) -> tuple[DimensionDefinition, ...]:
    """Charge un fichier JSON de dimensions et les enregistre."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, Mapping) or not isinstance(
        payload.get("dimensions"), list
    ):
        raise ValueError(
            f"Fichier de dimensions invalide : {path} (clé 'dimensions' attendue)."
        )
    return tuple(
        register_dimension(_dimension_from_mapping(item))
        for item in payload["dimensions"]
    )


def _dimension_from_mapping(payload: Mapping[str, Any]) -> DimensionDefinition:
    unknown = sorted(set(payload) - set(DimensionDefinition.__dataclass_fields__))
    if unknown:
        raise ValueError(
            "Champ(s) inconnu(s) dans une dimension : " + ", ".join(unknown) + "."
        )
    data = dict(payload)
    data["aliases"] = tuple(data.get("aliases") or ())
    return DimensionDefinition(**data)


def all_dimensions(
    *, domain: str | None = None, status: str | None = None
) -> tuple[DimensionDefinition, ...]:
    return tuple(
        definition
        for _, definition in sorted(_DIMENSIONS.items())
        if (domain is None or definition.domain == domain)
        and (status is None or definition.status == status)
    )


def get_dimension(dimension_id: str) -> DimensionDefinition:
    """Résout un identifiant ou un alias de dimension. Lève si inconnue."""
    resolved = (
        dimension_id
        if dimension_id in _DIMENSIONS
        else _DIMENSION_ALIASES.get(_normalise(dimension_id).strip())
    )
    if resolved is None:
        known = ", ".join(sorted(_DIMENSIONS)) or "aucune"
        raise UnknownDimensionError(
            f"Dimension inconnue : {dimension_id!r}. Dimensions enregistrées : {known}."
        )
    return _DIMENSIONS[resolved]


def _from_mapping(payload: Mapping[str, Any]) -> MeasureDefinition:
    unknown = sorted(set(payload) - set(MeasureDefinition.__dataclass_fields__))
    if unknown:
        raise ValueError(
            "Champ(s) inconnu(s) dans une définition : " + ", ".join(unknown) + "."
        )
    data = dict(payload)
    data["required_columns"] = tuple(data.get("required_columns") or ())
    data["aliases"] = tuple(data.get("aliases") or ())
    data["tools"] = tuple(data.get("tools") or ())
    data["default_filters"] = dict(data.get("default_filters") or {})
    return MeasureDefinition(**data)


def load_measures(path: str | Path) -> tuple[MeasureDefinition, ...]:
    """Charge un fichier JSON de définitions et les enregistre.

    Le format est du JSON, pas du YAML : aucune dépendance supplémentaire n'est
    ajoutée pour un fichier lu une fois au démarrage.
    """
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, Mapping) or not isinstance(payload.get("measures"), list):
        raise ValueError(f"Fichier de définitions invalide : {path} (clé 'measures' attendue).")
    return tuple(register_measure(_from_mapping(item)) for item in payload["measures"])


def all_measures(
    *,
    domain: str | None = None,
    status: str | Sequence[str] | None = None,
) -> tuple[MeasureDefinition, ...]:
    """Définitions enregistrées, filtrées par domaine et/ou par statut."""
    statuses = {status} if isinstance(status, str) else set(status or ())
    return tuple(
        definition
        for _, definition in sorted(_DEFINITIONS.items())
        if (domain is None or definition.domain == domain)
        and (not statuses or definition.status in statuses)
    )


def get_measure(measure_id: str) -> MeasureDefinition:
    """Résout un identifiant ou un alias déprécié. Lève si inconnu."""
    key = _normalise(measure_id).strip()
    resolved = measure_id if measure_id in _DEFINITIONS else _ALIASES.get(key)
    if resolved is None:
        known = ", ".join(sorted(_DEFINITIONS)) or "aucun"
        raise UnknownMeasureError(
            f"Indicateur inconnu : {measure_id!r}. Indicateurs enregistrés : {known}."
        )
    return _DEFINITIONS[resolved]


def require_implemented(measure_id: str) -> MeasureDefinition:
    """Valide à l'exécution qu'un outil ne produit qu'un indicateur utilisable.

    Raises:
        ToolInputError: l'indicateur existe mais n'est pas implémenté.
    """
    definition = get_measure(measure_id)
    if not definition.usable:
        raise ToolInputError(
            f"Indicateur {definition.id!r} non disponible : statut {definition.status!r}. "
            + (definition.notes or "Aucune donnée ne permet de le calculer.")
        )
    return definition


def implemented_definitions(domain: str | None = None) -> dict[str, str]:
    """Définitions `implemented` sous forme id → texte, pour les packs existants."""
    return {
        definition.id: definition.definition or definition.formula
        for definition in all_measures(domain=domain, status="implemented")
    }


def _mentions(question: str, definition: MeasureDefinition) -> bool:
    haystack = f" {_normalise(question)} "
    candidates = {definition.id, definition.label, *definition.aliases}
    for candidate in candidates:
        needle = _normalise(candidate).strip()
        if needle and f" {needle} " in haystack:
            return True
    return False


def unavailable_mentions(question: str) -> tuple[MeasureDefinition, ...]:
    """Indicateurs non utilisables nommés dans la question.

    Détection lexicale volontairement simple : elle ne remplace pas
    l'interprétation, elle évite au modèle d'improviser sur un indicateur dont la
    donnée manque.
    """
    if not isinstance(question, str):
        return ()
    return tuple(
        definition
        for definition in all_measures()
        if not definition.usable and _mentions(question, definition)
    )


def prompt_block(
    source_id: str | None = None,
    *,
    status: Sequence[str] = ("implemented", "defined", "unavailable"),
) -> str:
    """Contexte compact, versionné, destiné au prompt du modèle.

    Borné : une ligne par indicateur, aucune définition complète. Un indicateur
    `deprecated` n'est pas proposé au modèle.
    """
    definitions = [
        definition
        for definition in all_measures(status=status)
        if source_id is None or definition.source == source_id
    ]
    if not definitions:
        return ""

    usable = [definition for definition in definitions if definition.usable]
    blocked = [definition for definition in definitions if not definition.usable]

    lines = ["Indicateurs disponibles (registre sémantique, versionné) :"]
    lines.extend(
        f"  - {definition.id} v{definition.version} : {definition.formula} "
        f"(unité {definition.unit}, grain {definition.grain})"
        for definition in usable
    )
    if blocked:
        lines.append("Indicateurs non disponibles :")
        lines.extend(
            f"  - {definition.id} v{definition.version} [{definition.status}] : "
            f"{definition.notes or 'aucune donnée pour le calculer'}"
            for definition in blocked
        )
    return "\n".join(lines)


def consistency_problems(
    measures: Iterable[MeasureDefinition] | None = None,
    tools: Iterable[Any] | None = None,
    sources: Iterable[Any] | None = None,
) -> tuple[str, ...]:
    """Incohérences entre définitions, sources et outils.

    Paramétrable pour être testable sans polluer le registre global. Sans
    argument, utilise l'état réellement enregistré.
    """
    from agent.core.registry import all_sources, all_tools

    definitions = tuple(all_measures() if measures is None else measures)
    tool_specs = tuple(all_tools() if tools is None else tools)
    source_specs = tuple(all_sources() if sources is None else sources)

    source_ids = {source.id for source in source_specs}
    known_measures = {definition.id for definition in definitions}
    produced: dict[str, list[str]] = {}
    for spec in tool_specs:
        for measure_id in getattr(spec, "measures", ()) or ():
            produced.setdefault(measure_id, []).append(spec.name)

    problems: list[str] = []
    for definition in definitions:
        names = produced.get(definition.id, [])
        if definition.usable and not names:
            problems.append(
                f"{definition.id} est implémenté mais aucun outil ne le produit."
            )
        if definition.usable and definition.source not in source_ids:
            problems.append(
                f"{definition.id} cite la source {definition.source!r}, absente du registre."
            )
        if not definition.usable and names:
            problems.append(
                f"{definition.id} est {definition.status} mais un outil le produit : "
                + ", ".join(names)
                + "."
            )
    for measure_id in sorted(produced):
        if measure_id not in known_measures:
            problems.append(
                f"L'outil {produced[measure_id][0]!r} produit un indicateur non défini : "
                f"{measure_id!r}."
            )
    return tuple(problems)


def with_tools(measure_id: str, tool_names: Sequence[str]) -> MeasureDefinition:
    """Définition enrichie de ses outils (pour l'exposition API)."""
    return replace(get_measure(measure_id), tools=tuple(tool_names))
