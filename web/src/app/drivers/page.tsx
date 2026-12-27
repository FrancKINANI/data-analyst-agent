"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { BarChart } from "@/components/bar-chart";
import { LineChart } from "@/components/line-chart";
import { MultiSeriesBarChart } from "@/components/multi-series-bar-chart";
import {
  Button,
  Card,
  Empty,
  ErrorBox,
  Field,
  PageHeading,
  Pill,
  Spinner,
  TruncatedNotice,
  inputClass,
} from "@/components/ui";
import {
  ApiError,
  getCapabilities,
  getDrivers,
  getMetrics,
  getSources,
  type Capability,
  type Dimension,
  type DriversResponse,
  type MetricDefinition,
  type SourceSummary,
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
  objective: "decomposition" | "composition" | "segment_comparison";
};

const QUARTER_ENDS = ["03-31", "06-30", "09-30", "12-31"];
const TOP_OPTIONS = [5, 7, 10, 12, 20, 50];
// Un `stacked_bar` consacre une série à chaque segment (seau « autres »
// compris) et le contrat public borne le multi-séries à 8 séries.
const COMPOSITION_MAX_TOP = 7;

function iso(year: number, month: number, day: number) {
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

function shiftYears(date: string, years: number) {
  return `${Number(date.slice(0, 4)) + years}${date.slice(4)}`;
}

/**
 * Deux trimestres comparables, calculés depuis la couverture déclarée par la
 * source : aucun pack n'est supposé, aucune date Olist n'est codée en dur.
 */
function defaultPeriods(source?: SourceSummary | null): Form | null {
  const start = source?.metadata?.coverage_start;
  const end = source?.metadata?.coverage_end;
  if (!start || !end) return null;

  const endDate = new Date(`${end}T00:00:00Z`);
  let year = endDate.getUTCFullYear();
  let quarter = Math.floor(endDate.getUTCMonth() / 3);

  const endOfQuarter = (y: number, q: number) =>
    `${y}-${QUARTER_ENDS[q]}`;
  if (endOfQuarter(year, quarter) > end) {
    quarter -= 1;
    if (quarter < 0) {
      quarter = 3;
      year -= 1;
    }
  }
  const currentEnd = endOfQuarter(year, quarter);
  const currentStart = iso(year, quarter * 3 + 1, 1);

  let baseStart = shiftYears(currentStart, -1);
  let baseEnd = shiftYears(currentEnd, -1);
  if (baseStart < start) {
    // Couverture plus courte qu'un an : trimestre précédent plutôt qu'une
    // période hors couverture.
    const previous = new Date(`${currentStart}T00:00:00Z`);
    previous.setUTCMonth(previous.getUTCMonth() - 3);
    const previousQuarter = Math.floor(previous.getUTCMonth() / 3);
    baseStart = iso(previous.getUTCFullYear(), previousQuarter * 3 + 1, 1);
    baseEnd = `${previous.getUTCFullYear()}-${QUARTER_ENDS[previousQuarter]}`;
    if (baseStart < start) return null;
  }

  return {
    base_start: baseStart,
    base_end: baseEnd,
    current_start: currentStart,
    current_end: currentEnd,
    dimension: "category",
    top: 12,
    objective: "decomposition",
  };
}

/** Une capacité d'analyse qui accepte un axe est décomposable, par définition. */
function decomposableMeasures(capabilities: Capability[]): string[] {
  const found = new Set<string>();
  for (const capability of capabilities) {
    if (capability.kind !== "analysis") continue;
    const hasAxis = capability.inputs.some((input) =>
      input.startsWith("dimension"),
    );
    if (!hasAxis) continue;
    for (const measure of capability.measures) found.add(measure);
  }
  return Array.from(found);
}

function signed(value: number, unit: string) {
  const sign = value > 0 ? "+" : "";
  return `${sign}${formatNumber(value)} ${unit}`.trim();
}

function share(value?: number | null) {
  if (value === null || value === undefined) return "—";
  return `${value > 0 ? "+" : ""}${formatNumber(value)} %`;
}

export default function DriversPage() {
  const [sources, setSources] = useState<SourceSummary[]>([]);
  const [sourceId, setSourceId] = useState<string | null>(null);
  const [measures, setMeasures] = useState<Record<string, MetricDefinition>>({});
  const [measureId, setMeasureId] = useState<string | null>(null);
  const [supported, setSupported] = useState<string[]>([]);
  const [dimensions, setDimensions] = useState<Dimension[]>([]);
  const [form, setForm] = useState<Form | null>(null);
  const [loading, setLoading] = useState(false);
  const [booting, setBooting] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DriversResponse | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([getSources(), getMetrics(), getCapabilities()])
      .then(([sourcesPayload, metricsPayload, capabilitiesPayload]) => {
        if (cancelled) return;
        const usableSources = sourcesPayload.rows;
        setSources(usableSources);
        setMeasures(metricsPayload.measures);
        setDimensions(
          Object.values(metricsPayload.dimensions).filter(
            (dimension) => dimension.status === "implemented",
          ),
        );
        const decomposable = decomposableMeasures(
          capabilitiesPayload.selectable,
        );
        setSupported(decomposable);
        setMeasureId(decomposable[0] ?? null);

        const preferred =
          usableSources.find((source) => source.available !== false) ??
          usableSources[0] ??
          null;
        setSourceId(preferred?.id ?? null);
        setForm(defaultPeriods(preferred));
      })
      .catch((caught) => {
        if (!cancelled) {
          setError(
            caught instanceof ApiError
              ? caught.message
              : "Registre des sources indisponible.",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setBooting(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const source = useMemo(
    () => sources.find((item) => item.id === sourceId) ?? null,
    [sources, sourceId],
  );

  function chooseSource(nextId: string) {
    const next = sources.find((item) => item.id === nextId) ?? null;
    setSourceId(nextId);
    setResult(null);
    setForm(defaultPeriods(next) ?? form);
  }

  function update<K extends keyof Form>(key: K, value: Form[K]) {
    setForm((current) => (current ? { ...current, [key]: value } : current));
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form) return;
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

  const measure = measureId ? measures[measureId] : null;
  const executable = Boolean(
    measureId && supported.includes(measureId) && source?.available !== false,
  );
  const coverage = source
    ? [
        source.metadata?.coverage_start,
        source.metadata?.coverage_end,
      ].filter(Boolean)
    : [];

  return (
    <div className="space-y-4">
      <PageHeading
        title="Décomposition"
        hint="Variation d'une mesure décomposée par un axe du registre, réconciliée sur le total"
      />

      <Card className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <Field label="Source" hint="Toutes les sources déclarées au registre.">
            <select
              value={sourceId ?? ""}
              onChange={(event) => chooseSource(event.target.value)}
              className={inputClass}
              disabled={sources.length === 0}
            >
              {sources.length === 0 ? <option value="">Aucune source</option> : null}
              {sources.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                  {item.available === false ? " — inaccessible" : ""}
                </option>
              ))}
            </select>
          </Field>
          <Field
            label="Mesure décomposée"
            hint="Seules les mesures avec un parcours de décomposition sont proposées."
          >
            <select
              value={measureId ?? ""}
              onChange={(event) => {
                setMeasureId(event.target.value);
                setResult(null);
              }}
              className={inputClass}
              disabled={supported.length === 0}
            >
              {supported.length === 0 ? (
                <option value="">Aucune mesure décomposable</option>
              ) : null}
              {supported.map((id) => (
                <option key={id} value={id}>
                  {measures[id]?.label ?? id} · v{measures[id]?.version ?? "?"}
                </option>
              ))}
            </select>
          </Field>
        </div>

        {source ? (
          <div className="flex flex-wrap items-center gap-2 border-t border-ink/[0.06] pt-3 text-[11px] text-muted">
            <Pill variant={source.available === false ? "bad" : "ok"}>
              {source.available === false ? "inaccessible" : "disponible"}
            </Pill>
            <span className="font-mono">{source.kind}</span>
            <span>·</span>
            <span>
              {source.entities.length} table{source.entities.length > 1 ? "s" : ""}
            </span>
            {coverage.length === 2 ? (
              <>
                <span>·</span>
                <span>
                  couverture {coverage[0]} → {coverage[1]}
                </span>
              </>
            ) : null}
            {measure ? (
              <>
                <span>·</span>
                <span className="text-ink">
                  {measure.definition}
                </span>
              </>
            ) : null}
          </div>
        ) : null}

        {source?.limitations?.length ? (
          <ul className="space-y-0.5 border-t border-ink/[0.06] pt-2 text-[10.5px] text-muted">
            {source.limitations.map((limit) => (
              <li key={limit}>— {limit}</li>
            ))}
          </ul>
        ) : null}
      </Card>

      {booting ? (
        <Card>
          <Spinner label="Chargement du registre des sources…" />
        </Card>
      ) : !form ? (
        <Card>
          <Empty>
            Cette source ne déclare pas de couverture temporelle : la
            décomposition a besoin de deux périodes comparables. Décrivez la
            période à la main depuis l&apos;assistant.
          </Empty>
        </Card>
      ) : (
        <Card>
          <form onSubmit={submit} className="space-y-4">
            <div className="grid gap-4 md:grid-cols-2">
              <Period
                title="Période de référence"
                start={form.base_start}
                end={form.base_end}
                onChange={(key, value) => update(key, value)}
                startKey="base_start"
                endKey="base_end"
              />
              <Period
                title="Période comparée"
                start={form.current_start}
                end={form.current_end}
                onChange={(key, value) => update(key, value)}
                startKey="current_start"
                endKey="current_end"
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-[1fr_1fr_10rem_auto] sm:items-end">
              <Field
                label="Axe de décomposition"
                hint="Vient du registre sémantique versionné."
              >
                <select
                  value={form.dimension}
                  onChange={(event) => update("dimension", event.target.value)}
                  className={inputClass}
                  disabled={dimensions.length === 0}
                >
                  {dimensions.length === 0 ? (
                    <option value="">Aucun axe disponible</option>
                  ) : null}
                  {dimensions.map((dimension) => (
                    <option key={dimension.id} value={dimension.id}>
                      {dimension.label} (v{dimension.version})
                    </option>
                  ))}
                </select>
              </Field>
              <Field
                label="Vue du graphique"
                hint="Seule la disposition change : les montants restent identiques."
              >
                <select
                  value={form.objective}
                  onChange={(event) => {
                    const objective = event.target.value as Form["objective"];
                    setForm((current) =>
                      current
                        ? {
                            ...current,
                            objective,
                            top:
                              objective === "composition"
                                ? Math.min(current.top, COMPOSITION_MAX_TOP)
                                : current.top,
                          }
                        : current,
                    );
                  }}
                  className={inputClass}
                >
                  <option value="decomposition">Contribution à la variation</option>
                  <option value="segment_comparison">Comparaison par segment</option>
                  <option value="composition">Composition</option>
                </select>
              </Field>
              <Field label="Segments détaillés">
                <select
                  value={form.top}
                  onChange={(event) => update("top", Number(event.target.value))}
                  className={inputClass}
                >
                  {TOP_OPTIONS.filter(
                    (value) =>
                      form.objective !== "composition" ||
                      value <= COMPOSITION_MAX_TOP,
                  ).map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
              </Field>
              <Button type="submit" disabled={loading || !executable}>
                {loading ? "Décomposition…" : "Décomposer"}
              </Button>
            </div>

            {!executable ? (
              <p className="text-[11px] text-warn">
                {source?.available === false
                  ? "La source sélectionnée est déclarée mais inaccessible : aucune décomposition ne peut être lancée."
                  : "Aucun parcours de décomposition n'est exposé pour cette source et cette mesure."}
              </p>
            ) : null}
          </form>
        </Card>
      )}

      {loading ? (
        <Card>
          <Spinner label="Comparaison des périodes et agrégation des segments…" />
        </Card>
      ) : null}

      {error ? <ErrorBox message={error} /> : null}

      {result ? (
        <DriversView
          payload={result}
          measureLabel={measure?.label ?? result.metric}
        />
      ) : null}
    </div>
  );
}

function Period({
  title,
  start,
  end,
  onChange,
  startKey,
  endKey,
}: {
  title: string;
  start: string;
  end: string;
  onChange: (key: keyof Form, value: string) => void;
  startKey: keyof Form;
  endKey: keyof Form;
}) {
  return (
    <div className="grid gap-3 rounded-lg border border-ink/[0.08] p-3">
      <p className="text-[10.5px] font-medium uppercase tracking-wide text-muted">
        {title}
      </p>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Début">
          <input
            type="date"
            required
            value={start}
            onChange={(event) => onChange(startKey, event.target.value)}
            className={inputClass}
          />
        </Field>
        <Field label="Fin (incluse)">
          <input
            type="date"
            required
            value={end}
            onChange={(event) => onChange(endKey, event.target.value)}
            className={inputClass}
          />
        </Field>
      </div>
    </div>
  );
}

function DriversView({
  payload,
  measureLabel,
}: {
  payload: DriversResponse;
  measureLabel: string;
}) {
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
              {measureLabel} · {payload.dimension_label} v
              {payload.dimension_version}
            </p>
            <h2 className="mt-0.5 text-lg font-semibold text-ink">
              {signed(payload.change.absolute, payload.currency)}{" "}
              <span className="text-sm font-normal text-muted">
                (
                {payload.change.relative_percent === null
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
              className="rounded-md border border-ink/10 px-2 py-1 font-mono text-[11px] text-muted hover:text-ink"
            >
              run {payload.run_id.slice(0, 8)}
            </Link>
          </div>
        </div>

        <div className="grid gap-3 border-t border-ink/[0.06] pt-3 text-xs sm:grid-cols-2">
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

        <p className="whitespace-pre-wrap border-t border-ink/[0.06] pt-3 text-sm leading-relaxed text-ink">
          {payload.answer}
        </p>
      </Card>

      {charts.map((chart, index) =>
        chart.type === "line" ? (
          <LineChart key={`${chart.title}-${index}`} spec={chart} />
        ) : chart.type === "grouped_bar" || chart.type === "stacked_bar" ? (
          <MultiSeriesBarChart key={`${chart.title}-${index}`} spec={chart} />
        ) : (
          <BarChart key={`${chart.title}-${index}`} spec={chart} />
        ),
      )}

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
              <tr className="border-b border-ink/10 text-left text-[11px] uppercase tracking-wide text-muted">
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
                  className="border-b border-ink/[0.06]"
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
                        ? "text-ok"
                        : segment.change < 0
                          ? "text-bad"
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
                <tr className="border-t-2 border-ink/10 bg-canvas/40">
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
              className="rounded-lg border border-ink/[0.08] bg-canvas/50 px-3 py-2"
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
              <pre className="mt-2 max-h-64 overflow-auto font-mono text-[11px] leading-relaxed text-muted">
                {trace.sql_generated ?? "Aucun SQL enregistré."}
              </pre>
            </details>
          ))}
        </Card>
      ) : null}
    </div>
  );
}
