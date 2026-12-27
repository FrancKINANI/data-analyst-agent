"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
} from "react";

import { inputClass } from "@/components/ui";
import type { AskResponse, ConversationSummary } from "@/lib/api";
import { relativeTime } from "@/lib/view";

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  payload?: AskResponse;
  error?: string;
};

export type PanelMode = "docked" | "floating" | "maximized" | "minimized";

type Rect = { x: number; y: number; w: number; h: number };

const MIN_W = 340;
const MIN_H = 300;
const MARGIN = 12;

/** Vrai sous 1024 px : le panneau passe en feuille plein écran. */
function useCompact() {
  const [compact, setCompact] = useState(false);
  useEffect(() => {
    const query = window.matchMedia("(max-width: 1023px)");
    const update = () => setCompact(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return compact;
}

export function hasArtifact(payload?: AskResponse): boolean {
  if (!payload || payload.status !== "done") return false;
  if ((payload.charts?.length ?? 0) > 0) return true;
  if (payload.evidence?.sql_query) return true;
  if (payload.capability?.name !== "describe_schema") return false;
  const rows = payload.result?.valeurs_annexes?.rows;
  return Array.isArray(rows) && rows.length > 0;
}

export function ChatPanel({
  messages,
  activeId,
  busy,
  elapsed,
  question,
  onQuestion,
  onSend,
  onReset,
  onOpen,
  mode,
  onMode,
  context,
  conversations = [],
  includeArchived = false,
  onToggleArchived,
  activeThreadId = null,
  onSelectConversation,
  onRenameConversation,
  onArchiveConversation,
  onDeleteConversation,
  historyError = null,
}: {
  messages: ChatMessage[];
  activeId: string | null;
  busy: boolean;
  elapsed: number;
  question: string;
  onQuestion: (value: string) => void;
  onSend: (text: string) => void;
  onReset: () => void;
  onOpen: (id: string) => void;
  mode: PanelMode;
  onMode: (mode: PanelMode) => void;
  context?: string;
  conversations?: ConversationSummary[];
  includeArchived?: boolean;
  onToggleArchived?: () => void;
  activeThreadId?: string | null;
  onSelectConversation?: (threadId: string) => void | Promise<void>;
  onRenameConversation?: (
    threadId: string,
    title: string,
  ) => void | Promise<void>;
  onArchiveConversation?: (
    threadId: string,
    archived: boolean,
  ) => void | Promise<void>;
  onDeleteConversation?: (threadId: string) => void | Promise<void>;
  historyError?: string | null;
}) {
  const compact = useCompact();
  const panelRef = useRef<HTMLElement | null>(null);
  const scrollerRef = useRef<HTMLDivElement | null>(null);
  const [rect, setRect] = useState<Rect>({ x: 0, y: 0, w: 400, h: 560 });
  const [dragging, setDragging] = useState(false);
  const [resizing, setResizing] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const drag = useRef<{
    startX: number;
    startY: number;
    rect: Rect;
  } | null>(null);
  const resize = useRef<{ startX: number; startY: number; rect: Rect } | null>(
    null,
  );

  const clamp = useCallback((next: Rect): Rect => {
    const maxW = window.innerWidth - MARGIN * 2;
    const maxH = window.innerHeight - MARGIN * 2;
    const w = Math.min(Math.max(next.w, MIN_W), maxW);
    const h = Math.min(Math.max(next.h, MIN_H), maxH);
    return {
      w,
      h,
      x: Math.min(Math.max(next.x, MARGIN), window.innerWidth - w - MARGIN),
      y: Math.min(Math.max(next.y, MARGIN), window.innerHeight - h - MARGIN),
    };
  }, []);

  // Détachement : le panneau garde exactement la place qu'il occupait.
  const detach = useCallback(() => {
    const node = panelRef.current;
    if (!node) return;
    const box = node.getBoundingClientRect();
    setRect({
      x: box.left,
      y: box.top,
      w: box.width,
      h: box.height,
    });
    onMode("floating");
  }, [onMode]);

  useEffect(() => {
    if (!drag.current && !resize.current) return;

    const onMove = (event: PointerEvent) => {
      if (drag.current) {
        const { startX, startY, rect: origin } = drag.current;
        setRect(
          clamp({
            ...origin,
            x: origin.x + (event.clientX - startX),
            y: origin.y + (event.clientY - startY),
          }),
        );
      }
      if (resize.current) {
        const { startX, startY, rect: origin } = resize.current;
        setRect(
          clamp({
            ...origin,
            w: origin.w + (event.clientX - startX),
            h: origin.h + (event.clientY - startY),
          }),
        );
      }
    };
    const onUp = () => {
      drag.current = null;
      resize.current = null;
      setDragging(false);
      setResizing(false);
    };

    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onUp);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onUp);
    };
  }, [clamp, mode]);

  const startDrag = (event: ReactPointerEvent<HTMLElement>) => {
    if (compact || mode !== "floating") return;
    if ((event.target as HTMLElement).closest("button")) return;
    event.preventDefault();
    drag.current = {
      startX: event.clientX,
      startY: event.clientY,
      rect,
    };
    setDragging(true);
  };

  const startResize = (event: ReactPointerEvent<HTMLSpanElement>) => {
    if (compact || mode !== "floating") return;
    event.preventDefault();
    event.stopPropagation();
    resize.current = {
      startX: event.clientX,
      startY: event.clientY,
      rect,
    };
    setResizing(true);
  };

  useEffect(() => {
    const node = scrollerRef.current;
    if (!node) return;
    node.scrollTo({ top: node.scrollHeight, behavior: "smooth" });
  }, [messages.length, busy]);

  useEffect(() => {
    const node = document.getElementById(
      "chat-question",
    ) as HTMLTextAreaElement | null;
    if (!node) return;
    node.style.height = "auto";
    node.style.height = `${Math.min(node.scrollHeight, 160)}px`;
  }, [question]);

  if (mode === "minimized") {
    return (
      <button
        type="button"
        onClick={() => onMode("docked")}
        className="fixed bottom-5 right-5 z-40 flex items-center gap-2.5 rounded-full border border-ink/10 bg-surface/95 py-2 pl-2 pr-4 text-xs font-medium text-ink shadow-[var(--shadow-pop)] backdrop-blur-xl transition-transform hover:-translate-y-0.5"
      >
        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-ink text-[10px] font-bold text-canvas">
          S
        </span>
        Sabi
        {busy ? (
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent" />
        ) : null}
      </button>
    );
  }

  const floating = mode === "floating" && !compact;
  const style = floating
    ? {
        left: rect.x,
        top: rect.y,
        width: rect.w,
        height: rect.h,
      }
    : undefined;

  return (
    <aside
      ref={panelRef}
      style={style}
      aria-label="Sabi, assistant de données"
      className={[
        "z-40 flex flex-col overflow-hidden border border-ink/10 bg-surface/95 text-ink shadow-[var(--shadow-pop)] backdrop-blur-2xl",
        compact
          ? "fixed inset-x-2 bottom-2 top-2 rounded-2xl"
          : "fixed",
        !compact && mode === "docked"
          ? "bottom-3 right-3 top-3 w-[392px] rounded-2xl"
          : "",
        !compact && mode === "maximized" ? "inset-3 rounded-2xl" : "",
        floating ? "rounded-2xl" : "",
        dragging ? "cursor-grabbing transition-none" : "",
        mode === "floating" && !dragging
          ? "transition-[left,top,width,height] duration-150"
          : "",
      ].join(" ")}
    >
      <header
        onPointerDown={startDrag}
        onDoubleClick={() => {
          if (compact) return;
          onMode(mode === "maximized" ? "floating" : "maximized");
        }}
        className={`flex shrink-0 items-center gap-2.5 border-b border-ink/[0.08] px-3 py-2.5 ${
          floating ? "cursor-grab" : ""
        }`}
        title={floating ? "Glisser pour déplacer" : undefined}
      >
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-ink text-[10px] font-bold text-canvas">
          S
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-[13px] font-semibold leading-tight">
            Sabi
          </p>
          <p className="truncate text-[10.5px] text-muted">
            {busy
              ? `analyse en cours${elapsed > 0 ? ` · ${elapsed} s` : "…"}`
              : messages.length > 1
                ? `${Math.ceil((messages.length - 1) / 2)} échange${Math.ceil((messages.length - 1) / 2) > 1 ? "s" : ""}${context ? ` · ${context}` : ""}`
                : context ?? "sources du registre"}
          </p>
        </div>

        <div className="flex items-center gap-0.5">
          <IconButton
            label={showHistory ? "Retour à la conversation" : "Conversations"}
            onClick={() => {
              setShowHistory((current) => !current);
              setEditingId(null);
              setConfirmDeleteId(null);
            }}
          >
            <path d="M4 6h16M4 12h16M4 18h16" />
          </IconButton>
          <IconButton
            label="Nouvelle conversation"
            onClick={() => {
              setShowHistory(false);
              onReset();
            }}
          >
            <path d="M4 4v6h6M20 20v-6h-6" />
            <path d="M20 9a8 8 0 0 0-14.5-3L4 8m16 8-1.5 3A8 8 0 0 1 4 15" />
          </IconButton>
          {!compact ? (
            <>
              <IconButton
                label={mode === "docked" ? "Détacher le panneau" : "Ancrer à droite"}
                onClick={() => {
                  if (mode === "docked") detach();
                  else onMode("docked");
                }}
              >
                {mode === "docked" ? (
                  <>
                    <rect x="3" y="4" width="18" height="16" rx="2" />
                    <path d="M14 4v16" />
                    <path d="M17 10l-2 2 2 2" />
                  </>
                ) : (
                  <>
                    <rect x="3" y="4" width="18" height="16" rx="2" />
                    <path d="M14 4v16" />
                  </>
                )}
              </IconButton>
              <IconButton
                label={mode === "maximized" ? "Réduire" : "Agrandir"}
                onClick={() =>
                  onMode(mode === "maximized" ? "floating" : "maximized")
                }
              >
                {mode === "maximized" ? (
                  <>
                    <path d="M9 3v6H3M15 21v-6h6" />
                  </>
                ) : (
                  <>
                    <path d="M8 3H3v5M16 21h5v-5" />
                  </>
                )}
              </IconButton>
            </>
          ) : null}
          <IconButton
            label="Réduire la conversation"
            onClick={() => onMode("minimized")}
          >
            <path d="M5 12h14" />
          </IconButton>
        </div>
      </header>

      {showHistory ? (
        <div className="flex-1 overflow-y-auto px-3 py-3">
          <div className="mb-2 flex items-center justify-between gap-2">
            <p className="text-[10.5px] font-medium uppercase tracking-wide text-muted">
              Conversations
            </p>
            <button
              type="button"
              onClick={onToggleArchived}
              aria-pressed={includeArchived}
              className="rounded-full border border-ink/10 px-2 py-0.5 text-[10px] text-muted transition-colors hover:text-ink"
            >
              {includeArchived
                ? "Masquer les archivées"
                : "Afficher les archivées"}
            </button>
          </div>
          {historyError ? (
            <p
              role="alert"
              className="mb-2 rounded-lg border border-bad/25 bg-bad/[0.07] px-2.5 py-2 text-[11px] text-bad"
            >
              {historyError}
            </p>
          ) : null}
          {conversations.length === 0 ? (
            <p className="rounded-xl border border-dashed border-ink/15 px-3 py-4 text-center text-[11.5px] text-muted">
              Aucune conversation enregistrée.
            </p>
          ) : (
            <ul className="space-y-1.5">
              {conversations.map((conversation) => {
                const active = conversation.thread_id === activeThreadId;
                const title = conversation.title ?? "Conversation sans titre";
                const editing = editingId === conversation.thread_id;
                const confirming = confirmDeleteId === conversation.thread_id;
                return (
                  <li
                    key={conversation.thread_id}
                    className={`rounded-xl border transition-colors ${
                      active
                        ? "border-ink/25 bg-ink/[0.05]"
                        : "border-ink/[0.08] bg-canvas/40"
                    }`}
                  >
                    {editing ? (
                      <form
                        onSubmit={(event) => {
                          event.preventDefault();
                          const nextTitle = editingTitle.trim();
                          if (!nextTitle) return;
                          void Promise.resolve(
                            onRenameConversation?.(
                              conversation.thread_id,
                              nextTitle,
                            ),
                          ).then(() => {
                            setEditingId(null);
                            setEditingTitle("");
                          });
                        }}
                        className="space-y-1.5 p-2"
                      >
                        <label className="sr-only" htmlFor={`rename-${conversation.thread_id}`}>
                          Nouveau titre
                        </label>
                        <input
                          id={`rename-${conversation.thread_id}`}
                          value={editingTitle}
                          onChange={(event) => setEditingTitle(event.target.value)}
                          autoFocus
                          maxLength={200}
                          className={`${inputClass} px-2 py-1.5 text-[12px]`}
                        />
                        <div className="flex gap-1.5">
                          <button
                            type="submit"
                            disabled={!editingTitle.trim()}
                            className="rounded-md bg-ink px-2 py-1 text-[10.5px] font-medium text-canvas disabled:opacity-40"
                          >
                            Enregistrer
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setEditingId(null);
                              setEditingTitle("");
                            }}
                            className="rounded-md border border-ink/10 px-2 py-1 text-[10.5px] text-muted hover:text-ink"
                          >
                            Annuler
                          </button>
                        </div>
                      </form>
                    ) : (
                      <div className="flex items-start gap-1 p-1.5 pl-2.5">
                        <button
                          type="button"
                          onClick={() => {
                            setShowHistory(false);
                            void Promise.resolve(
                              onSelectConversation?.(conversation.thread_id),
                            );
                          }}
                          className="min-w-0 flex-1 py-1 text-left"
                        >
                          <p
                            className="truncate text-[12px] font-medium text-ink"
                            title={title}
                          >
                            {title}
                          </p>
                          <p className="mt-0.5 text-[10px] text-muted">
                            {conversation.turn_count} échange
                            {conversation.turn_count > 1 ? "s" : ""} ·{" "}
                            <span title={conversation.updated_at ?? undefined}>
                              {relativeTime(conversation.updated_at)}
                            </span>
                            {conversation.archived ? " · archivée" : ""}
                          </p>
                        </button>
                        <div className="flex shrink-0 items-center gap-0.5">
                          <IconButton
                            label="Renommer la conversation"
                            onClick={() => {
                              setEditingId(conversation.thread_id);
                              setEditingTitle(title);
                              setConfirmDeleteId(null);
                            }}
                          >
                            <path d="M4 20h4l10.5-10.5-4-4L4 16v4Z" />
                            <path d="m14.5 5.5 4 4" />
                          </IconButton>
                          <IconButton
                            label={
                              conversation.archived
                                ? "Restaurer la conversation"
                                : "Archiver la conversation"
                            }
                            onClick={() => {
                              void Promise.resolve(
                                onArchiveConversation?.(
                                  conversation.thread_id,
                                  !conversation.archived,
                                ),
                              );
                            }}
                          >
                            {conversation.archived ? (
                              <>
                                <path d="M3 12a9 9 0 1 0 3-6.7" />
                                <path d="M3 4v5h5" />
                              </>
                            ) : (
                              <>
                                <rect x="3" y="4" width="18" height="5" rx="1" />
                                <path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9" />
                                <path d="M10 13h4" />
                              </>
                            )}
                          </IconButton>
                          <IconButton
                            label="Supprimer la conversation"
                            onClick={() => setConfirmDeleteId(conversation.thread_id)}
                          >
                            <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13" />
                          </IconButton>
                        </div>
                      </div>
                    )}
                    {confirming ? (
                      <div
                        role="alertdialog"
                        aria-label="Confirmer la suppression"
                        className="mx-2 mb-2 rounded-lg border border-bad/25 bg-bad/[0.06] p-2 text-[11px] text-bad"
                      >
                        <p>
                          Supprimer cette conversation et tous ses messages ?
                          Cette action est irréversible.
                        </p>
                        <div className="mt-1.5 flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => {
                              setConfirmDeleteId(null);
                              void Promise.resolve(
                                onDeleteConversation?.(conversation.thread_id),
                              );
                            }}
                            className="rounded-md bg-bad px-2 py-1 font-medium text-canvas"
                          >
                            Supprimer définitivement
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="rounded-md border border-ink/10 px-2 py-1 text-muted hover:text-ink"
                          >
                            Annuler
                          </button>
                        </div>
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      ) : (
        <div ref={scrollerRef} className="flex-1 space-y-5 overflow-y-auto px-3.5 py-4">
          {messages.map((message) => (
            <ChatBubble
              key={message.id}
              message={message}
              active={message.id === activeId}
              onOpen={() => onOpen(message.id)}
              onSend={onSend}
            />
          ))}

          {busy ? (
            <div className="flex items-center gap-2.5 text-[11px] text-muted">
              <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-ink/[0.07]">
                <span className="flex gap-0.5">
                  <span className="h-1 w-1 animate-pulse rounded-full bg-ink" />
                  <span className="h-1 w-1 animate-pulse rounded-full bg-ink [animation-delay:150ms]" />
                  <span className="h-1 w-1 animate-pulse rounded-full bg-ink [animation-delay:300ms]" />
                </span>
              </span>
              interprétation, requête, réponse
            </div>
          ) : null}
        </div>
      )}

      <form
        onSubmit={(event) => {
          event.preventDefault();
          onSend(question);
        }}
        className="shrink-0 border-t border-ink/[0.08] p-2.5"
      >
        <label htmlFor="chat-question" className="sr-only">
          Votre question
        </label>
        <div className="rounded-xl border border-ink/10 bg-canvas/60 p-1.5 transition-colors focus-within:border-ink/20">
          <textarea
            id="chat-question"
            value={question}
            onChange={(event) => onQuestion(event.target.value)}
            rows={1}
            placeholder="Posez une question, décrivez un objectif…"
            className={`${inputClass} max-h-40 resize-none border-0 bg-transparent px-2 py-1.5 text-[12.5px] leading-relaxed shadow-none focus:shadow-none`}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                onSend(question);
              }
            }}
          />
          <div className="flex items-center justify-between gap-2 px-1 pb-0.5">
            <span className="text-[10px] text-muted/70">
              Entrée envoie · Maj+Entrée nouvelle ligne
            </span>
            <button
              type="submit"
              disabled={busy || question.trim().length < 3}
              aria-label="Envoyer"
              className="flex h-7 w-7 items-center justify-center rounded-lg bg-ink text-canvas transition-all hover:opacity-85 disabled:cursor-not-allowed disabled:bg-ink/10 disabled:text-muted"
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="h-3.5 w-3.5"
                aria-hidden="true"
              >
                <path d="M12 19V5M5 12l7-7 7 7" />
              </svg>
            </button>
          </div>
        </div>
      </form>

      {floating ? (
        <span
          onPointerDown={startResize}
          role="presentation"
          title="Redimensionner"
          className={`absolute bottom-0 right-0 h-4 w-4 cursor-nwse-resize ${resizing ? "bg-ink/10" : ""}`}
        >
          <svg
            viewBox="0 0 16 16"
            className="h-4 w-4 text-ink/25"
            aria-hidden="true"
          >
            <path d="M6 14h8V6" fill="none" stroke="currentColor" strokeWidth="1.2" />
            <path d="M10 14h4v-4" fill="none" stroke="currentColor" strokeWidth="1.2" />
          </svg>
        </span>
      ) : null}
    </aside>
  );
}

function IconButton({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      onClick={onClick}
      className="flex h-7 w-7 items-center justify-center rounded-md text-muted transition-colors hover:bg-ink/[0.08] hover:text-ink"
    >
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="h-3.5 w-3.5"
        aria-hidden="true"
      >
        {children}
      </svg>
    </button>
  );
}

function ChatBubble({
  message,
  active,
  onOpen,
  onSend,
}: {
  message: ChatMessage;
  active: boolean;
  onOpen: () => void;
  onSend: (text: string) => void;
}) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <p className="max-w-[88%] whitespace-pre-wrap rounded-2xl rounded-br-md border border-ink/10 bg-ink/[0.06] px-3.5 py-2.5 text-[12.5px] leading-relaxed text-ink">
          {message.text}
        </p>
      </div>
    );
  }

  const artifact = hasArtifact(message.payload);
  const suggestions =
    message.payload?.status === "done" ? message.payload.suggestions ?? [] : [];

  return (
    <div className="flex gap-2.5">
      <span
        className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-lg text-[9px] font-bold ${
          message.error
            ? "bg-bad/15 text-bad"
            : "bg-ink/[0.07] text-ink"
        }`}
      >
        S
      </span>
      <div className="min-w-0 flex-1 space-y-2">
        {message.error ? (
          <p
            role="alert"
            className="whitespace-pre-wrap rounded-xl border border-bad/25 bg-bad/[0.07] px-3 py-2 text-[12px] leading-relaxed text-bad"
          >
            {message.error}
          </p>
        ) : (
          <div className="rounded-2xl rounded-bl-md border border-ink/[0.08] bg-surface/80 px-3.5 py-2.5 shadow-[var(--shadow-card)]">
            <RichText text={message.text} />
          </div>
        )}

        {message.payload?.status === "done" &&
        message.payload.rewritten_question &&
        message.payload.rewritten_question !== message.payload.question ? (
          <p className="text-[10px] leading-snug text-muted/70">
            relu : {message.payload.rewritten_question}
          </p>
        ) : null}

        {artifact ? (
          <button
            type="button"
            onClick={onOpen}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2 py-1 text-[10.5px] transition-colors ${
              active
                ? "border-ink/20 bg-ink/[0.07] text-ink"
                : "border-ink/10 text-muted hover:border-ink/20 hover:text-ink"
            }`}
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              className="h-3 w-3"
              aria-hidden="true"
            >
              <path d="M4 20V10m5 10V4m5 16v-7m5 7V8" />
            </svg>
            {active ? "affiché au centre" : "voir au centre"}
          </button>
        ) : null}

        {suggestions.length > 0 ? (
          <div className="flex flex-wrap gap-1.5 pt-0.5">
            {suggestions.map((suggestion) => (
              <button
                key={suggestion}
                type="button"
                onClick={() => onSend(suggestion)}
                className="rounded-full border border-ink/10 px-2.5 py-1 text-left text-[10.5px] leading-snug text-muted transition-colors hover:border-ink/20 hover:text-ink"
              >
                {suggestion}
              </button>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}

/** Rendu léger : paragraphes, puces, gras et code inline. */
function RichText({ text }: { text: string }) {
  const blocks = text.split(/\n{2,}/);
  return (
    <div className="space-y-2">
      {blocks.map((block, blockIndex) => {
        const lines = block.split("\n");
        const isList = lines.every((line) => /^\s*[-*]\s+/.test(line));
        if (isList) {
          return (
            <ul key={blockIndex} className="space-y-1">
              {lines.map((line, index) => (
                <li
                  key={index}
                  className="flex gap-2 text-[12.5px] leading-relaxed text-ink/90"
                >
                  <span className="mt-[0.45rem] h-1 w-1 shrink-0 rounded-full bg-muted" />
                  <span>{inline(line.replace(/^\s*[-*]\s+/, ""))}</span>
                </li>
              ))}
            </ul>
          );
        }
        return (
          <p
            key={blockIndex}
            className="whitespace-pre-wrap text-[12.5px] leading-relaxed text-ink/90"
          >
            {inline(block)}
          </p>
        );
      })}
    </div>
  );
}

function inline(text: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean);
  return parts.map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={index} className="font-semibold text-ink">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={index}
          className="rounded bg-ink/[0.08] px-1 py-0.5 font-mono text-[11px] text-ink"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={index}>{part}</span>;
  });
}
