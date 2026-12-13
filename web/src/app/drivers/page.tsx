"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { BarChart } from "@/components/bar-chart";
import {
  Button,
  Card,
  Empty,
  ErrorBox,
  Field,
  Pill,
  Spinner,
  TruncatedNotice,
  inputClass,
} from "@/components/ui";
import {
  ApiError,
  getDrivers,
  getMetrics,
  type Dimension,
  type DriversResponse,
} from "@/lib/api";
import { formatNumber } from "@/lib/chart";
import { hasTruncatedTrace } from "@/lib/view";

type Form = {
  base_start: string;
  base_end: string;
  current_start: string;
  current_end: string;
  dimension: string;
  top: number;
};

const INITIAL: Form = {
  base_start: "2017-01-01",
  base_end: "2017-03-31",
  current_start: "2018-01-01",
  current_end: "2018-03-31",
  dimension: "category",
  top: 12,
};

const FALLBACK_DIMENSIONS: Dimension[] = [
  {
    id: "category",
    label: "Catégorie de produit",
    version: 1,
    status: "implemented",
    grain: "produit",
  },
  {
    id: "customer_state",
    label: "État du client",
    version: 1,
    status: "implemented",
    grain: "client",
  },
];

function signed(value: number, unit: string) {
  const sign = value > 0 ? "+" : "";
  return `${sign}${formatNumber(value)} ${unit}`;
}

function share(value?: number | null) {
  if (value === null || value === undefined) return "—";
  return `${value > 0 ? "+" : ""}${formatNumber(value)} %`;
}

export default function DriversPage() {
  const [form, setForm] = useState<Form>(INITIAL);
  const [dimensions, setDimensions] = useState<Dimension[]>(FALLBACK_DIMENSIONS);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DriversResponse | null>(null);

  useEffect(() => {
    let cancelled = false;
    getMetrics()
      .then((payload) => {
        if (cancelled) return;
        const usable = Object.values(payload.dimensions).filter(
          (dimension) => dimension.status === "implemented",
        );
        if (usable.length > 0) setDimensions(usable);
      })
      .catch(() => {
        // Registre indisponible : les deux dimensions connues restent proposées,
        // et une dimension invalide sera refusée par le serveur.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  function update<K extends keyof Form>(key: K, value: Form[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      setResult(await getDrivers(form));
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Erreur inattendue.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-5">
      <Card>
        <form onSubmit={submit} className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <div className="grid gap-3 rounded-lg border border-edge p-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-muted">
                Période de référence
              </p>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Début">
                  <input
                    type="date"
                    required
                    value={form.base_start}
                    onChange={(event) => update("base_start", event.target.value)}
                    className={inputClass}
                  />
                </Field>
                <Field label="Fin (incluse)">
                  <input
                    type="date"
                    required
                    value={form.base_end}
                    onChange={(event) => update("base_end", event.target.value)}
                    className={inputClass}
                  />
                </Field>
              </div>
            </div>

            <div className="grid gap-3 rounded-lg border border-edge p-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-muted">
                Période comparée
              </p>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Début">
                  <input
                    type="date"
                    required
                    value={form.current_start}
                    onChange={(event) =>
                      update("current_start", event.target.value)
                    }
                    className={inputClass}
                  />
                </Field>
                <Field label="Fin (incluse)">
                  <input
                    type="date"
                    required
                    value={form.current_end}
                    onChange={(event) => update("current_end", event.target.value)}
                    className={inputClass}
                  />
                </Field>
              </div>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-[1fr_10rem_auto] sm:items-end">
            <Field
              label="Axe de décomposition"
              hint="Vient du registre sémantique versionné."
            >
              <select
                value={form.dimension}
                onChange={(event) => update("dimension", event.target.value)}
                className={inputClass}
              >
                {dimensions.map((dimension) => (
                  <option key={dimension.id} value={dimension.id}>
                    {dimension.label} ({dimension.id} v{dimension.version})
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Segments détaillés">
              <select
                value={form.top}
                onChange={(event) => update("top", Number(event.target.value))}
                className={inputClass}
              >
                {[5, 10, 12, 20, 50].map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </Field>
            <Button type="submit" disabled={loading}>
              {loading ? "Décomposition…" : "Décomposer"}
            </Button>
          </div>
        </form>
      </Card>

      {loading ? (
        <Card>
          <Spinner label="Comparaison des périodes et agrégation des segments…" />
        </Card>
      ) : null}

      {error ? <ErrorBox message={error} /> : null}

      {result ? <DriversView payload={result} /> : null}
    </div>
  );
}

function DriversView({ payload }: { payload: DriversResponse }) {
  const charts = payload.charts?.length
    ? payload.charts
    : payload.visualization
      ? [payload.visualization]
      : [];
  const others = payload.others;

  return (
    <div className="space-y-4">
      <Card className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-[11px] uppercase tracking-[0.16em] text-muted">
              {payload.dimension_label} · v{payload.dimension_version}
            </p>
            <h2 className="mt-0.5 text-lg font-semibold text-ink">
              {signed(payload.change.absolute, payload.currency)}{" "}
              <span className="text-sm font-normal text-muted">
                ({payload.change.relative_percent === null
                  ? "variation relative non calculable"
                  : `${payload.change.relative_percent > 0 ? "+" : ""}${formatNumber(payload.change.relative_percent)} %`}
                )
              </span>
            </h2>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {payload.reconciled ? (
              <Pill variant="ok">Réconcilié au centime</Pill>
            ) : (
              <Pill variant="bad">Écart de réconciliation</Pill>
            )}
            <Link
              href={`/monitoring?run=${encodeURIComponent(payload.run_id)}`}
              className="rounded-md border border-edge px-2 py-1 font-mono text-[11px] text-muted hover:text-ink"
            >
              run {payload.run_id.slice(0, 8)}
            </Link>
          </div>
        </div>

        <div className="grid gap-3 border-t border-edge pt-3 text-xs sm:grid-cols-2">
          <p className="text-muted">
            Référence :{" "}
            <span className="font-mono text-ink">
              {formatNumber(payload.base.comparable_revenue ?? 0)}{" "}
              {payload.currency}
            </span>{" "}
            ({payload.base.start} → {payload.base.end})
          </p>
          <p className="text-muted">
            Comparée :{" "}
            <span className="font-mono text-ink">
              {formatNumber(payload.current.comparable_revenue ?? 0)}{" "}
              {payload.currency}
            </span>{" "}
            ({payload.current.start} → {payload.current.end})
          </p>
        </div>

        <p className="whitespace-pre-wrap border-t border-edge pt-3 text-sm leading-relaxed text-ink">
          {payload.answer}
        </p>
      </Card>

      {charts.map((chart, index) => (
        <BarChart key={`${chart.title}-${index}`} spec={chart} />
      ))}

      {hasTruncatedTrace(payload.traces) ? <TruncatedNotice /> : null}

      {payload.segments.length === 0 && !others ? (
        <Empty>
          Aucun segment pour ces périodes : l&apos;écran n&apos;affiche pas de
          tableau vide.
        </Empty>
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full min-w-[42rem] border-collapse text-sm">
            <caption className="pb-3 text-left text-xs text-muted">
              Contributions triées par amplitude. Le seau inconnu fait partie du
              total et n&apos;est jamais masqué.
            </caption>
            <thead>
              <tr className="border-b border-edge text-left text-[11px] uppercase tracking-wide text-muted">
                <th className="py-2 pr-3 font-medium">Segment</th>
                <th className="py-2 pr-3 text-right font-medium">Référence</th>
                <th className="py-2 pr-3 text-right font-medium">Comparée</th>
                <th className="py-2 pr-3 text-right font-medium">Variation</th>
                <th className="py-2 text-right font-medium">Part</th>
              </tr>
            </thead>
            <tbody>
              {payload.segments.map((segment) => (
                <tr
                  key={segment.key ?? segment.label}
                  className="border-b border-edge/60"
                >
                  <td className="py-2 pr-3 text-ink">
                    {segment.label}
                    {segment.unknown ? (
                      <span className="ml-2">
                        <Pill variant="warn">inconnu</Pill>
                      </span>
                    ) : null}
                  </td>
                  <td className="py-2 pr-3 text-right font-mono text-xs text-muted">
                    {formatNumber(segment.base)}
                  </td>
                  <td className="py-2 pr-3 text-right font-mono text-xs text-muted">
                    {formatNumber(segment.current)}
                  </td>
                  <td
                    className={`py-2 pr-3 text-right font-mono text-xs ${
                      segment.change > 0
                        ? "text-emerald-300"
                        : segment.change < 0
                          ? "text-rose-300"
                          : "text-muted"
                    }`}
                  >
                    {signed(segment.change, "")}
                  </td>
                  <td className="py-2 text-right font-mono text-xs text-muted">
                    {share(segment.change_share)}
                  </td>
                </tr>
              ))}
              {others ? (
                <tr className="border-t-2 border-edge bg-canvas/40">
                  <td className="py-2 pr-3 text-muted">
                    {others.label}
                    {others.unknown ? (
                      <span className="ml-2">
                        <Pill variant="warn">inconnu</Pill>
                      </span>
                    ) : null}
                  </td>
                  <td className="py-2 pr-3 text-right font-mono text-xs text-muted">
                    {formatNumber(others.base)}
                  </td>
                  <td className="py-2 pr-3 text-right font-mono text-xs text-muted">
                    {formatNumber(others.current)}
                  </td>
                  <td className="py-2 pr-3 text-right font-mono text-xs text-muted">
                    {signed(others.change, "")}
                  </td>
                  <td className="py-2 text-right font-mono text-xs text-muted">
                    —
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </Card>
      )}

      {payload.warnings.length > 0 ? (
        <Card>
          <h2 className="text-xs font-semibold uppercase tracking-wide text-muted">
            Avertissements
          </h2>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-ink">
            {payload.warnings.map((warning, index) => (
              <li key={`${warning}-${index}`}>{warning}</li>
            ))}
          </ul>
        </Card>
      ) : null}

      {payload.traces.length > 0 ? (
        <Card className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-muted">
            SQL exécuté ({payload.traces.length} requêtes)
          </h2>
          {payload.traces.map((trace, index) => (
            <details
              key={`${trace.tool ?? "trace"}-${index}`}
              className="rounded-lg border border-edge bg-canvas/50 px-3 py-2"
            >
              <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-mono text-ink">
                  {trace.tool ?? "requête"}
                </span>
                <span className="font-mono text-[11px] text-muted">
                  {[
                    typeof trace.row_count === "number"
                      ? `${trace.row_count} lignes`
                      : null,
                    typeof trace.execution_time_ms === "number"
                      ? `${Math.round(trace.execution_time_ms)} ms`
                      : null,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </summary>
              <pre className="mt-2 max-h-64 overflow-auto font-mono text-[11px] leading-relaxed text-slate-300">
                {trace.sql_generated ?? "Aucun SQL enregistré."}
              </pre>
            </details>
          ))}
        </Card>
      ) : null}
    </div>
  );
}
