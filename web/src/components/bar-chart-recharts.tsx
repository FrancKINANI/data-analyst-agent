"use client";

import { useEffect, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import {
  Bar,
  BarChart as RechartsBarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Rectangle,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type BarShapeProps,
} from "recharts";

import type { ChartSpec } from "@/lib/api";
import {
  chartRows,
  emphasisLabel,
  fillFor,
  formatValue,
  type BarRow,
} from "@/lib/chart";

type TickProps = {
  x?: number | string;
  y?: number | string;
  payload?: { value?: unknown };
};

function CategoryTick({ x = 0, y = 0, payload }: TickProps) {
  const label = String(payload?.value ?? "");
  const short = label.length > 18 ? `${label.slice(0, 17)}…` : label;
  return (
    <g transform={`translate(${Number(x)},${Number(y)})`}>
      <text
        x={-10}
        y={4}
        textAnchor="end"
        fill="var(--muted)"
        fontSize={11}
      >
        {short}
      </text>
      {short !== label ? <title>{label}</title> : null}
    </g>
  );
}

type ValueLabelProps = {
  x?: number | string;
  y?: number | string;
  width?: number | string;
  height?: number | string;
  index?: number;
  rows?: BarRow[];
};

/**
 * Une valeur nulle ne doit pas produire de barre de longueur positive :
 * Recharts fournit `x` au niveau de zéro et une largeur nulle. On dessine un
 * point au niveau de zéro pour les valeurs nulles, un rectangle sinon.
 */
function BarMark({
  x = 0,
  y = 0,
  width = 0,
  height = 0,
  fill,
  radius = 4,
  payload,
}: BarShapeProps) {
  const px = Number(x);
  const py = Number(y);
  const pw = Number(width);
  const ph = Number(height);
  const barRow = payload as BarRow | undefined;
  if (barRow?.value === 0) {
    return <circle cx={px} cy={py + ph / 2} r={3} fill={fill} />;
  }
  return (
    <Rectangle x={px} y={py} width={pw} height={ph} radius={radius} fill={fill} />
  );
}

/**
 * Étiquette de valeur rendue sur une seule ligne. Les valeurs strictement
 * positives sont placées à droite de la barre ; les valeurs nulles et
 * négatives restent à droite de l'axe zéro, côté libre de la ligne, pour ne
 * jamais chevaucher les libellés de catégorie sur une fenêtre étroite.
 */
function ValueLabel({
  x = 0,
  y = 0,
  width = 0,
  height = 0,
  index,
  rows = [],
}: ValueLabelProps) {
  const row = typeof index === "number" ? rows[index] : undefined;
  if (!row) return null;
  const zeroX = Number(x);
  const barWidth = Number(width);
  const centerY = Number(y) + Number(height) / 2;
  return (
    <text
      x={row.value > 0 ? zeroX + barWidth + 6 : zeroX + 6}
      y={centerY}
      textAnchor="start"
      dominantBaseline="central"
      fill="var(--ink)"
      fontSize={11}
    >
      {row.formatted}
    </text>
  );
}

function ChartTooltip({
  active,
  payload,
  unit,
}: {
  active?: boolean;
  payload?: { payload?: BarRow }[];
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
      <p className="mt-0.5 text-muted">
        {emphasisLabel(row.emphasis ?? "neutral")}
      </p>
    </div>
  );
}

/**
 * Renderer Recharts du type public `bar` (ADR-019, incrément 3).
 *
 * Le composant reçoit une spécification déjà validée par le serveur et ne
 * recalcule aucune valeur : il traduit les lignes en barres horizontales
 * divergentes autour de zéro, avec la même emphase que le contrat public.
 */
export function BarChartRecharts({ spec }: { spec: ChartSpec }) {
  const rows = chartRows(spec);
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReducedMotion(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  const max = Math.max(...rows.map((row) => Math.abs(row.value)), 0);
  const bound = max === 0 ? 1 : max;
  const height = Math.max(rows.length * 36 + 24, 120);

  // Recharts v3 applique la direction verticale à l'envers au clavier : dans
  // un graphique `layout="vertical"`, ArrowLeft avance et ArrowRight recule.
  // On remappe les flèches pour garder Droite/Bas = suivant, Gauche/Haut =
  // précédent, sans désactiver la couche d'accessibilité native.
  function remapKeyboard(event: ReactKeyboardEvent<HTMLDivElement>) {
    const target = event.target;
    if (
      !(target instanceof SVGElement) ||
      !target.classList.contains("recharts-surface")
    ) {
      return;
    }
    if ((event.nativeEvent as KeyboardEvent & { __chartRemapped?: boolean }).__chartRemapped) {
      return;
    }
    const mapped =
      event.key === "ArrowRight" || event.key === "ArrowDown"
        ? "ArrowLeft"
        : event.key === "ArrowLeft" || event.key === "ArrowUp"
          ? "ArrowRight"
          : null;
    if (mapped === null) return;
    event.preventDefault();
    event.stopPropagation();
    const synthetic = new KeyboardEvent("keydown", {
      key: mapped,
      bubbles: true,
      cancelable: true,
    });
    Object.defineProperty(synthetic, "__chartRemapped", { value: true });
    target.dispatchEvent(synthetic);
  }

  return (
    <div className="mt-5" style={{ height }} onKeyDownCapture={remapKeyboard}>
      <ResponsiveContainer
        width="100%"
        height="100%"
        initialDimension={{ width: 560, height }}
      >
        <RechartsBarChart
          data={rows}
          layout="vertical"
          margin={{ top: 8, right: 96, bottom: 8, left: 8 }}
          accessibilityLayer
          aria-label={`${spec.title} — ${spec.y.label}${spec.y.unit ? ` (${spec.y.unit})` : ""}`}
          desc="Graphique en barres horizontales. Utiliser les flèches pour parcourir les valeurs."
        >
          <CartesianGrid
            horizontal={false}
            stroke="var(--edge)"
            strokeDasharray="3 3"
          />
          <XAxis
            type="number"
            domain={[-bound, bound]}
            tick={false}
            axisLine={false}
            tickLine={false}
            height={4}
          />
          <YAxis
            type="category"
            dataKey="label"
            width={110}
            interval={0}
            tick={<CategoryTick />}
            axisLine={false}
            tickLine={false}
          />
          <ReferenceLine x={0} stroke="var(--edge)" strokeWidth={1.5} />
          <Tooltip
            content={<ChartTooltip unit={spec.y.unit} />}
            cursor={{ fill: "color-mix(in srgb, var(--ink) 5%, transparent)" }}
          />
          <Bar
            dataKey="value"
            name={spec.series[0]?.name ?? "valeur"}
            barSize={14}
            radius={4}
            shape={BarMark}
            isAnimationActive={!reducedMotion}
            animationDuration={550}
            animationEasing="ease-out"
            background={{ fill: "color-mix(in srgb, var(--ink) 5%, transparent)" }}
          >
            {rows.map((row, index) => (
              <Cell
                key={`${row.label}-${index}`}
                fill={fillFor(row.emphasis ?? "neutral")}
              />
            ))}
            <LabelList dataKey="value" content={<ValueLabel rows={rows} />} />
          </Bar>
        </RechartsBarChart>
      </ResponsiveContainer>
    </div>
  );
}
