/**
 * Client HTTP de l'API FastAPI.
 *
 * Aucun calcul métier ici : le frontend affiche ce que l'API renvoie. Les
 * erreurs du serveur (`detail`) sont remontées telles quelles, jamais
 * reformulées en message rassurant.
 */

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      cache: "no-store",
      ...init,
    });
  } catch {
    throw new ApiError(
      `API injoignable (${API_URL}). Lancez uvicorn puis réessayez.`,
      0,
    );
  }

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      body && typeof body === "object" && "detail" in body
        ? String((body as { detail: unknown }).detail)
        : `Erreur HTTP ${response.status}.`;
    throw new ApiError(detail, response.status);
  }
  return body as T;
}

// ---------------------------------------------------------------------------
// Specs de graphique (ADR-012)
// ---------------------------------------------------------------------------

export type Emphasis = "neutral" | "increase" | "decrease" | "unknown";

export type ChartPoint = {
  label: string;
  value: number;
  emphasis: Emphasis;
};

export type ChartSpec = {
  type: "bar";
  title: string;
  subtitle?: string;
  x: { label: string; type: "category" };
  y: { label: string; unit: string | null };
  series: { name: string; points: ChartPoint[] }[];
  source?: string | null;
};

// ---------------------------------------------------------------------------
// Réponses
// ---------------------------------------------------------------------------

export type PeriodValue = {
  start?: string;
  end?: string;
  comparable_revenue?: number;
  revenue?: number;
  orders?: number;
};

export type Trace = {
  tool?: string;
  sql_generated?: string | null;
  execution_time_ms?: number;
  row_count?: number;
  row_limit?: number;
  truncated?: boolean;
  provider?: string;
};

export type AskDone = {
  status: "done";
  run_id: string;
  question: string;
  rewritten_question?: string | null;
  capability?: { name: string; dimension?: string | null };
  response: string;
  evidence: Record<string, unknown> & {
    indicator?: string;
    indicator_version?: number;
    formula?: string;
    grain?: string;
    tables_used?: string[];
    columns_used?: string[];
    filters_applied?: Record<string, string>;
    sql_query?: string | null;
    limitations?: string[];
  };
  result: {
    valeur_principale?: string | null;
    unite?: string | null;
    valeurs_annexes?: Record<string, unknown>;
  };
  trace: {
    tool?: string;
    execution_time_ms?: number | null;
    row_count?: number | null;
    tools?: Trace[];
    steps?: Record<string, unknown>[];
  };
  limitations_globales?: Record<string, string | null>;
  interpretation?: Record<string, unknown> | null;
  charts?: ChartSpec[];
  visualization?: ChartSpec | null;
};

export type AskNeedsInput = {
  status: "needs_input";
  question: string;
  run_id: string;
  interpretation?: Record<string, unknown> | null;
};

export type AskResponse = AskDone | AskNeedsInput;

export type DriversResponse = {
  metric: string;
  metric_version: number;
  definition: string;
  dimension: string;
  dimension_version: number;
  dimension_label: string;
  currency: string;
  status_filter: string | null;
  base: PeriodValue;
  current: PeriodValue;
  change: {
    absolute: number;
    relative_percent: number | null;
    direction: string;
  };
  segments: {
    key?: string;
    label: string;
    base: number;
    current: number;
    change: number;
    change_share?: number | null;
    unknown?: boolean;
  }[];
  others: {
    label: string;
    base: number;
    current: number;
    change: number;
    aggregated?: boolean;
    unknown?: boolean;
  } | null;
  reconciled: boolean;
  answer: string;
  warnings: string[];
  traces: Trace[];
  run_id: string;
  charts?: ChartSpec[];
  visualization?: ChartSpec | null;
};

export type Dimension = {
  id: string;
  label: string;
  version: number;
  status: string;
  grain: string;
};

export type MetricDefinition = {
  id: string;
  label: string;
  version: number;
  status: string;
  definition: string;
};

export type RunSummary = {
  run_id: string;
  status: string;
  step_index?: number;
  created_at?: string;
  updated_at?: string;
  question?: string | null;
};

export type RunDetail = RunSummary & {
  attempts?: Record<string, number>;
  pending_question?: string | null;
  error?: string | null;
  events?: {
    type?: string;
    step?: string;
    at?: string;
    [key: string]: unknown;
  }[];
  data_keys?: string[];
};

export type Span = {
  trace_id?: string;
  span_id?: string;
  parent_id?: string | null;
  run_id?: string;
  name: string;
  status?: string;
  duration_ms?: number | null;
  attributes?: Record<string, unknown>;
  started_at?: string;
};

export type Stats = {
  runs: number;
  by_status: Record<string, number>;
  durations_ms: { count: number; median: number | null; max: number | null };
};

// ---------------------------------------------------------------------------
// Endpoints
// ---------------------------------------------------------------------------

export function ask(question: string, threadId?: string | null) {
  return request<AskResponse>("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      thread_id: threadId || null,
    }),
  });
}

export type DriversInput = {
  base_start: string;
  base_end: string;
  current_start: string;
  current_end: string;
  dimension: string;
  top: number;
  status_filter?: string | null;
};

export function getDrivers(input: DriversInput) {
  return request<DriversResponse>("/api/revenue/drivers", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
}

export function getMetrics() {
  return request<{
    measures: Record<string, MetricDefinition>;
    dimensions: Record<string, Dimension>;
  }>("/api/metrics");
}

export function getRuns(limit = 50) {
  return request<{ runs: RunSummary[] }>(`/api/runs?limit=${limit}`);
}

export function getRun(runId: string) {
  return request<RunDetail>(`/api/runs/${encodeURIComponent(runId)}`);
}

export function getRunResult(runId: string) {
  return request<{ run_id: string; data: Record<string, unknown> }>(
    `/api/runs/${encodeURIComponent(runId)}/result`,
  );
}

export function getSpans(limit = 200) {
  return request<{ spans: Span[]; count: number }>(`/api/spans?limit=${limit}`);
}

export function getStats() {
  return request<Stats>("/api/stats");
}
