// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { ChatPanel, type ChatMessage, type PanelMode } from "./chat-panel";
import type { AskDone, AskNeedsInput } from "@/lib/api";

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
  };
  return render(<ChatPanel {...props} />);
}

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
