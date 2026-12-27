"""Visualisations déclaratives (ADR-012, ADR-019) : un spec validé, aucun code exécuté.

Le contrat interne est `chart/v1` ; les producteurs construisent ce contrat à
partir de résultats déjà calculés, le validateur le vérifie récursivement, puis
l'adaptateur produit le contrat public (`bar`, `line`, `grouped_bar` ou
`stacked_bar`). Le modèle ne fournit jamais de valeurs ni de spécification non
validée.

Catalogue activé : `bar`, `line`, `grouped_bar` et `stacked_bar`, tous produits,
validés, adaptés et rendus publiquement (incrément 5 pour les barres groupées
et empilées).
"""

from __future__ import annotations

import datetime as _dt
import math
import re
from typing import Any, Mapping

SCHEMA_VERSION = "chart/v1"
CHART_TYPES = ("bar", "line", "grouped_bar", "stacked_bar")
MULTI_SERIES_CHART_TYPES = ("grouped_bar", "stacked_bar")
STACKING_BY_TYPE = {
    "bar": None,
    "line": None,
    "grouped_bar": "grouped",
    "stacked_bar": "stacked",
}
MAX_POINTS = 50
MAX_SERIES = 8
MAX_TEXT = 200
MAX_SUMMARY = 2000
MAX_MESSAGES = 20
MAX_MESSAGE = 500
EMPHASES = ("neutral", "increase", "decrease", "unknown")
FORMAT_VALUES = ("currency_BRL_fr", "decimal_fr", "integer", "percent_1")
FORMAT_X = ("none", "category", "month_fr")
SCALES = ("band", "time", "linear")
KINDS = ("category", "temporal", "quantitative")
ORDERS = ("input", "asc", "desc")
LEGEND_POSITIONS = ("top", "bottom", "left", "right")
TOOLTIP_FIELDS = ("label", "value", "unit", "emphasis")
SORT_BY = ("input", "value_asc", "value_desc")
EXPORT_FORMATS = ("svg", "png", "csv")
COLOR_TOKENS = ("accent", "ok", "warn", "bad", "muted", "neutral")

_TEMPORAL_KEY = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])(?:-((?:0[1-9]|[12]\d|3[01])))?$")
_MONTH_KEY = re.compile(r"^([1-9]\d{3})-(0[1-9]|1[0-2])$")
_SAFE_FILENAME = re.compile(r"^[A-Za-z0-9._-]+$")


class ChartSpecError(ValueError):
    """Spec de graphique invalide : refusé, jamais corrigé en silence."""


def _mapping(value: Any, field: str, *, allowed: set[str]) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ChartSpecError(f"{field} doit être un objet.")
    if any(not isinstance(key, str) for key in value):
        raise ChartSpecError(f"{field} ne doit contenir que des clés texte.")
    unexpected = set(value) - allowed
    if unexpected:
        raise ChartSpecError(
            f"Champs non autorisés dans {field} : " + ", ".join(sorted(unexpected)) + "."
        )
    return value


def _require(value: Mapping[str, Any], field: str, names: tuple[str, ...]) -> None:
    missing = [name for name in names if name not in value]
    if missing:
        raise ChartSpecError(
            f"Champs obligatoires manquants dans {field} : " + ", ".join(missing) + "."
        )


def _text(value: Any, field: str, *, max_len: int = MAX_TEXT) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ChartSpecError(f"{field} doit être un texte non vide.")
    cleaned = value.strip()
    if len(cleaned) > max_len:
        raise ChartSpecError(f"{field} dépasse {max_len} caractères.")
    return cleaned


def _is_clean_text(value: Any, *, max_len: int = MAX_TEXT) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and len(value.strip()) <= max_len
    )


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ChartSpecError(f"{field} doit être un nombre.")
    number = float(value)
    if not math.isfinite(number):
        raise ChartSpecError(f"{field} doit être un nombre fini.")
    return number


def _value(value: Any, field: str, *, allow_null: bool) -> float | None:
    if value is None:
        if allow_null:
            return None
        raise ChartSpecError(
            f"{field} ne peut pas être null quand presentation.missing vaut 'reject'."
        )
    return _number(value, field)


def _bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise ChartSpecError(f"{field} doit être un booléen.")
    return value


def _integer(value: Any, field: str, *, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ChartSpecError(f"{field} doit être un entier.")
    if value < minimum or value > maximum:
        raise ChartSpecError(f"{field} doit être compris entre {minimum} et {maximum}.")
    return value


def _list(value: Any, field: str) -> list[Any]:
    if not isinstance(value, (list, tuple)):
        raise ChartSpecError(f"{field} doit être une liste.")
    return list(value)


def _enum(value: Any, field: str, allowed: tuple[str, ...]) -> str:
    if value not in allowed:
        raise ChartSpecError(
            f"{field} invalide : {value!r}. Valeurs : " + ", ".join(allowed) + "."
        )
    return str(value)


def _text_list(value: Any, field: str) -> list[str]:
    items = _list(value, field)
    if len(items) > MAX_MESSAGES:
        raise ChartSpecError(f"{field} dépasse {MAX_MESSAGES} éléments.")
    return [_text(item, f"{field}[{index}]", max_len=MAX_MESSAGE) for index, item in enumerate(items)]


def _validate_temporal_keys(keys: list[str]) -> None:
    granularity: str | None = None
    previous: tuple[int, int, int] | None = None
    for index, key in enumerate(keys):
        match = _TEMPORAL_KEY.match(key)
        if not match:
            raise ChartSpecError(
                f"data.x[{index}].key doit être une date ISO 8601 YYYY-MM ou YYYY-MM-DD."
            )
        year = int(match.group(1))
        month = int(match.group(2))
        day = match.group(3)
        if year < 1:
            raise ChartSpecError(f"data.x[{index}].key a une année invalide.")
        if day is None:
            current_granularity = "month"
            current = (year, month, 0)
        else:
            try:
                _dt.date(year, month, int(day))
            except ValueError as exc:
                raise ChartSpecError(
                    f"data.x[{index}].key n'est pas une date valide."
                ) from exc
            current_granularity = "day"
            current = (year, month, int(day))
        if granularity is None:
            granularity = current_granularity
        elif granularity != current_granularity:
            raise ChartSpecError(
                "data.x ne peut pas mélanger des clés YYYY-MM et YYYY-MM-DD."
            )
        if previous is not None and current <= previous:
            raise ChartSpecError(
                "data.x doit être strictement croissant chronologiquement."
            )
        previous = current


def _validate_presentation(value: Any, chart_type: str) -> dict[str, Any]:
    raw = _mapping(
        value,
        "presentation",
        allowed={
            "legend",
            "tooltip",
            "missing",
            "sort",
            "stacking",
            "colors",
            "emphasis_legend",
        },
    )
    _require(
        raw,
        "presentation",
        ("legend", "tooltip", "missing", "sort", "stacking", "emphasis_legend"),
    )

    legend_raw = _mapping(raw["legend"], "presentation.legend", allowed={"show", "position"})
    _require(legend_raw, "presentation.legend", ("show", "position"))
    legend = {
        "show": _bool(legend_raw["show"], "presentation.legend.show"),
        "position": _enum(
            legend_raw["position"], "presentation.legend.position", LEGEND_POSITIONS
        ),
    }

    tooltip_raw = _mapping(
        raw["tooltip"], "presentation.tooltip", allowed={"show", "fields"}
    )
    _require(tooltip_raw, "presentation.tooltip", ("show", "fields"))
    fields_raw = _list(tooltip_raw["fields"], "presentation.tooltip.fields")
    if not fields_raw:
        raise ChartSpecError("presentation.tooltip.fields doit être non vide.")
    fields: list[str] = []
    for index, field in enumerate(fields_raw):
        name = _enum(field, f"presentation.tooltip.fields[{index}]", TOOLTIP_FIELDS)
        if name in fields:
            raise ChartSpecError("presentation.tooltip.fields contient un doublon.")
        fields.append(name)
    tooltip = {
        "show": _bool(tooltip_raw["show"], "presentation.tooltip.show"),
        "fields": fields,
    }

    missing = _enum(raw["missing"], "presentation.missing", ("reject", "gap"))

    sort_raw = _mapping(
        raw["sort"], "presentation.sort", allowed={"by", "top_n", "others_label"}
    )
    _require(sort_raw, "presentation.sort", ("by", "top_n", "others_label"))
    by = _enum(sort_raw["by"], "presentation.sort.by", SORT_BY)
    top_n_value = sort_raw["top_n"]
    if top_n_value is not None:
        top_n = _integer(top_n_value, "presentation.sort.top_n", minimum=1, maximum=MAX_POINTS)
    else:
        top_n = None
    others_label = sort_raw["others_label"]
    if others_label is not None:
        others_label = _text(others_label, "presentation.sort.others_label", max_len=100)
    if top_n is not None:
        if chart_type != "bar":
            raise ChartSpecError("presentation.sort.top_n est réservé au type bar.")
        if by == "input":
            raise ChartSpecError("presentation.sort.top_n exige un tri par valeur.")
        if others_label is None:
            raise ChartSpecError(
                "presentation.sort.others_label est requis quand top_n est défini."
            )
    elif others_label is not None:
        raise ChartSpecError(
            "presentation.sort.others_label n'est valide qu'avec top_n."
        )

    stacking = raw["stacking"]
    expected_stacking = STACKING_BY_TYPE.get(chart_type)
    if stacking != expected_stacking:
        raise ChartSpecError(
            f"presentation.stacking invalide pour le type {chart_type!r} : "
            f"attendu {expected_stacking!r}."
        )

    colors: dict[str, str] = {}
    if "colors" in raw:
        if not isinstance(raw["colors"], Mapping):
            raise ChartSpecError("presentation.colors doit être un objet.")
        if any(not isinstance(key, str) or not key.strip() for key in raw["colors"]):
            raise ChartSpecError("presentation.colors doit avoir des clés texte non vides.")
        for key, token in raw["colors"].items():
            colors[_text(key, "presentation.colors.clé", max_len=64)] = _enum(
                token, f"presentation.colors.{key}", COLOR_TOKENS
            )

    emphasis_legend = _bool(
        raw["emphasis_legend"], "presentation.emphasis_legend"
    )

    return {
        "legend": legend,
        "tooltip": tooltip,
        "missing": missing,
        "sort": {"by": by, "top_n": top_n, "others_label": others_label},
        "stacking": expected_stacking,
        "colors": colors,
        "emphasis_legend": emphasis_legend,
    }


def _validate_axes(value: Any, chart_type: str) -> dict[str, Any]:
    raw = _mapping(value, "axes", allowed={"x", "y"})
    _require(raw, "axes", ("x", "y"))

    x_raw = _mapping(
        raw["x"], "axes.x", allowed={"label", "kind", "scale", "unit", "order"}
    )
    _require(x_raw, "axes.x", ("label", "kind", "scale", "order"))
    x_unit = x_raw.get("unit")
    if x_unit is not None:
        x_unit = _text(x_unit, "axes.x.unit", max_len=50)
    x_axis = {
        "label": _text(x_raw["label"], "axes.x.label"),
        "kind": _enum(x_raw["kind"], "axes.x.kind", KINDS),
        "scale": _enum(x_raw["scale"], "axes.x.scale", SCALES),
        "unit": x_unit,
        "order": _enum(x_raw["order"], "axes.x.order", ORDERS),
    }

    y_raw = _mapping(
        raw["y"], "axes.y", allowed={"label", "kind", "scale", "unit", "zero"}
    )
    _require(y_raw, "axes.y", ("label", "kind", "scale", "unit", "zero"))
    y_axis = {
        "label": _text(y_raw["label"], "axes.y.label"),
        "kind": _enum(y_raw["kind"], "axes.y.kind", KINDS),
        "scale": _enum(y_raw["scale"], "axes.y.scale", SCALES),
        "unit": _text(y_raw["unit"], "axes.y.unit", max_len=50),
        "zero": _bool(y_raw["zero"], "axes.y.zero"),
    }

    if y_axis["kind"] != "quantitative" or y_axis["scale"] != "linear":
        raise ChartSpecError(
            "axes.y doit être quantitative avec l'échelle linear pour ce type."
        )
    if chart_type in ("bar", "grouped_bar", "stacked_bar"):
        if x_axis["kind"] != "category" or x_axis["scale"] != "band":
            raise ChartSpecError(
                f"Type {chart_type} : axes.x doit être category avec l'échelle band."
            )
        if y_axis["zero"] is not True:
            raise ChartSpecError(
                f"Type {chart_type} : axes.y.zero doit valoir true."
            )
    elif chart_type == "line":
        if (
            x_axis["kind"] != "temporal"
            or x_axis["scale"] != "time"
            or x_axis["order"] != "asc"
        ):
            raise ChartSpecError(
                "Type line : axes.x doit être temporal, scale time et order asc."
            )
    return {"x": x_axis, "y": y_axis}


def _validate_data(
    value: Any, *, chart_type: str, x_kind: str, missing_policy: str
) -> dict[str, Any]:
    raw = _mapping(value, "data", allowed={"x", "series"})
    _require(raw, "data", ("x", "series"))
    x_items_raw = _list(raw["x"], "data.x")
    if not x_items_raw:
        raise ChartSpecError("data.x doit être non vide.")
    if len(x_items_raw) > MAX_POINTS:
        raise ChartSpecError(
            f"data.x dépasse {MAX_POINTS} points : choisir un top N explicite."
        )
    x_items: list[dict[str, str]] = []
    seen_keys: set[str] = set()
    for index, item in enumerate(x_items_raw):
        entry = _mapping(item, f"data.x[{index}]", allowed={"key", "label"})
        _require(entry, f"data.x[{index}]", ("key", "label"))
        key = _text(entry["key"], f"data.x[{index}].key", max_len=120)
        if key in seen_keys:
            raise ChartSpecError(f"data.x[{index}].key est dupliqué : {key!r}.")
        seen_keys.add(key)
        x_items.append(
            {
                "key": key,
                "label": _text(entry["label"], f"data.x[{index}].label"),
            }
        )
    if x_kind == "temporal":
        _validate_temporal_keys([item["key"] for item in x_items])

    series_items_raw = _list(raw["series"], "data.series")
    if not series_items_raw:
        raise ChartSpecError("data.series doit contenir au moins une série.")
    if len(series_items_raw) > MAX_SERIES:
        raise ChartSpecError(f"data.series dépasse {MAX_SERIES} séries.")
    if chart_type in MULTI_SERIES_CHART_TYPES and len(series_items_raw) < 2:
        raise ChartSpecError(
            f"Type {chart_type} : data.series doit contenir au moins 2 séries."
        )
    allow_null = missing_policy == "gap"
    series_items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(series_items_raw):
        entry = _mapping(
            item, f"data.series[{index}]", allowed={"id", "label", "values", "emphasis"}
        )
        _require(entry, f"data.series[{index}]", ("id", "label", "values"))
        series_id = _text(entry["id"], f"data.series[{index}].id", max_len=64)
        if series_id in seen_ids:
            raise ChartSpecError(
                f"data.series[{index}].id est dupliqué : {series_id!r}."
            )
        seen_ids.add(series_id)
        values_raw = _list(entry["values"], f"data.series[{index}].values")
        if len(values_raw) != len(x_items):
            raise ChartSpecError(
                f"data.series[{index}].values doit avoir la même longueur que "
                f"data.x ({len(values_raw)} valeurs pour {len(x_items)} points)."
            )
        values = [
            _value(raw_value, f"data.series[{index}].values[{position}]", allow_null=allow_null)
            for position, raw_value in enumerate(values_raw)
        ]
        if chart_type == "stacked_bar" and any(
            value is None or value < 0 for value in values
        ):
            raise ChartSpecError(
                f"Type stacked_bar : data.series[{index}].values doit contenir "
                "des nombres finis positifs ou nuls ; l'empilement refuse "
                "toute valeur négative."
            )
        normalized: dict[str, Any] = {
            "id": series_id,
            "label": _text(entry["label"], f"data.series[{index}].label"),
            "values": values,
        }
        if "emphasis" in entry:
            if chart_type != "bar":
                raise ChartSpecError(
                    f"data.series[{index}].emphasis n'est supporté que par le type bar "
                    "dans cet incrément."
                )
            emphases_raw = _list(entry["emphasis"], f"data.series[{index}].emphasis")
            if len(emphases_raw) != len(values):
                raise ChartSpecError(
                    f"data.series[{index}].emphasis doit avoir la même longueur que values."
                )
            normalized["emphasis"] = [
                _enum(item, f"data.series[{index}].emphasis[{position}]", EMPHASES)
                for position, item in enumerate(emphases_raw)
            ]
        series_items.append(normalized)
    return {"x": x_items, "series": series_items}


def _validate_format(value: Any, *, x_kind: str) -> dict[str, Any]:
    raw = _mapping(value, "format", allowed={"values", "x", "decimals"})
    _require(raw, "format", ("values",))
    values_format = _enum(raw["values"], "format.values", FORMAT_VALUES)
    x_format = None
    if "x" in raw:
        x_format = _enum(raw["x"], "format.x", FORMAT_X)
        if x_kind == "temporal" and x_format not in ("none", "month_fr"):
            raise ChartSpecError(
                "format.x incompatible avec un axe temporel (attendu : none ou month_fr)."
            )
        if x_kind != "temporal" and x_format == "month_fr":
            raise ChartSpecError(
                "format.x='month_fr' exige un axe x temporal."
            )
    decimals = 2
    if "decimals" in raw:
        decimals = _integer(raw["decimals"], "format.decimals", minimum=0, maximum=6)
    normalized: dict[str, Any] = {"values": values_format, "decimals": decimals}
    if x_format is not None:
        normalized["x"] = x_format
    return normalized


def _validate_provenance(value: Any) -> dict[str, Any]:
    raw = _mapping(
        value,
        "provenance",
        allowed={
            "source",
            "run_id",
            "metric",
            "metric_version",
            "capability",
            "generated_at",
            "warnings",
            "limitations",
        },
    )
    _require(raw, "provenance", ("source", "warnings", "limitations"))
    normalized: dict[str, Any] = {
        "source": _text(raw["source"], "provenance.source"),
        "warnings": _text_list(raw["warnings"], "provenance.warnings"),
        "limitations": _text_list(raw["limitations"], "provenance.limitations"),
    }
    for field in ("run_id", "metric", "capability", "generated_at"):
        if field in raw and raw[field] is not None:
            normalized[field] = _text(raw[field], f"provenance.{field}")
    has_metric = "metric" in normalized
    has_version = "metric_version" in raw and raw["metric_version"] is not None
    if has_version:
        if not has_metric:
            raise ChartSpecError("provenance.metric_version exige provenance.metric.")
        normalized["metric_version"] = _integer(
            raw["metric_version"], "provenance.metric_version", minimum=1, maximum=10**9
        )
    elif has_metric:
        raise ChartSpecError("provenance.metric exige provenance.metric_version.")
    return normalized


def _validate_accessibility(value: Any) -> dict[str, Any]:
    raw = _mapping(value, "accessibility", allowed={"summary", "table"})
    _require(raw, "accessibility", ("summary", "table"))
    table_raw = _mapping(raw["table"], "accessibility.table", allowed={"show", "caption"})
    _require(table_raw, "accessibility.table", ("show", "caption"))
    return {
        "summary": _text(raw["summary"], "accessibility.summary", max_len=MAX_SUMMARY),
        "table": {
            "show": _bool(table_raw["show"], "accessibility.table.show"),
            "caption": _text(table_raw["caption"], "accessibility.table.caption"),
        },
    }


def _validate_export(value: Any) -> dict[str, Any]:
    raw = _mapping(value, "export", allowed={"filename", "formats", "title"})
    _require(raw, "export", ("filename", "formats", "title"))
    filename = _text(raw["filename"], "export.filename", max_len=100)
    if not _SAFE_FILENAME.match(filename):
        raise ChartSpecError("export.filename ne doit contenir que des caractères sûrs.")
    formats_raw = _list(raw["formats"], "export.formats")
    if not formats_raw or len(formats_raw) > len(EXPORT_FORMATS):
        raise ChartSpecError("export.formats doit contenir entre 1 et 3 formats.")
    formats: list[str] = []
    for index, item in enumerate(formats_raw):
        name = _enum(item, f"export.formats[{index}]", EXPORT_FORMATS)
        if name in formats:
            raise ChartSpecError("export.formats contient un doublon.")
        formats.append(name)
    return {
        "filename": filename,
        "formats": formats,
        "title": _text(raw["title"], "export.title"),
    }


def validate_chart_v1(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Valide récursivement un spec `chart/v1` et renvoie une copie normalisée."""
    root = _mapping(
        spec,
        "spec",
        allowed={
            "schema_version",
            "type",
            "title",
            "subtitle",
            "data",
            "axes",
            "format",
            "presentation",
            "provenance",
            "accessibility",
            "export",
        },
    )
    _require(
        root,
        "spec",
        (
            "schema_version",
            "type",
            "title",
            "data",
            "axes",
            "format",
            "presentation",
            "provenance",
            "accessibility",
        ),
    )
    if root["schema_version"] != SCHEMA_VERSION:
        raise ChartSpecError(
            f"schema_version inconnue : {root['schema_version']!r}. Attendu : {SCHEMA_VERSION!r}."
        )
    chart_type = root["type"]
    if chart_type not in CHART_TYPES:
        raise ChartSpecError(
            f"Type de graphique inconnu : {chart_type!r}. Types : "
            + ", ".join(CHART_TYPES)
            + "."
        )
    title = _text(root["title"], "title")
    normalized: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "type": chart_type,
        "title": title,
    }
    if "subtitle" in root:
        normalized["subtitle"] = _text(root["subtitle"], "subtitle")

    presentation = _validate_presentation(root["presentation"], chart_type)
    axes = _validate_axes(root["axes"], chart_type)
    data = _validate_data(
        root["data"],
        chart_type=chart_type,
        x_kind=axes["x"]["kind"],
        missing_policy=presentation["missing"],
    )
    series_ids = {item["id"] for item in data["series"]}
    unknown_colors = set(presentation["colors"]) - series_ids
    if unknown_colors:
        raise ChartSpecError(
            "presentation.colors référence des séries inconnues : "
            + ", ".join(sorted(unknown_colors))
            + "."
        )
    if presentation["emphasis_legend"] and not any(
        "emphasis" in item for item in data["series"]
    ):
        raise ChartSpecError(
            "presentation.emphasis_legend exige au moins une série avec emphasis."
        )
    format_spec = _validate_format(root["format"], x_kind=axes["x"]["kind"])
    provenance = _validate_provenance(root["provenance"])
    accessibility = _validate_accessibility(root["accessibility"])

    normalized.update(
        {
            "data": data,
            "axes": axes,
            "format": format_spec,
            "presentation": presentation,
            "provenance": provenance,
            "accessibility": accessibility,
        }
    )
    if "export" in root:
        normalized["export"] = _validate_export(root["export"])
    return normalized


def to_public_chart(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Adaptateur rétrocompatible `chart/v1` -> contrat public.

    `bar`, `line`, `grouped_bar` et `stacked_bar` sont représentables. Refuse
    explicitement les types non représentables, les spécifications multi-séries
    pour `bar`/`line` (jamais de rendu silencieux de la première série), les
    séries hors 2..8 pour `grouped_bar`/`stacked_bar` et les valeurs manquantes
    (le contrat public n'a pas de représentation). Pour `line`, l'ordre
    chronologique est déjà garanti par le validateur et les points conservent
    les libellés de `data.x` dans cet ordre.
    """
    validated = validate_chart_v1(spec)
    chart_type = validated["type"]
    if chart_type not in CHART_TYPES:
        raise ChartSpecError(
            f"Le contrat public actuel ne représente pas le type {chart_type!r}."
        )
    series = validated["data"]["series"]
    is_multi = chart_type in MULTI_SERIES_CHART_TYPES
    if is_multi:
        if len(series) < 2 or len(series) > MAX_SERIES:
            raise ChartSpecError(
                f"Le type {chart_type!r} exige entre 2 et {MAX_SERIES} séries."
            )
    elif len(series) != 1:
        raise ChartSpecError(
            f"Le contrat public ne rend qu'une série pour {chart_type!r} : "
            "spécification multi-séries refusée explicitement."
        )

    public_series: list[dict[str, Any]] = []
    for serie in series:
        emphases = (
            serie.get("emphasis") or ["neutral"] * len(validated["data"]["x"])
            if chart_type == "bar"
            else None
        )
        points: list[dict[str, Any]] = []
        for index, item in enumerate(validated["data"]["x"]):
            value = serie["values"][index]
            if value is None:
                raise ChartSpecError(
                    "Le contrat public actuel ne représente pas les valeurs manquantes."
                )
            point: dict[str, Any] = {"label": item["label"], "value": value}
            if emphases is not None:
                point["emphasis"] = emphases[index]
            points.append(point)
        public_series.append({"name": serie["label"], "points": points})
    chart: dict[str, Any] = {
        "type": chart_type,
        "title": validated["title"],
        "x": {
            "label": validated["axes"]["x"]["label"],
            "type": "temporal" if chart_type == "line" else "category",
        },
        "y": {
            "label": validated["axes"]["y"]["label"],
            "unit": validated["axes"]["y"]["unit"],
        },
        "series": public_series,
        "source": validated["provenance"]["source"],
    }
    if "subtitle" in validated:
        chart["subtitle"] = validated["subtitle"]
    return chart


def _fr(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def _build_bar_v1(
    *,
    title: str,
    subtitle: str | None,
    x_label: str,
    y_label: str,
    unit: str,
    series_id: str,
    series_label: str,
    labels: list[str],
    values: list[float],
    emphases: list[str] | None,
    tooltip_fields: list[str],
    source: str,
    summary: str,
) -> dict[str, Any]:
    series: dict[str, Any] = {
        "id": series_id,
        "label": series_label,
        "values": values,
    }
    if emphases is not None:
        series["emphasis"] = emphases
    spec: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "type": "bar",
        "title": title,
        "data": {
            "x": [
                {"key": f"p{index}", "label": label}
                for index, label in enumerate(labels)
            ],
            "series": [series],
        },
        "axes": {
            "x": {
                "label": x_label,
                "kind": "category",
                "scale": "band",
                "unit": None,
                "order": "input",
            },
            "y": {
                "label": y_label,
                "kind": "quantitative",
                "scale": "linear",
                "unit": unit,
                "zero": True,
            },
        },
        "format": {
            "values": "currency_BRL_fr" if unit == "BRL" else "decimal_fr",
            "x": "category",
            "decimals": 2,
        },
        "presentation": {
            "legend": {"show": False, "position": "bottom"},
            "tooltip": {"show": True, "fields": tooltip_fields},
            "missing": "reject",
            "sort": {"by": "input", "top_n": None, "others_label": None},
            "stacking": None,
            "emphasis_legend": emphases is not None,
        },
        "provenance": {
            "source": source,
            "warnings": [],
            "limitations": [],
        },
        "accessibility": {
            "summary": summary,
            "table": {"show": True, "caption": title},
        },
    }
    if subtitle is not None:
        spec["subtitle"] = subtitle
    return validate_chart_v1(spec)


def comparison_chart_v1(
    comparison: Mapping[str, Any], *, source: str = "olist_postgres"
) -> dict[str, Any] | None:
    """Spécification interne `chart/v1` du revenu comparable des deux périodes."""
    base = comparison.get("base") or {}
    current = comparison.get("current") or {}
    values: list[float] = []
    for period in (base, current):
        value = period.get("comparable_revenue")
        if not isinstance(value, (int, float)):
            return None
        values.append(float(value))
    unit = comparison.get("currency") or "BRL"
    title = "Revenu comparable par période"
    subtitle = (
        f"{base.get('start')} → {base.get('end')} vs "
        f"{current.get('start')} → {current.get('end')}"
    )
    summary = (
        f"{title} : référence = {_fr(values[0])} {unit} ; "
        f"comparée = {_fr(values[1])} {unit}."
    )
    return _build_bar_v1(
        title=title,
        subtitle=subtitle,
        x_label="période",
        y_label="revenu produits",
        unit=unit,
        series_id="comparison",
        series_label="revenu comparable",
        labels=["référence", "comparée"],
        values=values,
        emphases=None,
        tooltip_fields=["label", "value", "unit"],
        source=source,
        summary=summary,
    )


def contribution_chart_v1(
    decomposition: Mapping[str, Any], *, limit: int = 12, source: str = "olist_postgres"
) -> dict[str, Any] | None:
    """Spécification interne `chart/v1` des contributions à la variation."""
    others = decomposition.get("others")
    segment_limit = min(limit, MAX_POINTS - 1) if others else min(limit, MAX_POINTS)
    segments = list(decomposition.get("segments") or ())[:segment_limit]
    if others:
        segments.append(others)
    labels: list[str] = []
    values: list[float] = []
    emphases: list[str] = []
    for segment in segments:
        if not segment.get("label"):
            continue
        value = float(segment.get("change") or 0.0)
        labels.append(str(segment.get("label")))
        values.append(value)
        emphases.append(
            "unknown"
            if segment.get("unknown")
            else "increase"
            if value > 0
            else "decrease"
            if value < 0
            else "neutral"
        )
    if not labels:
        return None
    unit = decomposition.get("currency") or "BRL"
    title = "Contribution à la variation de revenu"
    subtitle = (
        f"par {decomposition.get('dimension_label') or decomposition.get('dimension')} "
        f"(v{decomposition.get('dimension_version')}) — décrit où, pas pourquoi"
    )
    unknown_note = " ; seau inconnu inclus" if "unknown" in emphases else ""
    summary = (
        f"{title} : {len(labels)} segments affichés, variations en {unit}{unknown_note}."
    )
    return _build_bar_v1(
        title=title,
        subtitle=subtitle,
        x_label="segment",
        y_label="variation",
        unit=unit,
        series_id="contribution",
        series_label="contribution",
        labels=labels,
        values=values,
        emphases=emphases,
        tooltip_fields=["label", "value", "unit", "emphasis"],
        source=source,
        summary=summary,
    )


def _segment_items(
    decomposition: Mapping[str, Any],
) -> list[dict[str, Any]] | None:
    """Segments exploitables (top + `others`), sans rien inventer ni fusionner."""
    raw_segments = decomposition.get("segments") or ()
    if not isinstance(raw_segments, (list, tuple)):
        return None
    items: list[Any] = list(raw_segments)
    others = decomposition.get("others")
    if others is not None:
        items.append(others)
    if not items or len(items) > MAX_POINTS:
        return None
    cleaned: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, Mapping):
            return None
        label = item.get("label")
        if not _is_clean_text(label):
            return None
        base = item.get("base")
        current = item.get("current")
        if (
            isinstance(base, bool)
            or not isinstance(base, (int, float))
            or not math.isfinite(float(base))
            or isinstance(current, bool)
            or not isinstance(current, (int, float))
            or not math.isfinite(float(current))
        ):
            return None
        cleaned.append(
            {
                "label": str(label).strip(),
                "base": float(base),
                "current": float(current),
                "unknown": bool(item.get("unknown")),
            }
        )
    return cleaned


def _period_subtitle(decomposition: Mapping[str, Any]) -> str:
    base = decomposition.get("base") or {}
    current = decomposition.get("current") or {}
    if (
        isinstance(base, Mapping)
        and isinstance(current, Mapping)
        and _is_clean_text(base.get("start"))
        and _is_clean_text(base.get("end"))
        and _is_clean_text(current.get("start"))
        and _is_clean_text(current.get("end"))
    ):
        return (
            f"{base.get('start')} → {base.get('end')} vs "
            f"{current.get('start')} → {current.get('end')}"
        )
    return "référence vs comparée"


def _build_multi_bar_v1(
    *,
    chart_type: str,
    title: str,
    subtitle: str,
    x_label: str,
    y_label: str,
    unit: str,
    x_items: list[dict[str, str]],
    series: list[dict[str, Any]],
    summary: str,
    decomposition: Mapping[str, Any],
    source: str,
) -> dict[str, Any]:
    warnings = [
        str(item) for item in (decomposition.get("warnings") or ())
    ][:MAX_MESSAGES]
    provenance: dict[str, Any] = {
        "source": source,
        "capability": "revenue_drivers",
        "warnings": warnings,
        "limitations": ["Décomposition descriptive, sans causalité."],
    }
    metric = decomposition.get("metric")
    version = decomposition.get("metric_version")
    if _is_clean_text(metric) and isinstance(version, int) and not isinstance(version, bool):
        provenance["metric"] = str(metric).strip()
        provenance["metric_version"] = version
    spec: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "type": chart_type,
        "title": title,
        "subtitle": subtitle,
        "data": {"x": x_items, "series": series},
        "axes": {
            "x": {
                "label": x_label,
                "kind": "category",
                "scale": "band",
                "unit": None,
                "order": "input",
            },
            "y": {
                "label": y_label,
                "kind": "quantitative",
                "scale": "linear",
                "unit": unit,
                "zero": True,
            },
        },
        "format": {
            "values": "currency_BRL_fr" if unit == "BRL" else "decimal_fr",
            "x": "category",
            "decimals": 2,
        },
        "presentation": {
            "legend": {"show": True, "position": "bottom"},
            "tooltip": {"show": True, "fields": ["label", "value", "unit"]},
            "missing": "reject",
            "sort": {"by": "input", "top_n": None, "others_label": None},
            "stacking": STACKING_BY_TYPE[chart_type],
            "emphasis_legend": False,
        },
        "provenance": provenance,
        "accessibility": {
            "summary": summary,
            "table": {"show": True, "caption": title},
        },
    }
    return validate_chart_v1(spec)


def segment_comparison_chart_v1(
    decomposition: Mapping[str, Any], *, source: str = "olist_postgres"
) -> dict[str, Any] | None:
    """Barres groupées : montants référence/comparée par segment."""
    items = _segment_items(decomposition)
    if items is None:
        return None
    unit = str(decomposition.get("currency") or "BRL")
    dimension_label = (
        decomposition.get("dimension_label") or decomposition.get("dimension") or "segment"
    )
    version = decomposition.get("dimension_version")
    label = str(dimension_label)
    subtitle = (
        f"par {label} (v{version}) — {_period_subtitle(decomposition)} ; "
        "décrit où, pas pourquoi"
    )
    title = "Revenu par segment et par période"
    unknown_note = (
        " ; seau inconnu inclus" if any(item["unknown"] for item in items) else ""
    )
    summary = (
        f"{title} : {len(items)} segments, 2 séries (référence, comparée), "
        f"montants en {unit}{unknown_note}."
    )
    return _build_multi_bar_v1(
        chart_type="grouped_bar",
        title=title,
        subtitle=subtitle,
        x_label=label,
        y_label="revenu produits",
        unit=unit,
        x_items=[
            {"key": f"p{index}", "label": item["label"]}
            for index, item in enumerate(items)
        ],
        series=[
            {
                "id": "reference",
                "label": "Référence",
                "values": [item["base"] for item in items],
            },
            {
                "id": "courante",
                "label": "Comparée",
                "values": [item["current"] for item in items],
            },
        ],
        summary=summary,
        decomposition=decomposition,
        source=source,
    )


def segment_composition_chart_v1(
    decomposition: Mapping[str, Any], *, source: str = "olist_postgres"
) -> dict[str, Any] | None:
    """Barres empilées : composition du revenu par segment sur deux périodes."""
    items = _segment_items(decomposition)
    if items is None:
        return None
    if any(item["base"] < 0 or item["current"] < 0 for item in items):
        return None
    unit = str(decomposition.get("currency") or "BRL")
    dimension_label = (
        decomposition.get("dimension_label") or decomposition.get("dimension") or "segment"
    )
    label = str(dimension_label)
    subtitle = f"par {label} — {_period_subtitle(decomposition)} ; décrit où, pas pourquoi"
    title = "Composition du revenu par segment"
    unknown_note = (
        " ; seau inconnu inclus" if any(item["unknown"] for item in items) else ""
    )
    summary = (
        f"{title} : 2 périodes, {len(items)} segments empilés, "
        f"montants en {unit}{unknown_note}."
    )
    return _build_multi_bar_v1(
        chart_type="stacked_bar",
        title=title,
        subtitle=subtitle,
        x_label="période",
        y_label="revenu produits",
        unit=unit,
        x_items=[
            {"key": "base", "label": "référence"},
            {"key": "current", "label": "comparée"},
        ],
        series=[
            {
                "id": f"segment-{index}",
                "label": item["label"],
                "values": [item["base"], item["current"]],
            }
            for index, item in enumerate(items)
        ],
        summary=summary,
        decomposition=decomposition,
        source=source,
    )


def evolution_chart_v1(
    evolution: Mapping[str, Any], *, source: str = "olist_postgres"
) -> dict[str, Any] | None:
    """Spécification interne `chart/v1` de la série mensuelle déjà calculée.

    Aucune période n'est ajoutée ni interpolée : seuls les mois fournis par le
    workflow sont représentés, dans leur ordre chronologique. Les mois partiels
    signalés par le workflow restent visibles dans le sous-titre et la provenance.
    """
    raw_points = evolution.get("points")
    if not isinstance(raw_points, (list, tuple)) or not raw_points:
        return None
    x_items: list[dict[str, str]] = []
    values: list[float] = []
    for point in raw_points:
        if not isinstance(point, Mapping):
            return None
        month = point.get("month")
        label = point.get("label")
        value = point.get("revenue")
        if not _is_clean_text(month) or not _MONTH_KEY.match(str(month).strip()):
            return None
        if not _is_clean_text(label):
            return None
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
        ):
            return None
        x_items.append({"key": str(month).strip(), "label": str(label).strip()})
        values.append(float(value))

    unit = evolution.get("currency") or "BRL"
    partial = [str(item) for item in (evolution.get("partial_months") or ())]
    period = evolution.get("period") or {}
    title = "Revenu mensuel"
    subtitle = f"{period.get('start')} → {period.get('end')}"
    if partial:
        subtitle += " ; mois partiels : " + ", ".join(partial)
    summary = (
        f"{title} : {len(values)} mois, de {x_items[0]['label']} "
        f"({_fr(values[0])} {unit}) à {x_items[-1]['label']} "
        f"({_fr(values[-1])} {unit})."
    )
    if partial:
        summary += " Mois partiels : " + ", ".join(partial) + "."
    warnings = [str(item) for item in (evolution.get("warnings") or ())]
    provenance: dict[str, Any] = {
        "source": source,
        "capability": "revenue_evolution",
        "warnings": warnings[:MAX_MESSAGES],
        "limitations": ["Série mensuelle descriptive, sans prévision."],
    }
    metric = evolution.get("metric")
    version = evolution.get("metric_version")
    if _is_clean_text(metric) and isinstance(version, int) and not isinstance(version, bool):
        provenance["metric"] = str(metric).strip()
        provenance["metric_version"] = version
    spec: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "type": "line",
        "title": title,
        "subtitle": subtitle,
        "data": {
            "x": x_items,
            "series": [
                {
                    "id": "revenue",
                    "label": "revenu mensuel",
                    "values": values,
                }
            ],
        },
        "axes": {
            "x": {
                "label": "Mois",
                "kind": "temporal",
                "scale": "time",
                "unit": None,
                "order": "asc",
            },
            "y": {
                "label": "Revenu produits",
                "kind": "quantitative",
                "scale": "linear",
                "unit": unit,
                "zero": False,
            },
        },
        "format": {
            "values": "currency_BRL_fr" if unit == "BRL" else "decimal_fr",
            "x": "month_fr",
            "decimals": 2,
        },
        "presentation": {
            "legend": {"show": False, "position": "bottom"},
            "tooltip": {"show": True, "fields": ["label", "value", "unit"]},
            "missing": "reject",
            "sort": {"by": "input", "top_n": None, "others_label": None},
            "stacking": None,
            "emphasis_legend": False,
        },
        "provenance": provenance,
        "accessibility": {
            "summary": summary,
            "table": {"show": True, "caption": title},
        },
    }
    return validate_chart_v1(spec)
