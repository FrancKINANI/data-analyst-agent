// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it } from "vitest";

import type { ChartSpec } from "@/lib/api";
import { MultiSeriesBarChart } from "./multi-series-bar-chart";

afterEach(cleanup);

beforeAll(() => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: (query: string) => ({
      matches: query.includes("prefers-reduced-motion"),
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    }),
  });
});

const spec: ChartSpec = {
  type: "grouped_bar",
  title: "Revenu par segment et par période",
  subtitle: "par catégorie (v1) — 2017 vs 2018",
  x: { label: "catégorie", type: "category" },
  y: { label: "revenu produits", unit: "BRL" },
  series: [
    {
      name: "Référence",
      points: [
        { label: "A", value: 100 },
        { label: "catégorie inconnue", value: 10 },
      ],
    },
    {
      name: "Comparée",
      points: [
        { label: "A", value: 150 },
        { label: "catégorie inconnue", value: 15 },
      ],
    },
  ],
  source: "olist_postgres",
};

describe("MultiSeriesBarChart — enveloppe accessible et parité", () => {
  it("affiche titre, sous-titre, légende, résumé et tableau multi-séries", () => {
    render(<MultiSeriesBarChart spec={spec} />);

    expect(screen.getByText("Revenu par segment et par période")).toBeTruthy();
    expect(screen.getByText("par catégorie (v1) — 2017 vs 2018")).toBeTruthy();
    expect(
      screen.getByText("2 catégories · 2 séries · revenu produits"),
    ).toBeTruthy();
    expect(
      screen.getByText(
        "Revenu par segment et par période : 2 catégories, 2 séries, revenu produits en BRL, valeurs de 10,00 à 150,00, seau inconnu présent.",
      ),
    ).toBeTruthy();

    const legend = screen.getByRole("list", { name: "Légende des séries" });
    expect(legend.textContent).toContain("Référence");
    expect(legend.textContent).toContain("Comparée");

    const summary = screen.getByText("Voir les données en tableau (2 catégories)");
    expect(summary.closest("details")).toBeTruthy();
    expect(screen.getByRole("table")).toBeTruthy();
    expect(
      screen.getByRole("columnheader", { name: "catégorie" }),
    ).toBeTruthy();
    expect(
      screen.getByRole("columnheader", { name: "Référence" }),
    ).toBeTruthy();
    expect(
      screen.getByRole("columnheader", { name: "Comparée" }),
    ).toBeTruthy();
    expect(screen.getByRole("rowheader", { name: "A" })).toBeTruthy();
    expect(
      screen.getByRole("rowheader", { name: "catégorie inconnue" }),
    ).toBeTruthy();
    expect(screen.getByText("100,00 BRL")).toBeTruthy();
    expect(screen.getByText("150,00 BRL")).toBeTruthy();
    expect(screen.getByText("10,00 BRL")).toBeTruthy();
    expect(screen.getByText("15,00 BRL")).toBeTruthy();
  });

  it("refuse explicitement un empilement négatif, des séries désalignées ou bar multi-séries", () => {
    const { rerender } = render(
      <MultiSeriesBarChart
        spec={{
          ...spec,
          type: "stacked_bar",
          series: [
            spec.series[0],
            {
              name: "Comparée",
              points: [
                { label: "A", value: -1 },
                { label: "catégorie inconnue", value: 15 },
              ],
            },
          ],
        }}
      />,
    );
    expect(
      screen.getByText(
        "Un graphique empilé refuse les valeurs négatives : le graphique n'est pas dessiné.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();

    rerender(
      <MultiSeriesBarChart
        spec={{
          ...spec,
          series: [
            spec.series[0],
            {
              name: "Comparée",
              points: [{ label: "A", value: 150 }],
            },
          ],
        }}
      />,
    );
    expect(
      screen.getByText(
        "Séries désalignées : toutes les séries doivent avoir le même nombre de points.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();

    rerender(<MultiSeriesBarChart spec={{ ...spec, type: "bar" }} />);
    expect(
      screen.getByText(
        "Ce graphique déclare 2 séries : le rendu public n'en accepte qu'une.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("charge le renderer en différé puis expose un SVG nommé avec les barres", async () => {
    render(<MultiSeriesBarChart spec={spec} />);

    expect(screen.getByRole("status").textContent).toContain(
      "Chargement du graphique",
    );

    await waitFor(() => {
      const svg = document.querySelector('svg[role="application"]');
      expect(svg).toBeTruthy();
      expect(svg?.getAttribute("aria-label")).toBe(
        "Revenu par segment et par période — revenu produits (BRL)",
      );
      expect(svg?.querySelectorAll(".recharts-bar-rectangle").length).toBe(4);
    });
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("empile les séries dans un même stack pour stacked_bar", async () => {
    render(
      <MultiSeriesBarChart
        spec={{
          ...spec,
          type: "stacked_bar",
          title: "Composition",
          subtitle: "par catégorie",
        }}
      />,
    );

    await waitFor(() => {
      const svg = document.querySelector('svg[role="application"]');
      expect(svg).toBeTruthy();
      expect(svg?.querySelectorAll(".recharts-bar-rectangle").length).toBe(4);
    });
  });
});
