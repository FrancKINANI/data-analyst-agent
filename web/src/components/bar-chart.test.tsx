// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it } from "vitest";

import type { ChartSpec } from "@/lib/api";
import { BarChart } from "./bar-chart";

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
  type: "bar",
  title: "Contributions",
  subtitle: "par catégorie (v1)",
  x: { label: "segment", type: "category" },
  y: { label: "variation", unit: "BRL" },
  series: [
    {
      name: "contribution",
      points: [
        { label: "A", value: 200, emphasis: "increase" },
        { label: "B", value: -100, emphasis: "decrease" },
        { label: "inconnu", value: 50, emphasis: "unknown" },
      ],
    },
  ],
  source: "olist_postgres",
};

describe("BarChart — enveloppe accessible et parité", () => {
  it("affiche titre, sous-titre, unité, légende et résumé accessible contrôlé", () => {
    render(<BarChart spec={spec} />);

    expect(screen.getByText("Contributions")).toBeTruthy();
    expect(screen.getByText("par catégorie (v1)")).toBeTruthy();
    expect(screen.getByText(/axe des abscisses : segment/)).toBeTruthy();
    expect(screen.getAllByText("hausse").length).toBeGreaterThan(0);
    expect(screen.getAllByText("baisse").length).toBeGreaterThan(0);
    expect(screen.getAllByText("seau inconnu").length).toBeGreaterThan(0);
    expect(
      screen.getByText(
        "Contributions : 3 points, variation en BRL, valeurs de -100,00 à 200,00, seau inconnu présent.",
      ),
    ).toBeTruthy();
  });

  it("fournit un tableau alternatif avec les valeurs et emphases exactes", () => {
    render(<BarChart spec={spec} />);

    const summary = screen.getByText("Voir les données en tableau (3 points)");
    expect(summary.closest("details")).toBeTruthy();
    expect(screen.getByRole("table")).toBeTruthy();
    expect(screen.getByRole("rowheader", { name: "A" })).toBeTruthy();
    expect(screen.getByText("200,00 BRL")).toBeTruthy();
    expect(screen.getByText("-100,00 BRL")).toBeTruthy();
    expect(screen.getByText("50,00 BRL")).toBeTruthy();
  });

  it("refuse explicitement un graphique multi-séries sans en masquer une", () => {
    render(
      <BarChart
        spec={{
          ...spec,
          series: [spec.series[0], { name: "autre", points: spec.series[0].points }],
        }}
      />,
    );

    expect(
      screen.getByText(
        "Ce graphique déclare 2 séries : le rendu public n'en accepte qu'une.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("ne dessine pas de graphique quand les données sont vides", () => {
    render(
      <BarChart spec={{ ...spec, series: [{ name: "vide", points: [] }] }} />,
    );

    expect(
      screen.getByText(
        "Aucune donnée à représenter : le graphique n'est pas dessiné.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("charge le renderer en différé avec un fallback accessible puis expose un SVG nommé", async () => {
    render(<BarChart spec={spec} />);

    expect(screen.getByRole("status").textContent).toContain(
      "Chargement du graphique",
    );

    await waitFor(() => {
      const svg = document.querySelector('svg[role="application"]');
      expect(svg).toBeTruthy();
      expect(svg?.getAttribute("aria-label")).toBe(
        "Contributions — variation (BRL)",
      );
      const labels = Array.from(svg?.querySelectorAll("text") ?? []).map(
        (node) => node.textContent,
      );
      expect(labels).toEqual(
        expect.arrayContaining(["200,00 BRL", "-100,00 BRL", "50,00 BRL"]),
      );
    });
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("représente une valeur nulle par un marqueur ponctuel à zéro, pas une barre", async () => {
    render(
      <BarChart
        spec={{
          ...spec,
          series: [
            {
              name: "contribution",
              points: [
                { label: "A", value: 200, emphasis: "increase" },
                { label: "C", value: 0, emphasis: "neutral" },
              ],
            },
          ],
        }}
      />,
    );

    await waitFor(() => {
      const svg = document.querySelector('svg[role="application"]');
      expect(svg).toBeTruthy();
      const marker = svg?.querySelector(".recharts-bar-rectangle circle");
      expect(marker?.getAttribute("r")).toBe("3");
      expect(marker?.getAttribute("fill")).toBe("var(--accent)");
      expect(svg?.querySelectorAll(".recharts-bar-rectangle path").length).toBe(1);
      const zeroLabel = Array.from(svg?.querySelectorAll("text") ?? []).find(
        (node) => node.textContent === "0,00 BRL",
      );
      const zeroLine = svg?.querySelector(".recharts-reference-line-line");
      expect(zeroLabel?.getAttribute("text-anchor")).toBe("start");
      expect(Number(zeroLabel?.getAttribute("x"))).toBeGreaterThan(
        Number(zeroLine?.getAttribute("x1")),
      );
    });
  });

  it("place une valeur négative à droite de zéro pour ne pas heurter un libellé long", async () => {
    render(
      <BarChart
        spec={{
          ...spec,
          series: [
            {
              name: "contribution",
              points: [
                {
                  label: "catégorie très longue",
                  value: -150,
                  emphasis: "decrease",
                },
              ],
            },
          ],
        }}
      />,
    );

    await waitFor(() => {
      const svg = document.querySelector('svg[role="application"]');
      const label = Array.from(svg?.querySelectorAll("text") ?? []).find(
        (node) => node.textContent === "-150,00 BRL",
      );
      const zeroLine = svg?.querySelector(".recharts-reference-line-line");
      const category = Array.from(svg?.querySelectorAll("text") ?? []).find(
        (node) => node.textContent?.startsWith("catégorie très"),
      );
      expect(category).toBeTruthy();
      expect(label?.getAttribute("text-anchor")).toBe("start");
      expect(Number(label?.getAttribute("x"))).toBe(
        Number(zeroLine?.getAttribute("x1")) + 6,
      );
      expect(Number(category?.getAttribute("x"))).toBeLessThan(0);
    });
  });
});
