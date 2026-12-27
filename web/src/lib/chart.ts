/**
 * Géométrie et lignes d'un graphique déclaratif (ADR-012/019), sans bibliothèque.
 *
 * Le spec vient du serveur ; ce module ne fait que traduire des valeurs en
 * lignes exploitables par le renderer. Aucune donnée n'est recalculée ou
 * complétée.
 */

import type { ChartPoint, ChartSpec, Emphasis } from "./api.ts";

export type ChartRow = {
  label: string;
  value: number;
  /** Absente pour `line`, toujours portée par `bar`. */
  emphasis: Emphasis | null;
  /** Part de la demi-largeur disponible, entre 0 et 100. */
  widthPercent: number;
  positive: boolean;
  formatted: string;
};

export type BarRow = ChartRow;

export type MultiSeriesSerie = {
  key: string;
  name: string;
  index: number;
  values: number[];
};

export type MultiSeriesRow = {
  label: string;
  values: number[];
};

export type MultiSeries = {
  labels: string[];
  series: MultiSeriesSerie[];
  rows: MultiSeriesRow[];
};

const SERIES_COLORS = [
  "var(--accent)",
  "var(--ok)",
  "var(--warn)",
  "var(--bad)",
  "color-mix(in srgb, var(--accent) 60%, var(--ok))",
  "color-mix(in srgb, var(--accent) 60%, var(--warn))",
  "color-mix(in srgb, var(--ok) 60%, var(--warn))",
  "color-mix(in srgb, var(--bad) 60%, var(--accent))",
];

const SERIES_DASHES = [undefined, "7 3", "2 3", "9 3 2 3"];

const TONES: Record<Emphasis, string> = {
  increase: "bg-gradient-to-r from-ok to-ok/55",
  decrease: "bg-gradient-to-r from-bad to-bad/55",
  neutral: "bg-gradient-to-r from-accent to-accent/55",
  unknown: "bg-gradient-to-r from-warn to-warn/55",
};

const FILLS: Record<Emphasis, string> = {
  increase: "var(--ok)",
  decrease: "var(--bad)",
  neutral: "var(--accent)",
  unknown: "var(--warn)",
};

export function tone(emphasis: Emphasis): string {
  return TONES[emphasis] ?? TONES.neutral;
}

export function fillFor(emphasis: Emphasis): string {
  return FILLS[emphasis] ?? FILLS.neutral;
}

export function seriesColor(index: number): string {
  return SERIES_COLORS[index % SERIES_COLORS.length] ?? SERIES_COLORS[0];
}

export function seriesDashArray(index: number): string | undefined {
  return SERIES_DASHES[index % SERIES_DASHES.length];
}

export function isMultiSeries(spec: ChartSpec): boolean {
  return spec.type === "grouped_bar" || spec.type === "stacked_bar";
}

/**
 * Dépliage fidèle des séries du contrat public. Aucune valeur n'est recalculée,
 * complétée ou triée : les libellés viennent de l'axe et chaque série garde
 * exactement l'ordre des points reçus.
 */
export function multiSeriesData(spec: ChartSpec): MultiSeries {
  const labels = (spec.series[0]?.points ?? []).map((point) => point.label);
  const series: MultiSeriesSerie[] = spec.series.map((serie, index) => ({
    key: `s${index}`,
    name: serie.name,
    index,
    values: labels.map((_, position) => serie.points[position]?.value ?? Number.NaN),
  }));
  const rows: MultiSeriesRow[] = labels.map((label, position) => ({
    label,
    values: series.map((serie) => serie.values[position]),
  }));
  return { labels, series, rows };
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat("fr-FR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value);
}

export function formatValue(value: number, unit?: string | null): string {
  const formatted = formatNumber(value);
  return unit ? `${formatted} ${unit}` : formatted;
}

export function chartRows(spec: ChartSpec, seriesIndex = 0): ChartRow[] {
  const points = spec.series[seriesIndex]?.points ?? [];
  const max = Math.max(...points.map((point) => Math.abs(point.value)), 0);
  return points.map((point) => ({
    label: point.label,
    value: point.value,
    emphasis: point.emphasis ?? null,
    widthPercent: max === 0 ? 0 : (Math.abs(point.value) / max) * 100,
    positive: point.value >= 0,
    formatted: formatValue(point.value, spec.y.unit),
  }));
}

/** Motif explicite quand le spec ne peut pas être rendu, sans rien corriger. */
export function chartIssue(spec: ChartSpec): string | null {
  const supported = ["bar", "line", "grouped_bar", "stacked_bar"];
  if (!supported.includes(spec.type)) {
    return `Type de graphique non pris en charge : ${String(spec.type)}.`;
  }
  const multi = isMultiSeries(spec);
  if ((spec.type === "bar" || multi) && spec.x?.type !== "category") {
    return "Axe des abscisses incompatible : un graphique en barres exige des catégories.";
  }
  if (spec.type === "line" && spec.x?.type !== "temporal") {
    return "Axe des abscisses incompatible : une courbe exige un axe temporel.";
  }
  if (!Array.isArray(spec.series) || spec.series.length === 0) {
    return "Aucune série à représenter : le graphique n'est pas dessiné.";
  }
  if (multi) {
    if (spec.series.length < 2 || spec.series.length > 8) {
      return `Un graphique ${spec.type} exige entre 2 et 8 séries : le graphique n'est pas dessiné.`;
    }
    const first = spec.series[0]?.points ?? [];
    if (first.length === 0) {
      return "Aucune donnée à représenter : le graphique n'est pas dessiné.";
    }
    if (first.length > 50) {
      return "Ce graphique dépasse le plafond de 50 catégories : le graphique n'est pas dessiné.";
    }
    for (const [index, serie] of spec.series.entries()) {
      const points = serie.points ?? [];
      if (points.length !== first.length) {
        return "Séries désalignées : toutes les séries doivent avoir le même nombre de points.";
      }
      if (points.some((point, position) => point.label !== first[position]?.label)) {
        return "Séries désalignées : les libellés de catégories doivent être identiques pour chaque série.";
      }
      if (points.some((point) => point.emphasis !== undefined)) {
        return "Un graphique multi-séries n'accepte pas de mise en évidence : le graphique n'est pas dessiné.";
      }
      if (points.some((point) => !Number.isFinite(point.value))) {
        return `Valeur non finie dans la série ${index + 1} : le graphique n'est pas dessiné.`;
      }
      if (spec.type === "stacked_bar" && points.some((point) => point.value < 0)) {
        return "Un graphique empilé refuse les valeurs négatives : le graphique n'est pas dessiné.";
      }
    }
    return null;
  }
  if (spec.series.length > 1) {
    return `Ce graphique déclare ${spec.series.length} séries : le rendu public n'en accepte qu'une.`;
  }
  const points = spec.series[0]?.points ?? [];
  if (points.length === 0) {
    return "Aucune donnée à représenter : le graphique n'est pas dessiné.";
  }
  if (points.some((point) => !Number.isFinite(point.value))) {
    return "Valeur non finie : le graphique n'est pas dessiné.";
  }
  if (spec.type === "line") {
    if (points.length < 2) {
      return "Une courbe exige au moins 2 points : le graphique n'est pas dessiné.";
    }
    if (points.some((point) => point.emphasis !== undefined)) {
      return "Une courbe n'accepte pas de mise en évidence : le graphique n'est pas dessiné.";
    }
  }
  return null;
}

/** Résumé accessible déterministe, dérivé uniquement des données du spec. */
export function chartSummary(spec: ChartSpec): string {
  const unit = spec.y.unit ? ` en ${spec.y.unit}` : "";
  if (isMultiSeries(spec)) {
    const data = multiSeriesData(spec);
    const values = data.series.flatMap((serie) => serie.values);
    const unknown = [...data.labels, ...data.series.map((serie) => serie.name)].some(
      (label) => /inconnu/i.test(label),
    );
    return (
      `${spec.title} : ${data.labels.length} catégorie${data.labels.length > 1 ? "s" : ""}, ` +
      `${data.series.length} séries, ${spec.y.label}${unit}, valeurs de ` +
      `${formatNumber(Math.min(...values))} à ${formatNumber(Math.max(...values))}` +
      `${unknown ? ", seau inconnu présent" : ""}.`
    );
  }
  const rows = chartRows(spec);
  const values = rows.map((row) => row.value);
  const count = rows.length;
  const unknown =
    spec.type === "bar" && rows.some((row) => row.emphasis === "unknown");
  return (
    `${spec.title} : ${count} point${count > 1 ? "s" : ""}, ` +
    `${spec.y.label}${unit}, valeurs de ${formatNumber(Math.min(...values))} ` +
    `à ${formatNumber(Math.max(...values))}${unknown ? ", seau inconnu présent" : ""}.`
  );
}

export function summaryLine(spec: ChartSpec): string {
  if (isMultiSeries(spec)) {
    const data = multiSeriesData(spec);
    return `${data.labels.length} catégorie${data.labels.length > 1 ? "s" : ""} · ${data.series.length} séries · ${spec.y.label}`;
  }
  const count = spec.series.reduce(
    (total, serie) => total + serie.points.length,
    0,
  );
  return `${count} point${count > 1 ? "s" : ""} · ${spec.y.label}`;
}

export function emphasisLabel(emphasis: Emphasis): string {
  switch (emphasis) {
    case "increase":
      return "hausse";
    case "decrease":
      return "baisse";
    case "unknown":
      return "seau inconnu";
    default:
      return "neutre";
  }
}

export type { ChartPoint };
