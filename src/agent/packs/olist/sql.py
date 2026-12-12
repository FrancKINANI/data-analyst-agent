"""Assemblage SQL à partir des définitions du registre sémantique.

Objectif de l'incrément 3 : une définition ne doit pas seulement décrire le
calcul, elle doit **produire** le SQL. Sinon la formule de `measures.json` et la
requête de `tools.py` peuvent diverger sans qu'aucun test ne le voie.

Ce module ne génère pas de SQL libre : il lit une formule au format strict
(`SUM(table.colonne)`, `COUNT(DISTINCT table.colonne)`), la rattache aux alias de
la requête et refuse tout le reste. Une formule non reconnue fait échouer le
chargement du pack, pas une requête utilisateur.

Les filtres par défaut (statuts exclus, colonne temporelle) viennent aussi de la
définition : la définition du revenu et le filtre appliqué ne peuvent plus
diverger.
"""

from __future__ import annotations

import re
from typing import Mapping

from agent.core.semantic import MeasureDefinition, all_measures, get_measure
from agent.core.types import ToolInputError

__all__ = [
    "parse_formula",
    "expression",
    "select_expression",
    "status_clause",
    "validate_formulas",
]

# Formules autorisées : une agrégation simple sur une colonne qualifiée.
_FORMULA = re.compile(
    r"^\s*(SUM|COUNT|AVG|MIN|MAX)\s*\(\s*(DISTINCT\s+)?"
    r"([a-z_][a-z0-9_]*)\.([a-z_][a-z0-9_]*)\s*\)\s*$",
    re.IGNORECASE,
)


def parse_formula(formula: str) -> tuple[str, bool, str, str]:
    """Décompose une formule déclarée en (fonction, distinct, table, colonne).

    Raises:
        ToolInputError: formule hors du sous-ensemble autorisé.
    """
    match = _FORMULA.match(formula or "")
    if match is None:
        raise ToolInputError(
            f"Formule non supportée : {formula!r}. Format attendu : "
            "`SUM(table.colonne)` ou `COUNT(DISTINCT table.colonne)`."
        )
    function, distinct, table, column = match.groups()
    return function.upper(), bool(distinct), table, column


def expression(measure_id: str, aliases: Mapping[str, str]) -> str:
    """Expression SQL d'une mesure, avec les alias de la requête.

    Raises:
        ToolInputError: mesure inconnue ou table non mappée dans la requête.
    """
    definition = get_measure(measure_id)
    function, distinct, table, column = parse_formula(definition.formula)
    if table not in aliases:
        raise ToolInputError(
            f"La mesure {measure_id!r} porte sur la table {table!r}, absente de la "
            "requête : " + ", ".join(sorted(aliases)) + "."
        )
    prefix = "DISTINCT " if distinct else ""
    return f"{function}({prefix}{aliases[table]}.{column})"


def select_expression(
    measure_id: str, aliases: Mapping[str, str], *, output: str
) -> str:
    """Expression SQL avec son alias de sortie."""
    return f"{expression(measure_id, aliases)} AS {output}"


def status_clause(measure_id: str, alias: str, status: str | None) -> str:
    """Filtre de statut : le statut demandé, sinon les exclusions de la définition."""
    definition = get_measure(measure_id)
    if status is not None:
        return f"AND {alias}.status = %(status)s"

    excluded = definition.default_filters.get("exclude_status") or ()
    if not excluded:
        return ""
    literals = ", ".join(f"'{value}'" for value in excluded)
    return f"AND {alias}.status NOT IN ({literals})"


def time_column(measure_id: str) -> str | None:
    """Colonne temporelle déclarée par la définition."""
    return get_measure(measure_id).default_filters.get("time_column")


def validate_formulas() -> None:
    """Vérifie que toute mesure `implemented` a une formule exploitable.

    Appelé au chargement du pack : une définition incorrecte casse le démarrage,
    pas une requête utilisateur.
    """
    problems: list[str] = []
    for definition in all_measures(status="implemented"):
        try:
            _, _, table, column = parse_formula(definition.formula)
        except ToolInputError as error:
            problems.append(f"{definition.id}: {error}")
            continue
        declared = {
            value.split(".", 1)[1]
            for value in definition.required_columns
            if value.startswith(f"{table}.")
        }
        if column not in declared:
            problems.append(
                f"{definition.id}: la formule utilise {table}.{column}, absent de "
                "required_columns."
            )
    if problems:
        raise ValueError("Définitions incohérentes : " + " | ".join(problems))


def describe_definition(measure_id: str) -> MeasureDefinition:
    """Raccourci lisible pour les tests et la trace."""
    return get_measure(measure_id)
