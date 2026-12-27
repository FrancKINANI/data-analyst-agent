"""Politique déterministe de sélection des visualisations (ADR-019, incrément 2).

Le backend décide seul si un résultat analytique peut être accompagné d'un
graphique. Le modèle peut fournir une intention (objectif, type recommandé,
justification), mais cette intention est **indicative** : elle ne peut ni
autoriser un type désactivé, ni rendre complet un résultat incomplet, ni
modifier les valeurs. La décision finale appartient aux contrôles ci-dessous,
appliqués dans un ordre fixe, et renvoie un motif stable pour les tests et la
traçabilité.

Trois états de type sont distingués :

- `schema_known` : le validateur `chart/v1` connaît le type ;
- `catalog_enabled` : le type est activé dans le catalogue de cet incrément ;
- `public_renderer` : un rendu public existe réellement dans l'application.

`bar`, `line`, `grouped_bar` et `stacked_bar` réunissent les trois depuis
l'incrément 5. Les autres types documentés (`histogram`, `scatter`, `boxplot`,
`heatmap`) ne sont pas encore connus du schéma.

La complétude est lue dans une preuve structurée produite par chaque workflow
(`result["completeness"]`) : la politique ne connaît ni `change.comparable` ni
`reconciled`. Pour `bar`, `grouped_bar` et `stacked_bar`, un résultat doit être
complet ; pour `line`, des périodes partielles déclarées restent autorisées et
visibles, mais des périodes manquantes ou un résultat tronqué sont refusés.

La recommandation de type du modèle est purement indicative : sa syntaxe est
validée à l'entrée, mais un type indisponible ou divergent du candidat backend
est ignoré et tracé dans la décision, sans jamais servir de veto.

Aucun code, expression, callback ni HTML ne vient du modèle. Les producteurs de
`chart/v1` restent des fonctions Python du dépôt.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from agent.core import capabilities
from agent.core.completeness import PROOF_FIELDS, validate_period
from agent.core.types import ToolInputError
from agent.core.visualizations import (
    MAX_POINTS,
    MAX_TEXT,
    ChartSpecError,
    comparison_chart_v1,
    contribution_chart_v1,
    evolution_chart_v1,
    segment_comparison_chart_v1,
    segment_composition_chart_v1,
    to_public_chart,
    validate_chart_v1,
)

# Bornes de l'entrée d'intention : le modèle ne peut pas noyer la décision dans
# un texte arbitrairement long ni proposer un identifiant démesuré.
MAX_OBJECTIVE = 100
MAX_CAPABILITY = 100
MAX_TYPE = 40
MAX_JUSTIFICATION = 500

STATUS_SELECTED = "selected"
STATUS_REJECTED = "rejected"
STATUS_NOT_APPLICABLE = "not_applicable"

# Objectifs reconnus. Un objectif hors de cette liste est refusé, pas deviné.
OBJECTIVES = (
    "comparison",
    "decomposition",
    "composition",
    "segment_comparison",
    "trend",
    "distribution",
    "relationship",
    "ranking",
    "single_value",
    "conversation",
)


@dataclass(frozen=True)
class ChartTypeState:
    """État d'un type de graphique dans le produit actuel."""

    name: str
    schema_known: bool
    catalog_enabled: bool
    public_renderer: bool


# Catalogue explicite : les types documentés mais non implémentés restent
# visibles avec `schema_known=False`, pour ne pas les confondre avec `line`.
CHART_CATALOG: dict[str, ChartTypeState] = {
    "bar": ChartTypeState("bar", True, True, True),
    "line": ChartTypeState("line", True, True, True),
    "histogram": ChartTypeState("histogram", False, False, False),
    "grouped_bar": ChartTypeState("grouped_bar", True, True, True),
    "stacked_bar": ChartTypeState("stacked_bar", True, True, True),
    "scatter": ChartTypeState("scatter", False, False, False),
    "boxplot": ChartTypeState("boxplot", False, False, False),
    "heatmap": ChartTypeState("heatmap", False, False, False),
}

# Objectif → type candidat déterminé par le backend. Le modèle ne choisit pas
# ce mapping : il peut seulement recommander un type, qui sera contrôlé.
OBJECTIVE_CHART_TYPES: dict[str, str] = {
    "comparison": "bar",
    "decomposition": "bar",
    "composition": "stacked_bar",
    "segment_comparison": "grouped_bar",
    "trend": "line",
    "distribution": "histogram",
    "relationship": "scatter",
    "ranking": "bar",
}

# Capacité → objectifs autorisés (le premier est le défaut). Cette table
# empêche une intention de déclarer un objectif incompatible avec le résultat
# réellement calculé.
CAPABILITY_OBJECTIVES: dict[str, tuple[str, ...]] = {
    "revenue_comparison": ("comparison",),
    "revenue_drivers": ("decomposition", "composition", "segment_comparison"),
    "revenue_evolution": ("trend",),
    "order_count": ("single_value",),
    "converse": ("conversation",),
}

# Capacités analytiques qui possèdent un parcours exécutable dans l'application.
EXECUTABLE_ANALYSES = frozenset(
    {"revenue_comparison", "revenue_drivers", "revenue_evolution", "order_count"}
)

# Capacités analytiques qui possèdent un producteur de graphique dans cet
# incrément. `order_count` reste volontairement dehors : on ne lui invente pas
# de graphique.
CHARTABLE_CAPABILITIES = frozenset(
    {"revenue_comparison", "revenue_drivers", "revenue_evolution"}
)

CHART_PRODUCERS: dict[
    str, Callable[[Mapping[str, Any]], Mapping[str, Any] | None]
] = {
    "revenue_comparison": comparison_chart_v1,
    "revenue_drivers": contribution_chart_v1,
    "revenue_evolution": evolution_chart_v1,
}

# Producteurs spécifiques d'un type : la décomposition garde `bar` par défaut,
# et `grouped_bar`/`stacked_bar` ont leur propre construction.
CHART_TYPE_PRODUCERS: dict[
    tuple[str, str], Callable[[Mapping[str, Any]], Mapping[str, Any] | None]
] = {
    ("revenue_drivers", "grouped_bar"): segment_comparison_chart_v1,
    ("revenue_drivers", "stacked_bar"): segment_composition_chart_v1,
}


class SelectionError(ValueError):
    """Intention de visualisation invalide : refusée, jamais corrigée."""


@dataclass(frozen=True)
class ChartIntent:
    """Intention structurée, bornée et validée.

    `recommended_type` et `justification` sont facultatifs. La justification
    n'est jamais une preuve de compatibilité : elle sert seulement à la
    traçabilité.
    """

    objective: str
    capability: str
    recommended_type: str | None = None
    justification: str | None = None

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "ChartIntent":
        if not isinstance(value, Mapping):
            raise SelectionError("L'intention doit être un objet.")
        if any(not isinstance(key, str) for key in value):
            raise SelectionError("L'intention ne doit contenir que des clés texte.")
        allowed = {"objective", "capability", "recommended_type", "justification"}
        unexpected = set(value) - allowed
        if unexpected:
            raise SelectionError(
                "Champs non autorisés dans l'intention : "
                + ", ".join(sorted(unexpected))
                + "."
            )
        objective = _intent_text(value.get("objective"), "objective", MAX_OBJECTIVE)
        capability = _intent_text(value.get("capability"), "capability", MAX_CAPABILITY)
        recommended = value.get("recommended_type")
        if recommended is not None:
            recommended = _intent_text(recommended, "recommended_type", MAX_TYPE)
        justification = value.get("justification")
        if justification is not None:
            if not isinstance(justification, str):
                raise SelectionError("justification doit être un texte ou null.")
            justification = justification.strip()
            if len(justification) > MAX_JUSTIFICATION:
                raise SelectionError(
                    f"justification dépasse {MAX_JUSTIFICATION} caractères."
                )
            if not justification:
                justification = None
        return cls(
            objective=objective,
            capability=capability,
            recommended_type=recommended,
            justification=justification,
        )

    def normalized(self) -> "ChartIntent":
        """Revalide les champs, y compris pour une instance construite à la main."""
        return type(self).from_mapping(
            {
                "objective": self.objective,
                "capability": self.capability,
                "recommended_type": self.recommended_type,
                "justification": self.justification,
            }
        )


@dataclass(frozen=True)
class SelectionDecision:
    """Décision explicite : sélection, refus ou absence de graphique attendu."""

    status: str
    chart_type: str | None
    reason: str
    detail: str
    objective: str | None = None
    capability: str | None = None
    recommendation_status: str = "none"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "chart_type": self.chart_type,
            "reason": self.reason,
            "detail": self.detail,
            "objective": self.objective,
            "capability": self.capability,
            "recommendation_status": self.recommendation_status,
        }


def _intent_text(value: Any, field: str, max_len: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SelectionError(f"{field} doit être un texte non vide.")
    cleaned = value.strip()
    if len(cleaned) > max_len:
        raise SelectionError(f"{field} dépasse {max_len} caractères.")
    return cleaned


def _recommendation_status(
    intent: ChartIntent | None, candidate: str | None
) -> str:
    """Trace stable de la recommandation : acceptée, indisponible ou divergente."""
    if intent is None or intent.recommended_type is None:
        return "none"
    if _type_problem(intent.recommended_type) is not None:
        return "ignored_unavailable"
    if candidate is not None and intent.recommended_type == candidate:
        return "accepted"
    return "ignored_divergent"


def _decision(
    status: str,
    reason: str,
    detail: str,
    *,
    intent: ChartIntent | None = None,
    chart_type: str | None = None,
) -> SelectionDecision:
    candidate = chart_type
    if candidate is None and intent is not None:
        candidate = OBJECTIVE_CHART_TYPES.get(intent.objective)
    return SelectionDecision(
        status=status,
        chart_type=chart_type,
        reason=reason,
        detail=detail,
        objective=intent.objective if intent else None,
        capability=intent.capability if intent else None,
        recommendation_status=_recommendation_status(intent, candidate),
    )


def _selected(intent: ChartIntent, chart_type: str) -> SelectionDecision:
    return _decision(
        STATUS_SELECTED,
        "selected",
        f"Graphique {chart_type} autorisé par le backend.",
        intent=intent,
        chart_type=chart_type,
    )


def _rejected(intent: ChartIntent, reason: str, detail: str) -> SelectionDecision:
    return _decision(STATUS_REJECTED, reason, detail, intent=intent)


def _not_applicable(intent: ChartIntent, reason: str, detail: str) -> SelectionDecision:
    return _decision(STATUS_NOT_APPLICABLE, reason, detail, intent=intent)


def _is_finite_number(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
    )


def _is_text(value: Any, *, max_len: int = MAX_TEXT) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and len(value.strip()) <= max_len
    )


def _check_segment_shape(segment: Any, field: str) -> tuple[str, str] | None:
    if not isinstance(segment, Mapping):
        return "data_incompatible", f"{field} n'est pas un objet."
    if not _is_text(segment.get("label")):
        return "data_incompatible", f"{field}.label est absent ou invalide."
    if not _is_finite_number(segment.get("change")):
        return "data_incompatible", f"{field}.change n'est pas un nombre fini."
    return None


def _is_month_key(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 7
        and value[4] == "-"
        and value[:4].isdigit()
        and value[5:].isdigit()
        and 1 <= int(value[5:]) <= 12
    )


def _check_empty(capability: str, result: Mapping[str, Any]) -> bool:
    """Résultat sans aucune donnée exploitable (motif `data_empty`)."""
    if capability == "revenue_comparison":
        return result.get("base") is None or result.get("current") is None
    if capability == "revenue_drivers":
        segments = result.get("segments")
        empty_segments = segments is None or (
            isinstance(segments, (list, tuple)) and len(segments) == 0
        )
        return empty_segments and result.get("others") is None
    points = result.get("points")
    return points is None or (isinstance(points, (list, tuple)) and len(points) == 0)


def _check_shape(capability: str, result: Mapping[str, Any]) -> tuple[str, str] | None:
    """Structure des données, indépendante de la complétude déclarée."""
    if capability == "revenue_comparison":
        base = result.get("base")
        current = result.get("current")
        if not isinstance(base, Mapping) or not isinstance(current, Mapping):
            return "data_incompatible", "base et current doivent être des objets."
        for name, period in (("base", base), ("current", current)):
            if not _is_finite_number(period.get("comparable_revenue")):
                return (
                    "data_incompatible",
                    f"{name}.comparable_revenue n'est pas un nombre fini.",
                )
            for field in ("start", "end"):
                if not _is_text(period.get(field), max_len=40):
                    return (
                        "data_incompatible",
                        f"{name}.{field} n'est pas une date exploitable.",
                    )
        change = result.get("change")
        if not isinstance(change, Mapping):
            return "data_incompatible", "change n'est pas un objet."
        return None

    if capability == "revenue_evolution":
        points = result.get("points")
        if not isinstance(points, (list, tuple)):
            return "data_incompatible", "points doit être une liste."
        previous: str | None = None
        for index, point in enumerate(points):
            if not isinstance(point, Mapping):
                return "data_incompatible", f"points[{index}] n'est pas un objet."
            month = point.get("month")
            if not _is_month_key(month):
                return (
                    "data_incompatible",
                    f"points[{index}].month n'est pas une clé YYYY-MM valide.",
                )
            if previous is not None and month <= previous:
                return (
                    "data_incompatible",
                    "points doivent être strictement croissants chronologiquement.",
                )
            previous = month
            if not _is_text(point.get("label")):
                return "data_incompatible", f"points[{index}].label est invalide."
            if not _is_finite_number(point.get("revenue")):
                return (
                    "data_incompatible",
                    f"points[{index}].revenue n'est pas un nombre fini.",
                )
        return None

    segments = result.get("segments")
    if segments is None:
        return None
    if not isinstance(segments, (list, tuple)):
        return "data_incompatible", "segments doit être une liste."
    others = result.get("others")
    if others is not None and not isinstance(others, Mapping):
        return "data_incompatible", "others doit être un objet ou null."
    for index, segment in enumerate(segments):
        problem = _check_segment_shape(segment, f"segments[{index}]")
        if problem is not None:
            return problem
    if others is not None:
        problem = _check_segment_shape(others, "others")
        if problem is not None:
            return problem
    return None


def _read_completeness(
    result: Mapping[str, Any],
) -> tuple[dict[str, Any] | None, tuple[str, str] | None]:
    """Lit et valide la preuve générique produite par le workflow."""
    proof = result.get("completeness")
    if not isinstance(proof, Mapping):
        return None, (
            "completeness_invalid",
            "Preuve de complétude absente ou invalide.",
        )
    if any(not isinstance(key, str) for key in proof) or set(proof) != set(PROOF_FIELDS):
        return None, (
            "completeness_invalid",
            "La preuve de complétude doit contenir exactement : "
            + ", ".join(PROOF_FIELDS)
            + ".",
        )
    complete = proof["complete"]
    truncated = proof["truncated"]
    if not isinstance(complete, bool) or not isinstance(truncated, bool):
        return None, (
            "completeness_invalid",
            "complete et truncated doivent être des booléens.",
        )
    periods: dict[str, list[str]] = {}
    for field in ("partial_periods", "missing_periods"):
        raw = proof[field]
        if not isinstance(raw, (list, tuple)):
            return None, (
                "completeness_invalid",
                f"completeness.{field} doit être une liste.",
            )
        cleaned: list[str] = []
        for index, item in enumerate(raw):
            try:
                cleaned.append(validate_period(item))
            except (TypeError, ValueError):
                return None, (
                    "completeness_invalid",
                    f"completeness.{field}[{index}] est invalide.",
                )
        periods[field] = cleaned
    if complete and (periods["partial_periods"] or periods["missing_periods"] or truncated):
        return None, (
            "completeness_invalid",
            "Preuve de complétude incohérente : résultat complet malgré des "
            "périodes partielles, manquantes ou tronquées.",
        )
    return {
        "complete": complete,
        "partial_periods": periods["partial_periods"],
        "missing_periods": periods["missing_periods"],
        "truncated": truncated,
    }, None


def _check_completeness(
    chart_type: str, result: Mapping[str, Any]
) -> tuple[str, str] | None:
    """Complétude générique, interprétée selon le type candidat."""
    proof, problem = _read_completeness(result)
    if problem is not None:
        return problem
    assert proof is not None
    if proof["truncated"]:
        return "data_truncated", "Le résultat analytique est déclaré tronqué."
    if proof["missing_periods"]:
        return (
            "data_incomplete",
            "Périodes manquantes non représentables sans fabrication : "
            + ", ".join(proof["missing_periods"])
            + ".",
        )
    if chart_type in ("bar", "grouped_bar", "stacked_bar"):
        if not proof["complete"]:
            return (
                "data_incomplete",
                f"Preuve de complétude négative pour un graphique {chart_type}.",
            )
        return None
    # `line` : des périodes partielles déclarées restent visibles et autorisées ;
    # une preuve négative sans période partielle n'est pas contournée.
    if not proof["complete"] and not proof["partial_periods"]:
        return (
            "data_incomplete",
            "Preuve de complétude négative sans période partielle déclarée.",
        )
    return None


def _check_constraints(
    capability: str, chart_type: str, result: Mapping[str, Any]
) -> tuple[str, str] | None:
    """Contraintes propres au type candidat (cardinalité, effectifs)."""
    if capability == "revenue_drivers":
        segments = result.get("segments") or ()
        others = result.get("others")
        total = len(segments) + (1 if others is not None else 0)
        if total > MAX_POINTS:
            return (
                "data_truncated",
                f"{total} points dépassent la limite de {MAX_POINTS}.",
            )
        if chart_type in ("grouped_bar", "stacked_bar"):
            items = list(segments)
            if others is not None:
                items.append(others)
            for index, segment in enumerate(items):
                if not isinstance(segment, Mapping):
                    continue
                for field in ("base", "current"):
                    value = segment.get(field)
                    if not _is_finite_number(value):
                        return (
                            "data_incompatible",
                            f"segments[{index}].{field} n'est pas un nombre fini "
                            f"pour le type {chart_type}.",
                        )
                    if chart_type == "stacked_bar" and value < 0:
                        return (
                            "data_incompatible",
                            f"segments[{index}].{field} est négatif : "
                            "incompatible avec un empilement.",
                        )
    if chart_type == "line":
        count = len(result.get("points") or ())
        if count < 2:
            return (
                "data_incomplete",
                "Une évolution temporelle exige au moins deux points.",
            )
        if count > MAX_POINTS:
            return (
                "data_truncated",
                f"{count} points dépassent la limite de {MAX_POINTS}.",
            )
    return None


def _type_problem(name: str) -> tuple[str, str] | None:
    state = CHART_CATALOG.get(name)
    if state is None or not state.schema_known:
        return "type_not_supported", f"Type {name!r} inconnu du schéma."
    if not state.catalog_enabled:
        return (
            "type_not_catalog_enabled",
            f"Type {name!r} connu du schéma mais désactivé dans le catalogue.",
        )
    if not state.public_renderer:
        return (
            "type_not_publicly_rendered",
            f"Type {name!r} validable en interne mais non rendu publiquement.",
        )
    return None


def select_chart(
    intent: ChartIntent | Mapping[str, Any],
    result: Mapping[str, Any] | None,
    *,
    executed_capability: str | None = None,
) -> SelectionDecision:
    """Décide si `result` peut produire un graphique public.

    L'ordre est fixe : objectif, capacité, exécution, cohérence du résultat,
    structure, type candidat, complétude, contraintes. La recommandation du
    modèle est tracée mais n'influence jamais la sélection (ni veto ni override).
    Le premier échec renvoie un refus explicite ; aucune donnée n'est corrigée.
    """
    try:
        normalized = (
            intent.normalized()
            if isinstance(intent, ChartIntent)
            else ChartIntent.from_mapping(intent)
        )
    except SelectionError as error:
        return SelectionDecision(
            status=STATUS_REJECTED,
            chart_type=None,
            reason="intent_invalid",
            detail=str(error),
        )

    if normalized.objective not in OBJECTIVES:
        return _rejected(
            normalized,
            "objective_unknown",
            f"Objectif inconnu : {normalized.objective!r}.",
        )

    try:
        capability = capabilities.get_capability(normalized.capability)
    except ToolInputError as error:
        return _rejected(normalized, "capability_unknown", str(error))

    if capability.kind != "analysis":
        return _not_applicable(
            normalized,
            "capability_not_analytical",
            f"La capacité {normalized.capability!r} n'est pas analytique : "
            "aucun graphique attendu.",
        )

    if normalized.capability not in EXECUTABLE_ANALYSES:
        return _rejected(
            normalized,
            "capability_not_executable",
            f"La capacité {normalized.capability!r} n'a pas de parcours exécutable "
            "dans cet incrément.",
        )

    if normalized.capability not in CHARTABLE_CAPABILITIES:
        return _not_applicable(
            normalized,
            "capability_not_chartable",
            f"La capacité {normalized.capability!r} n'a pas de producteur de "
            "graphique : aucun graphique n'est inventé.",
        )

    if executed_capability is not None and executed_capability != normalized.capability:
        return _rejected(
            normalized,
            "capability_mismatch",
            f"Capacité annoncée {normalized.capability!r} mais exécutée "
            f"{executed_capability!r}.",
        )

    allowed_objectives = CAPABILITY_OBJECTIVES.get(normalized.capability)
    if allowed_objectives is None or normalized.objective not in allowed_objectives:
        return _rejected(
            normalized,
            "objective_capability_mismatch",
            f"Objectif {normalized.objective!r} incompatible avec la capacité "
            f"{normalized.capability!r}.",
        )

    if not isinstance(result, Mapping) or not result:
        return _rejected(
            normalized,
            "result_missing",
            "Aucun résultat analytique à représenter.",
        )

    if _check_empty(normalized.capability, result):
        return _rejected(
            normalized,
            "data_empty",
            "Le résultat analytique ne contient aucune donnée à représenter.",
        )

    # 4. Structure des données compatible avec le type candidat.
    problem = _check_shape(normalized.capability, result)
    if problem is not None:
        reason, detail = problem
        return _rejected(normalized, reason, detail)

    # 5. Type candidat déterminé par le backend et sélectionnable publiquement.
    # La recommandation du modèle est purement indicative : elle est consignée
    # dans `recommendation_status` mais ne rejette ni ne remplace ce candidat.
    candidate = OBJECTIVE_CHART_TYPES.get(normalized.objective)
    if candidate is None:
        return _not_applicable(
            normalized,
            "objective_not_chartable",
            f"L'objectif {normalized.objective!r} ne requiert pas de graphique.",
        )
    problem = _type_problem(candidate)
    if problem is not None:
        reason, detail = problem
        return _rejected(normalized, reason, detail)

    # 6. Complétude suffisante, lue dans la preuve structurée du workflow.
    problem = _check_completeness(candidate, result)
    if problem is not None:
        reason, detail = problem
        return _rejected(normalized, reason, detail)

    # 7. Contraintes propres au type.
    problem = _check_constraints(normalized.capability, candidate, result)
    if problem is not None:
        reason, detail = problem
        return _rejected(normalized, reason, detail)

    # 8. La validation finale du chart/v1 a lieu dans `build_public_chart`,
    # juste avant l'adaptation publique.
    return _selected(normalized, candidate)


def build_public_chart(
    capability: str,
    result: Mapping[str, Any],
    *,
    executed_capability: str | None = None,
    objective: str | None = None,
    recommended_type: str | None = None,
    justification: str | None = None,
) -> tuple[dict[str, Any] | None, SelectionDecision]:
    """Sélectionne, construit, valide et adapte un graphique public.

    Renvoie `(chart, decision)`. `chart` vaut `None` dès que la sélection, la
    construction ou la validation finale échoue : la réponse analytique reste
    alors intacte et sera présentée en texte/tableau.
    """
    allowed_objectives = CAPABILITY_OBJECTIVES.get(capability, ())
    default_objective = allowed_objectives[0] if allowed_objectives else "unknown"
    intent = ChartIntent(
        objective=objective or default_objective,
        capability=capability,
        recommended_type=recommended_type,
        justification=justification,
    )
    decision = select_chart(
        intent, result, executed_capability=executed_capability
    )
    if decision.status != STATUS_SELECTED:
        return None, decision

    producer = CHART_TYPE_PRODUCERS.get((capability, decision.chart_type or ""))
    if producer is None:
        producer = CHART_PRODUCERS.get(capability)
    if producer is None:
        return None, _rejected(
            intent,
            "producer_missing",
            f"Aucun producteur de graphique pour la capacité {capability!r}.",
        )

    try:
        spec = producer(result)
        if spec is None:
            return None, _rejected(
                intent,
                "spec_unavailable",
                "Le producteur n'a pas pu construire de spécification exploitable.",
            )
        validated = validate_chart_v1(spec)
        chart = to_public_chart(validated)
    except ChartSpecError as error:
        return None, _rejected(intent, "spec_invalid", str(error))
    except Exception as error:  # noqa: BLE001 - ne jamais perdre la réponse analytique
        return None, _rejected(
            intent,
            "producer_error",
            f"{type(error).__name__}: {error}",
        )

    if capability == "revenue_drivers":
        segments = result.get("segments") or ()
        others = result.get("others")
        expected = len(segments) + (1 if others is not None else 0)
        if decision.chart_type == "stacked_bar":
            actual = len(chart["series"])
            complete_points = all(
                len(serie["points"]) == 2 for serie in chart["series"]
            )
            truncated = actual < min(expected, MAX_POINTS) or not complete_points
        else:
            actual = len(chart["series"][0]["points"])
            truncated = actual < min(expected, MAX_POINTS)
        if truncated:
            return None, _rejected(
                intent,
                "data_truncated",
                f"Le graphique ne représente que {actual} points sur {expected} : "
                "troncature silencieuse refusée.",
            )
    if capability == "revenue_evolution":
        expected = len(result.get("points") or ())
        actual = len(chart["series"][0]["points"])
        if actual != expected:
            return None, _rejected(
                intent,
                "data_truncated",
                f"Le graphique ne représente que {actual} points sur {expected} : "
                "troncature silencieuse refusée.",
            )

    return chart, decision
