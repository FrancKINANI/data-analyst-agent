import type { ReactNode } from "react";

import type { ChartSpec } from "@/lib/api";
import { chartRows, emphasisLabel, summaryLine, tone } from "@/lib/chart";

/**
 * Rendu d'un spec `bar` validé par le serveur.
 *
 * Le composant ne reçoit ni code ni expression : seulement des libellés, des
 * valeurs et une emphase. C'est la règle d'ADR-012 côté client.
 */
export function BarChart({
  spec,
  bare = false,
  action,
}: {
  spec: ChartSpec;
  bare?: boolean;
  action?: ReactNode;
}) {
  const rows = chartRows(spec);

  if (rows.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-edge p-6 text-sm text-muted">
        Aucune donnée à représenter : le graphique n&apos;est pas dessiné.
      </div>
    );
  }

  return (
    <section className={bare ? "" : "rounded-xl border border-edge bg-surface p-5"}>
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

      <div className="mt-5 space-y-1.5">
        {rows.map((row, index) => (
          <div
            key={`${row.label}-${index}`}
            className="group grid grid-cols-[minmax(0,8.5rem)_minmax(0,1fr)_auto] items-center gap-3"
          >
            <span
              className="truncate text-right text-[11px] text-muted transition-colors group-hover:text-ink"
              title={row.label}
            >
              {row.label}
            </span>
            <div className="relative h-7 overflow-hidden rounded-md bg-[linear-gradient(90deg,rgba(255,255,255,0.05)_1px,transparent_1px)] bg-canvas/60 bg-[length:10%_100%]">
              <span className="absolute inset-y-0 left-1/2 w-px bg-white/15" />
              <span
                className={`chart-bar absolute inset-y-2 rounded-full ${tone(row.emphasis)} ${
                  row.positive ? "" : "chart-bar-negative"
                }`}
                style={{
                  width: `${row.widthPercent / 2}%`,
                  left: row.positive
                    ? "50%"
                    : `${50 - row.widthPercent / 2}%`,
                  animationDelay: `${index * 35}ms`,
                }}
                title={`${row.label} : ${row.formatted}`}
              />
            </div>
            <span className="min-w-28 text-right font-mono text-[11px] tabular-nums text-ink">
              {row.formatted}
            </span>
          </div>
        ))}
      </div>

      <footer className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-3 text-[10px] text-muted">
        <span>
          axe des abscisses : {spec.x.label} · axe des ordonnées : {spec.y.label}
          {spec.y.unit ? ` (${spec.y.unit})` : ""}
        </span>
        <span className="flex flex-wrap gap-3">
          {Array.from(new Set(rows.map((row) => row.emphasis))).map(
            (emphasis) => (
              <span key={emphasis} className="inline-flex items-center gap-1.5">
                <span className={`h-2 w-2 rounded-sm ${tone(emphasis)}`} />
                {emphasisLabel(emphasis)}
              </span>
            ),
          )}
        </span>
      </footer>
    </section>
  );
}
