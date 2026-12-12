import { describe, expect, it } from "vitest";

import type { ChartSpec } from "./api";
import { chartRows, formatValue } from "./chart";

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
