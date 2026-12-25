"use client";

import dynamic from "next/dynamic";
import { useId, type ReactNode } from "react";

import type { ChartSpec } from "@/lib/api";
import {
  chartIssue,
  chartRows,
  chartSummary,
  summaryLine,
} from "@/lib/chart";

// Le renderer Recharts est chargé dans un chunk séparé, après hydratation :
// les pages sans graphique ne paient pas son coût de bundle.
const LineChartRecharts = dynamic(
  () =>
    import("@/components/line-chart-recharts").then(
      (module) => module.LineChartRecharts,
    ),
  {
    ssr: false,
    loading: () => (
      <div
        role="status"
        aria-live="polite"
        className="mt-5 flex h-24 items-center justify-center rounded-lg border border-dashed border-edge text-xs text-muted"
      >
        Chargement du graphique…
      </div>
    ),
  },
);

/**
 * Enveloppe accessible d'un spec `line` validé par le serveur.
 *
 * Le composant ne reçoit ni code ni expression : seulement des libellés et des
 * valeurs. Le tableau alternatif n'affiche pas de mise en évidence, absente
 * du contrat `line`. Le rendu graphique Recharts est isolé dans
 * `line-chart-recharts.tsx`.
 */
export function LineChart({
  spec,
  bare = false,
  action,
}: {
  spec: ChartSpec;
  bare?: boolean;
  action?: ReactNode;
}) {
  const summaryId = useId();
  const issue = chartIssue(spec);

  if (issue !== null) {
    return (
      <div
        role="note"
        className="rounded-xl border border-dashed border-edge p-6 text-sm text-muted"
      >
        {issue}
      </div>
    );
  }

  const rows = chartRows(spec);
  const summary = chartSummary(spec);

  return (
    <section
      aria-describedby={summaryId}
      className={bare ? "" : "rounded-xl border border-edge bg-surface p-5"}
    >
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-ink">{spec.title}</h3>
          {spec.subtitle ? (
            <p className="mt-0.5 text-xs text-muted">{spec.subtitle}</p>
          ) : null}
        </div>
        <span className="flex items-center gap-2">
          {action}
          <span className="rounded-md border border-edge px-2 py-0.5 font-mono text-[11px] text-muted">
            {summaryLine(spec)}
          </span>
        </span>
      </header>

      <p id={summaryId} className="sr-only">
        {summary}
      </p>

      <LineChartRecharts spec={spec} />

      <details className="mt-3 rounded-lg border border-ink/[0.08] px-3 py-2 text-[11px] text-muted">
        <summary className="cursor-pointer select-none rounded-sm font-medium text-ink">
          Voir les données en tableau ({rows.length} point
          {rows.length > 1 ? "s" : ""})
        </summary>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[18rem] border-collapse text-left">
            <caption className="pb-2 text-muted">
              {spec.title} — {spec.y.label}
              {spec.y.unit ? ` (${spec.y.unit})` : ""}
            </caption>
            <thead>
              <tr className="border-b border-ink/10 text-[10px] uppercase tracking-wide">
                <th scope="col" className="py-1.5 pr-3 font-medium">
                  {spec.x.label}
                </th>
                <th scope="col" className="py-1.5 text-right font-medium">
                  {spec.y.label}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr
                  key={`${row.label}-${index}`}
                  className="border-b border-ink/[0.06] last:border-0"
                >
                  <th scope="row" className="py-1.5 pr-3 font-normal text-ink">
                    {row.label}
                  </th>
                  <td className="py-1.5 text-right font-mono tabular-nums text-ink">
                    {row.formatted}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      <footer className="mt-4 border-t border-ink/[0.08] pt-3 text-[10px] text-muted">
        axe des abscisses : {spec.x.label} · axe des ordonnées : {spec.y.label}
        {spec.y.unit ? ` (${spec.y.unit})` : ""}
      </footer>
    </section>
  );
}
