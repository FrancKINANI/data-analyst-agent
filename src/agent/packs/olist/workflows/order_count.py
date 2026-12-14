"""Parcours « nombre de commandes » : une période, un compteur, une preuve.

Le calcul existe déjà dans `get_order_count` (mesure `order_count`, outil
déclaré). Ce parcours l'expose comme capacité sélectionnable : le modèle choisit
« combien de commandes », pas une formule. Aucun SQL n'est produit ici.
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
from agent.packs.olist.tools import get_order_count


@dataclass(frozen=True)
class OrderCount:
    """Résultat complet de la capacité `order_count`."""

    start: date
    end: date
    status_filter: str | None
    count: int
    answer: str
    warnings: tuple[str, ...]
    traces: tuple[Mapping[str, Any], ...]
    default_period: bool = False

    def to_dict(self) -> dict[str, Any]:
        definition = get_measure("order_count")
        return {
            "metric": definition.id,
            "metric_version": definition.version,
            "definition": definition.definition,
            "currency": None,
            "unit": "commandes",
            "status_filter": self.status_filter,
            "period": {
                "start": self.start.isoformat(),
                "end": self.end.isoformat(),
                # D3 : la période vient du défaut « couverture complète », pas
                # d'une question de l'utilisateur.
                "default": self.default_period,
            },
            "value": self.count,
            "answer": self.answer,
            "warnings": list(self.warnings),
            "traces": list(self.traces),
        }


def count_orders(
    start: Any,
    end: Any,
    *,
    status_filter: Any = None,
    dsn: str | None = None,
    default_period: bool = False,
) -> OrderCount:
    """Compte les commandes d'une période avec la définition officielle."""
    result = get_order_count(start, end, status_filter, dsn=dsn)
    if not result.rows:
        raise ToolInputError("Le décompte n'a retourné aucune ligne.")

    count = int(result.rows[0]["commandes"] or 0)
    start_date = _as_date(start)
    end_date = _as_date(end)

    if status_filter is None:
        status_text = (
            "Statuts exclus : " + ", ".join(schema.EXCLUDED_STATUSES) + "."
        )
    else:
        status_text = f"Seul le statut {status_filter!r} est retenu."

    definition = get_measure("order_count")
    lines = [
        (
            f"Du {start_date} au {end_date}, {count} commande"
            f"{'s' if count > 1 else ''} distincte"
            f"{'s' if count > 1 else ''} avec au moins une ligne d'article."
        )
    ]
    if default_period:
        lines.append(
            "Aucune période n'ayant été précisée, le décompte porte sur toute "
            f"la couverture disponible ({schema.COVERAGE_START} → "
            f"{schema.COVERAGE_END})."
        )
    lines.extend(
        [
            "",
            f"Définition ({definition.cite()}) : {definition.definition}.",
            status_text,
            "Une commande sans ligne d'article n'est pas comptée : elle ne "
            "contribue à aucun montant et le décompte reste réconciliable "
            "avec les totaux.",
            "Limites : " + " ".join(schema.KNOWN_LIMITATIONS),
        ]
    )

    return OrderCount(
        start=start_date,
        end=end_date,
        status_filter=status_filter,
        count=count,
        answer="\n".join(lines),
        warnings=tuple(result.warnings),
        traces=(result.trace,),
        default_period=default_period,
    )


def _as_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


class OrderCountStep:
    """Étape d'orchestration : `order_count_request` → `state.data["order_count"]`."""

    name = "order_count"

    def __init__(self, dsn: str | None = None) -> None:
        self.dsn = dsn

    def run(self, state: RunState) -> StepOutcome:
        request = state.data.get("order_count_request")
        if not isinstance(request, Mapping):
            return StepOutcome(
                state,
                Outcome.FAILED,
                message="Période absente : `state.data['order_count_request']` est requis.",
            )

        try:
            result = count_orders(
                request["start"],
                request["end"],
                status_filter=request.get("status_filter"),
                dsn=self.dsn,
                default_period=bool(request.get("default_period")),
            )
        except ToolInputError as error:
            return StepOutcome(state, Outcome.FAILED, message=str(error))

        state.data["order_count"] = result.to_dict()
        state.data["answer"] = result.answer
        state.data["next"] = None

        return StepOutcome(
            state,
            attributes={
                "count": result.count,
                "start": result.start.isoformat(),
                "end": result.end.isoformat(),
                "default_period": result.default_period,
            },
        )
