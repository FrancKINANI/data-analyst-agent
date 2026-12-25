"""Comparaison de deux périodes (T010) : calcul pur, sans SQL ni LLM.

Règle issue de `docs/metrics/revenue.md` et `tasks.md` : un mois incomplet n'est
jamais traité comme un mois complet. On l'affiche, mais on l'exclut du total
comparable — sinon une période de 3 mois tronquée paraîtrait en baisse.

Aucune dépendance : ce module ne fait que des additions et des divisions sur des
lignes déjà extraites par les outils.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class PeriodSummary:
    """Résumé d'une période, avec la part réellement comparable."""

    label: str
    start: date
    end: date
    months: int
    revenue: float
    freight: float
    orders: int
    comparable_revenue: float
    comparable_orders: int
    partial_months: tuple[str, ...] = ()
    missing_months: tuple[str, ...] = ()
    rows: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)

    @property
    def complete(self) -> bool:
        """Vrai si la période ne contient aucun mois incomplet."""
        return not self.partial_months


@dataclass(frozen=True)
class PeriodComparison:
    """Écart entre deux périodes, exprimé en absolu et en relatif."""

    base: PeriodSummary
    current: PeriodSummary
    absolute_change: float
    relative_change: float | None
    comparable: bool
    warnings: tuple[str, ...] = ()

    @property
    def direction(self) -> str:
        if self.absolute_change > 0:
            return "hausse"
        if self.absolute_change < 0:
            return "baisse"
        return "stable"


def _month_key(month: str) -> tuple[int, int]:
    """Extrait (année, mois) d'une date ISO `AAAA-MM-JJ` ou de `AAAA-MM`."""
    parts = str(month).split("-")
    return int(parts[0]), int(parts[1])


def month_period(month: str) -> str:
    """Clé mensuelle `AAAA-MM` d'une date ISO `AAAA-MM` ou `AAAA-MM-JJ`."""
    year, number = _month_key(month)
    return f"{year:04d}-{number:02d}"


def is_partial_month(month: str, start: date, end: date) -> bool:
    """Un mois est incomplet s'il est le premier ou le dernier et ne couvre pas le mois."""
    year, month_number = _month_key(month)
    last_day = calendar.monthrange(year, month_number)[1]

    if (year, month_number) == (start.year, start.month) and start.day != 1:
        return True
    if (year, month_number) == (end.year, end.month) and end.day != last_day:
        return True
    return False


def summarise(
    label: str,
    start: date,
    end: date,
    rows: Sequence[Mapping[str, Any]],
) -> PeriodSummary:
    """Agrège des lignes mensuelles en un résumé de période."""
    revenue = 0.0
    freight = 0.0
    orders = 0
    comparable_revenue = 0.0
    comparable_orders = 0
    partial: list[str] = []
    present: set[str] = set()

    for row in rows:
        month = str(row["mois"])
        present.add(month)
        month_revenue = float(row["revenu_produits"] or 0)
        month_freight = float(row["fret"] or 0)
        month_orders = int(row["commandes"] or 0)

        revenue += month_revenue
        freight += month_freight
        orders += month_orders

        if is_partial_month(month, start, end):
            partial.append(month)
            continue

        comparable_revenue += month_revenue
        comparable_orders += month_orders

    return PeriodSummary(
        label=label,
        start=start,
        end=end,
        months=len(rows),
        revenue=round(revenue, 2),
        freight=round(freight, 2),
        orders=orders,
        comparable_revenue=round(comparable_revenue, 2),
        comparable_orders=comparable_orders,
        partial_months=tuple(partial),
        missing_months=missing_months(start, end, present),
        rows=tuple(rows),
    )


def missing_months(start: date, end: date, present: set[str]) -> tuple[str, ...]:
    """Mois de la période sans aucune ligne : trou de couverture, pas un zéro."""
    known = {_month_key(month) for month in present}
    missing: list[str] = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        if (year, month) not in known:
            missing.append(f"{year:04d}-{month:02d}")
        month += 1
        if month > 12:
            year, month = year + 1, 1
    return tuple(missing)


def compare(base: PeriodSummary, current: PeriodSummary) -> PeriodComparison:
    """Compare deux résumés, sans jamais inventer un pourcentage sans base."""
    absolute = round(current.comparable_revenue - base.comparable_revenue, 2)

    relative: float | None = None
    warnings: list[str] = []

    if base.comparable_revenue == 0:
        warnings.append(
            "La période de référence est à zéro : la variation relative n'a pas de sens."
        )
    else:
        relative = round(absolute / base.comparable_revenue * 100, 2)

    if base.partial_months:
        warnings.append(
            f"{base.label} contient un ou plusieurs mois incomplets "
            f"({', '.join(base.partial_months)}) : exclus du total comparable."
        )
    if current.partial_months:
        warnings.append(
            f"{current.label} contient un ou plusieurs mois incomplets "
            f"({', '.join(current.partial_months)}) : exclus du total comparable."
        )

    comparable = base.complete and current.complete
    if not comparable and base.comparable_revenue and current.comparable_revenue:
        warnings.append(
            "Les périodes ne sont pas strictement comparables : lire l'écart "
            "sur les totaux comparables uniquement."
        )

    return PeriodComparison(
        base=base,
        current=current,
        absolute_change=absolute,
        relative_change=relative,
        comparable=comparable,
        warnings=tuple(warnings),
    )
