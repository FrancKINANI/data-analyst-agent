"""Décalages temporels relatifs, calculés sans modèle (FR-01).

« et le trimestre précédent ? » ne doit pas dépendre de l'humeur d'un LLM. Cette
étape reconnaît une expression relative bornée, décale **les deux périodes** du
tour précédent du même nombre de mois, conserve la durée et vérifie la
couverture. Si l'expression est ambiguë ou sort de la couverture, elle demande
une clarification au lieu de deviner.

Elle ne lit que des paramètres déjà validés (`periods`, `result.capability`) :
aucune donnée n'est réinterprétée, aucune définition n'est modifiée.
"""

from __future__ import annotations

import re
import unicodedata
from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping, Sequence

from agent.core import semantic
from agent.core.orchestration.state import RunState
from agent.core.orchestration.step import Outcome, StepOutcome
from agent.packs.olist import schema

MONTH = 1
QUARTER = 3
YEAR = 12


@dataclass(frozen=True)
class Resolution:
    """Résultat de la reconnaissance : résolu, ambigu, hors couverture ou absent."""

    status: str
    base: tuple[str, str] | None = None
    current: tuple[str, str] | None = None
    label: str = ""
    message: str = ""

    @property
    def resolved(self) -> bool:
        return self.status == "resolved"


_NEXT = r"(suivant|suivante|d'apr[èe]s|next|after)"
_PREVIOUS = r"(pr[ée]c[ée]dent|pr[ée]c[ée]dente|d'avant|dernier|derni[èe]re|before|previous|last)"

_PATTERNS: tuple[tuple[re.Pattern[str], int, str], ...] = (
    # Anglais : l'adjectif précède le nom (« previous quarter »).
    (re.compile(r"\b(previous|last)\s+quarter\b"), -QUARTER, "trimestre précédent"),
    (re.compile(r"\b(next|following)\s+quarter\b"), QUARTER, "trimestre suivant"),
    (re.compile(r"\b(previous|last)\s+month\b"), -MONTH, "mois précédent"),
    (re.compile(r"\b(next|following)\s+month\b"), MONTH, "mois suivant"),
    (re.compile(r"\b(previous|last)\s+year\b"), -YEAR, "année précédente"),
    (re.compile(r"\b(next|following)\s+year\b"), YEAR, "année suivante"),
    (re.compile(r"\bprevious\s+period\b"), 0, "période précédente"),
    # Même période l'an dernier : décalage annuel explicite.
    (
        re.compile(
            r"(m[êe]me\s+p[ée]riode\s+(l'an|de l'ann[ée]e)\s+(dernier|derni[èe]re)|"
            r"same\s+period\s+last\s+year|year[\s-]over[\s-]year)"
        ),
        -YEAR,
        "même période l'an dernier",
    ),
    (
        re.compile(rf"\b(trimestre|quarter)\s+{_NEXT}\b"),
        QUARTER,
        "trimestre suivant",
    ),
    (
        re.compile(rf"\b(trimestre|quarter)\s+{_PREVIOUS}\b"),
        -QUARTER,
        "trimestre précédent",
    ),
    (re.compile(rf"\b(mois|month)\s+{_NEXT}\b"), MONTH, "mois suivant"),
    (re.compile(rf"\b(mois|month)\s+{_PREVIOUS}\b"), -MONTH, "mois précédent"),
    (
        re.compile(rf"\b(ann[ée]e|an|year)\s+{_NEXT}\b"),
        YEAR,
        "année suivante",
    ),
    (
        re.compile(rf"\b(ann[ée]e|an|year)\s+{_PREVIOUS}\b"),
        -YEAR,
        "année précédente",
    ),
    (
        re.compile(
            rf"\b(p[ée]riode|period)\s+{_PREVIOUS}\b|"
            r"\b(la\s+)?p[ée]riode\s+d'avant\b|"
            r"\b(celle|celui|celles|ceux)\s+d'avant\b"
        ),
        0,
        "période précédente",
    ),
)


def _normalise(question: str) -> str:
    return " ".join(question.lower().replace("’", "'").split())


def _fold(question: str) -> str:
    """Minuscules, sans accents : la détection d'axe ne dépend pas du clavier."""
    decomposed = unicodedata.normalize("NFKD", _normalise(question))
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _dimension_in_question(question: str) -> str | None:
    """Dimension explicitement nommée (« et par État ? »), sinon `None`.

    On ne devine pas un axe absent : sans mention, l'étape conserve celui du
    tour précédent. Un seul axe nommé l'emporte ; plusieurs mentions restent
    ambiguës et ne sont pas arbitrées ici.
    """
    text = _fold(question)
    found: list[str] = []
    for definition in semantic.all_dimensions(domain="olist", status="implemented"):
        terms = {definition.id, definition.label, *definition.aliases}
        if any(
            term
            and re.search(rf"(?<!\w){re.escape(_fold(term))}(?!\w)", text)
            for term in terms
        ):
            found.append(definition.id)
    return found[0] if len(found) == 1 else None


def detect_shift(question: str) -> tuple[int, str] | None:
    """Mois de décalage et libellé, ou `None` si la question n'est pas relative.

    Un décalage nul signale une expression ambiguë (« la période précédente ») :
    elle sera traitée comme une demande de clarification par l'appelant.
    """
    text = _normalise(question)
    for pattern, months, label in _PATTERNS:
        if pattern.search(text):
            return months, label
    return None


def shift_date(value: date, months: int) -> date:
    """Décale une date de N mois en gardant son alignement de fin de mois.

    Un 30 juin devient un 31 mars (fin de trimestre), pas un 30 mars : c'est ce
    qui rend « trimestre précédent » comparable au trimestre d'origine.
    """
    index = value.month - 1 + months
    year = value.year + index // 12
    month = index % 12 + 1
    last_day = monthrange(year, month)[1]
    was_month_end = value.day == monthrange(value.year, value.month)[1]
    day = last_day if was_month_end else min(value.day, last_day)
    return date(year, month, day)


def _as_date(value: Any) -> date | None:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return None


def _window(payload: Any) -> tuple[date, date] | None:
    if not (isinstance(payload, (list, tuple)) and len(payload) == 2):
        return None
    start, end = _as_date(payload[0]), _as_date(payload[1])
    if start is None or end is None:
        return None
    return start, end


def resolve_shift(
    question: str,
    base: Sequence[Any] | None,
    current: Sequence[Any] | None,
) -> Resolution | None:
    """Décale les deux périodes d'un tour précédent. `None` = pas une expression."""
    detected = detect_shift(question)
    if detected is None:
        return None
    months, label = detected
    if months == 0:
        return Resolution(
            status="ambiguous",
            label=label,
            message=(
                "La période visée n'est pas déterminable : voulez-vous le mois, le "
                "trimestre ou l'année précédente ?"
            ),
        )

    base_window, current_window = _window(base), _window(current)
    if base_window is None or current_window is None:
        return Resolution(
            status="ambiguous",
            label=label,
            message=(
                "Je ne retrouve pas deux périodes comparables dans le tour "
                "précédent : reposez la comparaison avec ses dates."
            ),
        )

    shifted_base = (shift_date(base_window[0], months), shift_date(base_window[1], months))
    shifted_current = (
        shift_date(current_window[0], months),
        shift_date(current_window[1], months),
    )

    for window in (shifted_base, shifted_current):
        # La fenêtre entière doit tenir dans la couverture, pas seulement la
        # chevaucher : un mois à cheval n'est pas un mois comparable.
        if window[0] < schema.COVERAGE_START or window[1] > schema.COVERAGE_END:
            return Resolution(
                status="out_of_coverage",
                label=label,
                message=(
                    f"{label.capitalize()} tombe hors de la couverture "
                    f"({schema.COVERAGE_START} → {schema.COVERAGE_END}). "
                    "Précisez une autre période."
                ),
            )

    return Resolution(
        status="resolved",
        base=(shifted_base[0].isoformat(), shifted_base[1].isoformat()),
        current=(shifted_current[0].isoformat(), shifted_current[1].isoformat()),
        label=label,
    )


def _last_turn(history: list[Any]) -> Mapping[str, Any] | None:
    if not history:
        return None
    last = history[-1]
    if isinstance(last, Mapping):
        return last
    return None


class TemporalFollowupStep:
    """Étape d'orchestration : décalage relatif → périodes validées.

    Si la question n'est pas relative, l'étape passe la main à la réécriture
    LLM existante (`resolve_followup`). Aucun appel modèle n'a lieu quand le
    décalage est reconnu.
    """

    name = "resolve_temporal_followup"

    def __init__(self, next_step: str = "resolve_followup") -> None:
        self._next_step = next_step

    def run(self, state: RunState) -> StepOutcome:
        state.data["next"] = self._next_step
        history = state.data.get("history") or []
        last = _last_turn(list(history))
        if last is None:
            return StepOutcome(state, attributes={"skipped": "empty_history"})

        result = last.get("result") if isinstance(last.get("result"), Mapping) else {}
        capability = str((result or {}).get("capability") or "")
        periods = last.get("periods") if isinstance(last.get("periods"), Mapping) else None
        if not capability or not periods:
            return StepOutcome(state, attributes={"skipped": "no_structured_context"})

        if capability == "order_count":
            period = periods.get("order_count") if isinstance(periods, Mapping) else None
            window = _window(
                [period.get("start"), period.get("end")]
                if isinstance(period, Mapping)
                else None
            )
            resolution = resolve_shift(state.question, window, window)
        elif capability in {"revenue_comparison", "revenue_drivers"}:
            resolution = resolve_shift(
                state.question, periods.get("base"), periods.get("current")
            )
        else:
            return StepOutcome(state, attributes={"skipped": "unsupported_capability"})

        if resolution is None:
            return StepOutcome(state, attributes={"skipped": "not_relative"})
        if not resolution.resolved:
            return StepOutcome(state, Outcome.NEEDS_INPUT, message=resolution.message)

        status_filter = (
            periods.get("status_filter") if isinstance(periods, Mapping) else None
        )
        if capability == "order_count":
            assert resolution.base is not None
            state.data["order_count_request"] = {
                "start": resolution.base[0],
                "end": resolution.base[1],
                "status_filter": status_filter,
            }
        else:
            assert resolution.base is not None and resolution.current is not None
            state.data["periods"] = {
                "base": list(resolution.base),
                "current": list(resolution.current),
                "status_filter": status_filter,
            }

        if capability == "revenue_drivers":
            # Un suivi peut changer d'axe en même temps que de période :
            # « et par État sur le trimestre précédent ? » ne doit pas garder
            # silencieusement la catégorie du tour précédent.
            inherited = periods.get("dimension") or (result or {}).get("dimension")
            requested = _dimension_in_question(state.question)
            dimension = requested or inherited or "category"
            state.data["dimension"] = dimension
            state.data["periods"]["dimension"] = dimension
            if periods.get("top") is not None:
                state.data["top"] = periods["top"]

        state.data["interpretation"] = {
            "capability": capability,
            "reasoning": f"décalage déterministe : {resolution.label}",
            "temporal_shift": resolution.label,
            "deterministic": True,
        }
        # Trace de la sélection : la supervision affiche la capacité choisie (N4),
        # y compris quand l'interprétation LLM est court-circuitée par ce décalage.
        state.data["capability"] = {
            "name": capability,
            "dimension": state.data.get("dimension"),
        }
        state.data["next"] = capability if capability != "revenue_comparison" else "revenue_comparison"

        return StepOutcome(
            state,
            attributes={
                "capability": capability,
                "shift": resolution.label,
                "base": f"{resolution.base[0]}→{resolution.base[1]}",
                "current": (
                    f"{resolution.current[0]}→{resolution.current[1]}"
                    if resolution.current
                    else None
                ),
                "deterministic": True,
            },
        )
