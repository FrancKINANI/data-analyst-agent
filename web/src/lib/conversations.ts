import type { AskResponse, ConversationTurn } from "@/lib/api";

export type HydratedMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  payload?: AskResponse;
};

/**
 * Reconstruit le fil affiché depuis les tours conservés par l'API.
 * Les tours antérieurs à la conservation de la réponse d'affichage restent
 * visibles avec une mention explicite, sans inventer de contenu.
 */
export function hydrateConversationTurns(
  turns: ConversationTurn[],
): HydratedMessage[] {
  const messages: HydratedMessage[] = [];
  for (const turn of turns) {
    messages.push({
      id: `u-${turn.index}`,
      role: "user",
      text: turn.question,
    });
    const payload = turn.response ?? undefined;
    let text: string;
    if (payload) {
      text = payload.status === "needs_input" ? payload.question : payload.response;
    } else {
      const capability =
        typeof turn.result?.capability === "string"
          ? ` (${turn.result.capability})`
          : "";
      text = `Réponse enregistrée${capability} — contenu d'affichage non conservé pour ce tour.`;
    }
    messages.push({
      id: `a-${turn.index}`,
      role: "assistant",
      text,
      payload,
    });
  }
  return messages;
}
