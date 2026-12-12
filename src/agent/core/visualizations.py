"""Visualisations déclaratives (ADR-012) : un spec validé, aucun code exécuté.

Le modèle ne produit jamais de graphique : les specs sont construites par le
code du projet à partir de résultats déjà calculés, puis validées ici. Le
frontend ne reçoit que des données et des libellés, jamais une expression.

Catalogue volontairement minimal : un histogramme vertical. Un besoin visuel
qui n'entre pas dans ce spec n'est pas rendu — c'est la règle d'ADR-012.
"""

from __future__ import annotations

import math
from typing import Any, Iterable, Mapping

CHART_TYPES = ("bar",)
MAX_POINTS = 50
EMPHASES = ("neutral", "increase", "decrease", "unknown")


class ChartSpecError(ValueError):
    """Spec de graphique invalide : refusé, jamais corrigé en silence."""


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ChartSpecError(f"{field} doit être un texte non vide.")
    return value.strip()


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ChartSpecError(f"{field} doit être un nombre.")
    if not math.isfinite(float(value)):
        raise ChartSpecError(f"{field} doit être un nombre fini.")
    return float(value)


def build_bar_chart(
    *,
    title: str,
    x_label: str,
    y_label: str,
    series: Iterable[Mapping[str, Any]],
    unit: str | None = None,
    subtitle: str | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    """Construit et valide un histogramme déclaratif.

    Chaque série porte un nom et des points `{label, value, emphasis?}`. Le
    nombre de points est borné : au-delà, le graphique serait illisible et la
    réponse doit choisir un top N explicite.
    """
    cleaned_series: list[dict[str, Any]] = []
    for index, item in enumerate(series):
        if not isinstance(item, Mapping):
            raise ChartSpecError(f"series[{index}] doit être un objet.")
        name = _text(item.get("name"), f"series[{index}].name")
        points = item.get("points")
        if not isinstance(points, (list, tuple)) or not points:
            raise ChartSpecError(f"series[{index}].points doit être non vide.")
        if len(points) > MAX_POINTS:
            raise ChartSpecError(
                f"series[{index}].points dépasse {MAX_POINTS} points : "
                "choisir un top N explicite."
            )
        cleaned_points = []
        for position, point in enumerate(points):
            if not isinstance(point, Mapping):
                raise ChartSpecError(f"series[{index}].points[{position}] invalide.")
            emphasis = point.get("emphasis", "neutral")
            if emphasis not in EMPHASES:
                raise ChartSpecError(
                    f"emphasis inconnue : {emphasis!r}. Valeurs : "
                    + ", ".join(EMPHASES)
                    + "."
                )
            cleaned_points.append(
                {
                    "label": _text(
                        point.get("label"), f"series[{index}].points[{position}].label"
                    ),
                    "value": _number(
                        point.get("value"), f"series[{index}].points[{position}].value"
                    ),
                    "emphasis": emphasis,
                }
            )
        cleaned_series.append({"name": name, "points": cleaned_points})

    if not cleaned_series:
        raise ChartSpecError("Un graphique doit contenir au moins une série.")

    spec: dict[str, Any] = {
        "type": "bar",
        "title": _text(title, "title"),
        "x": {"label": _text(x_label, "x_label"), "type": "category"},
        "y": {"label": _text(y_label, "y_label"), "unit": unit},
        "series": cleaned_series,
        "source": _text(source, "source") if source is not None else None,
    }
    if subtitle is not None:
        spec["subtitle"] = _text(subtitle, "subtitle")
    return spec


def validate_chart(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Valide un spec déjà construit. Aucun autre type n'est accepté."""
    if not isinstance(spec, Mapping):
        raise ChartSpecError("Un spec de graphique doit être un objet.")
    chart_type = spec.get("type")
    if chart_type not in CHART_TYPES:
        raise ChartSpecError(
            f"Type de graphique inconnu : {chart_type!r}. Types : "
            + ", ".join(CHART_TYPES)
            + "."
        )
    allowed = {"type", "title", "subtitle", "x", "y", "series", "source"}
    unexpected = set(spec) - allowed
    if unexpected:
        raise ChartSpecError(
            "Champs non autorisés dans un spec : " + ", ".join(sorted(unexpected)) + "."
        )
    x = spec.get("x") or {}
    y = spec.get("y") or {}
    return build_bar_chart(
        title=spec.get("title"),
        x_label=x.get("label"),
        y_label=y.get("label"),
        series=spec.get("series") or (),
        unit=y.get("unit"),
        subtitle=spec.get("subtitle"),
        source=spec.get("source"),
    )


def comparison_chart(comparison: Mapping[str, Any], *, source: str = "olist_postgres") -> dict[str, Any] | None:
    """Histogramme des revenus comparables des deux périodes.

    Les montants viennent du résultat, pas du texte : le graphique ne peut pas
    diverger de la réponse écrite.
    """
    base = comparison.get("base") or {}
    current = comparison.get("current") or {}
    points = []
    for period, label in ((base, "référence"), (current, "comparée")):
        value = period.get("comparable_revenue")
        if not isinstance(value, (int, float)):
            return None
        points.append({"label": label, "value": float(value)})
    return build_bar_chart(
        title="Revenu comparable par période",
        subtitle=f"{base.get('start')} → {base.get('end')} vs {current.get('start')} → {current.get('end')}",
        x_label="période",
        y_label="revenu produits",
        unit=comparison.get("currency") or "BRL",
        series=[{"name": "revenu comparable", "points": points}],
        source=source,
    )


def contribution_chart(
    decomposition: Mapping[str, Any], *, limit: int = 12, source: str = "olist_postgres"
) -> dict[str, Any] | None:
    """Histogramme des contributions à la variation, triées par amplitude.

    Le seau inconnu reste visible, signalé par une emphase dédiée : le masquer
    ferait mentir la réconciliation.
    """
    others = decomposition.get("others")
    segment_limit = min(limit, MAX_POINTS - 1) if others else min(limit, MAX_POINTS)
    segments = list(decomposition.get("segments") or ())[:segment_limit]
    if others:
        segments.append(others)
    points = [
        {
            "label": str(segment.get("label")),
            "value": float(segment.get("change") or 0.0),
            "emphasis": (
                "unknown"
                if segment.get("unknown")
                else "increase"
                if float(segment.get("change") or 0.0) > 0
                else "decrease"
                if float(segment.get("change") or 0.0) < 0
                else "neutral"
            ),
        }
        for segment in segments
        if segment.get("label")
    ]
    if not points:
        return None
    return build_bar_chart(
        title="Contribution à la variation de revenu",
        subtitle=(
            f"par {decomposition.get('dimension_label') or decomposition.get('dimension')} "
            f"(v{decomposition.get('dimension_version')}) — décrit où, pas pourquoi"
        ),
        x_label="segment",
        y_label="variation",
        unit=decomposition.get("currency") or "BRL",
        series=[{"name": "contribution", "points": points}],
        source=source,
    )
