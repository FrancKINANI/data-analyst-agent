"""Types partagés du cœur : erreurs, résultat d'outil, trace."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any


class SqlSafetyError(RuntimeError):
    """Requête refusée par le linter : elle ne doit jamais atteindre la base."""


class ToolInputError(ValueError):
    """Entrée invalide : l'outil s'arrête avant d'exécuter quoi que ce soit."""


class UnknownSourceError(KeyError):
    """Source ou outil non enregistré."""


class SourceUnavailable(RuntimeError):
    """Base ou pool indisponible : erreur de dépendance, pas une entrée invalide.

    Le message est destiné au client ; la cause technique (connexion refusée,
    pool saturé, délai) reste dans la trace de l'étape et les journaux.
    """


@dataclass(frozen=True)
class ToolResult:
    """Sortie structurée d'un outil : données, trace et avertissements."""

    tool: str
    rows: list[dict[str, Any]]
    trace: dict[str, Any]
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def first(self) -> dict[str, Any] | None:
        """Première ligne, ou None si le résultat est vide."""
        return self.rows[0] if self.rows else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "rows": self.rows,
            "trace": self.trace,
            "warnings": list(self.warnings),
        }


def jsonable(value: Any) -> Any:
    """Convertit les types de base de données en types sérialisables en JSON."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [jsonable(item) for item in value]
    return value
