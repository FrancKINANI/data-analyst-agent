/**
 * Client HTTP de l'API FastAPI.
 *
 * Aucun calcul métier ici : le frontend affiche ce que l'API renvoie. Les
 * erreurs du serveur (`detail`) sont remontées telles quelles, jamais
 * reformulées en message rassurant.
 */

export const API_URL = "";
export const API_DOCS_URL = "/api/docs";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export class NetworkError extends ApiError {
  constructor(message: string) {
    super(message, 0);
    this.name = "NetworkError";
  }
}

export class ValidationError extends ApiError {
  constructor(message: string) {
    super(message, 422);
    this.name = "ValidationError";
  }
}

export class AuthenticationError extends ApiError {
  constructor(message: string) {
    super(message, 401);
    this.name = "AuthenticationError";
  }
}

export class AuthorizationError extends ApiError {
  constructor(message: string) {
    super(message, 403);
    this.name = "AuthorizationError";
  }
}

export class NotFoundError extends ApiError {
  constructor(message: string) {
    super(message, 404);
    this.name = "NotFoundError";
  }
}

export class ServerError extends ApiError {
  constructor(message: string) {
    super(message, 500);
    this.name = "ServerError";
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
    throw new NetworkError(
      "API injoignable via le proxy Next.js. Lancez l'API FastAPI puis réessayez.",
    );
  }

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      body && typeof body === "object" && "detail" in body
        ? String((body as { detail: unknown }).detail)
        : `Erreur HTTP ${response.status}.`;
    switch (response.status) {
      case 401:
        throw new AuthenticationError(detail);
      case 403:
        throw new AuthorizationError(detail);
      case 404:
        throw new NotFoundError(detail);
      case 422:
        throw new ValidationError(detail);
      case 500:
        throw new ServerError(detail);
      default:
        throw new ApiError(detail, response.status);
    }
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
  /** Optionnelle : `bar` la porte, `line` n'en accepte pas. */
  emphasis?: Emphasis;
};

export type ChartType = "bar" | "line" | "grouped_bar" | "stacked_bar";

export type ChartSpec = {
  type: ChartType;
  title: string;
  subtitle?: string;
  x: { label: string; type: "category" | "temporal" };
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

/** Qualification analytique d'une variation (N1) : calcul inchangé, lecture dite. */
export type VariationQualification = {
  metric: string;
  base_value: number;
  current_value: number;
  absolute_change: number;
  relative_percent: number | null;
  mathematically_correct: boolean;
  /** Fiable à lire comme tendance (pas une significativité statistique). */
  interpretation_reliable: boolean;
  /** @deprecated alias historique de `interpretation_reliable`. */
  analytically_significant?: boolean;
  threshold?: number | null;
  flags: string[];
  notes: string[];
};

/** Métadonnée `capability` commune aux endpoints (ADR-008 / ADR-018). */
export type CapabilityMetadata = {
  name: string;
  kind: string;
  source_id?: string | null;
  measures?: string[];
  dimension?: string | null;
  executable?: boolean;
  arguments?: Record<string, unknown>;
};

export type Evidence = {
  indicator?: string;
  indicator_version?: number;
  /** Formule mathématique de la mesure, jamais réécrite par un filtre. */
  formula?: string;
  /** Texte de la définition de référence (`measures.json`). */
  definition?: string;
  canonical_definition?: {
    measure: string;
    version: number;
    status: string;
    text: string;
    formula: string;
    default_filters?: Record<string, unknown>;
  };
  effective_calculation?: {
    status_filter?: string | null;
    status_exclusions?: string[];
    status_scope?: string;
    formula_applied?: string;
    period?: string;
    scope?: string;
    limitations?: string[];
  };
  grain?: string;
  tables_used?: string[];
  columns_used?: string[];
  filters_applied?: Record<string, string>;
  sql_query?: string | null;
  limitations?: string[];
};

export type StepTrace = {
  step: string;
  outcome: string;
  message?: string;
  [key: string]: unknown;
};

export type LimitationsGlobales = Record<string, string | null>;

export type Interpretation = Record<string, unknown>;

export type AnnexValues = Record<string, unknown>;

export type AskDone = {
  status: "done";
  run_id: string;
  question: string;
  rewritten_question?: string | null;
  capability?: CapabilityMetadata;
  response: string;
  /** Questions proposées par l'assistant, à envoyer en un clic. */
  suggestions?: string[];
  evidence: Evidence;
  result: {
    valeur_principale?: string | null;
    unite?: string | null;
    valeurs_annexes?: AnnexValues;
  };
  trace: {
    tool?: string;
    execution_time_ms?: number | null;
    row_count?: number | null;
    truncated?: boolean | null;
    tools?: Trace[];
    steps?: StepTrace[];
  };
  limitations_globales?: LimitationsGlobales;
  interpretation?: Interpretation | null;
  charts?: ChartSpec[];
  visualization?: ChartSpec | null;
};

export type AskNeedsInput = {
  status: "needs_input";
  question: string;
  run_id: string;
  interpretation?: Interpretation | null;
};

export type AskResponse = AskDone | AskNeedsInput;

export type ConversationSummary = {
  thread_id: string;
  title: string | null;
  summary: string | null;
  archived: boolean;
  updated_at: string | null;
  turn_count: number;
};

export type ConversationTurn = {
  index: number;
  question: string;
  rewritten_question?: string | null;
  periods?: Record<string, unknown> | null;
  result?: Record<string, unknown> | null;
  run_id?: string | null;
  created_at?: string | null;
  response?: AskResponse | null;
};

export type ConversationDetail = {
  thread_id: string;
  title: string | null;
  summary: string | null;
  archived: boolean;
  updated_at: string | null;
  turns: ConversationTurn[];
};

export type DriversResponse = {
  capability?: CapabilityMetadata;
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
    qualification?: VariationQualification;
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
  domain?: string;
};

export type MetricDefinition = {
  id: string;
  label: string;
  version: number;
  status: string;
  definition: string;
  unit?: string | null;
  source?: string | null;
  aliases?: string[];
};

/** Source déclarée au registre : le frontend ne suppose aucun pack. */
export type SourceSummary = {
  id: string;
  kind: string;
  label: string;
  description: string;
  measures: string[];
  entities: string[];
  grain?: string;
  limitations?: string[];
  metadata?: Record<string, string>;
  available?: boolean | null;
  tool_count?: number;
  probe?: { reachable?: boolean; error?: string } | null;
};

export function getSources() {
  return request<{ rows: SourceSummary[] }>("/api/sources");
}

export type RunSummary = {
  run_id: string;
  status: string;
  step_index?: number;
  created_at?: string;
  updated_at?: string;
  question?: string | null;
  capability?: string | null;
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

export type Capability = {
  name: string;
  kind: "analysis" | "inspection" | "discovery";
  description: string;
  inputs: string[];
  source_id: string | null;
  measures: string[];
  executable: boolean;
};

export type MeasureCoverage = {
  measure: string;
  definition: string;
  sources: string[];
  tools: string[];
};

export type CapabilitiesResponse = {
  rows: MeasureCoverage[];
  selectable: Capability[];
  warnings: string[];
};

export type Health = {
  status: string;
  sources: number;
  tools: number;
  database_configured: boolean;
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
  objective?: "decomposition" | "composition" | "segment_comparison";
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

export function getCapabilities() {
  return request<CapabilitiesResponse>("/api/capabilities");
}

export function getHealth() {
  return request<Health>("/api/health");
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

export function listConversations(includeArchived = false) {
  return request<{ conversations: ConversationSummary[] }>(
    `/api/conversations${includeArchived ? "?include_archived=true" : ""}`,
  );
}

export function getConversation(threadId: string) {
  return request<ConversationDetail>(
    `/api/conversations/${encodeURIComponent(threadId)}`,
  );
}

export function updateConversation(
  threadId: string,
  patch: { title?: string; archived?: boolean },
) {
  return request<{
    thread_id: string;
    title: string | null;
    archived: boolean;
    updated_at: string | null;
  }>(`/api/conversations/${encodeURIComponent(threadId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
}

export function deleteConversation(threadId: string) {
  return request<{ deleted: boolean; thread_id: string }>(
    `/api/conversations/${encodeURIComponent(threadId)}`,
    { method: "DELETE" },
  );
}
