"""Découverte des sources de données et des capacités de l'agent.

L'agent ne sait rien à l'avance : il interroge ce registre avant toute analyse.

  1. `list_data_sources()`      — quelles sources existent, et sont-elles joignables ;
  2. `describe_data_source(id)` — que contient une source, à quel grain, avec
     quels vocabulaires, quelles mesures et quels outils ;
  3. `list_capabilities()`      — quelle mesure peut être calculée depuis quelle
     source, par quel outil.

Aucune source n'est nommée ici : la découverte est entièrement déclarative.
"""

from __future__ import annotations

import time
from typing import Any

from agent.core.registry import (
    DataSource,
    all_sources,
    all_tools,
    get_source,
    tools_for_source,
)
from agent.core.types import ToolResult

PROVIDER = "registry"


def _trace(tool: str, payload: dict[str, Any], started: float, row_count: int) -> dict[str, Any]:
    return {
        "tool": tool,
        "provider": PROVIDER,
        "input": payload,
        "sql_generated": None,
        "execution_time_ms": int((time.perf_counter() - started) * 1000),
        "row_count": row_count,
        "row_limit": None,
        "truncated": False,
    }


def _probe(source: DataSource, dsn: str | None) -> dict[str, Any] | None:
    """Interroge la sonde d'une source ; une panne ne fait jamais échouer l'outil."""
    if source.probe is None:
        return None
    try:
        return source.probe(dsn)
    except Exception as error:  # noqa: BLE001 - la découverte reste best-effort
        return {"reachable": False, "error": str(error).strip().splitlines()[0]}


def list_data_sources(
    *,
    probe: bool = True,
    dsn: str | None = None,
) -> ToolResult:
    """Liste les sources déclarées et vérifie leur disponibilité.

    Args:
        probe: vérifier réellement l'accès (lecture seule). Sans sonde, l'état
            est *déclaré*, pas vérifié : les avertissements le disent.
    """
    started = time.perf_counter()
    rows: list[dict[str, Any]] = []

    for source in all_sources():
        status = _probe(source, dsn) if probe else None
        row = source.to_dict(
            available=None if status is None else bool(status.get("reachable"))
        )
        row["tool_count"] = len(tools_for_source(source.id))
        row["probe"] = status
        rows.append(row)

    warnings: list[str] = []
    unreachable = [row["id"] for row in rows if row.get("available") is False]
    if unreachable:
        warnings.append(
            "Source(s) déclarée(s) mais inaccessible(s) : "
            + ", ".join(unreachable)
            + ". Toute réponse fondée sur ces sources serait impossible."
        )
    if not probe:
        warnings.append(
            "Disponibilité non vérifiée (probe=False) : état déclaré seulement."
        )
    if not rows:
        warnings.append("Aucun pack de données n'est enregistré : l'agent est sans données.")

    return ToolResult(
        tool="list_data_sources",
        rows=rows,
        trace=_trace("list_data_sources", {"probe": probe}, started, len(rows)),
        warnings=tuple(warnings),
    )


def describe_data_source(
    source_id: str,
    *,
    probe: bool = True,
    dsn: str | None = None,
) -> ToolResult:
    """Décrit une source : contenu, grain, vocabulaires, mesures, outils, limites."""
    started = time.perf_counter()
    source = get_source(source_id)

    status = _probe(source, dsn) if probe else None
    row = source.to_dict(
        available=None if status is None else bool(status.get("reachable"))
    )
    row["probe"] = status
    row["measure_definitions"] = dict(source.measures)
    row["tools"] = [spec.to_dict() for spec in tools_for_source(source_id)]

    warnings: list[str] = []
    if status is not None and not status.get("reachable"):
        warnings.append(
            f"La source {source_id!r} est déclarée mais inaccessible : "
            + str(status.get("error", "raison inconnue"))
        )
    if not row["tools"]:
        warnings.append(
            f"Aucun outil n'exploite la source {source_id!r} : elle est découvrable "
            "mais pas encore interrogeable."
        )

    return ToolResult(
        tool="describe_data_source",
        rows=[row],
        trace=_trace("describe_data_source", {"source_id": source_id}, started, 1),
        warnings=tuple(warnings),
    )


def list_capabilities() -> ToolResult:
    """Matrice mesure × source : ce que l'agent peut réellement produire."""
    started = time.perf_counter()
    sources = all_sources()
    specs = all_tools()

    # Toutes les mesures déclarées par au moins une source, dédupliquées.
    definitions: dict[str, str] = {}
    for source in sources:
        for measure, definition in source.measures.items():
            definitions.setdefault(measure, definition)

    rows: list[dict[str, Any]] = []
    for measure in sorted(definitions):
        rows.append(
            {
                "measure": measure,
                "definition": definitions[measure],
                "sources": [
                    source.id for source in sources if measure in source.measures
                ],
                "tools": [spec.name for spec in specs if measure in spec.measures],
            }
        )

    warnings: list[str] = []
    orphan = [row["measure"] for row in rows if not row["tools"]]
    if orphan:
        warnings.append(
            "Mesure(s) déclarée(s) sans outil pour la produire : " + ", ".join(orphan) + "."
        )

    return ToolResult(
        tool="list_capabilities",
        rows=rows,
        trace=_trace("list_capabilities", {}, started, len(rows)),
        warnings=tuple(warnings),
    )


DISCOVERY_TOOLS = (
    {
        "name": "list_data_sources",
        "description": "Liste les sources de données disponibles et vérifie leur accès.",
        "inputs": ("probe?",),
    },
    {
        "name": "describe_data_source",
        "description": "Décrit une source : contenu, grain, mesures, outils, limites.",
        "inputs": ("source_id", "probe?"),
    },
    {
        "name": "list_capabilities",
        "description": "Indique quelle mesure peut être calculée depuis quelle source.",
        "inputs": (),
    },
    {
        "name": "describe_schema",
        "description": (
            "Décrit les métadonnées réelles d'une source autorisée (colonnes, types, "
            "clés, commentaires) sans lire aucune ligne métier."
        ),
        "inputs": ("source_id", "table?"),
    },
)
