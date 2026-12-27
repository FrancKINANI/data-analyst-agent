import { describe, expect, it } from "vitest";

import type { ChartSpec } from "./api";
import {
  chartIssue,
  chartRows,
  chartSummary,
  fillFor,
  formatValue,
  multiSeriesData,
  seriesColor,
  seriesDashArray,
  summaryLine,
} from "./chart";

const spec: ChartSpec = {
  type: "bar",
  title: "Contributions",
  x: { label: "segment", type: "category" },
  y: { label: "variation", unit: "BRL" },
  series: [
    {
      name: "contribution",
      points: [
        { label: "A", value: 200, emphasis: "increase" },
        { label: "B", value: -100, emphasis: "decrease" },
        { label: "C", value: 0, emphasis: "neutral" },
        { label: "inconnu", value: 50, emphasis: "unknown" },
      ],
    },
  ],
};

const lineSpec: ChartSpec = {
  type: "line",
  title: "Revenu mensuel",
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
};

const groupedSpec: ChartSpec = {
  type: "grouped_bar",
  title: "Revenu par segment et par période",
  x: { label: "catégorie", type: "category" },
  y: { label: "revenu produits", unit: "BRL" },
  series: [
    {
      name: "Référence",
      points: [
        { label: "A", value: 100 },
        { label: "catégorie inconnue", value: 10 },
        { label: "B", value: 40 },
      ],
    },
    {
      name: "Comparée",
      points: [
        { label: "A", value: 150 },
        { label: "catégorie inconnue", value: 15 },
        { label: "B", value: 38 },
      ],
    },
  ],
};

const stackedSpec: ChartSpec = {
  type: "stacked_bar",
  title: "Composition du revenu par segment",
  x: { label: "période", type: "category" },
  y: { label: "revenu produits", unit: "BRL" },
  series: [
    {
      name: "A",
      points: [
        { label: "référence", value: 100 },
        { label: "comparée", value: 150 },
      ],
    },
    {
      name: "B",
      points: [
        { label: "référence", value: 40 },
        { label: "comparée", value: 38 },
      ],
    },
  ],
};

describe("chartRows", () => {
  it("normalise les largeurs sur la plus grande valeur absolue", () => {
    const rows = chartRows(spec);
    expect(rows.map((row) => row.widthPercent)).toEqual([100, 50, 0, 25]);
  });

  it("conserve le signe pour placer la barre de part et d'autre de zéro", () => {
    const rows = chartRows(spec);
    expect(rows[0].positive).toBe(true);
    expect(rows[1].positive).toBe(false);
  });

  it("transmet l'emphase sans la réinterpréter", () => {
    expect(chartRows(spec).map((row) => row.emphasis)).toEqual([
      "increase",
      "decrease",
      "neutral",
      "unknown",
    ]);
  });

  it("ne divise pas par zéro quand toutes les valeurs sont nulles", () => {
    const rows = chartRows({
      ...spec,
      series: [
        {
          name: "plat",
          points: [{ label: "A", value: 0, emphasis: "neutral" }],
        },
      ],
    });
    expect(rows[0].widthPercent).toBe(0);
  });
});

describe("chartIssue", () => {
  it("accepte un spec bar mono-série valide", () => {
    expect(chartIssue(spec)).toBeNull();
  });

  it("refuse explicitement un spec multi-séries au lieu de n'en rendre qu'une", () => {
    expect(
      chartIssue({
        ...spec,
        series: [spec.series[0], { name: "autre", points: [] }],
      }),
    ).toBe(
      "Ce graphique déclare 2 séries : le rendu public n'en accepte qu'une.",
    );
  });

  it("refuse une série vide ou absente sans dessiner de graphique", () => {
    expect(chartIssue({ ...spec, series: [] })).toBe(
      "Aucune série à représenter : le graphique n'est pas dessiné.",
    );
    expect(
      chartIssue({
        ...spec,
        series: [{ name: "vide", points: [] }],
      }),
    ).toBe("Aucune donnée à représenter : le graphique n'est pas dessiné.");
  });

  it("refuse un type inconnu et les valeurs non finies", () => {
    expect(
      chartIssue({ ...spec, type: "pie" as unknown as "bar" }),
    ).toContain("Type de graphique non pris en charge");
    expect(
      chartIssue({
        ...spec,
        series: [
          {
            name: "nan",
            points: [{ label: "A", value: Number.NaN, emphasis: "neutral" }],
          },
        ],
      }),
    ).toBe("Valeur non finie : le graphique n'est pas dessiné.");
  });

  it("accepte une courbe mono-série temporelle et transmet l'absence d'emphase", () => {
    expect(chartIssue(lineSpec)).toBeNull();
    expect(chartRows(lineSpec).map((row) => row.emphasis)).toEqual([
      null,
      null,
      null,
    ]);
  });

  it("refuse explicitement une courbe incomplète, non temporelle ou avec emphase", () => {
    expect(
      chartIssue({
        ...lineSpec,
        x: { label: "Mois", type: "category" },
      }),
    ).toBe(
      "Axe des abscisses incompatible : une courbe exige un axe temporel.",
    );
    expect(
      chartIssue({
        ...lineSpec,
        series: [
          {
            name: "un point",
            points: [{ label: "janv. 2017", value: 100 }],
          },
        ],
      }),
    ).toBe(
      "Une courbe exige au moins 2 points : le graphique n'est pas dessiné.",
    );
    expect(
      chartIssue({
        ...lineSpec,
        series: [
          {
            name: "avec emphase",
            points: [
              { label: "janv. 2017", value: 100, emphasis: "increase" },
              { label: "févr. 2017", value: 120 },
            ],
          },
        ],
      }),
    ).toBe(
      "Une courbe n'accepte pas de mise en évidence : le graphique n'est pas dessiné.",
    );
    expect(
      chartIssue({
        ...lineSpec,
        series: [lineSpec.series[0], { name: "autre", points: [] }],
      }),
    ).toBe(
      "Ce graphique déclare 2 séries : le rendu public n'en accepte qu'une.",
    );
    expect(
      chartIssue({
        ...spec,
        x: { label: "segment", type: "temporal" },
      }),
    ).toBe(
      "Axe des abscisses incompatible : un graphique en barres exige des catégories.",
    );
  });
});

describe("multi-series", () => {
  it("déplie les séries sans recalculer ni réordonner les valeurs", () => {
    const data = multiSeriesData(groupedSpec);
    expect(data.labels).toEqual(["A", "catégorie inconnue", "B"]);
    expect(data.series.map((serie) => serie.name)).toEqual([
      "Référence",
      "Comparée",
    ]);
    expect(data.rows.map((row) => row.values)).toEqual([
      [100, 150],
      [10, 15],
      [40, 38],
    ]);
  });

  it("accepte grouped_bar et stacked_bar multi-séries alignées", () => {
    expect(chartIssue(groupedSpec)).toBeNull();
    expect(chartIssue(stackedSpec)).toBeNull();
  });

  it("refuse séries désalignées, emphase, mauvais nombre de séries ou empilement négatif", () => {
    expect(
      chartIssue({
        ...groupedSpec,
        series: [groupedSpec.series[0], { name: "autre", points: [] }],
      }),
    ).toBe(
      "Séries désalignées : toutes les séries doivent avoir le même nombre de points.",
    );
    expect(
      chartIssue({
        ...groupedSpec,
        series: [
          groupedSpec.series[0],
          {
            name: "Comparée",
            points: [
              { label: "A", value: 150 },
              { label: "X", value: 15 },
              { label: "B", value: 38 },
            ],
          },
        ],
      }),
    ).toBe(
      "Séries désalignées : les libellés de catégories doivent être identiques pour chaque série.",
    );
    expect(
      chartIssue({
        ...groupedSpec,
        series: [
          {
            name: "Référence",
            points: [
              { label: "A", value: 100, emphasis: "neutral" },
              { label: "B", value: 40 },
            ],
          },
          {
            name: "Comparée",
            points: [
              { label: "A", value: 150 },
              { label: "B", value: 38 },
            ],
          },
        ],
      }),
    ).toBe(
      "Un graphique multi-séries n'accepte pas de mise en évidence : le graphique n'est pas dessiné.",
    );
    expect(
      chartIssue({ ...groupedSpec, series: [groupedSpec.series[0]] }),
    ).toBe(
      "Un graphique grouped_bar exige entre 2 et 8 séries : le graphique n'est pas dessiné.",
    );
    expect(
      chartIssue({
        ...stackedSpec,
        series: [
          stackedSpec.series[0],
          {
            name: "B",
            points: [
              { label: "référence", value: -1 },
              { label: "comparée", value: 38 },
            ],
          },
        ],
      }),
    ).toBe(
      "Un graphique empilé refuse les valeurs négatives : le graphique n'est pas dessiné.",
    );
  });

  it("résume catégories, séries, unité et seau inconnu", () => {
    expect(chartSummary(groupedSpec)).toBe(
      "Revenu par segment et par période : 3 catégories, 2 séries, revenu produits en BRL, valeurs de 10,00 à 150,00, seau inconnu présent.",
    );
    expect(summaryLine(groupedSpec)).toBe(
      "3 catégories · 2 séries · revenu produits",
    );
    expect(chartSummary(stackedSpec)).toBe(
      "Composition du revenu par segment : 2 catégories, 2 séries, revenu produits en BRL, valeurs de 38,00 à 150,00.",
    );
  });

  it("fournit des couleurs et motifs distincts pour les séries", () => {
    expect(seriesColor(0)).not.toBe(seriesColor(1));
    expect(seriesDashArray(0)).not.toBe(seriesDashArray(1));
  });
});

describe("chartSummary", () => {
  it("décrit les points, l'unité et les bornes sans recalculer autre chose", () => {
    expect(chartSummary(spec)).toBe(
      "Contributions : 4 points, variation en BRL, valeurs de -100,00 à 200,00, seau inconnu présent.",
    );
  });

  it("n'invente ni unité ni mention de seau inconnu", () => {
    expect(
      chartSummary({
        ...spec,
        y: { label: "variation", unit: null },
        series: [
          {
            name: "contribution",
            points: [{ label: "A", value: 2, emphasis: "neutral" }],
          },
        ],
      }),
    ).toBe(
      "Contributions : 1 point, variation, valeurs de 2,00 à 2,00.",
    );
  });

  it("résume une courbe sans mentionner de seau inconnu", () => {
    expect(chartSummary(lineSpec)).toBe(
      "Revenu mensuel : 3 points, Revenu produits en BRL, valeurs de 100,00 à 140,00.",
    );
    expect(summaryLine(lineSpec)).toBe("3 points · Revenu produits");
  });
});

describe("fillFor", () => {
  it("associe chaque emphase à une couleur de thème", () => {
    expect(fillFor("increase")).toBe("var(--ok)");
    expect(fillFor("decrease")).toBe("var(--bad)");
    expect(fillFor("neutral")).toBe("var(--accent)");
    expect(fillFor("unknown")).toBe("var(--warn)");
  });
});

describe("formatValue", () => {
  it("formate en français avec deux décimales et l'unité", () => {
    const text = formatValue(1234.5, "BRL");
    expect(text).toContain("1");
    expect(text).toContain(",50");
    expect(text).toContain("BRL");
  });

  it("n'ajoute aucune unité absente", () => {
    expect(formatValue(2.5)).not.toContain("BRL");
  });
});
