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

from agent.core.completeness import build_completeness, traces_truncated
from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome, StepOutcome
from agent.core.semantic import get_measure
from agent.core.types import ToolInputError
from agent.packs.olist import schema
from agent.packs.olist.analysis.period_comparison import (
    PeriodComparison,
    PeriodSummary,
    compare,
    month_period,
    summarise,
)
from agent.packs.olist.analysis.variation_qualification import (
    VariationQualification,
    qualify_variation,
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
    qualification: VariationQualification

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
                "missing_months": list(self.base.missing_months),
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
                "missing_months": list(self.current.missing_months),
            },
            "change": {
                "absolute": self.comparison.absolute_change,
                "relative_percent": self.comparison.relative_change,
                "direction": self.comparison.direction,
                "comparable": self.comparison.comparable,
                # N1 : le pourcentage est conservé tel quel ; sa lecture est
                # qualifiée séparément (base faible, mois manquants, couverture).
                "qualification": self.qualification.to_dict(),
            },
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
            ),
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
    qualification = qualify_variation(
        metric="revenue",
        base_value=base_summary.comparable_revenue,
        current_value=current_summary.comparable_revenue,
        relative_percent=comparison.relative_change,
        base_missing_months=base_summary.missing_months,
        current_missing_months=current_summary.missing_months,
        base_partial_months=base_summary.partial_months,
        current_partial_months=current_summary.partial_months,
    )

    warnings = list(base_result.warnings) + list(current_result.warnings)
    warnings += list(comparison.warnings)
    warnings += [note for note in qualification.notes if note not in warnings]

    answer = _render_answer(
        base_summary, current_summary, comparison, status_filter, qualification
    )

    return RevenueComparison(
        base=base_summary,
        current=current_summary,
        comparison=comparison,
        status_filter=status_filter,
        traces=(base_result.trace, current_result.trace),
        answer=answer,
        warnings=tuple(dict.fromkeys(warnings)),
        qualification=qualification,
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
    qualification: VariationQualification,
) -> str:
    """Assemble la réponse : valeurs absolues, variation, définition, filtres.

    La variation relative est toujours accompagnée des deux montants absolus,
    et sa portée analytique est dite explicitement (N1). La définition citée
    reste la définition de référence : un filtre d'exécution ne la réécrit pas
    (N3).
    """
    definition = get_measure("revenue")

    lines = [
        (
            f"Le montant produit passe de {_brl(base.comparable_revenue)} "
            f"({base.start} → {base.end}) à {_brl(current.comparable_revenue)} "
            f"({current.start} → {current.end}), soit {_brl(abs(comparison.absolute_change))} "
            f"de {comparison.direction} ({_pct(comparison.relative_change)})."
        )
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
            f"Définition de référence ({definition.cite()}) : {definition.definition}.",
        ]
    )
    if status_filter is None:
        lines.append(
            "Filtre effectif de cette exécution : filtre par défaut de la mesure "
            "(" + ", ".join(schema.EXCLUDED_STATUSES) + " exclus)."
        )
    else:
        lines.append(
            f"Filtre effectif de cette exécution : seul le statut {status_filter!r} "
            "est retenu ; la définition de référence n'est ni modifiée ni "
            "applicable telle quelle à cette population."
        )

    lines.extend(
        [
            f"Devise : {schema.CURRENCY}.",
            f"Commandes : {base.comparable_orders} puis {current.comparable_orders}.",
        ]
    )

    if base.partial_months or current.partial_months:
        partials = sorted(set(base.partial_months) | set(current.partial_months))
        lines.append(
            "Mois incomplets exclus du total comparable : " + ", ".join(partials) + "."
        )

    missing = sorted(set(base.missing_months) | set(current.missing_months))
    if missing:
        lines.append("Mois sans aucune commande : " + ", ".join(missing) + ".")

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
                "variation_flags": list(result.qualification.flags),
                "variation_interpretation_reliable": result.qualification.interpretation_reliable,
                "rows": result.base.months + result.current.months,
            },
        )
