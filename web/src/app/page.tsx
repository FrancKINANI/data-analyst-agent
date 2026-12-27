"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { BarChart } from "@/components/bar-chart";
import { LineChart } from "@/components/line-chart";
import { MultiSeriesBarChart } from "@/components/multi-series-bar-chart";
import {
  ChatPanel,
  hasArtifact,
  type ChatMessage,
  type PanelMode,
} from "@/components/chat-panel";
import { CapabilityCoverage } from "@/components/coverage";
import { EvidencePanel } from "@/components/evidence";
import { Card, Pill, TruncatedNotice } from "@/components/ui";
import {
  ApiError,
  ask,
  deleteConversation,
  getConversation,
  getSources,
  listConversations,
  updateConversation,
  type AskResponse,
  type ConversationSummary,
} from "@/lib/api";
import { hydrateConversationTurns } from "@/lib/conversations";
import { hasTruncatedTrace } from "@/lib/view";

const EXAMPLES = [
  {
    label: "Comparer deux périodes",
    question: "compare le revenu du T1 2017 et du T1 2018",
  },
  {
    label: "Expliquer une variation",
    question:
      "quelles catégories expliquent la variation du revenu entre le T1 2017 et le T1 2018 ?",
  },
  {
    label: "Voir la composition",
    question:
      "quelle est la répartition du revenu par catégorie entre le T1 2017 et le T1 2018 ?",
  },
  {
    label: "Comparer par segment",
    question:
      "compare le revenu de chaque catégorie entre le T1 2017 et le T1 2018",
  },
  {
    label: "Comprendre les données",
    question: "décris les données dont tu disposes et ce qu'on peut en faire",
  },
];

const GREETING: ChatMessage = {
  id: "welcome",
  role: "assistant",
  text: "Bonjour, moi c'est Sabi. Je travaille sur les sources déclarées dans votre registre : je peux décrire ce qu'elles contiennent, ce qu'on peut en faire, et calculer ce que leurs définitions autorisent. Dites-moi la décision que vous cherchez à éclairer — je vous propose les analyses possibles, ou je pose directement la question. Le centre ne s'ouvre que pour un schéma, un graphique ou une preuve SQL.",
};

export default function WorkspacePage() {
  const [messages, setMessages] = useState<ChatMessage[]>([GREETING]);
  const [selected, setSelected] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [mode, setMode] = useState<PanelMode>("docked");
  const [context, setContext] = useState<string | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>(
    [],
  );
  const [includeArchived, setIncludeArchived] = useState(false);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const threadId = useRef<string | null>(null);

  const refreshConversations = useCallback(async (withArchived: boolean) => {
    try {
      const { conversations: rows } = await listConversations(withArchived);
      setConversations(rows);
    } catch (caught) {
      setHistoryError(errorMessage(caught));
    }
  }, []);

  // Reprise après rechargement : le fil sélectionné est porté par l'URL et
  // rechargé depuis l'API, comme la liste des conversations du principal.
  useEffect(() => {
    let cancelled = false;
    const initialThread =
      typeof window !== "undefined"
        ? new URLSearchParams(window.location.search).get("thread")
        : null;

    const resume = async () => {
      try {
        const { conversations: rows } = await listConversations(false);
        if (cancelled) return;
        setConversations(rows);
      } catch (caught) {
        if (!cancelled) setHistoryError(errorMessage(caught));
      }
      if (!initialThread || cancelled) return;
      try {
        const detail = await getConversation(initialThread);
        if (cancelled) return;
        threadId.current = initialThread;
        setActiveThreadId(initialThread);
        setMessages([GREETING, ...hydrateConversationTurns(detail.turns)]);
      } catch (caught) {
        if (cancelled) return;
        writeThreadParam(null);
        setHistoryError(errorMessage(caught));
      }
    };
    void resume();
    return () => {
      cancelled = true;
    };
  }, []);

  // Le contexte affiché vient du registre : aucun pack n'est supposé.
  useEffect(() => {
    let cancelled = false;
    getSources()
      .then(({ rows }) => {
        if (cancelled || rows.length === 0) return;
        const source = rows[0];
        const short = source.label.split(" (")[0];
        const start = source.metadata?.coverage_start;
        const end = source.metadata?.coverage_end;
        setContext(start && end ? `${short} · ${start} → ${end}` : short);
      })
      .catch(() => {
        // Registre indisponible : le panneau reste utilisable, sans contexte.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!busy) return;
    const started = Date.now();
    const timer = setInterval(
      () => setElapsed(Math.round((Date.now() - started) / 1000)),
      1000,
    );
    return () => clearInterval(timer);
  }, [busy]);

  async function send(text: string) {
    const trimmed = text.trim();
    if (trimmed.length < 3 || busy) return;

    setMessages((current) => [
      ...current,
      { id: `u-${Date.now()}`, role: "user", text: trimmed },
    ]);
    setQuestion("");
    setElapsed(0);
    setBusy(true);

    let currentThread = threadId.current;
    if (!currentThread) {
      currentThread = crypto.randomUUID();
      threadId.current = currentThread;
      setActiveThreadId(currentThread);
    }

    try {
      const payload = await ask(trimmed, currentThread);
      const stillActive = threadId.current === currentThread;
      if (stillActive) {
        const id = `a-${Date.now()}`;
        const assistant: ChatMessage = {
          id,
          role: "assistant",
          text:
            payload.status === "needs_input"
              ? payload.question
              : payload.response,
          payload,
        };
        setMessages((current) => [...current, assistant]);
        setSelected(hasArtifact(payload) ? id : null);
        writeThreadParam(currentThread);
      }
      if (payload.status === "done") {
        setHistoryError(null);
        void refreshConversations(includeArchived);
      }
    } catch (caught) {
      if (threadId.current === currentThread) {
        const id = `e-${Date.now()}`;
        setMessages((current) => [
          ...current,
          {
            id,
            role: "assistant",
            text: "",
            error:
              caught instanceof ApiError
                ? caught.message
                : "Erreur inattendue.",
          },
        ]);
        setSelected(null);
      }
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    threadId.current = null;
    setActiveThreadId(null);
    setMessages([GREETING]);
    setSelected(null);
    setQuestion("");
    writeThreadParam(null);
  }

  async function selectConversation(targetThreadId: string) {
    setHistoryError(null);
    try {
      const detail = await getConversation(targetThreadId);
      threadId.current = targetThreadId;
      setActiveThreadId(targetThreadId);
      setMessages([GREETING, ...hydrateConversationTurns(detail.turns)]);
      setSelected(null);
      setQuestion("");
      writeThreadParam(targetThreadId);
    } catch (caught) {
      setHistoryError(errorMessage(caught));
    }
  }

  async function renameConversation(targetThreadId: string, title: string) {
    setHistoryError(null);
    try {
      await updateConversation(targetThreadId, { title });
    } catch (caught) {
      setHistoryError(errorMessage(caught));
    } finally {
      await refreshConversations(includeArchived);
    }
  }

  async function archiveConversation(
    targetThreadId: string,
    archived: boolean,
  ) {
    setHistoryError(null);
    try {
      await updateConversation(targetThreadId, { archived });
    } catch (caught) {
      setHistoryError(errorMessage(caught));
    } finally {
      await refreshConversations(includeArchived);
    }
  }

  async function removeConversation(targetThreadId: string) {
    setHistoryError(null);
    try {
      await deleteConversation(targetThreadId);
      if (threadId.current === targetThreadId) reset();
    } catch (caught) {
      setHistoryError(errorMessage(caught));
    } finally {
      await refreshConversations(includeArchived);
    }
  }

  function toggleArchived() {
    const next = !includeArchived;
    setIncludeArchived(next);
    setHistoryError(null);
    void refreshConversations(next);
  }

  const active = messages.find((message) => message.id === selected) ?? null;
  const artifact =
    active?.payload?.status === "done" && hasArtifact(active.payload)
      ? active.payload
      : null;

  return (
    <div className="relative min-h-full">
      <div
        className={`flex min-h-[calc(100vh-2rem)] flex-col transition-[padding] duration-300 ${
          mode === "docked" ? "lg:pr-[404px]" : ""
        }`}
      >
        {artifact ? (
          <ArtifactHeader payload={artifact} />
        ) : (
          <CanvasIntro context={context} />
        )}

        <div className="min-h-0 flex-1">
          {artifact ? (
            <Artifact payload={artifact} />
          ) : (
            <CanvasLanding
            onExample={send}
            onMode={setMode}
            mode={mode}
            context={context}
          />
          )}
        </div>
      </div>

      <ChatPanel
        messages={messages}
        activeId={selected}
        busy={busy}
        elapsed={elapsed}
        question={question}
        onQuestion={setQuestion}
        onSend={send}
        onReset={reset}
        onOpen={setSelected}
        mode={mode}
        onMode={setMode}
        context={context ?? undefined}
        conversations={conversations}
        includeArchived={includeArchived}
        onToggleArchived={toggleArchived}
        activeThreadId={activeThreadId}
        onSelectConversation={selectConversation}
        onRenameConversation={renameConversation}
        onArchiveConversation={archiveConversation}
        onDeleteConversation={removeConversation}
        historyError={historyError}
      />
    </div>
  );
}

function errorMessage(caught: unknown): string {
  return caught instanceof ApiError
    ? caught.message
    : "Erreur inattendue.";
}

function writeThreadParam(thread: string | null) {
  if (typeof window === "undefined") return;
  const url = new URL(window.location.href);
  if (thread) url.searchParams.set("thread", thread);
  else url.searchParams.delete("thread");
  window.history.replaceState(
    null,
    "",
    `${url.pathname}${url.search}${url.hash}`,
  );
}

function ArtifactHeader({ payload }: { payload: Extract<AskResponse, { status: "done" }> }) {
  return (
    <div className="mb-4 flex flex-wrap items-start justify-between gap-3 px-1">
      <div className="min-w-0">
        <p className="text-[10.5px] uppercase tracking-[0.16em] text-muted">
          {payload.capability?.name === "describe_schema"
            ? "Schéma"
            : "Analyse"}
        </p>
        <h1 className="mt-0.5 truncate text-[15px] font-medium text-ink">
          {payload.question}
        </h1>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {payload.capability?.name && payload.capability.name !== "describe_schema" ? (
          <Pill variant="accent">{payload.capability.name}</Pill>
        ) : null}
        {payload.capability?.dimension ? (
          <Pill>{payload.capability.dimension}</Pill>
        ) : null}
        <Link
          href={`/monitoring?run=${encodeURIComponent(payload.run_id)}`}
          className="rounded-lg border border-ink/10 px-2 py-1 font-mono text-[10.5px] text-muted transition-colors hover:text-ink"
        >
          run {payload.run_id.slice(0, 8)}
        </Link>
      </div>
    </div>
  );
}

function CanvasIntro({ context }: { context: string | null }) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-2 px-1">
      <div>
        <h1 className="text-[15px] font-medium text-ink">Espace d&apos;analyse</h1>
        <p className="text-[11px] text-muted">
          {context ?? "sources du registre"}
        </p>
      </div>
      <span className="rounded-full border border-ink/10 px-2.5 py-1 text-[10.5px] text-muted">
        le centre s&apos;ouvre pour un schéma, un graphique ou une preuve
      </span>
    </div>
  );
}

function CanvasLanding({
  onExample,
  onMode,
  mode,
  context,
}: {
  onExample: (text: string) => void;
  onMode: (mode: PanelMode) => void;
  mode: PanelMode;
  context: string | null;
}) {
  return (
    <div className="flex min-h-[70vh] flex-col justify-center">
      <div className="max-w-2xl space-y-6">
        <div className="space-y-3">
          <span className="inline-flex items-center gap-2 rounded-full border border-ink/10 bg-ink/[0.03] px-2.5 py-1 text-[10.5px] text-muted">
            <span className="h-1.5 w-1.5 rounded-full bg-ok" />
            Sabi · {context ? "connecté au registre" : "sources du registre"}
          </span>
          <h2 className="text-[26px] font-medium leading-tight tracking-tight text-ink sm:text-[30px]">
            Commencez par une décision à éclairer,
            <br className="hidden sm:block" /> pas par une syntaxe.
          </h2>
          <p className="max-w-xl text-[13px] leading-relaxed text-muted">
            L&apos;assistant décrit les sources disponibles, propose des angles
            d&apos;analyse et calcule seulement ce que leurs définitions autorisent.
            Chaque chiffre arrive avec sa définition, sa requête et ses limites ;
            aucune source n&apos;est supposée à l&apos;avance.
          </p>
        </div>

        <div className="grid gap-2 sm:grid-cols-3">
          {EXAMPLES.map((example) => (
            <button
              key={example.question}
              type="button"
              onClick={() => onExample(example.question)}
              className="group rounded-xl border border-ink/[0.09] bg-ink/[0.02] p-3 text-left transition-colors hover:border-ink/20 hover:bg-ink/[0.04]"
            >
              <p className="text-[11px] text-muted">{example.label}</p>
              <p className="mt-1 text-[12px] leading-snug text-ink">
                {example.question}
              </p>
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {mode !== "docked" ? (
            <button
              type="button"
              onClick={() => onMode("docked")}
              className="rounded-lg border border-ink/10 px-3 py-1.5 text-[11.5px] text-muted transition-colors hover:text-ink"
            >
              Ancrer la conversation à droite
            </button>
          ) : null}
          <div className="text-[11px] text-muted">
            <CapabilityCoverage />
          </div>
        </div>
      </div>
    </div>
  );
}

function Artifact({
  payload,
}: {
  payload: Extract<AskResponse, { status: "done" }>;
}) {
  const charts = payload.charts?.length
    ? payload.charts
    : payload.visualization
      ? [payload.visualization]
      : [];
  const truncated = hasTruncatedTrace(
    payload.trace?.tools,
    payload.trace?.truncated,
  );
  const rows = payload.result?.valeurs_annexes?.rows;

  return (
    <div className="space-y-3 pb-8">
      {charts.length === 0 && payload.response ? (
        <Card className="animate-fade-up">
          <p className="whitespace-pre-wrap text-[13.5px] leading-relaxed text-ink">
            {payload.response}
          </p>
          {payload.result?.valeur_principale ? (
            <div className="mt-3 flex flex-wrap items-baseline gap-2 border-t border-ink/[0.08] pt-3">
              <span className="font-mono text-2xl font-semibold text-ink">
                {payload.result.valeur_principale}
              </span>
              <span className="text-xs text-muted">
                {payload.result.unite ?? "unité non précisée"}
              </span>
            </div>
          ) : null}
        </Card>
      ) : null}

      {truncated ? <TruncatedNotice /> : null}

      {payload.capability?.name === "describe_schema" && Array.isArray(rows) ? (
        <SchemaView rows={rows} />
      ) : null}

      {charts.map((chart, index) => (
        <div
          key={`${chart.title}-${index}`}
          className={`animate-fade-up ${["", "animate-delay-60", "animate-delay-120"][index % 3]}`}
        >
          {chart.type === "line" ? (
            <LineChart spec={chart} />
          ) : chart.type === "grouped_bar" || chart.type === "stacked_bar" ? (
            <MultiSeriesBarChart spec={chart} />
          ) : (
            <BarChart spec={chart} />
          )}
        </div>
      ))}

      <EvidencePanel payload={payload} />
    </div>
  );
}

type SchemaRow = {
  table?: string;
  columns?: { name?: string; type?: string; nullable?: boolean }[];
  constraints?: { name?: string; kind?: string; columns?: string[] }[];
};

function SchemaView({ rows }: { rows: unknown[] }) {
  const tables = rows as SchemaRow[];
  return (
    <div className="space-y-3">
      {tables.map((table) => {
        const constraints = table.constraints ?? [];
        const keys = new Set(
          constraints.flatMap((constraint) => constraint.columns ?? []),
        );
        return (
          <Card key={table.table} className="animate-fade-up">
            <h2 className="font-mono text-[13px] font-semibold text-ink">
              {table.table}
            </h2>
            <div className="mt-3 grid gap-x-6 gap-y-1 sm:grid-cols-2">
              {(table.columns ?? []).map((column) => (
                <div
                  key={column.name}
                  className="flex items-baseline justify-between gap-3 border-b border-ink/[0.06] py-1 text-[11.5px]"
                >
                  <span className="font-mono text-ink">
                    {column.name}
                    {keys.has(column.name ?? "") ? (
                      <span className="ml-1 text-[9px] text-warn/80">PK</span>
                    ) : null}
                  </span>
                  <span className="truncate text-right text-muted">
                    {column.type}
                    {column.nullable ? " · null" : ""}
                  </span>
                </div>
              ))}
            </div>
            {constraints.length > 0 ? (
              <ul className="mt-2 space-y-0.5 text-[10.5px] text-muted">
                {constraints.map((constraint, index) => (
                  <li key={`${constraint.name}-${index}`}>
                    {constraint.kind} : {constraint.name} (
                    {(constraint.columns ?? []).join(", ")})
                  </li>
                ))}
              </ul>
            ) : null}
          </Card>
        );
      })}
    </div>
  );
}
