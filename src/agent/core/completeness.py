"""Preuve structurée de complétude d'un résultat analytique (ADR-019, §3.2).

Chaque workflow graphable déclare, à partir des mêmes données que sa réponse,
si le résultat est complet, quelles périodes sont partielles ou manquantes et
s'il a été tronqué. La politique de sélection lit cette preuve générique au lieu
de connaître les booléens propres à chaque capacité.

Les entrées ne sont jamais converties silencieusement : les booléens doivent
être de vrais booléens et les périodes des clés ISO valides `YYYY-MM` ou
`YYYY-MM-DD`, conservées telles quelles. La granularité est celle fournie par
l'appelant : deux dates journalières distinctes ne sont jamais fusionnées.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Iterable, Mapping

PROOF_FIELDS = ("complete", "partial_periods", "missing_periods", "truncated")

_MONTH_KEY = re.compile(r"([0-9]{4})-([0-9]{2})")
_DAY_KEY = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")


def validate_period(value: Any) -> str:
    """Valide une période ISO et la renvoie sans changer sa granularité.

    Formats admis : `YYYY-MM` (mois calendaire valide, année >= 0001) et
    `YYYY-MM-DD` (date calendaire réellement valide). Tout autre type ou format
    est refusé explicitement.
    """
    if not isinstance(value, str):
        raise TypeError(
            "Une période doit être un texte ISO 'YYYY-MM' ou 'YYYY-MM-DD', "
            f"reçu {type(value).__name__}."
        )
    text = value.strip()
    month = _MONTH_KEY.fullmatch(text)
    if month is not None:
        year, number = int(month.group(1)), int(month.group(2))
        if year < 1 or not 1 <= number <= 12:
            raise ValueError(f"Période invalide : {value!r}.")
        return text
    day = _DAY_KEY.fullmatch(text)
    if day is not None:
        year, number, day_number = (
            int(day.group(1)),
            int(day.group(2)),
            int(day.group(3)),
        )
        try:
            date(year, number, day_number)
        except ValueError as error:
            raise ValueError(f"Période invalide : {value!r}.") from error
        return text
    raise ValueError(
        f"Format de période invalide : {value!r} (attendu 'YYYY-MM' ou 'YYYY-MM-DD')."
    )


def _require_bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise TypeError(
            f"{field} doit être un booléen, reçu {type(value).__name__}."
        )
    return value


def _periods(values: Any, field: str) -> list[str]:
    if isinstance(values, (str, bytes)):
        raise TypeError(
            f"{field} doit être une collection de périodes, pas une chaîne."
        )
    if not isinstance(values, Iterable):
        raise TypeError(f"{field} doit être itérable.")
    return sorted({validate_period(item) for item in values})


def build_completeness(
    *,
    partial_periods: Iterable[Any] = (),
    missing_periods: Iterable[Any] = (),
    truncated: bool = False,
    totals_consistent: bool = True,
) -> dict[str, Any]:
    """Construit la preuve normalisée, sans corriger ni fusionner les faits.

    `totals_consistent` couvre les contrôles de cohérence propres à un résultat
    (par exemple la réconciliation d'une décomposition) : un résultat non
    réconcilié n'est pas déclaré complet. Les booléens sont validés strictement
    et les périodes conservent la précision fournie (`YYYY-MM` ou `YYYY-MM-DD`).
    """
    partial = _periods(partial_periods, "partial_periods")
    missing = _periods(missing_periods, "missing_periods")
    truncated = _require_bool(truncated, "truncated")
    totals_consistent = _require_bool(totals_consistent, "totals_consistent")
    return {
        "complete": (
            not partial and not missing and not truncated and totals_consistent
        ),
        "partial_periods": partial,
        "missing_periods": missing,
        "truncated": truncated,
    }


def traces_truncated(traces: Iterable[Mapping[str, Any]]) -> bool:
    """Vrai si au moins une trace d'outil déclare un résultat tronqué.

    Chaque trace doit être un objet et `truncated`, s'il est présent, un
    booléen strict : `"false"` ou `1` est refusé, jamais interprété.
    """
    truncated = False
    for trace in traces:
        if not isinstance(trace, Mapping):
            raise TypeError("Une trace d'outil doit être un objet.")
        value = trace.get("truncated", False)
        if not isinstance(value, bool):
            raise TypeError(
                "trace.truncated doit être un booléen, "
                f"reçu {type(value).__name__}."
            )
        truncated = truncated or value
    return truncated
