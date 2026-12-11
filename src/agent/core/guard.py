"""Linter SQL : refus avant exécution, sur une liste de tables fournie par la source.

Aucune liste de tables n'est codée ici : l'appelant passe `allowed_tables`, qui
vient de la déclaration de la source. Le même linter sert donc à n'importe quelle
base ou schéma.

Limite assumée : l'analyse est lexicale, pas syntaxique. Elle attrape les erreurs
et les requêtes manifestement dangereuses, pas un adversaire déterminé. La
garantie d'absence d'écriture vient de la transaction READ ONLY côté serveur.
"""

from __future__ import annotations

import re

from agent.core.types import SqlSafetyError

_FORBIDDEN_KEYWORDS = re.compile(
    r"\b("
    r"insert|update|delete|merge|upsert|"
    r"drop|alter|create|truncate|comment|rename|"
    r"grant|revoke|"
    r"copy|vacuum|analyze|analyse|refresh|reindex|cluster|"
    r"call|do|set|reset|begin|commit|rollback|savepoint|release|"
    r"listen|notify|lock|prepare|execute|deallocate|discard|import|"
    r"into"
    r")\b",
    re.IGNORECASE,
)

_READ_ONLY_START = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)

_TABLE_REF = re.compile(
    r"\b(?:from|join)\s+([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)?)",
    re.IGNORECASE,
)

_NOT_A_TABLE = frozenset({"select", "values", "lateral"})


def validate_query(sql: str, allowed_tables: frozenset[str] | set[str]) -> str:
    """Valide `sql` et le retourne sans point-virgule final.

    Raises:
        SqlSafetyError: requête vide, plusieurs instructions, autre chose qu'un
            SELECT/WITH, mot-clé d'écriture, ou table hors périmètre.
    """
    if not sql or not sql.strip():
        raise SqlSafetyError("Requête vide.")

    cleaned = sql.strip()
    while cleaned.endswith(";"):
        cleaned = cleaned[:-1].rstrip()

    if ";" in cleaned:
        raise SqlSafetyError(
            "Une seule instruction est autorisée : aucune requête en plusieurs "
            "instructions n'est exécutée."
        )

    if not _READ_ONLY_START.match(cleaned):
        raise SqlSafetyError(
            "Seules les requêtes en lecture (SELECT ou WITH) sont autorisées."
        )

    forbidden = _FORBIDDEN_KEYWORDS.search(cleaned)
    if forbidden:
        raise SqlSafetyError(
            f"Mot-clé interdit dans une requête en lecture : "
            f"{forbidden.group(0).upper()}."
        )

    tables = referenced_tables(cleaned)
    if not tables:
        raise SqlSafetyError("Aucune table du périmètre n'est référencée.")

    unknown = sorted(table for table in tables if not _is_allowed(table, allowed_tables))
    if unknown:
        raise SqlSafetyError(
            "Table(s) hors périmètre : "
            + ", ".join(unknown)
            + ". Tables autorisées : "
            + ", ".join(sorted(allowed_tables))
            + "."
        )

    return cleaned


def referenced_tables(sql: str) -> list[str]:
    """Extrait les tables citées après FROM/JOIN, sans doublons."""
    found: list[str] = []
    for match in _TABLE_REF.finditer(sql):
        name = match.group(1)
        if name.lower() in _NOT_A_TABLE:
            continue
        if name not in found:
            found.append(name)
    return found


def _is_allowed(table: str, allowed_tables: frozenset[str] | set[str]) -> bool:
    """Accepte le nom qualifié exact, ou un nom non qualifié d'un seul schéma autorisé."""
    if table in allowed_tables:
        return True
    if "." in table:
        return False
    return any(candidate.endswith(f".{table}") for candidate in allowed_tables)
