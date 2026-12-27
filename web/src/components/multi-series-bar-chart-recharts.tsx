"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart as RechartsBarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { ChartSpec } from "@/lib/api";
import {
  formatNumber,
  formatValue,
  multiSeriesData,
  seriesColor,
  seriesDashArray,
} from "@/lib/chart";

type TickProps = {
  x?: number | string;
  y?: number | string;
  payload?: { value?: unknown };
};

function CategoryTick({ x = 0, y = 0, payload }: TickProps) {
  const label = String(payload?.value ?? "");
  const short = label.length > 14 ? `${label.slice(0, 13)}…` : label;
  return (
    <g transform={`translate(${Number(x)},${Number(y)})`}>
      <text
        x={0}
        y={12}
        textAnchor="middle"
        fill="var(--muted)"
        fontSize={11}
      >
        {short}
      </text>
      {short !== label ? <title>{label}</title> : null}
    </g>
  );
}

type TooltipEntry = {
  dataKey?: string | number;
  name?: string | number;
  value?: number | string;
  color?: string;
  payload?: Record<string, string | number>;
};

function MultiBarTooltip({
  active,
  payload,
  unit,
  series,
}: {
  active?: boolean;
  payload?: TooltipEntry[];
  unit?: string | null;
  series: ReturnType<typeof multiSeriesData>["series"];
}) {
  const row = active ? payload?.[0]?.payload : undefined;
  if (!row) return null;
  const label = String(row.label ?? "");
  return (
    <div className="rounded-lg border border-edge bg-surface px-3 py-2 text-[11px] shadow-[var(--shadow-pop)]">
      <p className="font-semibold text-ink">{label}</p>
      <ul className="mt-1 space-y-0.5">
        {series.map((serie) => {
          const value = Number(row[serie.key]);
          return (
            <li key={serie.key} className="flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="inline-block h-0.5 w-3"
                style={{
                  backgroundColor: seriesColor(serie.index),
                  opacity: 0.85,
                }}
              />
              <span className="text-muted">{serie.name}</span>
              <span className="ml-auto font-mono tabular-nums text-ink">
                {formatValue(value, unit)}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/**
 * Renderer Recharts des types publics `grouped_bar` et `stacked_bar`
 * (ADR-019, incrément 5).
 *
 * Le composant reçoit une spécification déjà validée par le serveur et ne
 * recalcule aucune valeur : il dispose simplement les séries reçues en barres
 * verticales groupées ou empilées. La différenciation des séries combine une
 * couleur de thème et un motif de contour, jamais la seule couleur.
 */
export function MultiSeriesBarChartRecharts({ spec }: { spec: ChartSpec }) {
  const { series, rows } = multiSeriesData(spec);
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReducedMotion(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  const data = rows.map((row) => {
    const entry: Record<string, string | number> = { label: row.label };
    series.forEach((serie, index) => {
      entry[serie.key] = row.values[index];
    });
    return entry;
  });

  const stacked = spec.type === "stacked_bar";
  const height = 280;

  return (
    <div className="mt-5" style={{ height }}>
      <ResponsiveContainer
        width="100%"
        height="100%"
        initialDimension={{ width: 560, height }}
      >
        <RechartsBarChart
          data={data}
          margin={{ top: 12, right: 16, bottom: 8, left: 4 }}
          accessibilityLayer
          aria-label={`${spec.title} — ${spec.y.label}${spec.y.unit ? ` (${spec.y.unit})` : ""}`}
          desc={
            stacked
              ? "Graphique en barres empilées. Utiliser les flèches pour parcourir les valeurs."
              : "Graphique en barres groupées. Utiliser les flèches pour parcourir les valeurs."
          }
        >
          <CartesianGrid
            vertical={false}
            stroke="var(--edge)"
            strokeDasharray="3 3"
          />
          <XAxis
            dataKey="label"
            type="category"
            // Tous les ticks sur grand écran ; sur fenêtre étroite, Recharts
            // espace les libellés pour éviter leur chevauchement. Le tableau
            // alternatif garde toutes les catégories.
            interval="preserveStartEnd"
            minTickGap={20}
            tick={<CategoryTick />}
            tickMargin={6}
            axisLine={{ stroke: "var(--edge)" }}
            tickLine={false}
          />
          <YAxis
            type="number"
            domain={stacked ? [0, "auto"] : ["auto", "auto"]}
            width={68}
            tick={{ fill: "var(--muted)", fontSize: 11 }}
            tickFormatter={(value) => formatNumber(Number(value))}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            content={
              <MultiBarTooltip unit={spec.y.unit} series={series} />
            }
            cursor={{ fill: "color-mix(in srgb, var(--ink) 5%, transparent)" }}
          />
          {series.map((serie) => (
            <Bar
              key={serie.key}
              dataKey={serie.key}
              name={serie.name}
              fill={seriesColor(serie.index)}
              stroke={seriesColor(serie.index)}
              strokeWidth={1.5}
              strokeDasharray={seriesDashArray(serie.index)}
              stackId={stacked ? "stack" : undefined}
              radius={stacked ? 0 : 3}
              barSize={stacked ? 28 : undefined}
              isAnimationActive={!reducedMotion}
              animationDuration={550}
              animationEasing="ease-out"
            />
          ))}
        </RechartsBarChart>
      </ResponsiveContainer>
    </div>
  );
}
