"use client";

import { useEffect, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart as RechartsLineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { ChartSpec } from "@/lib/api";
import { chartRows, formatNumber, formatValue, type ChartRow } from "@/lib/chart";

type TickProps = {
  x?: number | string;
  y?: number | string;
  payload?: { value?: unknown };
};

function TemporalTick({ x = 0, y = 0, payload }: TickProps) {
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

function LineTooltip({
  active,
  payload,
  unit,
}: {
  active?: boolean;
  payload?: { payload?: ChartRow }[];
  unit?: string | null;
}) {
  const row = active ? payload?.[0]?.payload : undefined;
  if (!row) return null;
  return (
    <div className="rounded-lg border border-edge bg-surface px-3 py-2 text-[11px] shadow-[var(--shadow-pop)]">
      <p className="font-semibold text-ink">{row.label}</p>
      <p className="mt-0.5 font-mono tabular-nums text-ink">
        {formatValue(row.value, unit)}
      </p>
    </div>
  );
}

/**
 * Renderer Recharts du type public `line` (ADR-019, incrément 4).
 *
 * Le composant reçoit une spécification déjà validée par le serveur : chaque
 * point fourni est relié au suivant par un segment linéaire. Aucune courbe
 * lissée, aucune aire, aucune interpolation et aucun point implicite : un
 * point absent du spec n'existe pas dans le DOM.
 */
export function LineChartRecharts({ spec }: { spec: ChartSpec }) {
  const rows = chartRows(spec);
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReducedMotion(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  const height = 260;

  return (
    <div className="mt-5" style={{ height }}>
      <ResponsiveContainer
        width="100%"
        height="100%"
        initialDimension={{ width: 560, height }}
      >
        <RechartsLineChart
          data={rows}
          margin={{ top: 12, right: 20, bottom: 8, left: 4 }}
          accessibilityLayer
          aria-label={`${spec.title} — ${spec.y.label}${spec.y.unit ? ` (${spec.y.unit})` : ""}`}
          desc="Graphique en courbe. Utiliser les flèches pour parcourir les valeurs."
        >
          <CartesianGrid
            vertical={false}
            stroke="var(--edge)"
            strokeDasharray="3 3"
          />
          <XAxis
            dataKey="label"
            type="category"
            interval="preserveStartEnd"
            minTickGap={12}
            tick={<TemporalTick />}
            tickMargin={6}
            axisLine={{ stroke: "var(--edge)" }}
            tickLine={false}
            padding={{ left: 12, right: 12 }}
          />
          <YAxis
            type="number"
            domain={["auto", "auto"]}
            width={68}
            tick={{ fill: "var(--muted)", fontSize: 11 }}
            tickFormatter={(value) => formatNumber(Number(value))}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            content={<LineTooltip unit={spec.y.unit} />}
            cursor={{ stroke: "var(--edge)" }}
          />
          <Line
            type="linear"
            dataKey="value"
            name={spec.series[0]?.name ?? "valeur"}
            stroke="var(--accent)"
            strokeWidth={2}
            fill="none"
            dot={{
              r: 3,
              fill: "var(--accent)",
              stroke: "var(--surface)",
              strokeWidth: 1,
            }}
            activeDot={{ r: 5 }}
            connectNulls={false}
            isAnimationActive={!reducedMotion}
            animationDuration={550}
            animationEasing="ease-out"
          />
        </RechartsLineChart>
      </ResponsiveContainer>
    </div>
  );
}
