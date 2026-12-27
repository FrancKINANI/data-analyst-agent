// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { ChatPanel, type ChatMessage, type PanelMode } from "./chat-panel";
import type { AskDone, AskNeedsInput, ConversationSummary } from "@/lib/api";

afterEach(cleanup);

beforeAll(() => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: (query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    }),
  });
  Element.prototype.scrollTo = () => {};
});

const done: AskDone = {
  status: "done",
  run_id: "run-1",
  question: "compare le revenu du T1 2017 et du T1 2018",
  response: "Le montant produit augmente.",
  evidence: { sql_query: "SELECT 1" },
  result: { valeur_principale: "1 000 BRL", unite: "BRL" },
  trace: {},
  charts: [
    {
      type: "bar",
      title: "Revenu",
      x: { label: "Période", type: "category" },
      y: { label: "Revenu", unit: "BRL" },
      series: [{ name: "revenue", points: [{ label: "T1", value: 1, emphasis: "neutral" }] }],
    },
  ],
};

const clarification: AskNeedsInput = {
  status: "needs_input",
  question: "Précisez la période du décompte.",
  run_id: "run-2",
};

function mount(overrides: {
  messages?: ChatMessage[];
  busy?: boolean;
  onSend?: (text: string) => void;
  onOpen?: (id: string) => void;
  onMode?: (mode: PanelMode) => void;
  mode?: PanelMode;
  activeId?: string | null;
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
  const props = {
    messages: overrides.messages ?? [
      { id: "welcome", role: "assistant" as const, text: "Bonjour, moi c'est Sabi." },
    ],
    activeId: overrides.activeId ?? null,
    busy: overrides.busy ?? false,
    elapsed: 0,
    question: "",
    onQuestion: () => {},
    onSend: overrides.onSend ?? (() => {}),
    onReset: () => {},
    onOpen: overrides.onOpen ?? (() => {}),
    mode: overrides.mode ?? ("docked" as PanelMode),
    onMode: overrides.onMode ?? (() => {}),
    context: "Olist · 2016 → 2018",
    conversations: overrides.conversations,
    includeArchived: overrides.includeArchived,
    onToggleArchived: overrides.onToggleArchived,
    activeThreadId: overrides.activeThreadId,
    onSelectConversation: overrides.onSelectConversation,
    onRenameConversation: overrides.onRenameConversation,
    onArchiveConversation: overrides.onArchiveConversation,
    onDeleteConversation: overrides.onDeleteConversation,
    historyError: overrides.historyError,
  };
  return render(<ChatPanel {...props} />);
}

const historyRows: ConversationSummary[] = [
  {
    thread_id: "thread-1",
    title: "Revenu T1 comparé",
    summary: null,
    archived: false,
    updated_at: "2026-12-26 10:00:00",
    turn_count: 2,
  },
  {
    thread_id: "thread-2",
    title: null,
    summary: null,
    archived: false,
    updated_at: "2026-12-25 10:00:00",
    turn_count: 0,
  },
];

describe("ChatPanel — états de la conversation", () => {
  it("affiche l'accueil vide", () => {
    mount({});
    expect(screen.getByText("Bonjour, moi c'est Sabi.")).toBeTruthy();
    expect(screen.getAllByText("Sabi").length).toBeGreaterThan(0);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("affiche une demande de clarification sans artefact", () => {
    mount({
      messages: [
        { id: "u1", role: "user", text: "le total des commandes" },
        {
          id: "a1",
          role: "assistant",
          text: clarification.question,
          payload: clarification,
        },
      ],
    });

    expect(screen.getByText("Précisez la période du décompte.")).toBeTruthy();
    expect(screen.queryByText("voir au centre")).toBeNull();
  });

  it("propose le centre uniquement pour une réponse avec graphique", () => {
    const onOpen = vi.fn();
    mount({
      activeId: null,
      messages: [
        { id: "u1", role: "user", text: "compare" },
        { id: "a1", role: "assistant", text: done.response, payload: done },
      ],
      onOpen,
    });

    fireEvent.click(screen.getByText("voir au centre"));
    expect(onOpen).toHaveBeenCalledWith("a1");
  });

  it("affiche un état d'erreur stable et lisible", () => {
    mount({
      messages: [
        {
          id: "e1",
          role: "assistant",
          text: "",
          error: "Le fournisseur a refusé la requête (HTTP 500).",
        },
      ],
    });

    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain("HTTP 500");
  });

  it("envoie une suggestion au clic", () => {
    const onSend = vi.fn();
    mount({
      onSend,
      messages: [
        {
          id: "a1",
          role: "assistant",
          text: done.response,
          payload: { ...done, suggestions: ["compare le T1 2017 et le T1 2018"] },
        },
      ],
    });

    fireEvent.click(screen.getByText("compare le T1 2017 et le T1 2018"));
    expect(onSend).toHaveBeenCalledWith("compare le T1 2017 et le T1 2018");
  });

  it("réduit le panneau en pastille", () => {
    const onMode = vi.fn();
    mount({ onMode });

    fireEvent.click(
      screen.getByRole("button", { name: "Réduire la conversation" }),
    );
    expect(onMode).toHaveBeenCalledWith("minimized");
  });

  it("se réduit puis revient depuis la pastille", () => {
    mount({ mode: "minimized" });
    expect(screen.getAllByText("Sabi").length).toBeGreaterThan(0);
    expect(screen.queryByRole("textbox")).toBeNull();
  });
});

describe("ChatPanel — historique des conversations", () => {
  it("liste les conversations et reprend celle sélectionnée", async () => {
    const onSelectConversation = vi.fn();
    mount({ conversations: historyRows, onSelectConversation });

    fireEvent.click(screen.getByRole("button", { name: "Conversations" }));
    expect(screen.getByText("Revenu T1 comparé")).toBeTruthy();
    expect(screen.getByText("Conversation sans titre")).toBeTruthy();
    expect(screen.getByText(/2 échanges/)).toBeTruthy();

    fireEvent.click(screen.getByText("Revenu T1 comparé"));
    await vi.waitFor(() => {
      expect(onSelectConversation).toHaveBeenCalledWith("thread-1");
    });
    expect(screen.getByText("Bonjour, moi c'est Sabi.")).toBeTruthy();
  });

  it("affiche l'état vide et une erreur d'historique", () => {
    mount({ conversations: [], historyError: "API injoignable." });

    fireEvent.click(screen.getByRole("button", { name: "Conversations" }));
    expect(screen.getByText("Aucune conversation enregistrée.")).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain("API injoignable.");
  });

  it("renomme une conversation depuis la liste", async () => {
    const onRenameConversation = vi.fn().mockResolvedValue(undefined);
    mount({ conversations: historyRows, onRenameConversation });

    fireEvent.click(screen.getByRole("button", { name: "Conversations" }));
    fireEvent.click(
      screen.getAllByRole("button", { name: "Renommer la conversation" })[0],
    );
    const input = screen.getByLabelText("Nouveau titre");
    fireEvent.change(input, { target: { value: "  Marge T1  " } });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer" }));

    await vi.waitFor(() => {
      expect(onRenameConversation).toHaveBeenCalledWith(
        "thread-1",
        "Marge T1",
      );
    });
  });

  it("archive, restaure et bascule les archivées", async () => {
    const onArchiveConversation = vi.fn().mockResolvedValue(undefined);
    const onToggleArchived = vi.fn();
    mount({
      conversations: [
        ...historyRows,
        { ...historyRows[0], thread_id: "thread-3", archived: true },
      ],
      onArchiveConversation,
      onToggleArchived,
    });

    fireEvent.click(screen.getByRole("button", { name: "Conversations" }));
    fireEvent.click(
      screen.getAllByRole("button", { name: "Archiver la conversation" })[0],
    );
    await vi.waitFor(() => {
      expect(onArchiveConversation).toHaveBeenCalledWith("thread-1", true);
    });

    fireEvent.click(
      screen.getByRole("button", { name: "Restaurer la conversation" }),
    );
    await vi.waitFor(() => {
      expect(onArchiveConversation).toHaveBeenCalledWith("thread-3", false);
    });

    fireEvent.click(
      screen.getByRole("button", { name: "Afficher les archivées" }),
    );
    expect(onToggleArchived).toHaveBeenCalledTimes(1);
  });

  it("demande confirmation avant de supprimer", async () => {
    const onDeleteConversation = vi.fn().mockResolvedValue(undefined);
    mount({ conversations: historyRows, onDeleteConversation });

    fireEvent.click(screen.getByRole("button", { name: "Conversations" }));
    fireEvent.click(
      screen.getAllByRole("button", { name: "Supprimer la conversation" })[0],
    );
    expect(screen.getByRole("alertdialog").textContent).toContain(
      "irréversible",
    );
    fireEvent.click(screen.getByRole("button", { name: "Annuler" }));
    expect(onDeleteConversation).not.toHaveBeenCalled();

    fireEvent.click(
      screen.getAllByRole("button", { name: "Supprimer la conversation" })[0],
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Supprimer définitivement" }),
    );
    await vi.waitFor(() => {
      expect(onDeleteConversation).toHaveBeenCalledWith("thread-1");
    });
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });
});
