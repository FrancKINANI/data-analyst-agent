"""Qualification analytique d'une variation relative (N1).

Un pourcentage est **arithmétiquement exact** dès qu'il est calculé sur des
montants connus ; il n'est pas pour autant **fiable à lire comme une tendance**.
Une base proche de zéro, un mois sans commande ou une période partiellement
couverte produisent des pourcentages spectaculaires qui ne décrivent aucune
tendance.

Le champ canonique est `interpretation_reliable` (fiabilité d'interprétation).
`analytically_significant` reste un alias de compatibilité du contrat JSON : il
ne désigne **jamais** une significativité statistique (aucune p-value, aucun
intervalle de confiance, aucun test d'hypothèse n'est calculé).

Ce module ne modifie **jamais** le calcul : il qualifie le résultat déjà obtenu.
Il ne fixe pas non plus de seuil universel : chaque indicateur porte son propre
seuil, ou aucun. Un indicateur sans seuil déclaré n'est pas qualifié « base
faible » — le vide n'est pas remplacé par une valeur inventée.

Seuil Olist initial (documenté dans `docs/metrics/revenue.md`) :
`revenue` = 100 000,00 BRL de base sur la période comparée. Justification : en
2016, la base trimestrielle tombait à 44 518,20 BRL (aucune commande en
novembre 2016), contre 733 398,94 BRL pour le plus petit trimestre complet de
2017. 100 000 BRL marque une base inférieure à ~14 % de ce trimestre de
référence : à cette échelle, un pourcentage à quatre chiffres décrit un trou de
couverture, pas une croissance.

Le seuil est surchargeable sans toucher au code :
`VARIATION_MIN_BASE_REVENUE_BRL=…` (variables listées par
`THRESHOLD_ENV_VARS`).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

__all__ = [
    "DEFAULT_MIN_BASE_VALUES",
    "THRESHOLD_ENV_VARS",
    "VariationQualification",
    "qualify_variation",
]

# Seuils par défaut, par identifiant d'indicateur. Un indicateur absent de cette
# table n'a pas de seuil : il n'est jamais qualifié « base faible » au hasard.
DEFAULT_MIN_BASE_VALUES: dict[str, float] = {
    "revenue": 100_000.0,
}

THRESHOLD_ENV_VARS: dict[str, str] = {
    "revenue": "VARIATION_MIN_BASE_REVENUE_BRL",
}


@dataclass(frozen=True)
class VariationQualification:
    """Qualification d'une variation : chiffres bruts, drapeaux, explications."""

    metric: str
    base_value: float
    current_value: float
    absolute_change: float
    relative_percent: float | None
    mathematically_correct: bool
    interpretation_reliable: bool
    threshold: float | None
    flags: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    details: Mapping[str, Any] = field(default_factory=dict)

    @property
    def analytically_significant(self) -> bool:
        """Alias historique de `interpretation_reliable` (compatibilité JSON).

        Ne pas lire comme une significativité statistique : le drapeau dit
        seulement que le pourcentage est lisible comme tendance.
        """
        return self.interpretation_reliable

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric": self.metric,
            "base_value": self.base_value,
            "current_value": self.current_value,
            "absolute_change": self.absolute_change,
            "relative_percent": self.relative_percent,
            "mathematically_correct": self.mathematically_correct,
            "interpretation_reliable": self.interpretation_reliable,
            # Alias déprécié conservé pour les clients existants ; même valeur.
            "analytically_significant": self.interpretation_reliable,
            "threshold": self.threshold,
            "flags": list(self.flags),
            "notes": list(self.notes),
            "details": dict(self.details),
        }


def _threshold_for(metric: str, threshold: float | None) -> float | None:
    """Seuil explicite, sinon variable d'environnement, sinon défaut du pack."""
    if threshold is not None:
        return threshold
    env_name = THRESHOLD_ENV_VARS.get(metric)
    if env_name:
        raw = os.environ.get(env_name)
        if raw is not None and raw.strip():
            try:
                value = float(raw)
            except ValueError:
                return DEFAULT_MIN_BASE_VALUES.get(metric)
            return value if value >= 0 else DEFAULT_MIN_BASE_VALUES.get(metric)
    return DEFAULT_MIN_BASE_VALUES.get(metric)


def _money(value: float) -> str:
    return f"{value:,.2f}".replace(",", " ").replace(".", ",")


def qualify_variation(
    *,
    metric: str,
    base_value: float,
    current_value: float,
    relative_percent: float | None,
    base_missing_months: Sequence[str] = (),
    current_missing_months: Sequence[str] = (),
    base_partial_months: Sequence[str] = (),
    current_partial_months: Sequence[str] = (),
    threshold: float | None = None,
) -> VariationQualification:
    """Qualifie une variation sans la recalculer.

    Le calcul reste celui de `period_comparison.compare` ; cette fonction dit
    seulement si les conditions de lecture sont réunies.

    Args:
        metric: identifiant de l'indicateur, pour choisir le seuil.
        base_value: montant de la période de référence (total comparable).
        current_value: montant de la période comparée (total comparable).
        relative_percent: variation déjà calculée, ou None si la base est nulle.
        base_missing_months: mois sans aucune ligne dans la période de référence.
        current_missing_months: idem pour la période comparée.
        base_partial_months: mois incomplets exclus du total comparable.
        current_partial_months: idem.
        threshold: seuil de base faible, explicite (sinon configuration).
    """
    limit = _threshold_for(metric, threshold)
    absolute = round(float(current_value) - float(base_value), 2)
    flags: list[str] = []
    notes: list[str] = []

    zero_base = float(base_value) == 0
    negative_base = float(base_value) < 0
    sign_change = (float(base_value) > 0 > float(current_value)) or (
        float(current_value) > 0 > float(base_value)
    )

    if zero_base:
        flags.append("zero_base")
        notes.append(
            "La période de référence vaut zéro : aucune variation relative ne "
            "peut être calculée. Seul l'écart absolu est interprétable."
        )
    elif negative_base:
        flags.append("negative_base")
        notes.append(
            f"La période de référence est négative ({_money(float(base_value))}) : "
            "un pourcentage calculé sur une base négative inverse le sens de "
            "lecture. Lire l'écart absolu."
        )
    elif limit is not None and float(base_value) < limit:
        flags.append("low_base")
        notes.append(
            f"Base faible ({_money(float(base_value))} < seuil "
            f"{_money(limit)} pour {metric}) : la variation relative est exacte "
            "mais elle amplifie une petite base. Comparer les montants absolus."
        )

    if sign_change and not zero_base:
        flags.append("sign_change")
        notes.append(
            "Le montant change de signe entre les deux périodes : le pourcentage "
            "ne décrit pas une croissance ou une baisse comparable."
        )

    missing = sorted(set(base_missing_months) | set(current_missing_months))
    if missing:
        flags.append("missing_months")
        notes.append(
            "Aucune commande enregistrée pour "
            + ", ".join(missing)
            + " : c'est un trou de couverture des données, pas une performance."
        )

    partial = sorted(set(base_partial_months) | set(current_partial_months))
    if partial:
        flags.append("partial_coverage")
        notes.append(
            "Période partiellement couverte ("
            + ", ".join(partial)
            + ") : les mois incomplets sont exclus du total comparable, la "
            "variation porte donc sur une population réduite."
        )

    mathematically_correct = relative_percent is not None
    interpretation_reliable = mathematically_correct and not flags

    return VariationQualification(
        metric=metric,
        base_value=round(float(base_value), 2),
        current_value=round(float(current_value), 2),
        absolute_change=absolute,
        relative_percent=relative_percent,
        mathematically_correct=mathematically_correct,
        interpretation_reliable=interpretation_reliable,
        threshold=limit,
        flags=tuple(flags),
        notes=tuple(notes),
        details={
            "base_missing_months": list(base_missing_months),
            "current_missing_months": list(current_missing_months),
            "base_partial_months": list(base_partial_months),
            "current_partial_months": list(current_partial_months),
        },
    )
