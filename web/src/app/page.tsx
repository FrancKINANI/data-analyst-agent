"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { BarChart } from "@/components/bar-chart";
import { CapabilityCoverage } from "@/components/coverage";
import { EvidencePanel } from "@/components/evidence";
import {
  Button,
  Card,
  Empty,
  ErrorBox,
  Pill,
  TruncatedNotice,
  inputClass,
} from "@/components/ui";
import { ApiError, ask, type AskResponse } from "@/lib/api";
import { hasTruncatedTrace } from "@/lib/view";

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  payload?: AskResponse;
  error?: string;
};

const EXAMPLES = [
  "compare le revenu du T1 2017 et du T1 2018",
  "quelles catégories expliquent la variation du revenu entre le T1 2017 et le T1 2018 ?",
  "quels États expliquent la variation du revenu entre le T1 2017 et le T1 2018 ?",
];

const GREETING: ChatMessage = {
  id: "welcome",
  role: "assistant",
  text: "Posez une question sur le revenu. Je réponds ici, et j'affiche au centre le graphique, le tableau et la preuve SQL correspondants.",
};

export default function WorkspacePage() {
  const [messages, setMessages] = useState<ChatMessage[]>([GREETING]);
  const [selected, setSelected] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const threadId = useRef<string | null>(null);
  const bottom = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, busy]);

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

    const userMessage: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      text: trimmed,
    };
    setMessages((current) => [...current, userMessage]);
    setQuestion("");
    setElapsed(0);
    setBusy(true);

    try {
      if (!threadId.current) threadId.current = crypto.randomUUID();
      const payload = await ask(trimmed, threadId.current);
      const assistant: ChatMessage = {
        id: `a-${Date.now()}`,
        role: "assistant",
        text:
          payload.status === "needs_input"
            ? payload.question
            : payload.response,
        payload,
      };
      setMessages((current) => [...current, assistant]);
      setSelected(assistant.id);
    } catch (caught) {
      const assistant: ChatMessage = {
        id: `e-${Date.now()}`,
        role: "assistant",
        text: "",
        error:
          caught instanceof ApiError ? caught.message : "Erreur inattendue.",
      };
      setMessages((current) => [...current, assistant]);
      setSelected(assistant.id);
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    threadId.current = null;
    setMessages([GREETING]);
    setSelected(null);
    setQuestion("");
  }

  const active = messages.find((message) => message.id === selected) ?? null;

  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_23rem]">
      <section className="min-w-0 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-[11px] uppercase tracking-[0.16em] text-muted">
              Sortie de l&apos;agent
            </p>
            <h2 className="text-sm text-ink">
              {active?.payload?.status === "done"
                ? active.payload.question
                : "Les réponses, graphiques et preuves apparaissent ici"}
            </h2>
          </div>
          {active?.payload?.status === "done" ? (
            <Link
              href={`/monitoring?run=${encodeURIComponent(active.payload.run_id)}`}
              className="rounded-md border border-edge px-2 py-1 font-mono text-[11px] text-muted hover:text-ink"
            >
              run {active.payload.run_id.slice(0, 8)}
            </Link>
          ) : null}
        </div>

        {!active ? (
          <CanvasEmpty onExample={send} />
        ) : active.error ? (
          <ErrorBox message={active.error} />
        ) : active.payload?.status === "needs_input" ? (
          <Card className="border-amber-500/40 bg-amber-500/5">
            <Pill variant="warn">Précision nécessaire</Pill>
            <p className="mt-2 text-sm text-ink">{active.payload.question}</p>
            <p className="mt-1 text-xs text-muted">
              L&apos;agent préfère demander plutôt que de deviner.
            </p>
          </Card>
        ) : active.payload?.status === "done" ? (
          <Artifact payload={active.payload} />
        ) : (
          <CanvasEmpty onExample={send} />
        )}
      </section>

      <aside
        id="assistant"
        className="flex min-h-[32rem] flex-col overflow-hidden rounded-2xl border border-white/[0.07] bg-gradient-to-b from-surface to-canvas/90 shadow-[0_30px_80px_-40px_rgba(0,0,0,1)] lg:sticky lg:top-5 lg:h-[calc(100vh-9rem)]"
      >
        <header className="flex items-center justify-between gap-2 border-b border-white/[0.06] bg-white/[0.015] px-4 py-3">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-sky-400/30 to-violet-500/30 text-sky-300 ring-1 ring-sky-400/30">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="h-4 w-4"
                aria-hidden="true"
              >
                <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z" />
              </svg>
            </span>
            <div>
              <p className="text-sm font-semibold text-ink">Assistant IA</p>
              <p className="text-[11px] text-muted">
                {messages.length > 1 ? "conversation en cours" : "nouvelle conversation"}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={reset}
            className="rounded-md border border-edge px-2 py-1 text-[11px] text-muted hover:text-ink"
          >
            Nouvelle
          </button>
        </header>

        <div className="flex-1 space-y-4 overflow-y-auto px-4 py-4">
          {messages.map((message) => (
            <ChatBubble
              key={message.id}
              message={message}
              active={message.id === selected}
              onOpen={() => setSelected(message.id)}
            />
          ))}
          {busy ? (
            <div className="animate-fade-up flex items-center gap-2 text-[11px] text-muted">
              <span className="flex gap-1">
                <span className="h-1.5 w-1.5 rounded-full bg-sky-400/80 animate-pulse-soft" />
                <span className="h-1.5 w-1.5 rounded-full bg-sky-400/80 animate-pulse-soft animate-delay-150" />
                <span className="h-1.5 w-1.5 rounded-full bg-sky-400/80 animate-pulse-soft animate-delay-300" />
              </span>
              interprétation, SQL, analyse
              {elapsed > 0 ? ` — ${elapsed} s` : "…"}
            </div>
          ) : null}
          <div ref={bottom} />
        </div>

        <form
          onSubmit={(event) => {
            event.preventDefault();
            void send(question);
          }}
          className="border-t border-edge p-3"
        >
          <label htmlFor="chat-question" className="sr-only">
            Votre question
          </label>
          <div className="flex items-end gap-2">
            <textarea
              id="chat-question"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              rows={2}
              placeholder="Décrivez ce que vous voulez analyser…"
              className={`${inputClass} resize-none text-xs`}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  void send(question);
                }
              }}
            />
            <Button
              type="submit"
              disabled={busy || question.trim().length < 3}
              className="h-9 px-3"
              aria-label="Envoyer la question"
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="h-4 w-4"
                aria-hidden="true"
              >
                <path d="M4 12l16-8-6 8 6 8-16-8Z" />
              </svg>
            </Button>
          </div>
          <p className="mt-1.5 text-[10px] text-muted">
            Entrée envoie · Maj+Entrée ajoute une ligne
          </p>
        </form>
      </aside>
    </div>
  );
}

function ChatBubble({
  message,
  active,
  onOpen,
}: {
  message: ChatMessage;
  active: boolean;
  onOpen: () => void;
}) {
  if (message.role === "user") {
    return (
      <div className="animate-fade-up flex justify-end">
        <p className="max-w-[92%] rounded-2xl rounded-br-md border border-sky-400/20 bg-gradient-to-br from-sky-400/15 to-violet-500/10 px-3.5 py-2.5 text-xs leading-relaxed text-ink shadow-[0_8px_24px_-16px_rgba(56,189,248,0.6)]">
          {message.text}
        </p>
      </div>
    );
  }

  const payable = Boolean(message.payload || message.error);
  return (
    <div className="animate-fade-up flex gap-2.5">
      <span
        className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-[10px] font-semibold ring-1 ${
          message.error
            ? "bg-rose-500/10 text-rose-300 ring-rose-400/20"
            : "bg-gradient-to-br from-sky-400/20 to-violet-500/20 text-sky-200 ring-sky-400/25"
        }`}
      >
        IA
      </span>
      <div className="min-w-0 space-y-1">
        <p
          className={`whitespace-pre-wrap text-xs leading-relaxed ${
            message.error ? "text-rose-200" : "text-ink"
          }`}
        >
          {message.error ?? message.text}
        </p>
        {message.payload?.status === "done" ? (
          <p className="text-[10px] text-muted">
            {message.payload.capability?.name ?? "analyse"} ·{" "}
            {message.payload.charts?.length ?? 0} graphique
            {(message.payload.charts?.length ?? 0) > 1 ? "s" : ""}
          </p>
        ) : null}
        {payable ? (
          <button
            type="button"
            onClick={onOpen}
            className={`rounded-md border px-2 py-0.5 text-[10px] transition-colors ${
              active
                ? "border-sky-500/50 text-sky-300"
                : "border-edge text-muted hover:text-ink"
            }`}
          >
            {active ? "affiché au centre" : "afficher au centre"}
          </button>
        ) : null}
      </div>
    </div>
  );
}

function CanvasEmpty({ onExample }: { onExample: (text: string) => void }) {
  return (
    <Card className="flex min-h-[22rem] flex-col items-center justify-center gap-4 border-dashed bg-surface/40 text-center">
      <span className="relative flex h-14 w-14 items-center justify-center rounded-2xl border border-white/10 bg-gradient-to-br from-sky-400/15 via-surface to-violet-500/15 text-sky-200 shadow-[0_0_40px_-12px_rgba(56,189,248,0.5)]">
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="h-6 w-6"
          aria-hidden="true"
        >
          <path d="M4 20V10m5 10V4m5 16v-7m5 7V8" />
        </svg>
      </span>
      <div>
        <p className="text-sm font-medium text-ink">Le canvas est vide</p>
        <p className="mt-1 max-w-md text-xs text-muted">
          Posez une question dans la conversation à droite. La réponse, les
          graphiques, le tableau de contributions et la preuve SQL s&apos;affichent
          ici. Aucune donnée n&apos;est préchargée ni inventée.
        </p>
      </div>
      <div className="flex max-w-lg flex-wrap justify-center gap-2">
        {EXAMPLES.map((example) => (
          <button
            key={example}
            type="button"
            onClick={() => onExample(example)}
            className="rounded-full border border-edge px-2.5 py-1 text-[11px] text-muted transition-colors hover:border-sky-500/50 hover:text-ink"
          >
            {example}
          </button>
        ))}
      </div>
      <CapabilityCoverage />
    </Card>
  );
}

function Artifact({ payload }: { payload: Extract<AskResponse, { status: "done" }> }) {
  const charts = payload.charts?.length
    ? payload.charts
    : payload.visualization
      ? [payload.visualization]
      : [];
  const limitations = Object.entries(payload.limitations_globales ?? {}).filter(
    (entry): entry is [string, string] =>
      typeof entry[1] === "string" && entry[1].length > 0,
  );
  const truncated = hasTruncatedTrace(
    payload.trace?.tools,
    payload.trace?.truncated,
  );

  return (
    <div className="space-y-4">
      <Card className="animate-fade-up space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          {payload.capability?.name ? (
            <Pill variant="accent">{payload.capability.name}</Pill>
          ) : null}
          {payload.capability?.dimension ? (
            <Pill>{payload.capability.dimension}</Pill>
          ) : null}
          {payload.evidence?.indicator ? (
            <Pill>
              {payload.evidence.indicator} v
              {payload.evidence.indicator_version ?? "?"}
            </Pill>
          ) : null}
          {payload.rewritten_question &&
          payload.rewritten_question !== payload.question ? (
            <span className="text-[11px] text-muted">
              question réécrite : {payload.rewritten_question}
            </span>
          ) : null}
        </div>

        <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">
          {payload.response}
        </p>

        {payload.result?.valeur_principale ? (
          <div className="flex flex-wrap items-baseline gap-2 border-t border-edge pt-3">
            <span className="font-mono text-2xl font-semibold text-ink">
              {payload.result.valeur_principale}
            </span>
            <span className="text-xs text-muted">
              valeur comparée · {payload.result.unite ?? "unité non précisée"}
            </span>
          </div>
        ) : null}
      </Card>

      {truncated ? <TruncatedNotice /> : null}

      {charts.map((chart, index) => (
        <div
          key={`${chart.title}-${index}`}
          className={
            `animate-fade-up ${[
              "animate-delay-60",
              "animate-delay-120",
              "animate-delay-180",
              "animate-delay-240",
              "animate-delay-300",
              "animate-delay-360",
            ][index % 6]}`
          }
        >
          <BarChart spec={chart} />
        </div>
      ))}

      <EvidencePanel payload={payload} />

      {limitations.length > 0 ? (
        <Card className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-muted">
            Limites globales
          </h2>
          <dl className="space-y-1.5">
            {limitations.map(([key, value]) => (
              <div key={key} className="text-xs">
                <dt className="inline font-medium text-ink">{key} : </dt>
                <dd className="inline text-muted">{value}</dd>
              </div>
            ))}
          </dl>
        </Card>
      ) : null}

      {!charts.length && !payload.evidence?.sql_query ? (
        <Empty>
          Cette réponse ne comporte ni graphique ni requête métier : le texte
          fait foi.
        </Empty>
      ) : null}
    </div>
  );
}
