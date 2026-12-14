#!/usr/bin/env node
// Validation navigateur de la feature 003 (D5).
//
// Trois applications Next.js pointent vers trois API distinctes :
//   3012 → API 8012 → fournisseur factice `smart` (réponse, graphique, clarification)
//   3013 → API 8013 → fournisseur factice `down`  (panne fournisseur)
//   3014 → API 8014 → fournisseur factice `flaky` (deux 500 puis succès)
//
// Les captures sont écrites dans docs/validation/screenshots/feature-003/.
// Aucun secret n'est affiché : le fournisseur est local et factice.

import { mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const OUTPUT = fileURLToPath(
  new URL("../../docs/validation/screenshots/feature-003/", import.meta.url),
);
const MAIN = process.env.VALIDATION_MAIN_URL ?? "http://127.0.0.1:3012";
const DOWN = process.env.VALIDATION_DOWN_URL ?? "http://127.0.0.1:3013";
const FLAKY = process.env.VALIDATION_FLAKY_URL ?? "http://127.0.0.1:3014";
const QUESTION = "Posez une question, décrivez un objectif…";

const captured = [];

async function shot(page, name, note) {
  await page.screenshot({ path: `${OUTPUT}${name}.png`, fullPage: true });
  captured.push({ name: `${name}.png`, note });
  console.log(`captured ${name}.png — ${note}`);
}

async function ask(page, question) {
  const input = page.getByPlaceholder(QUESTION);
  await input.waitFor({ state: "visible", timeout: 30_000 });
  await input.fill(question);
  await page.getByRole("button", { name: "Envoyer" }).click();
}

async function openApp(page, base) {
  await page.goto(base, { waitUntil: "domcontentloaded" });
  await page.getByPlaceholder(QUESTION).waitFor({ state: "visible", timeout: 60_000 });
}

const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width: 1440, height: 980 },
  deviceScaleFactor: 1,
});

try {
  await mkdir(OUTPUT, { recursive: true });

  // 1. Conversation générale -------------------------------------------------
  {
    const page = await context.newPage();
    await openApp(page, MAIN);
    await ask(page, "What can you do?");
    await page.getByText("Je travaille sur les commandes Olist").first().waitFor({
      timeout: 60_000,
    });
    // N2 : la suggestion « revenu total incluant le fret » doit être filtrée.
    const dropped = await page
      .getByText("Compare le revenu total incluant le fret")
      .count();
    if (dropped !== 0) {
      throw new Error("N2 : une suggestion non exécutable est encore affichée.");
    }
    await shot(page, "01-conversation", "dialogue ancré, suggestions exécutables seulement");
    await page.close();
  }

  // 2 et 3. Réponse analytique avec preuve, puis graphique au centre ---------
  {
    const page = await context.newPage();
    await openApp(page, MAIN);
    await ask(page, "Compare revenue between Q1 2017 and Q1 2018.");
    await page.getByText("Le montant produit passe de").first().waitFor({
      timeout: 90_000,
    });
    await shot(page, "02-analysis-evidence", "comparaison, preuve SQL accessible");

    // Le centre s'ouvre dès qu'un graphique existe ; on réduit le panneau pour
    // capturer le graphique seul, sans dupliquer la réponse.
    await page
      .getByText("Revenu comparable par période")
      .first()
      .waitFor({ timeout: 30_000 });
    await page.getByRole("button", { name: "Réduire la conversation" }).click();
    await page.waitForTimeout(500);
    await shot(page, "03-chart", "graphique déclaratif rendu par l'interface");
    await page.close();
  }

  // 4. Clarification ---------------------------------------------------------
  {
    const page = await context.newPage();
    await openApp(page, MAIN);
    await ask(page, "Show revenue by state");
    await page.getByText("Quelle période voulez-vous analyser ?").first().waitFor({
      timeout: 60_000,
    });
    await shot(page, "04-clarification", "question incomplète : clarification, aucun chiffre inventé");
    await page.close();
  }

  // 5. Panne fournisseur -----------------------------------------------------
  {
    const page = await context.newPage();
    await openApp(page, DOWN);
    await ask(page, "Compare revenue between Q1 2017 and Q1 2018.");
    await page
      .getByText(/fournisseur|503|panne|indisponible/i)
      .first()
      .waitFor({ timeout: 90_000 });
    await shot(page, "05-provider-error", "panne fournisseur : erreur brute, aucun chiffre");
    await page.close();
  }

  // 6. Reprise après échec transitoire --------------------------------------
  {
    const page = await context.newPage();
    await openApp(page, FLAKY);
    await ask(page, "Compare revenue between Q1 2017 and Q1 2018.");
    await page.getByText("Le montant produit passe de").first().waitFor({
      timeout: 120_000,
    });
    await shot(page, "06-retry-success", "deux échecs transitoires puis réponse complète");

    const runLink = page.getByRole("link", { name: /supervision|voir le run|trace/i }).first();
    if ((await runLink.count()) > 0) {
      await runLink.click();
    } else {
      await page.goto(`${FLAKY}/monitoring`, { waitUntil: "domcontentloaded" });
    }
    await page.getByText("Runs", { exact: false }).first().waitFor({ timeout: 30_000 });
    await page.waitForTimeout(1_500);
    await shot(page, "07-retry-supervision", "run tracé, tentatives visibles dans la chronologie");
    await page.close();
  }

  // 8. Supervision remplie ---------------------------------------------------
  {
    const page = await context.newPage();
    await page.goto(`${MAIN}/monitoring`, { waitUntil: "domcontentloaded" });
    await page.getByText("runs", { exact: false }).first().waitFor({ timeout: 60_000 });
    await page.waitForTimeout(2_000);
    await shot(page, "08-supervision", "liste des runs, indicateurs et détail");
    await page.close();
  }
} finally {
  await context.close();
  await browser.close();
}

console.log(JSON.stringify({ captured }, null, 2));
