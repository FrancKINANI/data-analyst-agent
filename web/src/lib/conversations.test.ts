import { describe, expect, it } from "vitest";

import type { AskDone, AskNeedsInput, ConversationTurn } from "@/lib/api";
import { hydrateConversationTurns } from "@/lib/conversations";

const done: AskDone = {
  status: "done",
  run_id: "run-1",
  question: "compare le revenu",
  response: "Le montant produit augmente.",
  evidence: {},
  result: {},
  trace: {},
};

const clarification: AskNeedsInput = {
  status: "needs_input",
  question: "Précisez la période.",
  run_id: "run-2",
};

describe("hydrateConversationTurns", () => {
  it("reconstruit les messages affichés depuis les réponses conservées", () => {
    const turns: ConversationTurn[] = [
      { index: 1, question: "compare le revenu", response: done },
      { index: 2, question: "le total", response: clarification },
    ];

    const messages = hydrateConversationTurns(turns);

    expect(messages.map((message) => [message.role, message.text])).toEqual([
      ["user", "compare le revenu"],
      ["assistant", "Le montant produit augmente."],
      ["user", "le total"],
      ["assistant", "Précisez la période."],
    ]);
    expect(messages[1].payload).toEqual(done);
    expect(messages[3].payload).toEqual(clarification);
  });

  it("signale explicitement un ancien tour sans réponse d'affichage", () => {
    const messages = hydrateConversationTurns([
      {
        index: 1,
        question: "ancienne question",
        result: { capability: "revenue_comparison" },
      },
    ]);

    expect(messages[1].payload).toBeUndefined();
    expect(messages[1].text).toContain("contenu d'affichage non conservé");
    expect(messages[1].text).toContain("revenue_comparison");
  });
});
