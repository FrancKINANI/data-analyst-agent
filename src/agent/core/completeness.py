"""Preuve structurée de complétude d'un résultat analytique (ADR-019, §3.2).

Chaque workflow graphable déclare, à partir des mêmes données que sa réponse,
si le résultat est complet, quelles périodes sont partielles ou manquantes et
s'il a été tronqué. La politique de sélection lit cette preuve générique au lieu
de connaître les booléens propres à chaque capacité.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

PROOF_FIELDS = ("complete", "partial_periods", "missing_periods", "truncated")


def _period(value: Any) -> str:
    text = str(value).strip()
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return text[:7]
    return text


def build_completeness(
    *,
    partial_periods: Iterable[Any] = (),
    missing_periods: Iterable[Any] = (),
    truncated: bool = False,
    totals_consistent: bool = True,
) -> dict[str, Any]:
    """Construit la preuve normalisée, sans corriger les faits déclarés.

    `totals_consistent` couvre les contrôles de cohérence propres à un résultat
    (par exemple la réconciliation d'une décomposition) : un résultat non
    réconcilié n'est pas déclaré complet.
    """
    partial = sorted({_period(item) for item in partial_periods if _period(item)})
    missing = sorted({_period(item) for item in missing_periods if _period(item)})
    truncated = bool(truncated)
    return {
        "complete": not partial and not missing and not truncated and bool(totals_consistent),
        "partial_periods": partial,
        "missing_periods": missing,
        "truncated": truncated,
    }


def traces_truncated(traces: Iterable[Mapping[str, Any]]) -> bool:
    """Vrai si au moins une trace d'outil déclare un résultat tronqué."""
    return any(bool(trace.get("truncated")) for trace in traces)
