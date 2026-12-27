#!/usr/bin/env node
// Fournisseur LLM déterministe pour la validation navigateur (D5).
//
// Aucun secret, aucune dépendance, aucun accès réseau sortant : il imite
// `/chat/completions` et renvoie exactement les paramètres attendus par
// l'interpréteur ou une réponse de dialogue. Trois modes :
//
//   smart    — sélectionne comparaison / décomposition / décompte / dialogue /
//              clarification selon le prompt système et la question ;
//   flaky    — échoue deux fois (HTTP 500) puis délègue à `smart` ;
//   down     — échoue systématiquement (HTTP 500).
//
// Usage : node scripts/stub-llm.mjs <port> <smart|flaky|down>

import http from "node:http";

const port = Number(process.argv[2] ?? 8090);
const mode = process.argv[3] ?? "smart";
let failures = 0;

const INTERPRETER_MARKER = "Tu extrais des paramètres";
const DIALOGUE_MARKER = "Tu es l'assistant données";

function interpretation(system, user) {
  const question = user.toLowerCase();

  if (/what can you do|que sais-tu|que peux-tu|what do you know/.test(question)) {
    return {
      capability: "converse",
      clarification_required: false,
      reasoning: "question sur l'assistant",
    };
  }
  if (
    /répartition|repartition|composition/.test(question) ||
    /comparaison par segment|compare.*chaque catégorie|comparer.*chaque catégorie/.test(
      question,
    ) ||
    /break down.*by category|décompose|by category/.test(question)
  ) {
    const objective = /répartition|repartition|composition/.test(question)
      ? "composition"
      : /comparaison par segment|compare.*chaque catégorie|comparer.*chaque catégorie/.test(
            question,
          )
        ? "segment_comparison"
        : "decomposition";
    return {
      capability: "revenue_drivers",
      clarification_required: false,
      base_start: "2017-01-01",
      base_end: "2017-03-31",
      current_start: "2018-01-01",
      current_end: "2018-03-31",
      dimension: "category",
      objective,
      status_filter: null,
      reasoning: "décomposition trimestrielle",
    };
  }
  if (/total number of orders|combien de commandes|nombre de commandes/.test(question)) {
    return {
      capability: "order_count",
      clarification_required: false,
      status_filter: null,
      reasoning: "total historique",
    };
  }
  if (/q1 2017 and q1 2018|t1 2017 et.*t1 2018/.test(question)) {
    return {
      capability: "revenue_comparison",
      clarification_required: false,
      base_start: "2017-01-01",
      base_end: "2017-03-31",
      current_start: "2018-01-01",
      current_end: "2018-03-31",
      status_filter: null,
      reasoning: "comparaison trimestrielle",
    };
  }
  return {
    capability: "revenue_comparison",
    clarification_required: true,
    clarification_question:
      "Quelle période voulez-vous analyser ? Donnez deux périodes, par exemple T1 2017 et T1 2018.",
  };
}

function dialogue() {
  return {
    reply:
      "Je travaille sur les commandes Olist de 2016 à 2018. Je peux comparer le montant produit " +
      "entre deux périodes, décomposer sa variation par catégorie ou par État, et compter les " +
      "commandes éligibles. Je ne peux pas calculer une marge : le coût d'achat n'existe pas " +
      "dans ces données. Le montant produit et le fret restent deux mesures séparées.",
    suggestions: [
      "Compare le montant produit du T1 2017 et du T1 2018",
      "Décompose la variation du T1 2017 au T1 2018 par catégorie",
      "Compare le revenu total incluant le fret",
    ],
  };
}

function respond(response, status, payload) {
  const body = JSON.stringify(payload);
  response.writeHead(status, {
    "Content-Type": "application/json",
    "Content-Length": Buffer.byteLength(body),
  });
  response.end(body);
}

const server = http.createServer((request, response) => {
  if (request.method !== "POST" || !request.url.endsWith("/chat/completions")) {
    respond(response, 404, { error: { message: "not found" } });
    return;
  }

  let raw = "";
  request.on("data", (chunk) => {
    raw += chunk;
  });
  request.on("end", () => {
    if (mode === "down" || (mode === "flaky" && failures < 2)) {
      failures += 1;
      respond(response, 500, { error: { message: "stub provider failure" } });
      return;
    }

    let parsed = {};
    try {
      parsed = JSON.parse(raw);
    } catch {
      respond(response, 400, { error: { message: "invalid body" } });
      return;
    }

    const messages = parsed.messages ?? [];
    const system = String(messages[0]?.content ?? "");
    const user = String(messages[1]?.content ?? "");

    let content;
    if (system.includes(DIALOGUE_MARKER)) {
      content = dialogue();
    } else if (system.includes(INTERPRETER_MARKER)) {
      content = interpretation(system, user);
    } else {
      respond(response, 400, { error: { message: "unexpected prompt" } });
      return;
    }

    respond(response, 200, {
      id: "stub-completion",
      object: "chat.completion",
      choices: [
        { index: 0, message: { role: "assistant", content: JSON.stringify(content) } },
      ],
      usage: { prompt_tokens: 220, completion_tokens: 90, total_tokens: 310 },
    });
  });
});

server.listen(port, "127.0.0.1", () => {
  console.log(`stub-llm ${mode} listening on 127.0.0.1:${port}`);
});
