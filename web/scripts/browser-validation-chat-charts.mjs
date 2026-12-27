#!/usr/bin/env node
// Validation navigateur du chat : exemples composition / comparaison par
// segment et rendu des graphiques multi-séries dans l'espace d'analyse.
//
// Prérequis (aucun n'est lancé par ce script) :
//   1. PostgreSQL Olist en écoute et variables de `.env` exportées ;
//   2. fournisseur factice `smart` : node web/scripts/stub-llm.mjs 8090 smart ;
//   3. API FastAPI pointée vers ce fournisseur ;
//   4. interface construite et servie (`npm run build` puis `next start`).
//
// Les captures sont écrites dans docs/validation/screenshots/chat-charts/.
// Aucun secret n'est lu ni affiché.

import { mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const OUTPUT = fileURLToPath(
  new URL("../../docs/validation/screenshots/chat-charts/", import.meta.url),
);
const BASE = process.env.VALIDATION_CHAT_CHARTS_URL ?? "http://127.0.0.1:3015";
const PLACEHOLDER = "Posez une question, décrivez un objectif…";
const BUSY = "interprétation, requête, réponse";
const ANSWER_TIMEOUT = 90_000;

const captured = [];
const observed = {};

async function shot(page, name, note) {
  await page.screenshot({ path: `${OUTPUT}${name}.png`, fullPage: true });
  captured.push({ name: `${name}.png`, note });
  console.log(`captured ${name}.png — ${note}`);
}

async function waitForAnswer(page) {
  await page.waitForFunction(
    (busy) => !document.body.innerText.includes(busy),
    BUSY,
    { timeout: ANSWER_TIMEOUT },
  );
  await page.waitForTimeout(400);
}

async function countBars(page) {
  return page.locator("main svg .recharts-rectangle").count();
}

async function tableRows(page, title) {
  const chart = page.locator("main section", { hasText: title }).first();
  await chart.locator("details summary").click();
  return chart.locator("details tbody tr").count();
}

const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width: 1440, height: 980 },
  deviceScaleFactor: 1,
});

try {
  await mkdir(OUTPUT, { recursive: true });

  // 1. Exemples visibles dans l'interface du chat ----------------------------
  {
    const page = await context.newPage();
    const errors = [];
    page.on("console", (message) => {
      if (message.type() === "error") errors.push(message.text());
    });
    page.on("pageerror", (error) => errors.push(String(error)));

    await page.goto(BASE, { waitUntil: "domcontentloaded" });
    await page.getByPlaceholder(PLACEHOLDER).waitFor({ state: "visible", timeout: 60_000 });
    for (const label of ["Voir la composition", "Comparer par segment"]) {
      await page.getByRole("button", { name: new RegExp(label) }).waitFor({
        state: "visible",
        timeout: 30_000,
      });
    }
    observed.examples = await page
      .locator("main button")
      .filter({ hasText: /Comparer deux périodes|Expliquer une variation|Voir la composition|Comparer par segment|Comprendre les données/ })
      .allInnerTexts();
    await shot(page, "01-examples", "exemples de composition et de comparaison par segment visibles");
    if (errors.length > 0) {
      throw new Error(`Erreurs navigateur sur l'accueil : ${errors.join(" | ")}`);
    }
    await page.close();
  }

  // 2. Exemple « Voir la composition » → stacked_bar -------------------------
  {
    const page = await context.newPage();
    const errors = [];
    page.on("console", (message) => {
      if (message.type() === "error") errors.push(message.text());
    });
    page.on("pageerror", (error) => errors.push(String(error)));

    await page.goto(BASE, { waitUntil: "domcontentloaded" });
    await page.getByPlaceholder(PLACEHOLDER).waitFor({ state: "visible", timeout: 60_000 });
    await page.getByRole("button", { name: /Voir la composition/ }).click();
    await page
      .getByRole("heading", { name: "Composition du revenu par segment" })
      .waitFor({ state: "visible", timeout: ANSWER_TIMEOUT });
    await waitForAnswer(page);

    const title = "Composition du revenu par segment";
    await page.locator("main svg.recharts-surface").first().waitFor({ state: "visible", timeout: 30_000 });
    const footer = await page.locator("main footer").first().innerText();
    if (!footer.includes("barres empilées")) {
      throw new Error(`Composition : pied de graphique inattendu (${footer}).`);
    }
    const bars = await countBars(page);
    if (bars < 2) {
      throw new Error(`Composition : ${bars} rectangle(s) SVG rendu(s).`);
    }
    const legend = await page
      .getByRole("list", { name: "Légende des séries" })
      .first()
      .locator("li")
      .allInnerTexts();
    const rows = await tableRows(page, title);
    observed.composition = {
      title,
      footer,
      bars,
      legendItems: legend.length,
      tableRows: rows,
      bodyHasStacked: (await page.locator("main").innerText()).includes("barres empilées"),
    };
    await shot(page, "02-chat-composition-stacked", "chat → graphique en barres empilées");
    if (errors.length > 0) {
      throw new Error(`Erreurs navigateur sur la composition : ${errors.join(" | ")}`);
    }
    await page.close();
  }

  // 3. Question libre « comparaison par segment » → grouped_bar --------------
  {
    const page = await context.newPage();
    const errors = [];
    page.on("console", (message) => {
      if (message.type() === "error") errors.push(message.text());
    });
    page.on("pageerror", (error) => errors.push(String(error)));

    await page.goto(BASE, { waitUntil: "domcontentloaded" });
    const input = page.getByPlaceholder(PLACEHOLDER);
    await input.waitFor({ state: "visible", timeout: 60_000 });
    await input.fill(
      "compare le revenu de chaque catégorie entre le T1 2017 et le T1 2018",
    );
    await page.getByRole("button", { name: "Envoyer" }).click();
    await page
      .getByRole("heading", { name: "Revenu par segment et par période" })
      .waitFor({ state: "visible", timeout: ANSWER_TIMEOUT });
    await waitForAnswer(page);

    const title = "Revenu par segment et par période";
    await page.locator("main svg.recharts-surface").first().waitFor({ state: "visible", timeout: 30_000 });
    const footer = await page.locator("main footer").first().innerText();
    if (!footer.includes("barres groupées")) {
      throw new Error(`Comparaison par segment : pied de graphique inattendu (${footer}).`);
    }
    const bars = await countBars(page);
    if (bars < 4) {
      throw new Error(`Comparaison par segment : ${bars} rectangle(s) SVG rendu(s).`);
    }
    const legend = await page
      .getByRole("list", { name: "Légende des séries" })
      .first()
      .locator("li")
      .allInnerTexts();
    const rows = await tableRows(page, title);
    observed.segmentComparison = {
      title,
      footer,
      bars,
      legendItems: legend.length,
      tableRows: rows,
      hasReferenceAndCurrent:
        legend.join(" ").includes("Référence") && legend.join(" ").includes("Comparée"),
    };
    await shot(page, "03-chat-segment-comparison-grouped", "chat → graphique en barres groupées");
    if (errors.length > 0) {
      throw new Error(`Erreurs navigateur sur la comparaison : ${errors.join(" | ")}`);
    }
    await page.close();
  }
} finally {
  await context.close();
  await browser.close();
}

console.log(JSON.stringify({ captured, observed }, null, 2));
