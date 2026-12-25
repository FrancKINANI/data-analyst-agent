"""Parcours « évolution mensuelle du revenu » (ADR-019, incrément 4).

Expose la série mensuelle déjà calculée par `get_monthly_revenue`, sans nouvelle
formule : une ligne par mois présent en base, dans l'ordre chronologique. Les
mois absents ne sont jamais fabriqués ni complétés à zéro ; les mois partiels
aux bornes de la période sont signalés explicitement.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Mapping

from agent.core.completeness import build_completeness, traces_truncated
from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome, StepOutcome
from agent.core.semantic import get_measure
from agent.core.types import ToolInputError
from agent.packs.olist import schema
from agent.packs.olist.analysis.period_comparison import (
    is_partial_month,
    missing_months,
)
from agent.packs.olist.tools import get_monthly_revenue

_MONTH_LABELS = (
    "janv.",
    "févr.",
    "mars",
    "avr.",
    "mai",
    "juin",
    "juil.",
    "août",
    "sept.",
    "oct.",
    "nov.",
    "déc.",
)


def _brl(value: float) -> str:
    formatted = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    return f"{formatted} BRL"


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value).strip())


def _month_key(value: Any) -> str:
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return f"{value.year:04d}-{value.month:02d}"
    text = str(value).strip()
    if len(text) == 7:
        text = f"{text}-01"
    try:
        parsed = date.fromisoformat(text[:10])
    except ValueError as error:
        raise ToolInputError(
            f"Mois invalide retourné par l'outil mensuel : {value!r}."
        ) from error
    return f"{parsed.year:04d}-{parsed.month:02d}"


def _month_label(month: str) -> str:
    year, number = month.split("-")
    return f"{_MONTH_LABELS[int(number) - 1]} {year}"


@dataclass(frozen=True)
class RevenueEvolution:
    """Résultat complet du parcours d'évolution mensuelle."""

    start: date
    end: date
    status_filter: str | None
    points: tuple[Mapping[str, Any], ...]
    partial_months: tuple[str, ...]
    missing_months: tuple[str, ...]
    answer: str
    warnings: tuple[str, ...]
    traces: tuple[Mapping[str, Any], ...]

    @property
    def truncated(self) -> bool:
        return traces_truncated(self.traces)

    def completeness(self) -> dict[str, Any]:
        return build_completeness(
            partial_periods=self.partial_months,
            missing_periods=self.missing_months,
            truncated=self.truncated,
        )

    def to_dict(self) -> dict[str, Any]:
        definition = get_measure("revenue")
        return {
            "metric": definition.id,
            "metric_version": definition.version,
            "definition": definition.definition,
            "currency": schema.CURRENCY,
            "status_filter": self.status_filter,
            "period": {
                "start": self.start.isoformat(),
                "end": self.end.isoformat(),
            },
            "points": [dict(point) for point in self.points],
            "partial_months": list(self.partial_months),
            "missing_months": list(self.missing_months),
            "completeness": self.completeness(),
            "answer": self.answer,
            "warnings": list(self.warnings),
            "traces": list(self.traces),
        }


def monthly_revenue_evolution(
    start: Any,
    end: Any,
    *,
    status_filter: Any = None,
    dsn: str | None = None,
) -> RevenueEvolution:
    """Série mensuelle ordonnée, sans fabriquer les périodes absentes."""
    start_date = _as_date(start)
    end_date = _as_date(end)
    result = get_monthly_revenue(start_date, end_date, status_filter, dsn=dsn)

    points_by_month: dict[str, dict[str, Any]] = {}
    for row in result.rows:
        month = _month_key(row.get("mois"))
        if month in points_by_month:
            raise ToolInputError(f"Mois dupliqué dans la série mensuelle : {month}.")
        points_by_month[month] = {
            "month": month,
            "label": _month_label(month),
            "revenue": float(row.get("revenu_produits") or 0),
            "freight": float(row.get("fret") or 0),
            "orders": int(row.get("commandes") or 0),
        }

    ordered = [points_by_month[key] for key in sorted(points_by_month)]
    partial = [
        point["month"]
        for point in ordered
        if is_partial_month(f"{point['month']}-01", start_date, end_date)
    ]
    missing = list(
        missing_months(start_date, end_date, {point["month"] for point in ordered})
    )

    warnings = list(result.warnings)
    if partial:
        warnings.append(
            "Mois partiels aux bornes de la période : " + ", ".join(partial) + "."
        )
    if missing:
        warnings.append(
            "Mois sans aucune ligne sur la période (non fabriqués) : "
            + ", ".join(missing)
            + "."
        )

    answer = _render_answer(
        start_date,
        end_date,
        ordered,
        partial,
        missing,
        status_filter,
    )
    return RevenueEvolution(
        start=start_date,
        end=end_date,
        status_filter=status_filter,
        points=tuple(ordered),
        partial_months=tuple(partial),
        missing_months=tuple(missing),
        answer=answer,
        warnings=tuple(dict.fromkeys(warnings)),
        traces=(result.trace,),
    )


def _render_answer(
    start: date,
    end: date,
    points: list[dict[str, Any]],
    partial: list[str],
    missing: list[str],
    status_filter: str | None,
) -> str:
    definition = get_measure("revenue")
    count = len(points)
    lines = [
        f"Revenu mensuel du {start} au {end} : {count} mois présent"
        f"{'s' if count > 1 else ''} dans les données."
    ]
    if points:
        lines.append("Valeurs mensuelles :")
        lines.extend(
            f"- {point['label']} : {_brl(point['revenue'])} "
            f"({point['orders']} commande{'s' if point['orders'] > 1 else ''})"
            for point in points
        )
    else:
        lines.append("Aucune ligne mensuelle sur la période.")

    if partial:
        lines.append(
            "Mois partiels (bornes de période en cours de mois) : "
            + ", ".join(partial)
            + "."
        )
    if missing:
        lines.append(
            "Mois sans aucune ligne sur la période, ni fabriqués ni complétés à "
            "zéro : " + ", ".join(missing) + "."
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
            "est retenu."
        )
    lines.append("Limites : " + " ".join(schema.KNOWN_LIMITATIONS))
    return "\n".join(lines)


class RevenueEvolutionStep:
    """Étape d'orchestration : `evolution_request` → `state.data["evolution"]`."""

    name = "revenue_evolution"

    def __init__(self, dsn: str | None = None) -> None:
        self.dsn = dsn

    def run(self, state: RunState) -> StepOutcome:
        request = state.data.get("evolution_request")
        if not isinstance(request, Mapping):
            return StepOutcome(
                state,
                Outcome.FAILED,
                message=(
                    "Période absente : `state.data['evolution_request']` est requis."
                ),
            )
        try:
            result = monthly_revenue_evolution(
                request["start"],
                request["end"],
                status_filter=request.get("status_filter"),
                dsn=self.dsn,
            )
        except ToolInputError as error:
            return StepOutcome(state, Outcome.FAILED, message=str(error))

        state.data["evolution"] = result.to_dict()
        state.data["answer"] = result.answer
        state.data["next"] = None
        return StepOutcome(
            state,
            attributes={
                "start": result.start.isoformat(),
                "end": result.end.isoformat(),
                "points": len(result.points),
                "partial_months": len(result.partial_months),
                "missing_months": len(result.missing_months),
                "complete": result.completeness()["complete"],
            },
        )
