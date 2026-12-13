/**
 * Géométrie d'un histogramme déclaratif (ADR-012), sans bibliothèque.
 *
 * Le spec vient du serveur ; ce module ne fait que traduire des valeurs en
 * largeurs de barres. Aucune donnée n'est recalculée ou complétée.
 */

import type { ChartPoint, ChartSpec, Emphasis } from "./api.ts";

export type BarRow = {
  label: string;
  value: number;
  emphasis: Emphasis;
  /** Part de la demi-largeur disponible, entre 0 et 100. */
  widthPercent: number;
  positive: boolean;
  formatted: string;
};

const TONES: Record<Emphasis, string> = {
  increase: "bg-gradient-to-r from-ok to-ok/55",
  decrease: "bg-gradient-to-r from-bad to-bad/55",
  neutral: "bg-gradient-to-r from-accent to-accent/55",
  unknown: "bg-gradient-to-r from-warn to-warn/55",
};

export function tone(emphasis: Emphasis): string {
  return TONES[emphasis] ?? TONES.neutral;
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

export function chartRows(spec: ChartSpec, seriesIndex = 0): BarRow[] {
  const points = spec.series[seriesIndex]?.points ?? [];
  const max = Math.max(...points.map((point) => Math.abs(point.value)), 0);
  return points.map((point) => ({
    label: point.label,
    value: point.value,
    emphasis: point.emphasis,
    widthPercent: max === 0 ? 0 : (Math.abs(point.value) / max) * 100,
    positive: point.value >= 0,
    formatted: formatValue(point.value, spec.y.unit),
  }));
}

export function summaryLine(spec: ChartSpec): string {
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
