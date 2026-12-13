/**
 * Dérivations d'affichage, sans calcul métier.
 *
 * Deux règles d'ADR-008 rendues visibles : une réponse tronquée ne doit pas
 * passer pour complète, et un horodatage vient de la source, jamais de
 * l'horloge du navigateur.
 */

import type { Trace } from "./api.ts";

export function hasTruncatedTrace(
  traces?: (Trace | null | undefined)[] | null,
  direct?: boolean | null,
): boolean {
  return direct === true || (traces ?? []).some((trace) => trace?.truncated === true);
}

const RELATIVE = new Intl.RelativeTimeFormat("fr", { numeric: "auto" });

/**
 * `datetime('now')` de SQLite produit « YYYY-MM-DD HH:MM:SS » en UTC, sans
 * fuseau. Sans normalisation, le navigateur la lirait en heure locale.
 */
function parseTimestamp(value: string): number | null {
  const trimmed = value.trim();
  const sqlite = /^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})$/.exec(trimmed);
  const normalized = sqlite ? `${sqlite[1]}T${sqlite[2]}Z` : trimmed;
  const parsed = Date.parse(normalized);
  return Number.isNaN(parsed) ? null : parsed;
}

/** Horodatage relatif ; « — » si la valeur manque ou n'est pas datable. */
export function relativeTime(
  value?: string | null,
  now: number = Date.now(),
): string {
  if (!value) return "—";
  const parsed = parseTimestamp(value);
  if (parsed === null) return "—";
  const seconds = Math.round((parsed - now) / 1000);
  const magnitude = Math.abs(seconds);
  if (magnitude < 60) return RELATIVE.format(0, "second");
  if (magnitude < 3600) return RELATIVE.format(Math.round(seconds / 60), "minute");
  if (magnitude < 86_400) return RELATIVE.format(Math.round(seconds / 3600), "hour");
  return RELATIVE.format(Math.round(seconds / 86_400), "day");
}
