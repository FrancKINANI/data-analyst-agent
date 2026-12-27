"""Parcours US2 : décomposer une variation par catégorie ou par État.

Le parcours réutilise exactement la mesure et les filtres de l'US1, puis
décompose la variation sur les **mois complets** de chaque période. Les mois
partiels sont exclus, comme dans le total comparable, sinon les segments ne
pourraient pas réconcilier le total.

Ce parcours ne conclut jamais à une causalité : il classe des contributions
descriptives. La phrase de réponse le dit, et le résultat le porte aussi.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Mapping

from agent.core.completeness import build_completeness, traces_truncated
from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome, StepOutcome
from agent.core.semantic import get_dimension, get_measure
from agent.core.types import ToolInputError
from agent.core.visualizations import MAX_SERIES
from agent.packs.olist import schema
from agent.packs.olist.analysis.revenue_drivers import Decomposition, build_decomposition
from agent.packs.olist.analysis.period_comparison import (
    PeriodComparison,
    PeriodSummary,
    month_period,
)
from agent.packs.olist.analysis.variation_qualification import VariationQualification
from agent.packs.olist.dimensions import get_dimension_distribution
from agent.packs.olist.workflows.revenue_change import compare_revenue_periods


def _brl(value: float) -> str:
    formatted = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    return f"{formatted} BRL"


def _pct(value: float | None) -> str:
    if value is None:
        return "non calculable"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.2f} %".replace(".", ",")


def _comparable_window(start: date, end: date) -> tuple[date, date]:
    """Réduit une période à ses mois entiers, sans jamais inventer un jour."""
    if start > end:
        raise ToolInputError(
            f"Début {start} postérieur à la fin {end} pour la décomposition."
        )

    if start.day != 1:
        start = (
            date(start.year + 1, 1, 1)
            if start.month == 12
            else date(start.year, start.month + 1, 1)
        )

    last_day = calendar.monthrange(end.year, end.month)[1]
    if end.day != last_day:
        end = date(end.year, end.month, 1) - timedelta(days=1)

    if start > end:
        raise ToolInputError(
            "La période ne contient aucun mois complet : une décomposition "
            "compterait des mois tronqués et ne réconcilierait pas le total."
        )
    return start, end


@dataclass(frozen=True)
class RevenueDrivers:
    """Résultat complet de l'US2."""

    base: PeriodSummary
    current: PeriodSummary
    comparison: PeriodComparison
    decomposition: Decomposition
    status_filter: str | None
    answer: str
    warnings: tuple[str, ...]
    traces: tuple[Mapping[str, Any], ...]
    qualification: VariationQualification

    def to_dict(self) -> dict[str, Any]:
        driver = get_measure("revenue")
        dimension = get_dimension(self.decomposition.dimension)
        return {
            "metric": driver.id,
            "metric_version": driver.version,
            "definition": driver.definition,
            "dimension": dimension.id,
            "dimension_version": dimension.version,
            "dimension_label": dimension.label,
            "currency": schema.CURRENCY,
            "status_filter": self.status_filter,
            "base": {
                "start": self.base.start.isoformat(),
                "end": self.base.end.isoformat(),
                "comparable_revenue": self.base.comparable_revenue,
            },
            "current": {
                "start": self.current.start.isoformat(),
                "end": self.current.end.isoformat(),
                "comparable_revenue": self.current.comparable_revenue,
            },
            "change": {
                "absolute": self.comparison.absolute_change,
                "relative_percent": self.comparison.relative_change,
                "direction": self.comparison.direction,
                "qualification": self.qualification.to_dict(),
            },
            "segments": [segment.to_dict() for segment in self.decomposition.segments],
            "others": (
                self.decomposition.others.to_dict()
                if self.decomposition.others
                else None
            ),
            "reconciled": self.decomposition.reconciled,
            "completeness": build_completeness(
                partial_periods=[
                    month_period(month)
                    for month in self.base.partial_months
                    + self.current.partial_months
                ],
                missing_periods=[
                    month_period(month)
                    for month in self.base.missing_months
                    + self.current.missing_months
                ],
                truncated=traces_truncated(self.traces),
                totals_consistent=self.decomposition.reconciled,
            ),
            "answer": self.answer,
            "warnings": list(self.warnings),
            "traces": list(self.traces),
        }


def compare_revenue_drivers(
    base_start: Any,
    base_end: Any,
    current_start: Any,
    current_end: Any,
    *,
    dimension: str = "category",
    status_filter: Any = None,
    top: int = 12,
    dsn: str | None = None,
    base_label: str = "période de référence",
    current_label: str = "période comparée",
) -> RevenueDrivers:
    """Compare deux périodes puis décompose la variation par dimension."""
    definition = get_dimension(dimension)
    if not definition.usable:
        raise ToolInputError(
            f"Dimension {definition.id!r} non disponible : statut "
            f"{definition.status!r}. {definition.notes}"
        )

    comparison_result = compare_revenue_periods(
        base_start,
        base_end,
        current_start,
        current_end,
        status_filter=status_filter,
        dsn=dsn,
    )
    base_window = _comparable_window(
        comparison_result.base.start, comparison_result.base.end
    )
    current_window = _comparable_window(
        comparison_result.current.start, comparison_result.current.end
    )

    base_rows = get_dimension_distribution(
        definition.id, base_window[0], base_window[1], status_filter, dsn=dsn
    )
    current_rows = get_dimension_distribution(
        definition.id, current_window[0], current_window[1], status_filter, dsn=dsn
    )

    decomposition = build_decomposition(
        dimension=definition.id,
        dimension_version=definition.version,
        base_rows=base_rows.rows,
        current_rows=current_rows.rows,
        base_total=comparison_result.base.comparable_revenue,
        current_total=comparison_result.current.comparable_revenue,
        unknown_bucket=definition.unknown_bucket,
        top=top,
    )

    warnings = list(comparison_result.warnings)
    warnings += list(decomposition.warnings)
    if (
        comparison_result.base.partial_months
        or comparison_result.current.partial_months
    ):
        warnings.append(
            "La décomposition porte uniquement sur les mois complets : "
            "les mois tronqués sont exclus des deux périodes."
        )

    answer = _render_answer(
        comparison_result.comparison,
        decomposition,
        definition.label,
        status_filter,
        comparison_result.qualification,
    )

    return RevenueDrivers(
        base=comparison_result.base,
        current=comparison_result.current,
        comparison=comparison_result.comparison,
        decomposition=decomposition,
        status_filter=status_filter,
        answer=answer,
        warnings=tuple(dict.fromkeys(warnings)),
        traces=(
            *comparison_result.traces,
            base_rows.trace,
            current_rows.trace,
        ),
        qualification=comparison_result.qualification,
    )


def _render_answer(
    comparison: PeriodComparison,
    decomposition: Decomposition,
    dimension_label: str,
    status_filter: str | None,
    qualification: VariationQualification,
) -> str:
    top = decomposition.segments[:3]
    contributors = "; ".join(
        f"{segment.label} {segment.change:+.2f} BRL ({_pct(segment.change_share)} de la variation)"
        for segment in top
    )

    lines = [
        (
            f"Le montant produit passe de {_brl(comparison.base.comparable_revenue)} "
            f"à {_brl(comparison.current.comparable_revenue)}, soit "
            f"{_brl(abs(comparison.absolute_change))} de {comparison.direction} "
            f"({_pct(comparison.relative_change)})."
        ),
    ]

    if qualification.flags:
        lines.append(
            "Lecture de la variation : "
            + (
                "peu interprétable comme tendance en l'état"
                if not qualification.interpretation_reliable
                else "interprétable comme tendance"
            )
            + " — "
            + " ".join(qualification.notes)
        )

    lines.extend(
        [
        "",
        f"Décomposition par {dimension_label.lower()} "
        f"({decomposition.dimension} v{decomposition.dimension_version}) : "
        f"{contributors}.",
        ]
    )

    unknown = [segment for segment in decomposition.segments if segment.unknown]
    if unknown or (decomposition.others and decomposition.others.unknown):
        lines.append(
            "Le segment « catégorie inconnue » est conservé : il fait partie du total."
        )
    if decomposition.others:
        lines.append(
            f"{decomposition.others.label} regroupés : "
            f"{decomposition.others.change:+.2f} BRL."
        )

    gap = round(
        (
            sum(segment.current for segment in decomposition.segments)
            + (decomposition.others.current if decomposition.others else 0.0)
        )
        - decomposition.current_total,
        2,
    )
    lines.append(
        "Réconciliation : somme des segments = total de période, écart "
        f"{gap:+.2f} BRL."
    )

    if status_filter is None:
        lines.append(
            "Statuts exclus : " + ", ".join(schema.EXCLUDED_STATUSES) + "."
        )
    else:
        lines.append(f"Seul le statut {status_filter!r} est retenu.")
    lines.append("Limites : " + " ".join(schema.KNOWN_LIMITATIONS))
    lines.append(
        "Ce classement décrit où la variation s'est produite ; il n'établit "
        "aucune causalité."
    )
    return "\n".join(lines)


class RevenueDriversStep:
    """Étape d'orchestration : `periods` → décomposition par dimension."""

    name = "revenue_drivers"

    def __init__(self, dsn: str | None = None) -> None:
        self.dsn = dsn

    def run(self, state: RunState) -> StepOutcome:
        periods = state.data.get("periods")
        if not isinstance(periods, Mapping):
            return StepOutcome(
                state,
                Outcome.FAILED,
                message="Périodes absentes : `state.data['periods']` est requis.",
            )

        dimension = str(state.data.get("dimension") or "category")
        top = state.data.get("top", 12)
        # Une composition consacre une série à chaque segment (seau « autres »
        # compris) : borner le top évite de dépasser le plafond de séries.
        if state.data.get("visualization_objective") == "composition":
            top = min(top, MAX_SERIES - 1)
        try:
            result = compare_revenue_drivers(
                periods["base"][0],
                periods["base"][1],
                periods["current"][0],
                periods["current"][1],
                dimension=dimension,
                status_filter=periods.get("status_filter"),
                top=top,
                dsn=self.dsn,
            )
        except ToolInputError as error:
            return StepOutcome(state, Outcome.FAILED, message=str(error))

        state.data["decomposition"] = result.to_dict()
        state.data["answer"] = result.answer
        state.data["next"] = None

        return StepOutcome(
            state,
            attributes={
                "dimension": result.decomposition.dimension,
                "dimension_version": result.decomposition.dimension_version,
                "reconciled": result.decomposition.reconciled,
                "segments": len(result.decomposition.segments),
            },
        )
