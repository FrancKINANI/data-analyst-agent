#!/usr/bin/env node
// Validation navigateur contre le **vrai fournisseur** (complément de D5).
//
// Le script factice (`browser-validation.mjs`) prouve les états d'erreur, de
// reprise et de supervision avec des fournisseurs simulés. Celui-ci rejoue les
// états qu'un fournisseur réel produit et que le factice ne peut pas prouver :
// texte rédigé par le modèle, suggestions réellement proposées, réponse
// analytique, suivi relatif réécrit et graphique.
//
// Prérequis (aucun n'est lancé par ce script) :
//   1. PostgreSQL Olist en écoute, variables de `.env` exportées ;
//   2. API FastAPI réelle :   PYTHONPATH=src uvicorn api.main:app --port 8010
//   3. interface construite et servie :  API_URL=http://127.0.0.1:8010 \
//        npx next start -p 3012   (après `npm run build`)
//
// Les captures sont écrites dans docs/validation/screenshots/provider-real/.
// Aucun secret n'est lu ni affiché : le script ne parle qu'à l'interface.

import { mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const OUTPUT = fileURLToPath(
  new URL("../../docs/validation/screenshots/provider-real/", import.meta.url),
);
const BASE = process.env.VALIDATION_REAL_URL ?? "http://127.0.0.1:3012";
const PLACEHOLDER = "Posez une question, décrivez un objectif…";
const BUSY = "interprétation, requête, réponse";
const ANSWER_TIMEOUT = 180_000;

const captured = [];
const observed = {};

async function shot(page, name, note) {
  await page.screenshot({ path: `${OUTPUT}${name}.png`, fullPage: true });
  captured.push({ name: `${name}.png`, note });
  console.log(`captured ${name}.png — ${note}`);
}

async function openApp(page) {
  await page.goto(BASE, { waitUntil: "domcontentloaded" });
  await page.getByPlaceholder(PLACEHOLDER).waitFor({ state: "visible", timeout: 60_000 });
}

async function ask(page, question) {
  await page.getByPlaceholder(PLACEHOLDER).fill(question);
  await page.getByRole("button", { name: "Envoyer" }).click();
  // Attendre la fin du tour : l'indicateur d'attente disparaît.
  await page.waitForFunction(
    (busy) => !document.body.innerText.includes(busy),
    BUSY,
    { timeout: ANSWER_TIMEOUT },
  );
  await page.waitForTimeout(400);
}

const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width: 1440, height: 980 },
  deviceScaleFactor: 1,
});

try {
  await mkdir(OUTPUT, { recursive: true });

  // 1. Dialogue général : texte rédigé par le modèle et suggestions ----------
  {
    const page = await context.newPage();
    await openApp(page);
    await ask(page, "bonjour, que peux-tu faire sur ces données ?");
    // La réponse du modèle reste du texte libre : on attend qu'un message
    // substantiel soit rendu dans le panneau, sans figer une phrase.
    await page.waitForFunction(
      (busy) => {
        const panel = document.querySelector('aside');
        return Boolean(
          panel &&
            panel.innerText.length > 300 &&
            !panel.innerText.includes(busy),
        );
      },
      BUSY,
      { timeout: ANSWER_TIMEOUT },
    );

    observed.conversation = {
      panel: (await page.locator("aside").innerText()).slice(0, 1_200),
      suggestions: await page.locator("aside button.rounded-full").allInnerTexts(),
    };

    const forbidden = await page
      .getByText("Compare le revenu total incluant le fret", { exact: false })
      .count();
    if (forbidden !== 0) {
      throw new Error("N2 : une suggestion de mesure combinée est affichée.");
    }
    await shot(page, "01-conversation", "réponse du vrai modèle, suggestions visibles");
    await page.close();
  }

  // 2. Réponse analytique réelle --------------------------------------------
  {
    const page = await context.newPage();
    await openApp(page);
    await ask(page, "compare le revenu du T1 2017 et du T1 2018");
    await page.getByText("Le montant produit passe de").first().waitFor({ timeout: 60_000 });
    await shot(page, "02-analysis-evidence", "comparaison calculée, preuve SQL accessible");

    // 3. Suivi relatif réécrit par le modèle --------------------------------
    await ask(page, "et un trimestre plus tôt ?");
    // Le montant du T4 2016 vient du parcours, pas du modèle : c'est un point
    // d'ancrage sûr. `innerText` évite de matcher un détail replié et caché.
    await page.waitForFunction(
      () =>
        Boolean(document.querySelector('aside')?.innerText.includes("44 518,20")),
      undefined,
      { timeout: 120_000 },
    );
    observed.followup = {
      panel: (await page.locator("aside").innerText()).slice(-1_200),
    };
    await shot(page, "03-followup", "suivi relatif réécrit, périodes T4 2016 → T4 2017");

    // 4. Graphique au centre -------------------------------------------------
    await page.getByText("Revenu comparable par période").first().waitFor({ timeout: 30_000 });
    await page.getByRole("button", { name: "Réduire la conversation" }).click();
    await page.waitForTimeout(600);
    await shot(page, "04-chart", "graphique déclaratif alimenté par la réponse réelle");
    observed.chart = { url: page.url() };
    await page.close();
  }

  // 5. Supervision remplie ---------------------------------------------------
  {
    const page = await context.newPage();
    await page.goto(`${BASE}/monitoring`, { waitUntil: "domcontentloaded" });
    await page.getByText("runs", { exact: false }).first().waitFor({ timeout: 60_000 });
    await page.waitForTimeout(2_000);
    observed.supervision = (await page.locator("main").innerText()).slice(0, 1_500);
    await shot(page, "05-supervision", "runs réels : capacités, durées, traces");
    await page.close();
  }
} finally {
  await context.close();
  await browser.close();
}

console.log(JSON.stringify({ captured, observed }, null, 2));
