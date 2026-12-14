"use client";

import { useCallback, useEffect, useState } from "react";

import {
  Button,
  Card,
  Empty,
  ErrorBox,
  PageHeading,
  Pill,
  Spinner,
} from "@/components/ui";
import {
  ApiError,
  getRun,
  getRunResult,
  getRuns,
  getSources,
  getSpans,
  getStats,
  type RunDetail,
  type RunSummary,
  type SourceSummary,
  type Span,
  type Stats,
} from "@/lib/api";
import { relativeTime } from "@/lib/view";

type StatusTone = "ok" | "warn" | "bad" | "neutral";

function statusTone(status?: string): StatusTone {
  switch (status) {
    case "done":
      return "ok";
    case "needs_input":
    case "running":
      return "warn";
    case "failed":
      return "bad";
    default:
      return "neutral";
  }
}

function dot(status?: string) {
  const tones: Record<StatusTone, string> = {
    ok: "bg-ok",
    warn: "bg-warn",
    bad: "bg-bad",
    neutral: "bg-muted",
  };
  return tones[statusTone(status)];
}

function FilterChip({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`rounded-full border px-2 py-0.5 text-[10px] transition-colors ${
        active
          ? "border-ink/20 bg-ink/[0.07] text-ink"
          : "border-ink/10 text-muted hover:text-ink"
      }`}
    >
      {children}
    </button>
  );
}

function collectTraces(value: unknown, acc: Record<string, unknown>[] = []) {
  if (Array.isArray(value)) {
    for (const item of value) {
      if (
        item &&
        typeof item === "object" &&
        "tool" in item &&
        ("sql_generated" in item || "execution_time_ms" in item)
      ) {
        acc.push(item as Record<string, unknown>);
      } else {
        collectTraces(item, acc);
      }
    }
  } else if (value && typeof value === "object") {
    for (const item of Object.values(value)) collectTraces(item, acc);
  }
  return acc;
}

export default function MonitoringPage() {
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [spans, setSpans] = useState<Span[]>([]);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [sources, setSources] = useState<SourceSummary[]>([]);
  const [statusFilter, setStatusFilter] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const select = useCallback(async (runId: string) => {
    setSelected(runId);
    setDetail(null);
    setResult(null);
    setError(null);
    try {
      const [run, resultPayload, spanPayload] = await Promise.all([
        getRun(runId),
        getRunResult(runId),
        getSpans(),
      ]);
      setDetail(run);
      setResult(resultPayload.data);
      setSpans(spanPayload.spans);
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Erreur inattendue.",
      );
    }
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [runsPayload, statsPayload, sourcesPayload] = await Promise.all([
        getRuns(),
        getStats(),
        getSources(),
      ]);
      setRuns(runsPayload.runs);
      setStats(statsPayload);
      setSources(sourcesPayload.rows);

      const fromUrl =
        typeof window !== "undefined"
          ? new URLSearchParams(window.location.search).get("run")
          : null;
      const target =
        fromUrl ?? runsPayload.runs[0]?.run_id ?? null;
      if (target) {
        await select(target);
      } else {
        setSelected(null);
        setDetail(null);
        setResult(null);
        setSpans([]);
      }
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Erreur inattendue.",
      );
    } finally {
      setLoading(false);
    }
  }, [select]);

  useEffect(() => {
    // Différé d'un tick : le chargement des runs est un effet de bord externe,
    // pas un état dérivé calculé pendant le rendu.
    const timer = setTimeout(() => void refresh(), 0);
    return () => clearTimeout(timer);
  }, [refresh]);

  const runSpans = spans
    .filter((span) => span.run_id === selected)
    .slice()
    .sort((a, b) => (a.started_at ?? "").localeCompare(b.started_at ?? ""));
  const runSpan = runSpans.find((span) => span.name === "run");
  const traces = collectTraces(result);
  const statuses = Array.from(new Set(runs.map((run) => run.status)));
  const visibleRuns = statusFilter
    ? runs.filter((run) => run.status === statusFilter)
    : runs;

  return (
    <div className="space-y-4">
      <PageHeading
        title="Monitoring"
        hint="Toutes les sources · runs, étapes, spans et SQL réellement exécuté"
      />

      <Card className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-[10.5px] font-medium uppercase tracking-wide text-muted">
            Sources du registre
          </h2>
          <span className="text-[10.5px] text-muted">
            {sources.length} déclarée{sources.length > 1 ? "s" : ""}
          </span>
        </div>
        {sources.length === 0 ? (
          <p className="text-xs text-muted">
            Aucune source enregistrée : aucun run ne peut exister.
          </p>
        ) : (
          <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {sources.map((source) => (
              <li
                key={source.id}
                className="rounded-lg border border-ink/[0.08] bg-canvas/40 px-3 py-2"
              >
                <div className="flex items-start gap-2">
                  <span
                    className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${source.available === false ? "bg-bad" : "bg-ok"}`}
                  />
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium text-ink">
                      {source.label}
                    </p>
                    <p className="mt-0.5 font-mono text-[10px] text-muted">
                      {source.id} · {source.kind} · {source.entities.length} tables
                    </p>
                    <p className="mt-0.5 text-[10px] text-muted">
                      {source.metadata?.coverage_start &&
                      source.metadata?.coverage_end
                        ? `couverture ${source.metadata.coverage_start} → ${source.metadata.coverage_end}`
                        : "couverture non déclarée"}
                    </p>
                    {source.measures.length > 0 ? (
                      <p className="mt-1 flex flex-wrap gap-1">
                        {source.measures.slice(0, 4).map((measure) => (
                          <span
                            key={measure}
                            className="rounded border border-ink/10 px-1 font-mono text-[9.5px] text-muted"
                          >
                            {measure}
                          </span>
                        ))}
                      </p>
                    ) : null}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {stats ? (
            <>
              <Pill variant="accent">{stats.runs} runs</Pill>
              {Object.entries(stats.by_status).map(([status, count]) => (
                <Pill key={status} variant={statusTone(status)}>
                  {status} · {count}
                </Pill>
              ))}
              <Pill>
                médiane{" "}
                {stats.durations_ms.median === null
                  ? "—"
                  : `${stats.durations_ms.median} ms`}
              </Pill>
              <Pill>
                max{" "}
                {stats.durations_ms.max === null
                  ? "—"
                  : `${stats.durations_ms.max} ms`}
              </Pill>
            </>
          ) : null}
        </div>
        <Button variant="ghost" onClick={() => void refresh()} disabled={loading}>
          Rafraîchir
        </Button>
      </div>

      {error ? <ErrorBox message={error} /> : null}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
        <Card className="max-h-[70vh] overflow-auto p-0">
          <div className="sticky top-0 border-b border-ink/[0.08] bg-surface px-3 py-2.5">
            <h2 className="text-[10.5px] font-semibold uppercase tracking-wide text-muted">
              Runs récents
            </h2>
            {statuses.length > 0 ? (
              <div className="mt-2 flex flex-wrap gap-1">
                <FilterChip
                  active={statusFilter === null}
                  onClick={() => setStatusFilter(null)}
                >
                  tous · {runs.length}
                </FilterChip>
                {statuses.map((status) => (
                  <FilterChip
                    key={status}
                    active={statusFilter === status}
                    onClick={() => setStatusFilter(status)}
                  >
                    {status} · {runs.filter((run) => run.status === status).length}
                  </FilterChip>
                ))}
              </div>
            ) : null}
          </div>
          {loading && runs.length === 0 ? (
            <div className="p-4">
              <Spinner label="Chargement des runs…" />
            </div>
          ) : visibleRuns.length === 0 ? (
            <div className="p-4">
              <Empty>
                Aucun run {statusFilter ? `au statut « ${statusFilter} »` : "enregistré"}.
                Posez une question ou lancez une décomposition : elle apparaîtra
                ici.
              </Empty>
            </div>
          ) : (
            <ul>
              {visibleRuns.map((run) => (
                <li key={run.run_id}>
                  <button
                    type="button"
                    onClick={() => void select(run.run_id)}
                    className={`flex w-full flex-col gap-1 border-b border-edge/60 px-4 py-3 text-left transition-colors hover:bg-ink/5 ${
                      selected === run.run_id ? "bg-accent/10" : ""
                    }`}
                  >
                    <span className="flex items-center gap-2 text-xs">
                      <span
                        className={`h-2 w-2 rounded-full ${dot(run.status)}`}
                      />
                      <span className="font-medium text-ink">{run.status}</span>
                      <span className="ml-auto font-mono text-[10px] text-muted">
                        <time
                          dateTime={run.updated_at?.replace(" ", "T") ?? undefined}
                          title={run.updated_at ?? undefined}
                        >
                          {relativeTime(run.updated_at)}
                        </time>
                      </span>
                    </span>
                    <span className="truncate text-xs text-muted">
                      {run.question ?? "(question non conservée)"}
                    </span>
                    <span className="font-mono text-[10px] text-muted">
                      {run.run_id.slice(0, 8)}
                      {run.capability ? ` · ${run.capability}` : ""} · étape{" "}
                      {run.step_index ?? 0}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="space-y-4">
          {!selected ? (
            <Empty>Sélectionnez un run pour voir sa chronologie.</Empty>
          ) : !detail ? (
            <Card>
              <Spinner label="Chargement du run…" />
            </Card>
          ) : (
            <>
              <Card className="space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="text-[11px] uppercase tracking-[0.16em] text-muted">
                      Run {detail.run_id}
                    </p>
                    <h2 className="mt-1 text-sm text-ink">
                      {detail.question ?? "(question non conservée)"}
                    </h2>
                  </div>
                  <div className="flex items-center gap-2">
                    <Pill variant={statusTone(detail.status)}>
                      {detail.status}
                    </Pill>
                    {runSpan?.duration_ms !== undefined &&
                    runSpan?.duration_ms !== null ? (
                      <Pill>{Math.round(runSpan.duration_ms)} ms</Pill>
                    ) : null}
                  </div>
                </div>

                {detail.error ? (
                  <p className="rounded-lg border border-bad/40 bg-bad/10 p-3 text-xs text-bad">
                    {detail.error}
                  </p>
                ) : null}
                {detail.pending_question ? (
                  <p className="rounded-lg border border-warn/40 bg-warn/10 p-3 text-xs text-warn">
                    En attente : {detail.pending_question}
                  </p>
                ) : null}

                <div className="flex flex-wrap gap-2 text-[11px] text-muted">
                  <span>{detail.attempts ? "tentatives par étape :" : ""}</span>
                  {Object.entries(detail.attempts ?? {}).map(([step, count]) => (
                    <span
                      key={step}
                      className="rounded border border-edge px-1.5 py-0.5 font-mono"
                    >
                      {step} × {count}
                    </span>
                  ))}
                </div>
              </Card>

              <Card>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">
                  Chronologie
                </h3>
                <ol className="mt-3 space-y-2">
                  {runSpans.map((span) => (
                    <li
                      key={span.span_id ?? `${span.name}-${span.started_at}`}
                      className="rounded-lg border border-edge bg-canvas/40 px-3 py-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="flex items-center gap-2 text-xs">
                          <span
                            className={`h-2 w-2 rounded-full ${dot(span.status)}`}
                          />
                          <span className="font-mono text-ink">{span.name}</span>
                        </span>
                        <span className="font-mono text-[11px] text-muted">
                          {span.duration_ms !== null &&
                          span.duration_ms !== undefined
                            ? `${Math.round(span.duration_ms)} ms`
                            : "durée non mesurée"}
                        </span>
                      </div>
                      {span.attributes &&
                      Object.keys(span.attributes).length > 0 ? (
                        <details className="mt-1">
                          <summary className="cursor-pointer text-[11px] text-muted">
                            attributs
                          </summary>
                          <pre className="mt-1 overflow-auto font-mono text-[10px] text-muted">
                            {JSON.stringify(span.attributes, null, 2)}
                          </pre>
                        </details>
                      ) : null}
                    </li>
                  ))}
                  {runSpans.length === 0 ? (
                    <li className="text-xs text-muted">
                      Aucune span pour ce run.
                    </li>
                  ) : null}
                </ol>
              </Card>

              <Card className="space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">
                  SQL exécuté
                </h3>
                {traces.length === 0 ? (
                  <p className="text-xs text-muted">
                    Aucune requête métier : ce run n&apos;a peut-être fait que de
                    la découverte, ou le résultat n&apos;est pas disponible.
                  </p>
                ) : (
                  traces.map((trace, index) => (
                    <details
                      key={`${String(trace.tool)}-${index}`}
                      className="rounded-lg border border-edge bg-canvas/50 px-3 py-2"
                    >
                      <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 text-xs">
                        <span className="font-mono text-ink">
                          {String(trace.tool ?? "requête")}
                        </span>
                        <span className="font-mono text-[11px] text-muted">
                          {[
                            typeof trace.row_count === "number"
                              ? `${trace.row_count} lignes`
                              : null,
                            typeof trace.execution_time_ms === "number"
                              ? `${Math.round(trace.execution_time_ms)} ms`
                              : null,
                            trace.truncated ? "tronqué" : null,
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </span>
                      </summary>
                      <pre className="mt-2 max-h-64 overflow-auto font-mono text-[11px] leading-relaxed text-muted">
                        {typeof trace.sql_generated === "string"
                          ? trace.sql_generated
                          : "Aucune requête métier."}
                      </pre>
                    </details>
                  ))
                )}
              </Card>

              <Card>
                <details>
                  <summary className="cursor-pointer text-xs font-semibold uppercase tracking-wide text-muted">
                    Résultat complet du run
                  </summary>
                  <pre className="mt-2 max-h-80 overflow-auto rounded-lg bg-canvas p-3 font-mono text-[10px] text-muted">
                    {JSON.stringify(result, null, 2)}
                  </pre>
                </details>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
