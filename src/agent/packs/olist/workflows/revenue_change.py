"""Parcours US1 : comparer le revenu entre deux périodes.

Le parcours est une étape (`Step`) exécutable par le runner : il interroge les
outils, calcule l'écart, puis produit une réponse qui énonce la valeur, la
définition, les filtres et les limites.

Ce module ne parle pas à l'utilisateur en langage naturel libre : il assemble une
réponse structurée et son texte. L'interprétation d'une question en périodes est
faite en amont par `interpret_question` ; elle remplit `state.data["periods"]`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping

from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome, StepOutcome
from agent.core.semantic import get_measure
from agent.core.types import ToolInputError
from agent.packs.olist import schema
from agent.packs.olist.analysis.period_comparison import (
    PeriodComparison,
    PeriodSummary,
    compare,
    summarise,
)
from agent.packs.olist.tools import get_monthly_revenue


def _brl(value: float) -> str:
    """Formate un montant en BRL, à la française."""
    formatted = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    return f"{formatted} BRL"


def _pct(value: float | None) -> str:
    if value is None:
        return "non calculable"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.2f} %".replace(".", ",")


@dataclass(frozen=True)
class RevenueComparison:
    """Résultat complet du parcours US1."""

    base: PeriodSummary
    current: PeriodSummary
    comparison: PeriodComparison
    status_filter: str | None
    traces: tuple[Mapping[str, Any], ...]
    answer: str
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        definition = get_measure("revenue")
        return {
            "metric": definition.id,
            "metric_version": definition.version,
            "definition": definition.definition,
            "currency": schema.CURRENCY,
            "status_filter": self.status_filter,
            "base": {
                "label": self.base.label,
                "start": self.base.start.isoformat(),
                "end": self.base.end.isoformat(),
                "revenue": self.base.revenue,
                "comparable_revenue": self.base.comparable_revenue,
                "freight": self.base.freight,
                "orders": self.base.orders,
                "partial_months": list(self.base.partial_months),
            },
            "current": {
                "label": self.current.label,
                "start": self.current.start.isoformat(),
                "end": self.current.end.isoformat(),
                "revenue": self.current.revenue,
                "comparable_revenue": self.current.comparable_revenue,
                "freight": self.current.freight,
                "orders": self.current.orders,
                "partial_months": list(self.current.partial_months),
            },
            "change": {
                "absolute": self.comparison.absolute_change,
                "relative_percent": self.comparison.relative_change,
                "direction": self.comparison.direction,
                "comparable": self.comparison.comparable,
            },
            "answer": self.answer,
            "warnings": list(self.warnings),
            "traces": list(self.traces),
        }


def compare_revenue_periods(
    base_start: Any,
    base_end: Any,
    current_start: Any,
    current_end: Any,
    *,
    status_filter: Any = None,
    dsn: str | None = None,
    base_label: str = "période de référence",
    current_label: str = "période comparée",
) -> RevenueComparison:
    """Compare le revenu approuvé de deux périodes.

    Raises:
        ToolInputError: période invalide, hors couverture, statut inconnu.
    """
    base_result = get_monthly_revenue(base_start, base_end, status_filter, dsn=dsn)
    current_result = get_monthly_revenue(current_start, current_end, status_filter, dsn=dsn)

    base_summary = summarise(
        base_label,
        _as_date(base_start),
        _as_date(base_end),
        base_result.rows,
    )
    current_summary = summarise(
        current_label,
        _as_date(current_start),
        _as_date(current_end),
        current_result.rows,
    )
    comparison = compare(base_summary, current_summary)

    warnings = list(base_result.warnings) + list(current_result.warnings)
    warnings += list(comparison.warnings)

    answer = _render_answer(base_summary, current_summary, comparison, status_filter)

    return RevenueComparison(
        base=base_summary,
        current=current_summary,
        comparison=comparison,
        status_filter=status_filter,
        traces=(base_result.trace, current_result.trace),
        answer=answer,
        warnings=tuple(dict.fromkeys(warnings)),
    )


def _as_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _render_answer(
    base: PeriodSummary,
    current: PeriodSummary,
    comparison: PeriodComparison,
    status_filter: str | None,
) -> str:
    """Assemble la réponse : valeur, définition, filtres, limites."""
    excluded = "aucun (tous statuts inclus)"
    if status_filter is None:
        excluded = ", ".join(schema.EXCLUDED_STATUSES)
    else:
        excluded = f"seul le statut {status_filter!r} est retenu"

    lines = [
        (
            f"Le montant produit passe de {_brl(base.comparable_revenue)} "
            f"({base.start} → {base.end}) à {_brl(current.comparable_revenue)} "
            f"({current.start} → {current.end}), soit {_brl(abs(comparison.absolute_change))} "
            f"de {comparison.direction} ({_pct(comparison.relative_change)})."
        ),
        "",
        f"Définition ({get_measure('revenue').cite()}) : {get_measure('revenue').definition}.",
        f"Devise : {schema.CURRENCY}.",
        f"Statuts : {excluded}.",
        f"Commandes : {base.comparable_orders} puis {current.comparable_orders}.",
    ]

    if base.partial_months or current.partial_months:
        partials = sorted(set(base.partial_months) | set(current.partial_months))
        lines.append(
            "Mois incomplets exclus du total comparable : " + ", ".join(partials) + "."
        )

    lines.append("Limites : " + " ".join(schema.KNOWN_LIMITATIONS))
    return "\n".join(lines)


class RevenueComparisonStep:
    """Étape d'orchestration du parcours US1.

    Lit `state.data["periods"]` (base et current), écrit `state.data["comparison"]`
    et `state.data["answer"]`, puis termine le run.
    """

    name = "revenue_comparison"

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

        try:
            result = compare_revenue_periods(
                periods["base"][0],
                periods["base"][1],
                periods["current"][0],
                periods["current"][1],
                status_filter=periods.get("status_filter"),
                dsn=self.dsn,
            )
        except ToolInputError as error:
            # Erreur d'entrée : on ne réessaie pas (ADR-007).
            return StepOutcome(state, Outcome.FAILED, message=str(error))

        state.data["comparison"] = result.to_dict()
        state.data["answer"] = result.answer
        state.data["next"] = None

        return StepOutcome(
            state,
            attributes={
                "relative_percent": result.comparison.relative_change,
                "comparable": result.comparison.comparable,
                "rows": result.base.months + result.current.months,
            },
        )
