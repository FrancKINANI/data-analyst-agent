// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it } from "vitest";

import type { ChartSpec } from "@/lib/api";
import { LineChart } from "./line-chart";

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
  type: "line",
  title: "Revenu mensuel",
  subtitle: "2017-01-01 → 2017-03-31 ; mois partiels : 2017-03",
  x: { label: "Mois", type: "temporal" },
  y: { label: "Revenu produits", unit: "BRL" },
  series: [
    {
      name: "revenu mensuel",
      points: [
        { label: "janv. 2017", value: 100 },
        { label: "févr. 2017", value: 120 },
        { label: "mars 2017", value: 140 },
      ],
    },
  ],
  source: "olist_postgres",
};

describe("LineChart — enveloppe accessible et parité", () => {
  it("affiche titre, sous-titre, axes, période partielle et tableau sans emphase", () => {
    render(<LineChart spec={spec} />);

    expect(screen.getByText("Revenu mensuel")).toBeTruthy();
    expect(
      screen.getByText("2017-01-01 → 2017-03-31 ; mois partiels : 2017-03"),
    ).toBeTruthy();
    expect(
      screen.getByText(
        "axe des abscisses : Mois · axe des ordonnées : Revenu produits (BRL)",
      ),
    ).toBeTruthy();
    expect(
      screen.getByText(
        "Revenu mensuel : 3 points, Revenu produits en BRL, valeurs de 100,00 à 140,00.",
      ),
    ).toBeTruthy();
    expect(screen.getByText("3 points · Revenu produits")).toBeTruthy();

    const summary = screen.getByText("Voir les données en tableau (3 points)");
    expect(summary.closest("details")).toBeTruthy();
    expect(screen.getByRole("table")).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Mois" })).toBeTruthy();
    expect(
      screen.getByRole("columnheader", { name: "Revenu produits" }),
    ).toBeTruthy();
    expect(screen.queryByText("Mise en évidence")).toBeNull();
    expect(screen.getByRole("rowheader", { name: "janv. 2017" })).toBeTruthy();
    expect(screen.getByText("100,00 BRL")).toBeTruthy();
    expect(screen.getByText("120,00 BRL")).toBeTruthy();
    expect(screen.getByText("140,00 BRL")).toBeTruthy();
    expect(screen.queryByText("neutre")).toBeNull();
  });

  it("refuse explicitement une courbe à un seul point, multi-séries ou avec emphase", () => {
    const { rerender } = render(
      <LineChart
        spec={{
          ...spec,
          series: [
            {
              name: "un point",
              points: [{ label: "janv. 2017", value: 100 }],
            },
          ],
        }}
      />,
    );
    expect(
      screen.getByText(
        "Une courbe exige au moins 2 points : le graphique n'est pas dessiné.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();

    rerender(
      <LineChart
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

    rerender(
      <LineChart
        spec={{
          ...spec,
          series: [
            {
              name: "avec emphase",
              points: [
                { label: "janv. 2017", value: 100, emphasis: "increase" },
                { label: "févr. 2017", value: 120 },
              ],
            },
          ],
        }}
      />,
    );
    expect(
      screen.getByText(
        "Une courbe n'accepte pas de mise en évidence : le graphique n'est pas dessiné.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("refuse une série vide ou un axe non temporel sans dessiner de graphique", () => {
    const { rerender } = render(
      <LineChart spec={{ ...spec, series: [{ name: "vide", points: [] }] }} />,
    );
    expect(
      screen.getByText(
        "Aucune donnée à représenter : le graphique n'est pas dessiné.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();

    rerender(
      <LineChart spec={{ ...spec, x: { label: "Mois", type: "category" } }} />,
    );
    expect(
      screen.getByText(
        "Axe des abscisses incompatible : une courbe exige un axe temporel.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("charge le renderer en différé avec un fallback accessible puis expose un SVG nommé", async () => {
    render(<LineChart spec={spec} />);

    expect(screen.getByRole("status").textContent).toContain(
      "Chargement du graphique",
    );

    await waitFor(() => {
      const svg = document.querySelector('svg[role="application"]');
      expect(svg).toBeTruthy();
      expect(svg?.getAttribute("aria-label")).toBe(
        "Revenu mensuel — Revenu produits (BRL)",
      );
      const labels = Array.from(svg?.querySelectorAll("text") ?? []).map(
        (node) => node.textContent ?? "",
      );
      expect(labels).toContain("100,00");
      expect(labels.some((label) => label.includes("janv. 2017"))).toBe(true);
    });
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("trace des segments linéaires sans aire ni point inventé", async () => {
    render(<LineChart spec={spec} />);

    await waitFor(() => {
      const svg = document.querySelector('svg[role="application"]');
      expect(svg).toBeTruthy();
      const curve = svg?.querySelector(".recharts-line-curve");
      expect(curve).toBeTruthy();
      const d = curve?.getAttribute("d") ?? "";
      expect(d).toMatch(/L/);
      expect(d).not.toMatch(/[CQ]/);
      expect(curve?.getAttribute("fill")).toBe("none");
      expect(svg?.querySelector(".recharts-area")).toBeNull();
      expect(svg?.querySelectorAll(".recharts-line-dots circle").length).toBe(3);
    });
  });
});
