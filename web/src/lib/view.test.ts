import { describe, expect, it } from "vitest";

import { hasTruncatedTrace, relativeTime } from "./view";

describe("hasTruncatedTrace", () => {
  it("ignore l'absence de trace", () => {
    expect(hasTruncatedTrace()).toBe(false);
    expect(hasTruncatedTrace([])).toBe(false);
    expect(hasTruncatedTrace([null, {}])).toBe(false);
  });

  it("signale une seule requête tronquée", () => {
    expect(
      hasTruncatedTrace([{ row_count: 10 }, { truncated: true }]),
    ).toBe(true);
  });

  it("lit aussi le drapeau porté directement par la trace", () => {
    expect(hasTruncatedTrace([], true)).toBe(true);
    expect(hasTruncatedTrace([], null)).toBe(false);
  });
});

describe("relativeTime", () => {
  const now = Date.parse("2026-12-13T12:05:00Z");

  it("lit le format SQLite comme de l'UTC", () => {
    expect(relativeTime("2026-12-13 12:00:00", now)).toBe("il y a 5 minutes");
  });

  it("accepte un horodatage ISO avec fuseau", () => {
    expect(relativeTime("2026-12-13T10:05:00Z", now)).toBe("il y a 2 heures");
  });

  it("n'invente rien quand la valeur manque ou est illisible", () => {
    expect(relativeTime(undefined, now)).toBe("—");
    expect(relativeTime("pas une date", now)).toBe("—");
  });
});
