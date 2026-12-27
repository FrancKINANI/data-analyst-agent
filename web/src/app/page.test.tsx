// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import WorkspacePage from "./page";
import type { AskDone, ConversationDetail, ConversationSummary } from "@/lib/api";

const api = vi.hoisted(() => ({
  ask: vi.fn(),
  deleteConversation: vi.fn(),
  getConversation: vi.fn(),
  getSources: vi.fn(),
  listConversations: vi.fn(),
  updateConversation: vi.fn(),
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, ...api };
});

const done: AskDone = {
  status: "done",
  run_id: "run-1",
  question: "décris les données",
  response: "Trois tables décrivent les commandes.",
  evidence: {},
  result: {},
  trace: {},
};

const summary: ConversationSummary = {
  thread_id: "thread-existant",
  title: "Décrire les données",
  summary: null,
  archived: false,
  updated_at: "2026-12-26 10:00:00",
  turn_count: 1,
};

const detail: ConversationDetail = {
  thread_id: "thread-existant",
  title: "Décrire les données",
  summary: null,
  archived: false,
  updated_at: "2026-12-26 10:00:00",
  turns: [
    {
      index: 1,
      question: "décris les données",
      response: done,
    },
  ],
};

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

beforeEach(() => {
  vi.stubGlobal("crypto", {
    ...(globalThis.crypto ?? {}),
    randomUUID: () => "thread-nouveau",
  });
  api.ask.mockReset();
  api.deleteConversation.mockReset();
  api.getConversation.mockReset();
  api.getSources.mockReset();
  api.listConversations.mockReset();
  api.updateConversation.mockReset();
  api.getSources.mockResolvedValue({ rows: [] });
  api.listConversations.mockResolvedValue({ conversations: [summary] });
  api.getConversation.mockResolvedValue(detail);
  window.history.replaceState(null, "", "/");
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("WorkspacePage — reprise et cycle de vie", () => {
  it("reprend la conversation désignée par l'URL après rechargement", async () => {
    window.history.replaceState(null, "", "/?thread=thread-existant");
    render(<WorkspacePage />);

    expect(
      await screen.findByText("Trois tables décrivent les commandes."),
    ).toBeTruthy();
    expect(screen.getByText("décris les données")).toBeTruthy();
    expect(api.getConversation).toHaveBeenCalledWith("thread-existant");
    expect(api.listConversations).toHaveBeenCalledWith(false);
  });

  it("persiste le fil sélectionné après une réponse et rafraîchit la liste", async () => {
    api.ask.mockResolvedValue(done);
    render(<WorkspacePage />);

    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "décris les données" },
    });
    fireEvent.submit(screen.getByRole("textbox").closest("form")!);

    expect(
      await screen.findByText("Trois tables décrivent les commandes."),
    ).toBeTruthy();
    expect(api.ask).toHaveBeenCalledWith(
      "décris les données",
      "thread-nouveau",
    );
    expect(window.location.search).toBe("?thread=thread-nouveau");
    await vi.waitFor(() => {
      expect(api.listConversations).toHaveBeenCalledWith(false);
    });
  });

  it("ignore la réponse en vol si un autre fil est sélectionné entre-temps", async () => {
    let resolveAsk!: (value: AskDone) => void;
    api.ask.mockReturnValue(
      new Promise<AskDone>((resolve) => {
        resolveAsk = resolve;
      }),
    );
    render(<WorkspacePage />);

    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "décris les données" },
    });
    fireEvent.submit(screen.getByRole("textbox").closest("form")!);
    await vi.waitFor(() => {
      expect(api.ask).toHaveBeenCalledWith(
        "décris les données",
        "thread-nouveau",
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "Conversations" }));
    fireEvent.click(await screen.findByText("Décrire les données"));
    expect(
      await screen.findByText("Trois tables décrivent les commandes."),
    ).toBeTruthy();
    expect(window.location.search).toBe("?thread=thread-existant");

    const callsBefore = api.listConversations.mock.calls.length;
    resolveAsk({ ...done, response: "Réponse du fil quitté." });
    await vi.waitFor(() => {
      expect(api.listConversations).toHaveBeenCalledTimes(callsBefore + 1);
    });
    expect(screen.queryByText("Réponse du fil quitté.")).toBeNull();
    expect(
      screen.getByText("Trois tables décrivent les commandes."),
    ).toBeTruthy();
  });

  it("supprime la conversation active et revient à un fil vierge", async () => {
    window.history.replaceState(null, "", "/?thread=thread-existant");
    api.deleteConversation.mockResolvedValue({
      deleted: true,
      thread_id: "thread-existant",
    });
    render(<WorkspacePage />);
    await screen.findByText("Trois tables décrivent les commandes.");

    fireEvent.click(screen.getByRole("button", { name: "Conversations" }));
    fireEvent.click(
      screen.getByRole("button", { name: "Supprimer la conversation" }),
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Supprimer définitivement" }),
    );

    await vi.waitFor(() => {
      expect(api.deleteConversation).toHaveBeenCalledWith("thread-existant");
    });
    await vi.waitFor(() => {
      expect(window.location.search).toBe("");
    });
    expect(
      screen.queryByText("Trois tables décrivent les commandes."),
    ).toBeNull();
  });

  it("renomme et archive depuis l'historique puis recharge la liste", async () => {
    api.updateConversation.mockResolvedValue({
      thread_id: "thread-existant",
      title: "Nouveau titre",
      archived: true,
      updated_at: "2026-12-26 11:00:00",
    });
    render(<WorkspacePage />);

    fireEvent.click(screen.getByRole("button", { name: "Conversations" }));
    await screen.findByText("Décrire les données");
    fireEvent.click(
      screen.getByRole("button", { name: "Renommer la conversation" }),
    );
    fireEvent.change(screen.getByLabelText("Nouveau titre"), {
      target: { value: "Nouveau titre" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer" }));

    await vi.waitFor(() => {
      expect(api.updateConversation).toHaveBeenCalledWith(
        "thread-existant",
        { title: "Nouveau titre" },
      );
    });
    await vi.waitFor(() => {
      expect(api.listConversations).toHaveBeenCalledTimes(2);
    });
    await vi.waitFor(() => {
      expect(screen.queryByLabelText("Nouveau titre")).toBeNull();
    });

    fireEvent.click(
      screen.getByRole("button", { name: "Archiver la conversation" }),
    );
    await vi.waitFor(() => {
      expect(api.updateConversation).toHaveBeenCalledWith(
        "thread-existant",
        { archived: true },
      );
    });
    await vi.waitFor(() => {
      expect(api.listConversations).toHaveBeenLastCalledWith(false);
    });
  });
});
